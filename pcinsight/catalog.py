"""Local-first identity resolution for every input surface."""
from copy import copy, deepcopy
import csv
import hashlib
import re
from pathlib import Path
from threading import Lock
from urllib.parse import urlencode, quote
from rapidfuzz.fuzz import ratio
from rapidfuzz.process import extract_iter
from .money import clean, Clarify
from .part_data import DETAILS, PartData, REFERENCE_TABLES, sources, summary

KINDS = {"cpu":"CPU", "board":"메인보드", "gpu":"그래픽카드", "ram":"메모리",
         "ssd":"저장장치", "psu":"파워", "case":"케이스", "cooler":"쿨러"}
FILES = {
    "cpu": ("cpu_spec","cpus","cpus_wiki"), "board": ("board_spec","boards","motherboards"),
    "gpu": ("gpu_chip_spec","gpu_spec","gpu_card_spec","gpu_cards","gpu_chips_wiki","gpus"),
    "ram": ("ram_spec","memory_spec","ram_kits","ram"),
    "ssd": ("ssd_spec","ssds","storage_spec"), "psu": ("psu_spec","psus","power_spec"),
    "case": ("case_spec","cases"), "cooler": ("cooler_spec","coolers")
}
LABELS={
 "socket":"소켓","chipset":"칩셋","cores":"코어","threads":"스레드","family":"제품군",
 "memory_types":"지원 메모리","memory_type":"메모리 규격","form_factor":"규격",
 "base_ghz":"기본 GHz","boost_ghz":"부스트 GHz","tdp_w":"TDP (W)","base_power_w":"기본 전력 (W)",
 "max_memory_gb":"최대 메모리 (GB)","dimm_slots":"메모리 슬롯","release":"출시","igpu":"내장 그래픽",
 "memory_speed":"메모리 속도","pcie":"PCIe","m2_slots":"M.2 슬롯","sata_ports":"SATA 포트",
 "vram_gb":"VRAM (GB)","length_mm":"길이 (mm)","recommended_psu_w":"권장 파워 (W)",
 "wattage_w":"출력 (W)","type":"종류","total_gb":"총 용량 (GB)","capacity_gb":"용량 (GB)",
 "max_gpu_length_mm":"허용 길이 (mm)","summary":"검색 요약"
}
LABELS.update(DETAILS)
HAN={"삼성전자":"samsung","삼성":"samsung","하이닉스":"hynix","크루셜":"crucial",
     "마이크론":"micron","커세어":"corsair","지스킬":"gskill","킹스톤":"kingston","렉사":"lexar",
     "팀그룹":"teamgroup","아크":"arc","라이젠":"ryzen","지포스":"geforce","라데온":"radeon","인텔":"intel","코어":"core","에이엠디":"amd",
     "기가바이트":"gigabyte","아수스":"asus","에이수스":"asus","애즈락":"asrock","엔비디아":"nvidia",
     "녹투아":"noctua","딥쿨":"deepcool","써멀라이트":"thermalright","서멀라이트":"thermalright",
     "아틱":"arctic","쿨러마스터":"coolermaster","쿨러 마스터":"coolermaster","비콰이어트":"bequiet",
     "아이디쿨링":"idcooling","잘만":"zalman","리안리":"lianli","엔지엑스티":"nzxt",
     "에즈락":"asrock","엠에스아이":"msi","와이파이":"wifi","슈퍼":"super","에이엠포":"am4"}



def norm(s):
    s=clean(s)
    if not s.isascii():
        for a,b in HAN.items():
            s=s.replace(a,b)
    s=re.sub(r"\((?:r|tm|정품|벌크|멀티팩)\)|정품|벌크|멀티팩|병행수입","",s)
    return re.sub(r"[^a-z0-9가-힣+]","",s)


def names(kind, name, aliases=()):
    full=norm(name)
    model=re.sub(r"^(?:amd|intel|nvidia|asus|msi|asrock|gigabyte)(?=.{4,})","",full)
    choices={full,model,*(norm(x) for x in aliases)}
    if kind=="cpu":
        short=re.sub(r"^(?:core|ryzen[3579])","",model)
        if model.startswith("ryzen"):
            choices.add("ryzen"+short)
        choices.update([short,re.sub(r"^i[3579](?=\d{4,})","",short)])
    if kind=="gpu":
        choices.add(re.sub("^(?:geforce|radeon)","",model))
    return {x for x in choices if x}


