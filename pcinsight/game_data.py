"""Read the bundled Korean game list and its PC requirements. No network lookups."""
import csv
from dataclasses import dataclass
from pathlib import Path
import re
import unicodedata
from urllib.parse import urlsplit

DIRECTORY=Path(__file__).resolve().parents[1]/"data"/"games"
SNAPSHOT="2026-12-18"

# Retain games outside the imported list for existing reports and saved chats.
EXTRA={
 "사이버펑크 2077":(["사이버펑크","사펑","cyberpunk"],[12,16,6,None,70,70,10],["i7-6700 / Ryzen 5 1600","i7-12700 / Ryzen 7 7800X3D","GTX 1060 / RX 580 / Arc A380","RTX 2060 SUPER / RX 5700 XT / Arc A770"],
 "https://store.steampowered.com/app/1091500/Cyberpunk_2077/")
}

for name,aliases,req,examples,app in [
 ("엘든 링",["elden ring","엘든링"],[12,16,3,8,60,60,10],["i5-8400 / Ryzen 3 3300X","i7-8700K / Ryzen 5 3600X","GTX 1060 / RX 580","GTX 1070 / RX Vega 56"],1245620),
 ("데스티니 가디언즈",["데스티니","destiny 2"],[6,8,2,4,105,105,10],["i3-3250 / FX-4350","i5-2400 / Ryzen 5 1600X","GTX 660 / HD 7850","GTX 970 / R9 390"],1085660),
 ("호그와트 레거시",["호그와트","hogwarts"],[16,16,4,None,85,85,10],["i5-6600 / Ryzen 5 1400","i7-8700 / Ryzen 5 3600","GTX 960 / RX 470","1080 Ti / RX 5700 XT / Arc A770"],990080),
 ("검은 신화 오공",["오공","wukong"],[16,16,6,None,130,130,10],["i5-8400 / Ryzen 5 1600","i7-9700 / Ryzen 5 5500","GTX 1060 / RX 580","RTX 2060 / RX 5700 XT / Arc A750"],2358720),
 ("시티즈 스카이라인",["시티즈","cities skylines"],[8,16,1,1.5,4,4,10],["i7-930 / FX-6350","i7-2700K / Ryzen 7 2700X","GTS 450 / R7 250 / Iris Xe G7","GTX 580 / RX 560"],255710),
 ("더 라스트 오브 어스 파트 1",["라오어","last of us"],[16,16,4,8,100,100,10],["Ryzen 5 1500X / i7-4770K","Ryzen 5 3600X / i7-8700","RX 470 / GTX 970","RX 5700 XT / RTX 2070 SUPER"],1888930),
]:
    EXTRA[name]=(aliases,req,examples,f"https://store.steampowered.com/app/{app}/")


