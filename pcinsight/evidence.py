"""Game requirements and local retrieval corpus. No component catalogue or demo prices."""
import math
import re
from collections import Counter

from .game_ratings import compare_directx, compare_model, gpu_specs, memory_gb
from .graphics import integrated
from .compat import num, get
from .money import clean
from .specs import storage_text

from .game_data import GAMES, find_game, model, size, high_target, spec_line


GUIDES=[
 ("전력과 파워 용량","파워 psu 전원 와트 정격 출력 전력 여유율","정격 출력과 GPU 보조 전원은 따로 확인하세요. 이 도구는 확인된 부품의 최대 전력에 주변 장치 전력을 더해 여유율 30%를 적용합니다. 누락된 장치가 있으면 낮게 나올 수 있습니다.","`15.5"),
 ("CPU와 소켓","CPU 소켓 세대 메인보드 칩셋 교체","소켓이 맞아도 칩셋과 BIOS 지원 여부가 다를 수 있습니다. 정확한 보드 모델과 리비전에 해당하는 CPU 지원 목록을 확인하세요.","`15.3 CPU-01~03"),
 ("BIOS 버전","BIOS 바이오스 업데이트 CPU 메인보드 유지","현재 BIOS와 보드별 최소 버전을 같은 형식끼리 비교하세요. 업데이트를 원하지 않으면 현재 버전에서 지원되는 CPU만 검토하세요.","`24.2 G-2"),
 ("메모리 규격","램 메모리 DDR3 DDR4 DDR5 RAM DIMM 속도 채널","보드의 메모리 세대, 모듈 형태와 슬롯 수를 먼저 확인하세요. 혼용하면 클럭과 채널 구성에 제약이 생길 수 있습니다.","`15.3 MEM"),
 ("공간과 냉각","그래픽카드 케이스 길이 쿨러 라디에이터 두께","전면 팬과 라디에이터가 차지하는 공간을 제외한 장착 한도를 확인하세요. 그래픽카드 여유 10mm 미만이나 쿨러 여유 5mm 미만은 재확인 대상입니다.","`15.3 GPU·COOL"),
 ("게임 목표","게임 해상도 FHD QHD UHD FPS 프레임 144Hz 모니터","최소 사양으로 목표 FPS 달성을 보장할 수 없습니다. 게임, GPU, 해상도와 그래픽 옵션이 일치하는 측정 자료를 사용하세요.","`15.6"),
 ("병목 판단","업그레이드 병목 성능 CPU GPU 사용률 p95 기록","실제 작업을 하며 5분 이상 기록하세요. p95는 전체 측정값 중 95%가 그 값 이하라는 뜻입니다. 전체 CPU 사용률이 낮아도 특정 코어가 한계일 수 있습니다.","`15.4"),
 ("견적 조정","견적 예산 가격 비용 가성비 과잉 영상 편집 사무","비싼 항목부터 용도에 맞는지 확인하고 저장장치, 파워, 케이스와 운영체제가 포함됐는지 살펴보세요. 미입력 가격은 합산하지 않습니다.","`15.7"),
 ("부분 교체와 신규 구성","새로 신규 교체 업그레이드 재사용 비용","CPU, 보드와 메모리를 동시에 교체한다면 파워와 케이스까지 재사용할 수 있는지 확인한 뒤 신규 구성 가격과 비교하세요.","`24.2 F"),
 ("저장장치 연결","SSD M.2 SATA NVMe PCIe 레인 저장장치","슬롯의 물리 규격과 프로토콜을 모두 확인하세요. 보드 설명서에서 M.2 사용 시 비활성화되는 SATA 포트도 확인하세요.","`15.3 STO")
]


def tokens(q):
    return re.findall(r"[a-z0-9]+|[가-힣]+",clean(q))


def grams(q):
    return Counter(w[i:i+2] for w in tokens(q) for i in range(len(w)-1))