def make_part(kind, name, specs=None, source="", origin="직접 입력", aliases=(), prefer=""):
    name=" ".join(name.split())
    if kind not in KINDS or len(name)>150 or len(norm(name))<2 or "://" in name:
        raise Clarify("부품 분류와 모델명을 확인해 주세요.")
    key=hashlib.sha256((kind+"|"+clean(name)).encode()).hexdigest()[:24]
    if prefer not in ("danawa","ali"):
        prefer="danawa"
    return dict(id=key,kind=kind,name=name,specs=specs or {},source=source,
                origin=origin,aliases=list(aliases),preferred=prefer)


def shopping(part):
    q=part["name"]
    slug=re.sub(r"[^\w]+","-",clean(q)).strip("-") or "computer"
    return {"danawa":"https://search.danawa.com/dsearch.php?"+urlencode({"query":q}),
            "ali":"https://www.aliexpress.com/w/wholesale-"+quote(slug)+".html?"+urlencode({"SearchText":q})}


def part_details(p):
    return [[label,p["specs"][key]] for key,label in LABELS.items() if p["specs"].get(key)]


def public(p):
    short=summary(p["kind"],p["specs"])
    return dict(p,info=short,links=shopping(p),details=part_details(p))


FOLD=str.maketrans({"o":"0","i":"1","l":"1"})


def similarity(q,a):
    # OCR alternatives can propose a candidate but can never make it an exact hit.
    return max(ratio(q,a),min(99.9,ratio(q.translate(FOLD),a.translate(FOLD))))


def grade(spec):
    level=next((str(spec[k]).strip().upper() for k in ("verify_level","grade","data_grade")
                if spec.get(k) not in (None,"")), "")
    return level if level in ("A","B") else "C"


class _ReadOnlyList(list):
    """Retain list equality with estimates read back from JSON."""
    def _readonly(self,*args,**kwargs):
        raise TypeError("Shared catalog lists cannot be edited")

    __setitem__=__delitem__=__iadd__=__imul__=append=clear=extend=insert=pop=remove=reverse=sort=_readonly

    def __deepcopy__(self,memo):
        return list(self)


class _ReadOnlyRecord(dict):
    """JSON-compatible, flat CSV values. Working copies used in reports stay editable."""
    def _readonly(self,*args,**kwargs):
        raise TypeError("Shared catalog records cannot be edited")

    __setitem__=__delitem__=__ior__=clear=pop=popitem=setdefault=update=_readonly

    def __deepcopy__(self,memo):
        return deepcopy(dict(self),memo)


class CatalogSource:
    """Load bundled data once per web application, never a user's additions."""
    def __init__(self,directory):
        self.directory=directory
        self._lock=Lock()
        self._base=None

    def create(self,extras=()):
        with self._lock:
            if self._base is None:
                self._base=Catalog(self.directory,shared=True)
        return self._base.fork(extras)


