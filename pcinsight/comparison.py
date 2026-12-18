"""Explain one metric at a time. Keep signed deltas for exports and older clients."""
import re
from decimal import Decimal

from . import specs
from .game_ratings import band,exact
from .money import clean

# These fields describe a cost or a space requirement, not capacity.
LOWER={"base_power_w","max_power_w","power","recommended_psu_w","length_mm","length",
       "height_mm","width_mm","depth_mm","radiator_thickness_mm","noise_dba_max","weight_g"}
MORE={
    "cores":"코어 {} 더 많음","threads":"스레드 {} 더 많음","cache":"캐시 {} 더 큼",
    "max_memory_gb":"메모리 {} 더 지원","vram_gb":"그래픽 메모리 {} 더 큼",
    "total_gb":"메모리 {} 더 큼","per_module":"모듈당 {} 더 큼",
    "capacity_gb":"저장 공간 {} 더 큼","second_gb":"추가 용량 {} 더 큼","free":"여유 공간 {} 더 많음",
    "memory_speed":"전송 속도 {} 더 높음","memory_speed_max":"최대 지원 속도 {} 더 높음",
    "m2_slots":"M.2 슬롯 {} 더 많음","sata_ports":"SATA 포트 {} 더 많음",
    "dimm_slots":"메모리 슬롯 {} 더 많음","bus":"메모리 버스 {} 더 넓음",
    "max_gpu_length_mm":"{} 더 긴 그래픽카드 지원","max_cooler_mm":"{} 더 높은 쿨러 지원",
    "ram_clearance_mm":"메모리 장착 여유 {} 더 큼","wattage_w":"정격 출력 {} 더 높음",
    "rated_tdp_w":"표기 방열 용량 {} 더 큼","hz":"주사율 {} 더 높음",
    "size":"화면 {} 더 큼","battery":"배터리 용량 {} 더 큼",
}
LESS={
    "recommended_psu_w":"필요한 파워 용량 {} 낮음","power":"표기 소비 전력 {} 낮음",
    "base_power_w":"표기 전력 {} 낮음","max_power_w":"최대 전력 {} 낮음",
    "length_mm":"{} 짧아 장착에 유리","length":"{} 짧아 장착에 유리",
    "height_mm":"높이 {} 낮아 장착에 유리","width_mm":"폭 {} 좁음","depth_mm":"깊이 {} 짧음",
    "radiator_thickness_mm":"{} 더 얇음","noise_dba_max":"최대 소음 {} 낮음","weight_g":"{} 가벼움",
}
# A count, release date or larger dimension alone does not establish a performance lead.
FACTS={"modules":"모듈 {} 더 사용","slots":"슬롯 {} 더 차지","m2_count":"M.2 장치 {} 더 사용",
       "year":"{} 늦게 출시","fans":"팬 {} 더 많음","fan_mm":"팬 지름 {} 더 큼",
       "fan_rpm_max":"최대 회전수 {} 더 높음","radiator":"라디에이터 {} 더 큼"}
DETAILS={
    "socket":"각 소켓에 맞는 메인보드 필요","chipset":"지원 CPU와 확장 단자 확인",
    "family":"세대보다 모델별 성능 등급 참고","cpu_families":"장착할 CPU의 지원 여부 확인",
    "memory_types":"해당 규격에 맞는 메모리 필요","ram_form":"메모리 슬롯 규격 확인",
    "manufacturer":"제조사만으로 성능 판단 불가","form_factor":"장착할 규격과 크기 확인",
    "vram_type":"전송 속도와 버스 폭도 고려","power_pin":"파워의 보조 전원 단자 확인",
    "ports":"모니터와 맞는 출력 단자 확인","port":"그래픽카드와 맞는 단자 확인",
    "panel":"색감·응답 속도는 패널별 확인","m2_specs":"슬롯별 속도와 지원 길이 확인",
    "lane_sharing":"동시에 쓸 수 있는 포트 확인","board":"메인보드 장착 규격 확인",
    "bios":"사용할 CPU의 지원 버전 확인","min_bios":"보드별 업데이트 필요 여부 확인",
    "size":"드라이브 장착 공간 확인","psu":"케이스에 맞는 파워 규격 확인",
    "arch":"프로그램과 드라이버 호환성 확인","os":"사용할 프로그램의 지원 여부 확인",
    "driver":"그래픽카드별 지원 버전 확인","channel":"채널 구성과 전송 속도 함께 확인",
    "eps":"메인보드의 CPU 전원 단자 확인","eps_connectors":"파워의 CPU 전원 단자 확인",
    "atx":"지원 전원 규격과 케이블 확인","mixed":"혼용 시 공통 지원 속도 확인",
}
PRIMARY={"ram":("total_gb","memory_speed"),"ssd":("capacity_gb","interface","type"),
         "board":("max_memory_gb","m2_slots","dimm_slots","sata_ports"),"psu":("wattage_w","efficiency"),
         "case":("max_gpu_length_mm","max_cooler_mm"),"cooler":("noise_dba_max","rated_tdp_w"),
         "display":("resolution","hz","size"),"system":("battery",)}