def search(q):
    words=tokens(q)
    keys=grams(q)
    scores=[]
    documents=[tokens(a+" "+b+" "+c) for a,b,c,_ in GUIDES]
    avg=sum(map(len,documents))/len(documents)
    for (title,terms,content,source),doc in zip(GUIDES,documents):
        tf=Counter(doc)
        bm=0
        for token in set(words):
            df=sum(token in d for d in documents)
            bm+=math.log(1+(len(documents)-df+.5)/(df+.5))*tf[token]*2.2/(tf[token]+1.2*(.25+.75*len(doc)/avg))
        other=grams(title+" "+terms)
        cosine=sum(n*other[w] for w,n in keys.items())/max(1,math.sqrt(sum(n*n for n in keys.values())*sum(n*n for n in other.values())))
        if bm or cosine>.06:
            scores.append((bm+cosine*4,dict(title=title,body=content,source="통합개발계획서 "+source)))
    return [r for _,r in sorted(scores,key=lambda x:-x[0])[:5]]


def amount(n,storage=False):
    if n is None:
        return "—"
    if storage:
        return storage_text(n)
    return f"{n*1024:g} MB" if 0<n<1 else f"{n:g} GB"


def capacity_row(v,name,catalog,title,min_size,rec_size):
    storage=title=="설치 여유 공간"
    gpu=v.get("gpu",{})
    shared=get(gpu,"type") in ("내장","공유 메모리") or (not gpu.get("type") and integrated(get(gpu,"label")))
    provenance=""
    if storage:
        value=num(v.get("ssd",{}).get("free"),"GB")
    elif title=="메모리":
        value=memory_gb(v.get("ram",{}).get("total_gb"))
    else:
        value=memory_gb(gpu.get("vram_gb"))
        if value is None and not shared:
            choices={memory_gb(p.get("vram_gb")) for p in gpu_specs(catalog,gpu)}
            if len(choices)==1:
                value=choices.pop()
                provenance="부품 자료 기준 · "
        if gpu.get("_vram_catalog"):
            provenance="부품 자료 기준 · "
    def fmt(n):
        return amount(n,storage)
    row=dict(label=title,current=fmt(value),minimum=fmt(min_size),recommended=fmt(rec_size))
    if min_size is None and rec_size is None:
        return dict(row,status="별도 기준 없음",why="공개 요구 사양에 별도 용량 기준이 없습니다.")
    if title=="VRAM" and shared:
        if name=="발로란트":
            return dict(row,status="외장만 적용",why="내장 그래픽에는 외장 카드의 전용 VRAM 조건을 적용하지 않습니다.")
        return dict(row,status="공유 메모리 확인",why="내장 그래픽은 시스템 메모리도 사용합니다. 전용 용량만으로는 판단하기 어렵습니다.")
    if value is None:
        why={"설치 여유 공간":"게임을 설치할 드라이브의 남은 용량을 입력하세요.",
             "메모리":"설치한 RAM 총용량을 입력하세요.",
             "VRAM":"사양을 다시 수집하거나 그래픽카드의 전용 메모리 용량을 입력하세요."}
        return dict(row,status="여유 공간 확인" if storage else title+" 확인",why=why[title])
    if min_size is None and value<rec_size:
        status,why="권장 미달",f"권장보다 {fmt(rec_size-value)} 부족"
    elif min_size is not None and value<min_size:
        status,why="최소 미달",f"최소보다 {fmt(min_size-value)} 부족"
    elif rec_size is not None and value>=rec_size:
        status,why="권장 충족",f"권장보다 {fmt(value-rec_size)} 여유" if value>rec_size else "권장 용량과 일치"
    elif rec_size is not None:
        status,why="최소 충족",f"권장보다 {fmt(rec_size-value)} 부족"
    else:
        status,why="최소 충족",f"최소보다 {fmt(value-min_size)} 여유" if value>min_size else "최소 용량과 일치"
    return dict(row,status=status,why=provenance+why)