class Catalog:
    def __init__(self, directory: Path, extras=(), *, shared=False):
        self.by_kind={k:{} for k in KINDS}
        self.keys={}
        self.parts={}
        self.inventory={k:dict.fromkeys("ABC",0) for k in KINDS}
        self.verified={k:[] for k in KINDS}
        self._aliases={}
        self._listings={}
        self.warnings=[]
        self.directory=directory
        self.exact={k:{} for k in KINDS}
        self.reference=PartData(lambda stem:self._rows(directory/(stem+".csv")),norm)
        self.chipsets=self.reference.chipsets
        self.references={REFERENCE_TABLES[k]:len(v) for k,v in self.reference.tables.items() if v}
        for kind,files in FILES.items():
            for filename in files:
                rows=list(self._rows(directory/(filename+".csv")))
                loaded=0
                for name,row,aliases in self.reference.models(kind,filename,rows):
                    source=row.get("source_url") or row.get("source","")
                    urls=sources(source)
                    for key in ("chipset_source","encoder_source","jedec_source","chip_source"):
                        urls.extend(sources(row.get(key,"")))
                    pref=row.get("preferred_store","")
                    if row.get("china_budget","").lower() in ("1","true","예","yes"):
                        pref="ali"
                    try:
                        part=make_part(kind,name,row,urls[0] if urls else source,"보유 자료",aliases,pref)
                    except Clarify:
                        continue
                    if part["id"] in self.parts:
                        continue
                    part["sources"]=list(dict.fromkeys(urls))
                    if shared:
                        part=_ReadOnlyRecord(part,specs=_ReadOnlyRecord(row),
                                             aliases=_ReadOnlyList(part["aliases"]),
                                             sources=_ReadOnlyList(part["sources"]))
                    self.add(part)
                    loaded+=1
                if loaded!=len(rows):
                    self.warnings.append(f"{filename}.csv · 중복 또는 모델명 확인 필요 {len(rows)-loaded}행")
        # These sheets reuse the canonical CSV models, including capacity variants.
        # Keep quote additions and the count of independent reference rows separate.
        self.model_sheets={KINDS[k]:tuple(self.by_kind[k].values()) for k in ("ssd","cooler") if self.by_kind[k]}
        self.sheet_counts={**self.references,**{title:len(parts) for title,parts in self.model_sheets.items()}}
        for part in extras:
            self.add(part)

    def fork(self,extras=()):
        # Only immutable records, alias buckets and CSV reference tables are shared.
        child=copy(self)
        child.parts=self.parts.copy()
        child.keys=self.keys.copy()
        child.warnings=self.warnings.copy()
        child.by_kind={k:v.copy() for k,v in self.by_kind.items()}
        child.exact={k:v.copy() for k,v in self.exact.items()}
        child.inventory={k:v.copy() for k,v in self.inventory.items()}
        child.verified={k:v.copy() for k,v in self.verified.items()}
        child._aliases={}
        child._listings={}
        for part in extras:
            child.add(part)
        return child

    def describe_sheet(self,title):
        if title not in self.model_sheets:
            return self.reference.describe(title)
        rows=[]
        for part in self.model_sheets[title]:
            specs=part["specs"]
            details=part_details(part)
            if specs.get("brand"):
                details.insert(0,["제조사",specs["brand"]])
            if part["sources"]:
                details.append(["출처"," · ".join(part["sources"])])
            rows.append(dict(name=part["name"],details=details))
        return rows

    def _rows(self,path):
        if not path.is_file() or path.is_symlink():
            return
        try:
            with path.open(encoding="utf-8-sig",newline="") as f:
                for row in csv.DictReader(f):
                    if None in row:
                        self.warnings.append(f"{path.name} 열 개수 오류")
                        continue
                    yield {k.strip().lower():v.strip() for k,v in row.items() if k and v}
        except (OSError,UnicodeError,csv.Error):
            self.warnings.append(f"{path.name}을 UTF-8 CSV로 확인해 주세요.")

    def add(self,p):
        if p["id"] in self.parts:
            return
        self.by_kind[p["kind"]][p["id"]]=p
        self.parts[p["id"]]=p
        kind=p["kind"]
        level=grade(p["specs"])
        self.inventory[kind][level]+=1
        if level!="C":
            self.verified[kind].append(p)
        self._aliases.pop(kind,None)
        self._listings.pop(kind,None)
        self.keys[p["id"]]=frozenset(names(kind,p["name"],p["aliases"]))
        index=self.exact[kind]
        for key in self.keys[p["id"]]:
            index[key]=(*index.get(key,()),p)

    def infer_kind(self,query):
        q=norm(query)
        hits=[k for k,index in self.exact.items() if q in index]
        return hits[0] if len(hits)==1 else None

    def resolve(self,kind,query):
        if kind not in KINDS or not (q:=norm(query)) or len(query)>150:
            raise Clarify("부품 종류를 고르고 모델명을 입력해 주세요.")
        index=self.exact[kind]
        exact=index.get(q,())
        if len(exact)==1:
            return {"status":"exact","query":query,"kind":kind,"items":[dict(public(exact[0]),score=100)]}
        # Score unique aliases in native code. A shared alias must expand to every
        # capacity/model variant, with the maximum original or OCR score per id.
        if kind not in self._aliases:
            keys=tuple(index)
            self._aliases[kind]=(keys,tuple(key.translate(FOLD) for key in keys))
        keys,folded=self._aliases[kind]
        best={}
        for word,choices,cap in ((q,keys,100.0),(q.translate(FOLD),folded,99.9)):
            for _,score,pos in extract_iter(word,choices,scorer=ratio,score_cutoff=90):
                for p in index[keys[pos]]:
                    ident=p["id"]
                    best[ident]=max(best.get(ident,0),min(cap,score))
        options=[dict(public(self.parts[ident]),score=round(score,2)) for ident,score in best.items()]
        options.sort(key=lambda p:(-p["score"],p["name"]))
        return {"status":"select" if options else "none","kind":kind,"query":query,"items":options}

    def browse(self,kind,query,offset=None):
        q=norm(query)
        # Partial search stays separate from the full >=90% spelling check.
        if kind not in self._listings:
            parts=sorted(self.by_kind[kind].values(),key=lambda p:p["name"].lower())
            self._listings[kind]=[dict(id=p["id"],name=p["name"],info=summary(kind,p["specs"]))
                                  for p in parts]
        rows=self._listings[kind]
        if q:
            rows=[r for r in rows if any(q in v for v in self.keys[r["id"]])]
            if q in self.exact[kind]:
                rows.sort(key=lambda r:q not in self.keys[r["id"]])
        if offset is None:
            return [row.copy() for row in rows]
        if type(offset) is not int or offset<0:
            raise Clarify("부품 목록의 시작 위치를 확인하세요.")
        return {"total":len(rows),"items":[row.copy() for row in rows[offset:offset+50]]}