# Keep the names already used in saved reports. Also index both source titles.
DISPLAY={"플레이어언노운스 배틀그라운드":"배틀그라운드","오버워치(오버워치 2)":"오버워치 2"}
ALIASES={
    "리그 오브 레전드":["롤","LoL"],"FC 온라인":["피파","피파온라인4","피파4","FC online"],
    "배틀그라운드":["배그","PUBG"],"발로란트":["발로"],"메이플스토리":["메이플","MapleStory"],
    "리니지":["Lineage"],"리니지 2":["Lineage 2"],"리니지M":["Lineage M"],
    "서든어택":["서든","Sudden Attack"],"오버워치 2":["오버워치","옵치","옵치2","Overwatch 2"],
    "패스 오브 엑자일 2":["POE2"],"전략적 팀 전투":["롤토체스","TFT"],"메이플스토리 월드":["메월"],
    "로스트아크":["로아","Lost Ark"],"스타크래프트":["스타1","StarCraft","스타 리마스터"],
    "월드 오브 워크래프트":["와우","WoW"],"마인크래프트":["마크"],"던전앤파이터":["던파","DNF"],
    "카운터 스트라이크 2":["CS2","카스2"],"워크래프트 3":["워크3"],
    "디아블로 2":["디아2","디아블로 II","D2R"],"디아블로 3":["디아3"],"디아블로 4":["디아4"],
    "천하제일상 거상":["거상"],"검은사막":["검사 온라인","BDO"],"명조: 워더링 웨이브":["명조","WuWa"],
    "스타크래프트 2: 자유의 날개":["스타크래프트2","스타2","StarCraft 2","SC2"],
    "블레이드앤소울":["블소"],"마비노기 모바일":["마비 모바일","마비노기M","마비모"],
    "패스 오브 엑자일":["POE"],"에이펙스 레전드":["에이펙스","apex"],
    "크레이지 아케이드 비엔비":["크레이지 아케이드","크아"],"GTA 5":["GTA V","Grand Theft Auto 5","그타5"],
    "파이널 판타지 14":["파판14","FF14","FFXIV"],"카운터 스트라이크 온라인":["카스온라인","카스온"],
    "데드 바이 데이라이트":["데바데"],"오딘: 발할라 라이징":["오딘"],"카트라이더":["KartRider"],
    "이환":["NTE"],"젠레스 존 제로":["젠존제","ZZZ"],"블루 아카이브":["블아"],
    "라그나로크M: 클래식":["라그나로크M","Ragnarok M"],"EA 스포츠 FC 27":["FC27"],
}
SOURCE_ORDER=("공식","스팀","위키","리뷰")
EDITIONS={"마인크래프트":("Java","Bedrock"),"GTA 5":("인핸스드","레거시"),"리니지2M":("한국","글로벌")}


def read_table(filename):
    with (DIRECTORY/filename).open(encoding="utf-8-sig",newline="") as f:
        return list(csv.DictReader(f))


def edition_of(name,row):
    if name=="마인크래프트":
        return "Bedrock" if "Bedrock" in row["other"] else "Java"
    if name=="GTA 5":
        return "레거시" if "Legacy" in row["notes"] else "인핸스드"
    if name=="리니지2M":
        return "한국" if "help.plaync.com" in row["source"] else "글로벌"
    return ""


def model(row,kind):
    if not row:
        return "—"
    fields=("cpu_intel","cpu_amd") if kind=="cpu" else ("gpu_nvidia","gpu_amd","gpu_intel")
    parts=[row.get(k) for k in fields if row.get(k)]
    text=" / ".join(parts) or row.get(kind+"_note","")
    if "스레드 4개" in text:
        return "i5-750 · 4스레드"
    if "셰이더 모델 5.0" in text and "DirectX 11" in text:
        return "DirectX 11 · 셰이더 모델 5.0"
    # Preserve unscored categories and alternatives, strip only comparison boilerplate.
    text=re.sub(r"®|DX11 Compatible |(?:NVIDIA|AMD|ATI|Intel|인텔 코어)\s+(?=[A-Za-z])","",text,flags=re.I)
    text=re.sub(r"GeForce\s+(?=[GR])|Radeon\s+(?=(?:HD|R[579X]))|Core\s+(?=i[3579]\s*[-\d])","",text,flags=re.I)
    text=re.sub(r"\b(i[3579])\s*[- ]\s*(?=\d{3,5}\b|\d{3,5}[a-z])",r"\1-",text,flags=re.I)
    text=re.sub(r"(\d{3}[FK]?)\s+(?:@\s*)?\d+(?:\.\d+)?\s*GHz\b",r"\1",text,flags=re.I)
    text=re.sub(r"Ryzen(?=[3579])","Ryzen ",text,flags=re.I)
    text=re.sub(r"\s*(?:또는 동급|or (?:better|higher|equivalent)|equivalent|이상|Six-Core)\s*(?=$| / )","",text,flags=re.I)
    text=re.sub(r"\s*(?:,\s*(?=(?:Athlon|FX|Ryzen))|\s+/\s+)\s*"," / ",text)
    return text.strip() or "—"


