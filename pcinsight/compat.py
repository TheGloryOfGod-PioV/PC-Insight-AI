"""Plan `15.3–15.5. A missing measurement is never a successful test."""
import math
import re
from .catalog import norm
from .money import clean
from .specs import number

OK,COND,LIMIT,BAD,CHECK,NA="호환 가능","조건부 호환","성능 제한 가능성","호환 불가","추가 확인 필요","데이터 부족"
ORDER=[BAD,CHECK,NA,COND,LIMIT,OK]
KEYS={
 "CPU-01":"CPU 소켓","CPU-02":"CPU 세대 지원","CPU-03":"BIOS 최소 버전","CPU-04":"화면 출력","CPU-05":"CPU 전력 여유",
 "MEM-01":"메모리 규격","MEM-02":"모듈 형태","MEM-03":"메모리 슬롯 수","MEM-04":"최대 메모리","MEM-05":"메모리 속도","MEM-06":"채널 및 혼용",
 "GPU-01":"PCIe x16 슬롯","GPU-02":"PCIe 대역폭","GPU-03":"그래픽카드 길이","GPU-04":"그래픽카드 두께",
 "PSU-01":"정격 출력","PSU-02":"GPU 전원 단자","PSU-03":"CPU 전원 단자","PSU-04":"파워 크기",
 "CASE-01":"보드 크기","CASE-02":"라디에이터","COOL-01":"쿨러 소켓","COOL-02":"쿨러 높이","COOL-03":"쿨러 방열",
 "STO-01":"M.2 슬롯 수","STO-02":"M.2 프로토콜","STO-03":"저장장치 PCIe","STO-04":"레인 공유"
}


def num(v,unit=""):
    if v is None or isinstance(v,bool):
        return None
    n=number(str(v),unit)
    return float(n) if n is not None and 0<=n<=10**8 else None


def get(d,*keys):
    return next((str(d[x]).strip() for x in keys if d.get(x) not in (None,"")),"")


def values(v):
    return {norm(s) for s in re.split(r"[,;|/·\n]",v) if s.strip()}


def cooler_fit(socket,supported):
    """Compare socket families without treating bracket notes as unconditional matches."""
    def canonical(value):
        key=norm(value).replace("2011v3","20113")
        return "lga"+key if re.fullmatch(r"775|1[\dx]{3}|20[\dx]{2}|20113",key) else key
    target=canonical(socket)
    text=clean(supported)
    text=re.sub(r"\b(am[23]|fm2)(?:\(\+\)|/\+)",r"\1;\1+",text)
    text=re.sub(r"2011\(-3\)([^;,]*)",r"2011\1;lga2011-3\1",text)
    uncertain=False
    for entry in re.split(r"[,;|/·\n]",text):
        token=re.sub(r"^(?:intel|amd|sandy bridge)\s*:?\s+(?:socket:\s*)?","",entry.strip())
        token=re.sub(r"\s+cpus?$","",token)
        base=re.split(r"[\*(]|\s+square ilm",token,1)[0].strip()
        key=canonical(base)
        if key in {"intel","amd","amx","fmx"} or (key=="lga20xx" and target=="lga20113"):
            uncertain=True
        family=re.fullmatch(r"lga\d{2,3}x{1,2}",key)
        if key==target or (family and re.fullmatch(key.replace("x",r"\d"),target)):
            if base==token:
                return OK
            uncertain=True
    return CHECK if uncertain else BAD


def generation(s):
    m=re.search(r"(?:PCIe|Gen)?\s*([1-7])(?:\.0)?(?:\s|$|x)",s,re.I)
    return int(m[1]) if m else None


def eps_count(text):
    # The board CSV describes pins (8+4), while users may enter a connector count.
    if re.fullmatch(r"[48](?:\+[48])*",text):
        return text.count("+")+1
    if match:=re.fullmatch(r"(\d+)x\s*CPU_PWR",text,re.I):
        return int(match[1])
    return num(text,"개")


def memory_limit(cpu,ram):
    text=get(cpu,"memory_speed_max","memory_speed")
    if (speed:=num(text,"MT/s")) is not None:
        return speed
    typ=get(ram,"type","memory_type").upper()
    values={int(speed) for kind,speed in re.findall(r"\b(DDR\dL?)-(\d+)\b",text.upper()) if kind==typ}
    return values.pop() if len(values)==1 else None


def bios(s):
    m=re.fullmatch(r"([FfPp]?)(\d{1,7}(?:\.\d{1,5}){0,2})",s)
    if m:
        parts=m[2].split(".")
        return (m[1].lower(),len(parts)),tuple(map(int,parts))
    return None