def checks(parts, catalog):
    spec=lambda k:parts.get(k,{}).get("specs",{})
    board=spec("board")
    cpu=spec("cpu")
    result=[]
    def line(title,tag,desc):
        result.append(dict(title=title,level=tag,description=desc))
    if cpu.get("cores") and cpu.get("threads"):
        line("CPU 구성","info",f"{cpu['cores']}코어 {cpu['threads']}스레드 · 기본 {cpu.get('base_ghz','미상')} GHz · 부스트 {cpu.get('boost_ghz','미상')} GHz")
    if board.get("dimm_slots"):
        line("메모리 확장","info",f"{board.get('memory_types','규격 미상')} · 슬롯 {board['dimm_slots']}개 · 최대 {board.get('max_memory_gb','미상')} GB")
    if board.get("socket") and cpu.get("socket"):
        a,b=cpu["socket"],board["socket"]
        same=norm(a)==norm(b)
        line("CPU 소켓","ok" if same else "bad",f"CPU {a} / 보드 {b}. "+("소켓 일치. 세대와 BIOS 지원은 별도 확인하세요." if same else "소켓 불일치. 다른 보드 또는 CPU가 필요합니다."))
        chip=catalog.chipsets.get((norm(board.get("chipset","")),norm(b)))
        if chip and chip.get("cpu_families"):
            line("지원 계열","info",chip["cpu_families"])
    else:
        line("CPU 소켓","check","CPU와 보드의 소켓 자료가 모두 있어야 비교할 수 있습니다.")
    types=[]
    for mem in (cpu.get("memory_types",""),board.get("memory_types",board.get("memory_type","")),spec("ram").get("type","")):
        if vals:=set(re.findall(r"\bDDR[23456]\b",mem.upper())):
            types.append(vals)
    if len(types)>1:
        both=set.intersection(*types)
        line("메모리 규격","ok" if both else "bad",("공통 규격 "+" / ".join(sorted(both))) if both else "지원 메모리 규격이 다릅니다.")
    for a,b,x,y,t,unit in [("gpu","psu","recommended_psu_w","wattage_w","권장 파워","W"),("gpu","case","length_mm","max_gpu_length_mm","장착 공간","mm"),("cooler","case","height_mm","max_cooler_mm","쿨러 높이","mm")]:
        u,v=spec(a).get(x,""),spec(b).get(y,"")
        if str(u).isdigit() and str(v).isdigit():
            line(t,"ok" if int(v)>=int(u) else "bad",f"필요 {u}{unit} / 선택 {v}{unit}")
    return result