def windows_row(system,name,low,high):
    osname=get(system,"os")
    arch=get(system,"arch")
    build=num(system.get("build"))
    def version(text):
        m=re.search(r"(?:windows?|win|윈도우?)®?\s*(xp|vista|8\.1|\d+)",text,re.I)
        if m:
            return {"xp":5,"vista":6}.get(m[1].lower()) or float(m[1])
    current=" · ".join(filter(None,[osname,arch]))
    actual=version(osname)
    def check(text):
        if not text:
            return None,""
        minimum=version(text)
        if not minimum or not actual:
            return None,"Windows 확인"
        if actual<minimum:
            return False,f"Windows {minimum:g} 이상 필요"
        if name=="발로란트" and "arm" in (arch or osname).lower():
            return False,"발로란트는 ARM을 지원하지 않습니다."
        if re.search(r"(?:64\s*-?\s*(?:비트|bit)|x64)",text,re.I) and "32" not in text:
            if re.search(r"32\s*(?:비트|-?bit)|x86(?![_-]?64)",arch or osname,re.I):
                return False,"64비트 Windows 필요"
            if "64" not in (arch or osname):
                return None,"64비트 확인"
        if actual==10 and "19041" in text:
            if not build:
                return None,"빌드 확인"
            if build<19041:
                return False,"Windows 10 빌드 19041 이상 필요"
        return True,"Windows 버전 기준입니다."
    minimum,why=check(low)
    recommended,reason=check(high)
    if actual==10 and build and "19041" in low+high:
        current+=f" · 빌드 {build:g}"
    if not low and not high:
        status,why="별도 기준 없음","공개된 운영체제 조건이 없습니다."
    elif low and minimum is not True:
        status="최소 미달" if minimum is False else why
    elif high and high!=low:
        status="권장 충족" if recommended else "최소 충족" if minimum else "권장 미달" if recommended is False else reason
        why=reason
    else:
        status="최소 충족"
    return dict(label="운영체제",current=current or "—",minimum=low or "—",
                recommended=high if high and high!=low else "—",status=status,why=why)


def game_summary(rows):
    failed=[r["label"] for r in rows if r["status"]=="최소 미달"]
    near=[r["label"] for r in rows if r["status"]=="최소 근접"]
    pending=[r["label"] for r in rows if r["status"] not in
             ("권장 충족","최소 충족","최소 미달","최소 근접","별도 기준 없음","외장만 적용")]
    limited=[r["label"] for r in rows if r["status"]=="최소 충족" and r["recommended"]!="—"]
    if failed:
        return "최소 사양 미달 · "+", ".join(failed)
    if near:
        return "최소 사양에 근접 · "+", ".join(near)+" 성능 확인 필요"
    below=[r["label"] for r in rows if r["status"]=="권장 미달"]
    if below:
        return "권장 사양 미달 · "+", ".join(below)
    if pending:
        passed=[r for r in rows[:2] if r["status"].endswith("충족")]
        prefix=""
        if passed:
            prefix="·".join(r["label"] for r in passed)+(" 권장" if all(r["status"]=="권장 충족" for r in passed) else " 최소")+" 충족 예상 · "
        return prefix+", ".join(pending)+" 확인 필요"
    if limited:
        return "최소 사양 충족 예상 · 권장 미달 "+", ".join(limited)
    return "권장 사양 충족 예상" if any(r["recommended"]!="—" and r["label"]!="운영체제" for r in rows) else "최소 사양 충족 예상"