def direction(diff):
    return "right" if diff>0 else "left" if diff<0 else ""


def amount(value,unit):
    digits=format(value.normalize(),"f")
    gap="" if unit in ("개","대","년","슬롯","인치") else " "
    return digits+gap+unit


def measure(kind,key,value,unit):
    if key=="cl":
        value=re.sub(r"^cl\s*","",clean(value))
    if key=="bus":
        value=re.sub(r"[- ]?(?:bits?|비트)$","",clean(value))
    if kind in ("ram","gpu") and unit=="GB":
        m=re.fullmatch(r"(\d+(?:\.\d+)?)\s*(mib|mb|gib|tib|tb)",clean(value))
        if m:
            return Decimal(m[1])*{"mib":Decimal(1)/1024,"mb":Decimal(1)/1024,"gib":1,"tib":1024,"tb":1024}[m[2]]
    return specs.number(value,unit)


def cas_ns(part):
    # Kingston, "What is CAS Latency?" DDR data rate is in MT/s, time in nanoseconds.
    speed=specs.number(part.get("memory_speed",""),"MT/s")
    cycles=measure("ram","cl",part.get("cl",""),"CL")
    if speed and cycles and 1<=speed<=1000000 and 0<cycles<=10000:
        return cycles*2000/speed


def latency(left,right):
    if left is None or right is None:
        return "","전송 속도와 CL이 있어야 지연 비교 가능"
    diff=left-right
    if not diff:
        return "","계산한 CAS 지연 시간은 같음"
    if abs(diff)<Decimal("0.01"):
        return "","계산한 차이 0.01 ns 미만"
    return direction(diff),"CAS 지연 약 "+amount(round(abs(diff),2),"ns")+" 짧음"


def numeric(kind,key,unit,values):
    diff=values[1]-values[0]
    size=amount(abs(diff),unit)
    if kind=="ssd" and unit=="GB":
        size=specs.storage_text(str(abs(diff)))
    if key in FACTS:
        return direction(diff),FACTS[key].format(size)
    if key in LOWER:
        return direction(-diff),LESS[key].format(size)
    phrase=MORE.get(key,"{} 더 많음" if unit in ("개","대") else "{} 더 높음")
    return direction(diff),phrase.format(size)


def power_range(raw):
    m=re.fullmatch(r"(\d+(?:\.\d+)?)w?(?:[/~–-](\d+(?:\.\d+)?)w?)?",clean(raw).replace(" ",""))
    if m:
        return sorted([Decimal(m[1]),Decimal(m[2] or m[1])])


def power_difference(x,y):
    a,b=power_range(x),power_range(y)
    if not a or not b:
        return "","같은 단위의 정확한 수치 필요"
    if a[1]<b[0] or b[1]<a[0]:
        low,high=sorted((a,b))
        gap=amount(high[0]-low[1],"W")
        return ("left" if a==low else "right"),"표기 전력 최소 "+gap+" 낮음"
    return "","표기 전력 범위가 겹침"


def pcie(raw):
    value=clean(raw).replace(" ","").replace("×","x")
    m=re.fullmatch(r"(?:pcie)?(?:gen)?([1-6])(?:\.0)?(?:x(1|2|4|8|16))?",value)
    if m:
        return int(m[1]),int(m[2]) if m[2] else None