def power(v):
    c,g,r,s=[v.get(k,{}) for k in ("cpu","gpu","ram","ssd")]
    cpu=num(get(c,"max_power_w","ppt_w"),"W")
    gpu=num(get(g,"power","board_power_w","tdp_w","tgp_w","tbp_w"),"W")
    if not cpu and "amd" in clean(get(c,"label","brand")) and (tdp:=num(get(c,"base_power_w","tdp_w"),"W")):
        cpu=tdp*1.35
    if get(g,"type") in ("내장","없음"):
        gpu=0
    minimum=num(get(g,"recommended_psu_w"),"W")
    ram=num(get(r,"modules"),"개")
    disks=[get(s,"type"),get(s,"second")]
    storage=sum(10 if "hdd" in x.lower() else 8 if "nvme" in x.lower() else 5 if "ssd" in x.lower() else 0 for x in disks)
    load=math.ceil(cpu+gpu+80+5*(ram or 0)+storage) if cpu and gpu is not None else None
    suggested=max(minimum or 0,math.ceil(load*1.3/50)*50) if load else minimum
    return dict(load=load,recommended=suggested,partial=not load or not ram or not storage,
                note="추정 기준은 CPU·GPU 전력, 보드와 팬 등 80W, 메모리당 5W, 확인된 저장장치별 5~10W입니다. 30% 여유를 두고 50W 단위로 올립니다.")


