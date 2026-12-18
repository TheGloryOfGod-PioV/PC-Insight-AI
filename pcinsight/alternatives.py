"""Specification-first replacements. Product searches require a new chat request."""
import math
import re
from .catalog import KINDS
from .compat import get, num, BAD, COND, CHECK, NA, power, eps_count
from .money import clean
from .specs import storage_text


def conflict(row):
    return row.get("provisional") or (BAD if row["why"].startswith("잠정 호환 불가") else row["status"])


def collisions(check):
    return [row for row in check["rows"] if conflict(row)==BAD]


def verdict(check):
    problems=collisions(check)
    definite=sum(row["status"]==BAD for row in problems)
    pending=len(problems)-definite
    parts=[]
    if definite:
        parts.append(f"호환 불가 {definite}건")
    if pending:
        parts.append(f"잠정 호환 불가 {pending}건")
    if not problems:
        parts.append(check["overall"])
    if problems:
        parts.append(", ".join(row["title"] for row in problems))
    return " · ".join(parts)


def _number(d,key,unit):
    v=num(d.get(key),unit)
    return int(v) if v and v==int(v) else v


def _ddr(s):
    return list(dict.fromkeys(re.findall(r"\b(?:LP)?DDR[2-6][LX]?\b",s.upper())))


def requirements(v,watts=0,case_type="",board_form=""):
    """Only report dimensions and power requirements supported by the build."""
    if get(v.get("system",{}),"device")=="노트북":
        return []
    b,g,p,k,f=[v.get(key,{}) for key in ("board","gpu","psu","case","cooler")]
    pw=power(v)
    result=[]
    def add(key,value,display):
        if value:
            terms.append(display)
            limits[key]=value

    terms,limits,notes=[],{},[]
    w=max(pw["recommended"] or 0,watts)
    if w:
        add("wattage",w,f"정격 {w:g}W 이상")
        if watts and watts>=(pw["recommended"] or 0):
            notes.append("요청한 출력 기준입니다.")
        if pw["partial"]:
            notes.append("일부 전력 정보가 없어 실제 구성의 소비 전력을 확인하세요.")
    else:
        notes.append("CPU 최대 전력과 GPU 소비 전력 또는 그래픽카드 권장 파워를 입력해 주세요.")
    pins=get(g,"power_pin","power_connectors")
    if pins and pins!="없음":
        add("connector",pins,"GPU 보조 전원 "+pins)
    eps=eps_count(get(b,"eps_connectors"))
    if eps:
        add("eps",eps,f"CPU 보조 전원 {eps:g}개 이상")
    form=get(k,"psu","psu_support")
    if form and re.search(r"[,/|·]",form):
        notes.append("케이스가 지원하는 규격 중 하나를 선택하세요. "+form)
    else:
        add("form",form,form+" 파워")
    if not form:
        notes.append("케이스의 파워 규격과 장착 가능 길이를 확인하세요.")
    if not pins or not eps:
        notes.append("GPU와 CPU 전원 단자도 확인하세요.")
    result.append(dict(kind="psu",title=KINDS["psu"],reason="정격 출력과 연결 규격",
                       criteria=terms,limits=limits,note=" ".join(notes)))

    terms,limits,notes=[],{},[]
    form=board_form or get(b,"form_factor")
    add("case_type",case_type,case_type)
    add("form",form,form+" 보드 지원")
    if not form:notes.append("메인보드 규격을 확인하세요.")
    length=_number(g,"length_mm","mm")
    if length:
        add("gpu_room",length,f"GPU 장착 공간 {length:g}mm 이상")
    elif get(g,"type") not in ("내장","없음"):
        notes.append("장착할 그래픽카드 길이를 확인하세요.")
    slots=num(get(g,"slots","slot_width"),"슬롯")
    if slots:
        add("slots",math.ceil(slots),f"확장 슬롯 {math.ceil(slots)}개 이상")
    radiator=num(get(f,"radiator","radiator_mm"),"mm")
    height=_number(f,"height_mm","mm")
    if radiator and get(f,"type") not in ("공랭","무팬","번들(박스)"):
        add("radiator",f"{radiator:g}mm",f"{radiator:g}mm 라디에이터 지원")
        notes.append("라디에이터와 팬을 장착한 뒤의 내부 여유를 확인하세요.")
    elif height and "수랭" not in get(f,"type"):
        add("cooler_room",height,f"CPU 쿨러 허용 높이 {height:g}mm 이상")
    else:
        notes.append("공랭 쿨러 높이나 수랭 라디에이터 크기를 확인하세요.")
    form=get(p,"form_factor")
    add("psu_form",form,form+" 파워 지원")
    length=num(get(p,"length","length_mm"),"mm")
    if length:add("psu_room",length,f"파워 장착 공간 {length:g}mm 이상")
    notes.append("배선과 팬을 위한 여유 공간도 확인하세요.")
    result.append(dict(kind="case",title=KINDS["case"],reason="장착 공간과 지원 규격",
                       criteria=terms,limits=limits,note=" ".join(notes)))
    return result