def interface(x,y):
    a,b=pcie(x),pcie(y)
    if a and b:
        if a==b:
            return "","동일"
        if a[1] and b[1]:
            # PCIe 3.0 to 5.0 double per-lane bandwidth each generation.
            if all(3<=g<=5 for g,_ in (a,b)):
                diff=2**b[0]*b[1]-2**a[0]*a[1]
                return (direction(diff),"이론상 대역폭이 더 큼") if diff else ("","이론상 대역폭은 같음")
            if a[0]==b[0]:
                return direction(b[1]-a[1]),"같은 세대에서 레인 수가 더 많음"
        if a[0]!=b[0]:
            return direction(b[0]-a[0]),"더 높은 PCIe 세대 지원"
    return "","보드의 연결 규격과 레인 수 확인"


def efficiency(value):
    levels=("standard","bronze","silver","gold","platinum","titanium")
    text=clean(value).replace(" ","")
    if not text.startswith(("80plus","80+")):
        return
    for name,en in zip(("스탠다드","브론즈","실버","골드","플래티넘","티타늄"),levels):
        if name in text or en in text:
            return levels.index(en)


def feature(value):
    text=clean(value)
    if text in ("없음","미포함","아니오","아니요","미지원","no","false","none","n","0","x"):
        return False
    if text in ("있음","포함","예","지원","yes","true","y","1","o") or re.search(r"radeon|iris|uhd|graphics|vega",text):
        return True


def category(kind,key,x,y):
    if key in ("igpu","box_cooler","ecc"):
        a,b=feature(x),feature(y)
        if a is not None and b is not None and a!=b:
            return ("left" if a else "right"),{"igpu":"내장 그래픽 사용 가능","box_cooler":"기본 쿨러 포함","ecc":"메모리 오류 정정 지원"}[key]
        return "","세부 지원 기능 확인"
    if key=="resolution":
        resolutions=[re.fullmatch(r"(\d+)\s*[×x*]\s*(\d+)",clean(v)) for v in (x,y)]
        if all(resolutions):
            a,b=[int(m[1])*int(m[2]) for m in resolutions]
            if a!=b:
                return direction(b-a),"표시 화소 수가 더 많음"
            return "","전체 화소 수는 같음"
    if key=="efficiency":
        a,b=efficiency(x),efficiency(y)
        if a is not None and b is not None:
            return (direction(b-a),"전력 효율 등급이 더 높음") if a!=b else ("","동일")
        return "","같은 인증 기준에서 효율 확인"
    if key in ("interface","pcie"):
        return interface(x,y)
    if key=="lanes":
        lanes=[re.fullmatch(r"[x×]?(\d+)",clean(v)) for v in (x,y)]
        if all(lanes):
            diff=int(lanes[1][1])-int(lanes[0][1])
            return (direction(diff),"연결 레인이 더 많음") if diff else ("","동일")
    if kind=="ssd" and key in ("type","second"):
        types=[clean(s) for s in (x,y)]
        if any("ssd" in s for s in types) and "hdd" in types:
            return ("right" if types[0]=="hdd" else "left"),"SSD로 파일 접근에 유리"
        return "","연결 규격과 실제 읽기 속도 확인"
    if kind=="ram" and key=="type":
        a,b=(re.fullmatch(r"ddr([2-5])",clean(v)) for v in (x,y))
        if a and b and a[1]!=b[1]:
            return "","서로 다른 세대로 같은 슬롯에 장착 불가"
        return "","보드의 지원 메모리 규격 확인"
    if key=="socket" and kind=="cooler":
        return "","CPU에 맞는 장착 브래킷 확인"
    if key=="socket" and kind=="board":
        return "","각 소켓에 맞는 CPU 필요"
    if key=="type":
        return "",{"gpu":"실제 모델별 게임 성능 참고","case":"부품 장착 공간 확인",
                   "cooler":"장착 공간·소음·방열 등급 비교"}.get(kind,"사용할 부품과 호환성 확인")
    return "",DETAILS.get(key,"사용 환경에 따라 선택")