def model_row(v,catalog,kind,low,high):
    part=v.get(kind,{})
    a,b=model(low,kind),model(high,kind)
    current=get(part,"label") or "—"
    if kind=="gpu" and (a.startswith(("DirectX","Direct X")) or "셰이더 모델" in a):
        version=re.search(r"Direct\s*X\s*(\d+)",a,re.I)
        if version:
            status,why=compare_directx(catalog,part,int(version[1]))
            if a==b and status=="최소 충족":
                status="권장 충족"
            return dict(label="GPU",current=current,minimum=a,recommended=b,status=status,why=why)
    status,why=compare_model(catalog,kind,part,(a,b))
    if kind=="cpu":
        if "4스레드" in a and (num(part.get("threads")) or 4)<4:
            status,why="최소 미달","최소 4스레드 필요"
        elif not low.get("cpu_intel") and not low.get("cpu_amd") and a!="—":
            cores=4 if re.search("4 코어|쿼드코어|코어 4개",a) else 2 if re.search("듀얼 ?코어",a) else None
            ghz=re.search(r"([\d.]+)\s*GHz",a,re.I)
            count=num(part.get("cores"))
            speed=num(part.get("base_ghz"),"GHz")
            if cores and count and count<cores:
                status,why="최소 미달",f"최소 {cores}코어 필요"
            elif status=="모델 비교 보류" and (cores or ghz) and (not cores or count) and (not ghz or speed):
                if ghz and speed<float(ghz[1]):
                    status,why="클럭 확인","기본 클럭이 기준보다 낮습니다. 실제 동작 속도를 확인하세요."
                else:
                    status,why="최소 충족","공개된 코어 수와 클럭 조건 기준입니다."
    elif a=="Dedicated Graphics Card":
        gpu_type=get(part,"type")
        if gpu_type=="외장":
            status,why="권장 충족" if a==b else "최소 충족","외장 그래픽카드가 있습니다."
        elif gpu_type=="내장" or integrated(current):
            status,why="최소 미달","외장 그래픽카드가 필요합니다."
    elif low.get("directx") and (dx:=re.match(r"\d+",low["directx"])):
        dx_status,dx_note=compare_directx(catalog,part,int(dx[0]))
        if dx_status=="최소 미달":
            status,why=dx_status,dx_note
    return dict(label=kind.upper(),current=current,minimum=a,recommended=b,status=status,why=why)


def requirement_rows(v,name,catalog,low,high):
    rows=[model_row(v,catalog,k,low,high) for k in ("cpu","gpu")]
    for title,field in (("메모리","ram_gb"),("VRAM","vram_gb"),("설치 여유 공간","storage_gb")):
        minimum=size(low,field)
        if field=="ram_gb" and name=="마인크래프트" and "12GB(통합형" in low.get("other",""):
            gpu=v.get("gpu",{})
            if get(gpu,"type")=="내장" or integrated(get(gpu,"label")):
                minimum=12
        rows.append(capacity_row(v,name,catalog,title,minimum,size(high,field)))
    disk=get(v.get("ssd",{}),"type")
    storage=low.get("storage_type","")
    if "SSD" in storage.upper() and not re.search("HDD|권장|recommended",storage,re.I) and disk=="HDD":
        rows.append(dict(label="저장장치",current=disk,minimum="SSD",recommended="—",
                         status="최소 미달",why="설치할 드라이브를 SSD로 변경하세요."))
    rows.append(windows_row(v.get("system",{}),name,low.get("os",""),high.get("os","")))
    return rows


def game_details(game,edition,profile):
    info=game.info
    low,high=profile.get("최소",{}),profile.get("권장",{})
    details={}
    if edition:
        details["버전"]=edition
    if info.get("status"):
        details["서비스"]=info["status"]
    for label,key in (("플랫폼","platforms"),("장르","genre"),("안티치트","anticheat"),("온라인 필요","online_required")):
        if info.get(key):
            details[label]=info[key].replace(";"," · ")
    for label,key in (("목표 조건","resolution_fps"),("DirectX","directx"),("설치 장치","storage_type")):
        a,b=low.get(key),high.get(key)
        if a or b:
            details[label]=a if a==b else " / ".join(f"{tier} {x}" for tier,x in (("최소",a),("권장",b)) if x)
    for i,r in enumerate(profile.get("high",[]),1):
        details[r["resolution_fps"] or "고사양 "+str(i)]=spec_line(r)
    sources=list(dict.fromkeys(r["source_type"]+(" · "+r["as_of"] if r.get("as_of") else "") for r in (low,high) if r))
    if sources:
        details["자료 출처"]=" / ".join(sources)
    return details