def alternatives(r):
    """One possible change per group. Don't claim that a label proves compatibility."""
    v=r["values"]
    c,b,g,m,s,k=[v.get(key,{}) for key in ("cpu","board","gpu","ram","ssd","case")]
    check=r.get("compat",{})
    options=r["options"]
    strategy=options.get("strategy","")
    focus={"CPU만 교체":"cpu","그래픽카드만 교체":"gpu"}.get(strategy)
    kinds=[]
    reasons={}
    def want(kind,reason):
        if kind not in kinds:
            kinds.append(kind)
            reasons[kind]=reason
    laptop=get(v.get("system",{}),"device")=="노트북"
    if focus and not laptop:
        want(focus,"요청한 교체 범위")
    for row in check.get("rows",[]):
        if conflict(row)!=BAD and not (row["code"] in ("CPU-03","MEM-05","GPU-03","GPU-04","COOL-02") and conflict(row)==COND):
            continue
        group=row["code"].split("-")[0]
        kind={"CPU":"cpu","MEM":"ram","PSU":"psu","GPU":"gpu","CASE":"case","COOL":"cooler","STO":"ssd"}[group]
        if row["code"] in ("GPU-01","STO-01"):
            kind="board"
        if row["code"]=="CPU-04":
            kind="gpu"
        if kind not in ("psu","case") and (not focus or focus==kind):
            want(kind,row["title"])
    game=r.get("game",{})
    tested={x["label"]:x for x in game.get("rows",[]) if game.get("actionable",True)}
    def goal(label):
        row=tested.get(label,{})
        return max((num(row.get(key),"GB") or 0 for key in ("minimum","recommended","targetSpec")),default=0)
    if r["kind"]=="upgrade" and not focus:
        for label,kind in (("메모리","ram"),("VRAM","gpu"),("저장장치","ssd"),("설치 여유 공간","ssd")):
            item=tested.get(label,{})
            if item.get("status") in ("최소 미달","권장 미달") or item.get("target")=="미달":
                want(kind,game["name"]+" · "+label+" 부족")
        if "게임" in options.get("purposes",[]) or "영상 편집" in options.get("purposes",[]):
            want("gpu","화면 출력 및 그래픽 성능")
        want("cpu","현재 보드 유지")
        if m or b.get("memory_types"):
            want("ram","메모리 확장")
        if s.get("type")=="HDD":
            want("ssd","저장장치 교체")

    result=[]
    for kind in kinds:
        if laptop and kind not in ("ram","ssd"):
            continue
        limits={}
        terms=[]
        notes=["노트북의 교체 가능한 슬롯과 폼팩터를 먼저 확인하세요."] if laptop else []
        def add(key,value,display):
            if value:
                terms.append(display)
                limits[key]=value
        if kind=="cpu":
            socket=get(b,"socket") or get(c,"socket")
            add("socket",socket,socket+" 소켓")
            types=_ddr(get(m,"type") or get(b,"memory_types"))
            supported=_ddr(get(b,"memory_types"))
            if supported and (not types or not set(types)&set(supported)):
                types=supported
            if len(types)==1:add("memory",types[0],types[0]+" 지원")
            cores=_number(c,"cores","개")
            if cores and r["kind"]=="upgrade":
                add("cores",cores,f"{cores:g}코어 이상")
            if options.get("noBios"):
                notes.append("BIOS 업데이트 없이 현재 버전에서 지원하는 CPU만 검토하세요.")
            else:
                notes.append("보드의 CPU 지원 목록과 최소 BIOS를 확인하세요.")
            if not socket:notes.append("메인보드 소켓을 입력하면 규격을 좁힐 수 있습니다.")
        elif kind=="ram":
            types=_ddr(get(b,"memory_types","memory_type")) or _ddr(get(c,"memory_types")) or _ddr(get(m,"type"))
            if len(types)==1:add("memory",types[0],types[0])
            elif types:notes.append("보드의 실제 메모리 세대를 확인하세요. "+" / ".join(types))
            form=get(b,"ram_form","dimm_form_factor")
            add("ram_form",form,form)
            capacity=_number(m,"total_gb","GB")
            if capacity or goal("메모리"):
                target=capacity or 0
                if any("메모리 사용률" in x or "메모리 · 현재" in x for x in r["notes"]):
                    target*=2
                target=max(target,goal("메모리"))
                target=min([target]+[n for d in (b,c) if (n:=_number(d,"max_memory_gb","GB"))])
                if target<goal("메모리"):
                    notes.append(f"현재 플랫폼의 최대 용량이 게임 기준 {goal('메모리'):g}GB보다 작습니다.")
                add("capacity",target,f"총 {target:g}GB 이상")
            slots=_number(b,"dimm_slots","개")
            if slots:notes.append(f"슬롯 {slots:g}개 이내로 구성하세요.")
            notes.append("기존 메모리와 함께 쓸 때 전송 속도와 모듈 형태를 확인하세요.")
        elif kind=="gpu":
            maxlen=_number(k,"max_gpu_length_mm","mm")
            if maxlen:
                add("max_length",maxlen,f"길이 {maxlen:g}mm 이하")
                notes.append("전면 팬과 전원 케이블 공간은 별도로 확인하세요.")
            slots=_number(k,"expansion_slots","개")
            if slots:add("max_slots",slots,f"두께 {slots:g}슬롯 이하")
            memory=max(_number(g,"vram_gb","GB") or 0,goal("VRAM"))
            if memory:add("vram",memory,f"VRAM {memory:g}GB 이상")
            if not terms:
                notes.append("케이스 장착 한도 또는 필요한 VRAM을 먼저 확인하세요.")
            notes.append("목표 성능은 같은 해상도와 옵션으로 측정한 자료가 필요합니다.")
        elif kind=="cooler":
            socket=get(c,"socket")
            add("socket",socket,socket+" 소켓")
            if height:=_number(k,"max_cooler_mm","mm"):
                add("max_height",height,f"높이 {height:g}mm 이하")
            if watt:=_number(c,"max_power_w","W"):
                add("tdp",watt,f"방열 {watt:g}W 이상")
        elif kind=="ssd":
            if storage:=game.get("details",{}).get("설치 장치"):
                notes.append("게임 설치 장치 · "+storage)
            if free:=goal("설치 여유 공간"):
                notes.append(f"설치 드라이브에 {free:g}GB 이상 여유 공간을 확보하세요.")
            modes=clean(get(b,"m2_specs"))
            if "pcie" in modes or "nvme" in modes:
                add("storage","M.2 NVMe","M.2 NVMe")
            elif "sata" in modes or _number(b,"sata_ports","개"):
                add("storage","SATA","SATA")
            if size:=_number(s,"capacity_gb","GB"):
                add("capacity",size,storage_text(size)+" 이상")
            notes.append("빈 슬롯과 보드에서 지원하는 장치 길이를 확인하세요.")
        elif kind=="board":
            socket=get(c,"socket")
            add("socket",socket,socket+" 소켓")
            types=_ddr(get(m,"type"))
            if len(types)==1:add("memory",types[0],types[0]+" 지원")
            if "M.2" in reasons[kind]:
                count=_number(s,"m2_count","개") or 1
                add("m2",count,f"M.2 슬롯 {count:g}개 이상")
            else:
                add("pcie","PCIe x16","PCIe x16 슬롯")
        if not terms and not notes:notes.append("장착할 부품과 연결 규격을 먼저 입력하세요.")
        # Keep criteria separate from the chat text so the user can preview the exact query.
        result.append(dict(kind=kind,title=KINDS[kind],reason=reasons[kind],criteria=terms,
                           limits=limits,note=" ".join(notes)))
    return result