def product(kind,pair,catalog,details):
    if kind in ("cpu","gpu"):
        a,b=(band(catalog,kind,v)[0] for v in pair)
        if not a or not b:
            return "","게임 성능 등급 자료 없음"
        if a==b:
            return "","같은 게임 성능 등급"
        return direction(b-a),"게임 성능 등급이 더 높음"
    keys=PRIMARY.get(kind,())
    for key in keys:
        if key in details and details[key]["side"]:
            r=details[key]
            return r["side"],r["verdict"]
    # Manual model-only comparisons may lack the detail rows. Only use unique local matches.
    if catalog is not None and kind in catalog.exact and keys:
        parts=[exact(catalog,kind,v["label"]) for v in pair]
        if all(parts):
            fields={f["key"]:f for g in specs.SCHEMA if g["kind"]==kind for f in g["fields"]}
            for key in keys:
                if any(key in v for v in pair):
                    continue
                data=[{key:str(p["specs"].get(key) or "")} for p in parts]
                r=metric(kind,fields[key],data)
                if r["side"]:
                    return r["side"],r["verdict"]+" (목록 기준)"
    return "","제품명만으로 우열 판단 불가"


def render_value(kind,key,unit,raw):
    if not raw:
        return ""
    if kind=="ssd" and unit=="GB":
        return specs.storage_text(raw)
    if re.fullmatch(r"\d[\d,]*(?:\.\d+)?",raw):
        if key=="cl":return "CL"+raw
        if key=="lanes":return "×"+raw
        if key=="pcie":return "PCIe "+raw
        if unit:return raw+" "+unit
    return raw


def metric(kind,field,pair):
    key,unit=field["key"],field["unit"]
    x,y=(part.get(key,"") for part in pair)
    side=""
    delta=""
    if not x or not y:
        delta=verdict="한쪽 미입력"
    elif key=="cl" and (clean(x)!=clean(y) or all(cas_ns(v) for v in pair)):
        ac,bc=(cas_ns(v) for v in pair)
        if ac is not None and bc is not None:
            x,y=(render_value(kind,key,unit,v["cl"])+" ("+amount(round(ns,2),"ns")+")" for v,ns in zip(pair,(ac,bc)))
        if ac is not None and ac==bc and clean(x)==clean(y):
            delta=verdict="동일"
        else:
            side,verdict=latency(ac,bc)
    elif clean(x)==clean(y):
        delta=verdict="동일"
    elif unit:
        a,b=values=[measure(kind,key,v,unit) for v in (x,y)]
        if None in values:
            if key in ("power","base_power_w","max_power_w"):
                side,verdict=power_difference(x,y)
            else:
                verdict="같은 단위의 정확한 수치 필요"
        elif a==b:
            delta=verdict="동일"
        else:
            diff=b-a
            gap=format(abs(diff).normalize(),"f")+unit
            if kind=="ssd" and unit=="GB":
                gap=specs.storage_text(str(abs(diff)),compact=True)
            delta=("+" if diff>0 else "-")+gap
            side,verdict=numeric(kind,key,unit,values)
    else:
        side,verdict=category(kind,key,x,y)
    return dict(kind=kind,group=specs.FIELD_NAMES[kind],field=key,label=field["label"],
                left=render_value(kind,key,unit,x),right=render_value(kind,key,unit,y),
                side=side,verdict=verdict,delta=delta or verdict)


def compare(profiles,catalog):
    result=[]
    for group in specs.SCHEMA:
        kind=group["kind"]
        pair=[p["values"].get(kind,{}) for p in profiles]
        if not any(pair):
            continue
        rows={f["key"]:metric(kind,f,pair) for f in group["fields"] if any(v.get(f["key"]) for v in pair)}
        model=rows.get("label")
        if model and model["delta"] not in ("동일","한쪽 미입력"):
            side,verdict=product(kind,pair,catalog,rows)
            model.update(side=side,verdict=verdict,delta=verdict)
        # Existing clients display delta directly. Preserve signed numbers and include
        # the configuration name for a text comparison when the two labels differ.
        for r in rows.values():
            if r["side"] and r["delta"]==r["verdict"]:
                i=int(r["side"]=="right")
                name=profiles[i].get("title")
                if not name or name==profiles[1-i].get("title"):
                    name="오른쪽" if i else "왼쪽"
                r["delta"]=name+" · "+r["verdict"]
        result.extend(rows.values())
    return result