def check(v,no_bios=False):
    c,b,g,r,p,k,f,s=[v.get(x,{}) for x in ("cpu","board","gpu","ram","psu","case","cooler","ssd")]
    out=[]
    def grade(d):
        return d.get("_grade","직접 입력")
    def add(code,owners,status,why):
        initial=status
        uncertain=any(grade(d)=="C" for d in owners)
        if uncertain and status not in (CHECK,NA):
            why="잠정 "+status+" · "+why+" · C등급 자료는 원본 사양을 확인하세요."
            status=CHECK
        out.append(dict(code=code,title=KEYS[code],status=status,why=why,provisional=initial if initial!=status else "",
                        grade=" / ".join(dict.fromkeys(grade(d) for d in owners if d)) or "미입력"))
    def same(code,owners,x,y,missing):
        if not x or not y:
            add(code,owners,NA,missing)
        else:
            fmt=lambda st:{w.replace("microatx","matx") for w in values(st)}
            add(code,owners,OK if fmt(x)&fmt(y) else BAD,f"{x} / 지원 {y}")
    def maxval(code,owners,x,y,unit,missing,margin=0,above=BAD):
        if x is None or y is None:
            add(code,owners,NA,missing)
        else:
            status=above if x>y else COND if y-x<margin else OK
            add(code,owners,status,f"필요 {x:g}{unit} / 한도 {y:g}{unit}"+(" · 장착 여유 확인" if y-x<margin and y>=x else ""))
    same("CPU-01",[c,b],get(c,"socket"),get(b,"socket"),"CPU와 메인보드의 소켓 입력 필요")
    families=get(b,"cpu_families","supported_families")
    if b.get("cpu_support") in ("yes","no"):
        supported=b["cpu_support"]=="yes"
        add("CPU-02",[],OK if supported else BAD,
            get(b,"label")+"에서 "+get(c,"label")+(" 지원" if supported else " 미지원"))
    elif not families and b.get("chipset_families"):
        add("CPU-02",[c,b],CHECK,"칩셋 지원 계열 "+b["chipset_families"]+" · 보드별 CPU 지원 목록 확인")
    else:
        same("CPU-02",[c,b],get(c,"family"),families,"칩셋의 지원 CPU 계열 목록 확인")
    now,minimum=get(b,"bios"),get(c,"min_bios") or get(b,"min_bios")
    a,z=bios(now),bios(minimum)
    bios_owners=[] if "min_bios" in b.get("_web_fields",()) else [c,b]
    if a and z and a[0]==z[0]:
        add("CPU-03",bios_owners,OK if a[1]>=z[1] else BAD if no_bios else COND,f"현재 {now} / 필요 {minimum}"+(" · 보드 제조사 지원 안내 확인" if a[1]<z[1] else ""))
    elif minimum:
        add("CPU-03",bios_owners,CHECK if no_bios or now else COND,
            f"필요한 BIOS는 {minimum} 이상입니다. "+(f"현재 {now} 버전과 비교해 주세요." if now else "현재 버전을 확인하세요."))
    else:
        add("CPU-03",[c,b],CHECK,"보드별 CPU 지원 목록과 현재 BIOS 버전을 확인하세요.")
    igpu=clean(get(c,"igpu","has_igpu"))
    no_igpu=igpu in ("없음","0","false","no","미지원")
    absent=get(g,"type","label")=="없음"
    display=(bool(igpu and not no_igpu) or (not absent and bool(g.get("label") or get(g,"type")=="외장")))
    add("CPU-04",[c,g],OK if display else BAD if no_igpu and absent else CHECK,
        "그래픽 출력 장치 확인" if display else "내장 그래픽이 없다면 외장 그래픽카드가 필요합니다.")
    maxval("CPU-05",[c,b],num(c.get("max_power_w"),"W"),num(b.get("power_limit"),"W"),"W","보드의 CPU 전력 한계 확인",above=LIMIT)
    same("MEM-01",[r,b],get(r,"type","memory_type"),get(b,"memory_types","memory_type"),"메모리 세대와 보드 규격 필요")
    def ram_form(text):
        return {"udimm":"DIMM","sodimm":"SO-DIMM"}.get(norm(text),text)
    def evidence(*pairs):
        return [part for part,key in pairs if key not in part.get("_web_fields",())]
    same("MEM-02",evidence((r,"form_factor"),(b,"ram_form")),ram_form(get(r,"form_factor")),ram_form(get(b,"ram_form","dimm_form_factor")),"DIMM과 SO-DIMM 규격 확인")
    n=num(r.get("modules"),"개")
    maxval("MEM-03",[r,b],n,num(b.get("dimm_slots"),"개"),"개","장착 모듈 수와 보드 슬롯 수 필요")
    for code,x,y,unit,above in [("MEM-04","total_gb","max_memory_gb","GB",BAD),("MEM-05","memory_speed","memory_speed_max","MT/s",COND)]:
        cpu_limit=memory_limit(c,r) if code=="MEM-05" else num(c.get(y),unit)
        thresholds=[t for t in [num(b.get(y),unit),cpu_limit] if t]
        actual=num(r.get(x),unit)
        owners=evidence((r,x),(b,y),(c,y))
        if len(thresholds)==1 and actual is not None and actual<=thresholds[0]:
            add(code,owners,CHECK,"확인된 한도 이내입니다. CPU와 보드 양쪽의 지원 한도를 확인하세요.")
        else:
            maxval(code,owners,actual,min(thresholds,default=None),unit,"CPU·보드 지원 한도와 메모리 사양 필요",above=above)
    single=n==1 or get(r,"mixed")=="예"
    if n==2 and not r.get("mixed") and b.get("dual_slots"):
        add("MEM-06",[],COND,"동일한 메모리 2개를 "+b["dual_slots"]+" 슬롯에 장착하세요. 실제 장착 위치는 확인이 필요합니다.")
    else:
        add("MEM-06",[r],LIMIT if single else OK if n and r.get("mixed")=="아니요" else CHECK,
            "단일 모듈 또는 혼용 시 채널 구성과 속도를 확인하세요." if single else "모듈 구성과 장착 위치 확인")
    slots=num(get(b,"pcie_x16_physical","pcie_x16_slots"),"개")
    add("GPU-01",[b],NA if slots is None else OK if slots else BAD,f"물리 x16 슬롯 {slots:g}개" if slots is not None else "보드의 x16 슬롯 수 확인")
    x,y=generation(get(g,"pcie","pcie_gen")),generation(get(b,"pcie","pcie_gen","pcie_gen_cpu"))
    lanes=num(get(g,"lanes","pcie_lanes").lower().lstrip("x"))
    add("GPU-02",[g,b],LIMIT if x and y and x>y else OK if x and y and lanes else NA,
        f"GPU PCIe {x} / 보드 {y} · {get(g,'lanes','pcie_lanes') or '레인 미확인'}" if x and y else "PCIe 세대와 레인 수 필요")
    maxval("GPU-03",[g,k],num(g.get("length_mm"),"mm"),num(k.get("max_gpu_length_mm"),"mm"),"mm","GPU 길이와 케이스 장착 한도 필요",10)
    maxval("GPU-04",[g,k],num(get(g,"slots","slot_width"),"슬롯"),num(k.get("expansion_slots"),"개"),"슬롯","확장 슬롯 수와 케이블 간섭 확인")
    pw=power(v)
    w=num(get(p,"wattage_w","watt"),"W")
    goal=pw["recommended"]
    load=pw["load"]
    status=NA if not w or not goal else BAD if load and w<load else COND if w<goal else CHECK if pw["partial"] else OK
    missing=[]
    if not load:
        missing.append("CPU·GPU 최대 전력")
    if not n:
        missing.append("메모리 개수")
    if not get(s,"type","second"):
        missing.append("저장장치 종류")
    extra=" · "+(", ".join(missing) or "저장장치 전력")+" 미확인" if pw["partial"] else ""
    add("PSU-01",[p,c,g,s,r],status,f"정격 {w:g}W / 권장 {goal:g}W"+extra if w and goal else "정격 출력과 CPU·GPU 전력 또는 제조사 권장값 필요")
    pins,available=get(g,"power_pin","power_connectors"),get(p,"power_pin","connectors")
    def connectors(val):
        match=re.fullmatch(r"(6\+2핀|6핀|8핀|12vhpwr|12v-2x6)(?:[×*x](\d+))?",clean(val).replace(" ",""))
        return (match[1],int(match[2] or 1)) if match else None
    need,have=connectors(pins),connectors(available)
    if pins=="없음":
        status=OK
    elif need and (have or available=="없음"):
        status=OK if have and (have[0]==need[0] or have[0]=="6+2핀" and need[0] in ("6핀","8핀")) and have[1]>=need[1] else COND if get(g,"adapter") in ("1","예","동봉") else BAD
    else:
        status=CHECK
    add("PSU-02",[p,g],status,f"필요 {pins or '미확인'} / 보유 {available or '미확인'}")
    maxval("PSU-03",[p,b],eps_count(get(b,"eps_connectors")),num(get(p,"eps","eps_count"),"개"),"개","CPU 보조 전원 단자 수를 확인하세요.")
    same("PSU-04",[p,k],get(p,"form_factor"),get(k,"psu","psu_support"),"파워와 케이스 지원 규격 확인")
    same("CASE-01",[b,k],get(b,"form_factor"),get(k,"board","board_support"),"케이스가 지원하는 보드 규격 확인")
    if get(f,"type") in ("공랭","무팬","번들(박스)"):
        add("CASE-02",[f],OK,"라디에이터가 필요 없는 구성")
    else:
        same("CASE-02",[f,k],get(f,"radiator","radiator_mm").replace("mm",""),get(k,"radiator","radiator_support").replace("mm",""),"라디에이터 크기와 장착 위치 확인")
    socket,supported=get(c,"socket"),get(f,"socket","sockets")
    if socket and supported:
        fit=cooler_fit(socket,supported)
        add("COOL-01",[f,c],fit,f"{socket} / 지원 {supported}"+(" · 장착 브래킷 확인" if fit==CHECK else ""))
    else:
        add("COOL-01",[f,c],NA,"쿨러의 소켓 지원표와 브래킷 확인")
    if "수랭" in get(f,"type"):
        add("COOL-02",[f],OK,"수랭은 라디에이터 확인 항목 참고")
    else:
        maxval("COOL-02",[f,k],num(f.get("height_mm"),"mm"),num(get(k,"max_cooler_mm","max_cooler_height_mm"),"mm"),"mm","쿨러 높이와 케이스 허용 높이 필요",5)
    maxval("COOL-03",[f,c],num(c.get("max_power_w"),"W"),num(f.get("rated_tdp_w"),"W"),"W","제조사 방열 등급 확인",above=LIMIT)
    m=num(s.get("m2_count"),"개")
    proto=clean(" ".join(get(s,key) for key in ("type","interface","protocol")))
    if m is None and ("nvme" in proto or "m.2" in proto):
        m=1
    if m==0:
        for i in range(1,5):
            add("STO-0"+str(i),[s],OK,"M.2 장치가 없는 구성")
    else:
        maxval("STO-01",[b,s],m,num(b.get("m2_slots"),"개"),"개","M.2 장치와 슬롯 수 확인")
        cap=clean(get(b,"m2_specs","m2_slot_specs"))
        mode="nvme" if "nvme" in proto else "sata" if "sata" in proto else ""
        status=CHECK
        support=clean(get(b,"m2_protocols"))
        if mode and mode in support:
            status=OK
            cap=support.upper()+" 지원"
        elif mode and mode in cap:
            status=OK
        elif (mode=="nvme" and "sata" in cap and "pcie" not in cap) or (mode=="sata" and "nvme" in cap):
            status=BAD
        device={"nvme":"NVMe","sata":"SATA"}.get(mode,"미확인")
        add("STO-02",evidence((b,"m2_protocols"),(s,"protocol")),status,
            f"장치 {device} / 슬롯 {cap.replace('NVME','NVMe').replace(';',' · ') or '미확인'}")
        # M2_1 and M2_2 identify slots, not their PCIe generations.
        dev=generation(get(s,"interface","pcie_gen"))
        board=max((int(x) for x in re.findall(r"(?:pcie|gen)\s*([1-7])(?=\.|x|\b)",cap)),default=None)
        add("STO-03",[b,s],NA if not dev or not board else LIMIT if dev>board else OK,
            f"PCIe {dev} / 슬롯 최대 {board}" if dev and board else "SSD와 해당 슬롯의 PCIe 세대 확인")
        share=get(b,"lane_sharing","lane_sharing_notes")
        add("STO-04",[b,s],OK if share=="없음" else COND if share else CHECK,share or "슬롯 장착 시 비활성화되는 포트를 보드 설명서에서 확인하세요.")
    counts={name:sum(item["status"]==name for item in out) for name in ORDER}
    overall=next(name for name in ORDER if counts[name])
    return dict(rows=out,counts=counts,power=pw,overall=CHECK if overall==NA else overall)