def size(row,field):
    if not row:
        return None
    if row.get(field):
        return float(row[field])
    if field=="vram_gb":
        # Only dedicated GPU model columns. Do not interpret a shared RAM note as VRAM.
        sizes=[float(n)/(1024 if unit.lower()=="mb" else 1)
               for key in ("gpu_nvidia","gpu_amd","gpu_intel")
               for n,unit in re.findall(r"(?<![\d.])(\d{1,3}(?:\.\d+)?)\s*(GB|MB|G)\b",row.get(key,""),re.I)]
        return min(sizes,default=None)
    return None


def high_target(profile,res,fps):
    """Select only published high tiers tied to the chosen resolution or refresh target."""
    for row in profile.get("high",[]):
        label=row["resolution_fps"]
        if "144fps" in label.lower().replace(" ","") and fps and fps>=144:
            return row,"144 FPS"
        for pattern in ("uhd|4k|2160","qhd|1440"):
            if re.search(pattern,res or "",re.I) and re.search(pattern,label,re.I):
                return row,re.sub(r" \(\d+x\d+\),?", "",label.removesuffix(" 기준"))
    return None,""


def spec_line(row):
    parts=[model(row,k) for k in ("cpu","gpu")]
    for key,label in (("ram_gb","RAM "),("vram_gb","VRAM "),("storage_gb","저장공간 ")):
        value=size(row,key)
        if value is not None:
            parts.append(f"{label}{value:g} GB")
    return " · ".join(p for p in parts if p!="—")


def select_rows(name,rows,edition):
    if name in EDITIONS:
        rows=[r for r in rows if edition_of(name,r)==edition]
    elif edition=="Steam":
        rows=[r for r in rows if r["source_type"]=="스팀"]
    # Choose a complete row. Never splice two editions or fill blank cells from an older source.
    def priority(r):
        return (SOURCE_ORDER.index(r["source_type"]),name=="마비노기 모바일" and "/FAQ/" not in r["source"],
                name=="뱀피르" and "help.netmarble.com" in r["source"])
    ranked=sorted(rows,key=priority)
    result={}
    for r in ranked:
        if r["tier"]=="고사양":
            result.setdefault("high",[]).append(r)
        else:
            result.setdefault(r["tier"],r)
    return result


@dataclass
class Game:
    name:str
    aliases:list
    info:dict
    profiles:dict
    date:str=SNAPSHOT

    def profile(self,edition=""):
        return self.profiles.get(edition,next(iter(self.profiles.values())))

    def edition(self,value=""):
        return value if value in self.profiles else next(iter(self.profiles))

    def links(self,edition=""):
        p=self.profile(edition)
        rows=[p.get("최소"),p.get("권장"),*p.get("high",[])]
        urls=[url.strip() for row in rows if row for url in row["source"].split(";")]
        if not urls:
            urls=[self.info.get("official_url","")]
        return list(dict.fromkeys(url for url in urls if urlsplit(url).scheme in ("https","http") and urlsplit(url).hostname))

    def menu(self):
        status=self.info.get("status")
        label=status if status in ("서비스 종료","출시 전","얼리 액세스") else ""
        if not self.profile():
            label="PC 사양 미공개"
        if self.name=="일랜시아 모바일":
            label="런처 사양만"
        return dict(aliases=self.aliases,editions=[x for x in self.profiles if x],label=label,
                    hasPC=bool(self.profile()))