def compare_game(v,name,res,fps,catalog,edition=""):
    game=GAMES[name]
    edition=game.edition(edition)
    profile=game.profile(edition)
    links=game.links(edition)
    details=game_details(game,edition,profile)
    result=dict(name=name,edition=edition,date=game.date,source=links[0],sources=links,details=details)
    status=game.info.get("status")
    if not profile:
        msg="출시 전 · PC 사양 미공개" if status=="출시 전" else "PC 사양 미공개"
        note="공개된 PC 요구 사양이 없어 실행 여부를 판단할 수 없습니다."
        return dict(result,actionable=False,rows=[],summary=msg,note=note)
    low,high=profile.get("최소",{}),profile.get("권장",{})
    rows=requirement_rows(v,name,catalog,low,high)
    if status=="서비스 종료":
        return dict(result,actionable=False,rows=rows,summary="서비스 종료 · 과거 사양만 표시",note="자료에 서비스 종료로 표시된 게임입니다.")
    if name=="일랜시아 모바일":
        return dict(result,actionable=False,rows=rows,summary="PC 런처 조건만 공개",note="게임 자체의 실행 성능은 판단할 수 없습니다.")
    notes=[]
    if not low:
        notes.append("권장 사양만 공개되어 최소 실행 여부는 판단하지 않습니다.")
    target,label=high_target(profile,res,fps)
    if target:
        checks={x["label"]:x for x in requirement_rows(v,name,catalog,target,{})}
        for row in rows:
            check=checks.get(row["label"])
            if not check or check["minimum"]=="—" or row["label"]=="운영체제":
                continue
            row["target"]=check["status"].removeprefix("최소 ")
            row["targetSpec"]=check["minimum"]
            if row["label"] in ("CPU","GPU"):
                row["why"]+=f" · {label} 기준 {check['minimum']}"
        result["targetLabel"]=label
        notes.append(label+" 기준 · "+" · ".join(f"{r['label']} {r['target']}" for r in rows if r.get("target")))
    if name=="발로란트" and "11" in get(v.get("system",{}),"os"):
        notes.append("Windows 11은 TPM 2.0과 보안 부팅도 필요합니다.")
    elif name!="발로란트":
        conditions=" ".join(r.get(k,"") for r in (low,high) for k in ("os","other","cpu_note"))
        security=[s for s in ("TPM 2.0","보안 부팅") if s in conditions or s=="보안 부팅" and "secure boot" in conditions.lower() and "필수 아님" not in conditions]
        if security:
            notes.append(" · ".join(security)+" 설정을 확인하세요.")
    if target and target["storage_type"]:
        details["목표 설치 장치"]=target["storage_type"]
    if details.get("설치 장치") and "SSD" in details["설치 장치"] and get(v.get("ssd",{}),"type")=="HDD":
        notes.append("설치 장치 · "+details["설치 장치"])
    goal=" · ".join(filter(None,[res,f"{fps} FPS" if fps else ""]))
    notes.append((goal+" 조건의 " if goal else "")+"벤치마크가 없어 실제 FPS는 예측하지 않습니다.")
    summary=game_summary(rows)
    if target and not summary.startswith(("최소 사양 미달","최소 사양에 근접")):
        shortfalls=[]
        for state in ("미달","근접"):
            parts=[x["label"] for x in rows if x.get("target")==state]
            if parts:
                shortfalls.append(", ".join(parts)+" "+state)
        if shortfalls:
            if "충족 예상 · " in summary and summary.endswith("확인 필요"):
                summary=summary.split("충족 예상 · ",1)[1]
            summary=label+" 기준 "+" · ".join(shortfalls)+" · "+summary
    return dict(result,rows=rows,summary=summary,note="\n".join(notes))