def prepare_report(r):
    """Also upgrade older reports on read, without changing their stored facts."""
    # Older game reports stored a weekly chart position alongside the specifications.
    if details:=(r.get("game") or {}).get("details"):
        details.pop("게임메카",None)
    if not (check:=r.get("compat")):
        return r
    if "strategies" in r:
        r["strategies"]=[x for x in r["strategies"] if x["title"]!="후보 한 개 교체"]
    for row in check["rows"]:
        if row["status"]=="추가 확인 필요" and row["why"].startswith("잠정 "):
            row.setdefault("provisional",row["why"][3:].split(" · ")[0])
    problems=collisions(check)
    check["provisionalBad"]=sum(x["status"]!=BAD for x in problems)
    check["verdict"]=verdict(check)
    if r["kind"]=="compat":
        r["summary"]=check["verdict"]
    elif problems and check["verdict"] not in r["summary"]:
        r["summary"]=check["verdict"]+" · "+r["summary"]
    r["requirements"]=requirements(r["values"])
    if r["kind"]=="quote":
        # Keep all rules accessible while surfacing only conclusions backed by entered specs.
        check["reviewed"]=[x["code"] for x in check["rows"] if conflict(x) not in (NA,CHECK)]
        r["requirements"]=[x for x in r["requirements"] if x["criteria"]]
    r["alternatives"]=alternatives(r)
    return r