def load_games():
    titles={}
    for item in read_table("games.csv"):
        title=item["name_ko"]
        if not title or title in titles:
            raise ValueError("게임 이름이 비어 있거나 중복됩니다.")
        titles[title]=item
    pc={title:[] for title in titles}
    for row in read_table("game_requirements.csv"):
        if row["name_ko"] not in titles or row["tier"] not in ("최소","권장","고사양","모바일"):
            raise ValueError("게임 사양의 이름 또는 구분을 확인하세요.")
        if row["tier"]!="모바일":
            pc[row["name_ko"]].append(row)
    result={}
    for title,t in titles.items():
        name=DISPLAY.get(title,title)
        if name in result:
            raise ValueError("화면에 표시할 게임 이름이 중복됩니다.")
        aliases=dict.fromkeys([title,t["name_en"],*ALIASES.get(name,[])])
        rows=pc[title]
        editions=EDITIONS.get(name,("",))
        if name not in EDITIONS and {r["source_type"] for r in rows}>={"공식","스팀"}:
            if {r["tier"] for r in rows if r["source_type"]=="스팀"}=={"최소","권장"}:
                editions=("기본","Steam")
        profiles={key:select_rows(name,rows,key) for key in editions}
        result[name]=Game(name,[a for a in aliases if a and a!=name],t,profiles)
    for name,(aliases,sizes,models,source) in EXTRA.items():
        profile={}
        for i,tier in enumerate(("최소","권장")):
            def legacy_size(n):
                return str(sizes[n+i]) if sizes[n+i] is not None else ""
            profile[tier]=dict(cpu_intel=models[i],gpu_nvidia=models[2+i],ram_gb=legacy_size(0),vram_gb=legacy_size(2),
                               storage_gb=legacy_size(4),os="" if i else f"Windows {sizes[6]} 64-bit",
                               source=source,source_type="스팀",as_of="2026-12-17")
        result.setdefault(name,Game(name,aliases,{},{"":profile},"2026-12-17"))
    # Sort by the displayed title, including aliases and the extra titles.
    names=sorted(result,key=lambda n:(not ("가"<=n[0]<="힣"),n.casefold()))
    return {name:result[name] for name in names}


GAMES=load_games()
GAME_MENU={name:g.menu() for name,g in GAMES.items()}


def normalized(text):
    return re.sub(r"[^가-힣a-z0-9]","",unicodedata.normalize("NFKC",text).casefold())


def _patterns():
    entries=[]
    for name,game in GAMES.items():
        for word in (name,*game.aliases):
            key=normalized(word)
            boundary=r"(?<![a-z0-9가-힣])" if len(key)<=2 else r"(?<![a-z0-9])"
            tail=r"(?:(?![a-z0-9])|(?=fhd|qhd|uhd|4k|\d{2,3}(?:fps|hz|프레임)))"
            if len(key)<=2:
                tail+=r"(?=$|[^가-힣]|은|는|이|가|을|를|도|의|로|에|만|할|하려|가능|돌|되|잘|사양|실행|게임|하고|이랑|좀|용|하면|기준|와|과|랑|에서|한테)"
            pattern=boundary+r"[^가-힣a-z0-9]*".join(key)+tail
            entries.append((len(key),name,re.compile(pattern)))
    return sorted(entries,key=lambda x:-x[0])


_NAMES=_patterns()


def game_names(text):
    """Take the longest title within each span, then return games in question order."""
    query=unicodedata.normalize("NFKC",text).casefold()
    matches=[]
    for _,name,pattern in _NAMES:
        for hit in pattern.finditer(query):
            if any(start<hit.end() and hit.start()<end for start,end,_ in matches):
                continue
            matches.append((*hit.span(),name))
            break
    return list(dict.fromkeys(name for _,_,name in sorted(matches)))


def find_game(text):
    return next(iter(game_names(text)),"")


def find_edition(name,text):
    if name not in GAMES:
        return ""
    for edition,pattern in (("Bedrock","베드락|베드록|bedrock"),("Java","자바|java"),
                            ("레거시","레거시|legacy"),("인핸스드","인핸스드|인핸스|enhanced"),
                            ("글로벌","글로벌|북미|유럽"),("한국","한국|국내"),("Steam","steam|스팀"),("기본","공식|기본")):
        if edition in GAMES[name].profiles and re.search(pattern,text,re.I):
            return edition
    return ""