def public_report(report):
    """Candidate trials are private diagnostics, not recommendations."""
    return {k:v for k,v in report.items() if k not in ("candidates","rejected")}


def requested_kind(text):
    """None = ordinary conversation, empty string = ask the user to select a category."""
    q=re.sub(r"\s+","",clean(text))
    if re.search(r"(?:추천|검색|찾아|말해|알려|보여|골라|뽑아)(?:하지)?(?:말|마)|제품말고|모델말고|사양만|스펙만|규격만",q):
        return None
    # A typed model (including a possible typo) belongs to local catalog resolution first.
    if re.search(r"(?<!\d)\d{3,}(?!\d|mm|gb|tb|mhz|hz|와트|핀|기가|슬롯|w\b)",q):
        return None
    if re.search(r"가격|시세|얼마|최저가|구매링크|몇원|만원|알리|어디서사",q):
        return None
    from .conversation import CATEGORY
    matches=[k for k,pat in CATEGORY.items() if re.search(pat,q)]
    explicit=re.search(r"제품|상품|모델|품번|다나와|구체적|실제부품|살만한|상위[123]|top[123]|[세3]개|뭘사|뭐사",q)
    followup=re.search(r"(?:이|그|해당|위)(?:사양|조건|규격|스펙).*(?:부품|추천)|대체부품",q)
    if not explicit and not followup and not (matches and re.search(r"추천|골라|뭘사|부품어떤|어떤부품",q)):
        return None
    ask=re.search(r"추천|알려|찾아|골라|검색|보여|뽑아|어떤|뭐|부탁|뭘사|제시|줘|살까|있어|뭔가|뭔데",q)
    if not ask and not re.search(r"구체적.*(?:제품|모델|부품)|상위[123]|top[123]|(?:제품|상품|모델)(?:은|는|명)?\?$",q):
        return None
    return matches[0] if len(matches)==1 else ""
