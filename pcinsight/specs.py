"""Stable field names for coarse, model-free comparison. No products or default builds."""
import re
from datetime import date
from decimal import Decimal,InvalidOperation,ROUND_HALF_UP
from .money import Clarify,clean

MEMORY="DDR2|DDR3|DDR3L|DDR4|DDR5|LPDDR2|LPDDR3|LPDDR4|LPDDR4X|LPDDR5|LPDDR5X"
SOCKETS="LGA 775|LGA 1156|LGA 1366|LGA 1155|LGA 2011|LGA 1150|LGA 2011-3|LGA 1151|LGA 2066|LGA 1200|LGA 1700|LGA 1851|AM2+|AM3|AM3+|FM1|FM2|FM2+|AM4|AM5|TR4|sTRX4|sTR5|BGA"
BOARD="ATX|Micro-ATX|Mini-ITX|E-ATX|Mini-DTX|기타"
PCI="PCIe 2.0|PCIe 3.0|PCIe 4.0|PCIe 5.0|PCIe 6.0"
DISK="HDD|SATA SSD|mSATA SSD|M.2 SATA SSD|M.2 NVMe SSD|SSHD|eMMC|외장 저장장치"
POWER="6핀|6+2핀|8핀|8핀 × 2|8핀 × 3|12VHPWR|12V-2x6|없음"
CASE_TYPES="빅타워|미들타워|미니타워|슬림|SFF|일체형"
YES="있음|없음"
# key, field label, optional numeric unit and suggestions. Free text always accepted.
FIELDS={
 "cpu":[("cores","코어","개"),("threads","스레드","개"),("base_ghz","기본 클럭","GHz"),("boost_ghz","최대 클럭","GHz"),
        ("socket","소켓","",SOCKETS),("family","세대 · 아키텍처"),("igpu","내장 그래픽","",YES),("memory_types","지원 메모리","",MEMORY),
        ("cache","L3 캐시","MB"),("base_power_w","기본 전력 / TDP","W"),("max_power_w","최대 전력","W")],
 "gpu":[("type","구분","","외장|내장|공유 메모리"),("vram_gb","그래픽 메모리","GB"),
        ("vram_type","메모리 규격","","DDR3|DDR4|GDDR3|GDDR4|GDDR5|GDDR5X|GDDR6|GDDR6X|GDDR7|HBM|HBM2|HBM3"),
        ("pcie","인터페이스","",PCI),("lanes","레인 수","","x4|x8|x16"),("bus","메모리 버스","bit"),("power","소비 전력","W"),
        ("recommended_psu_w","권장 파워","W"),("power_pin","보조 전원","",POWER),("length_mm","길이","mm"),
        ("slots","두께","슬롯"),("ports","영상 출력"),("driver","드라이버 버전")],
 "ram":[("manufacturer","제조사"),("total_gb","전체 용량","GB"),("type","규격","",MEMORY),("memory_speed","전송 속도","MT/s"),("modules","모듈 수","개"),
        ("per_module","모듈당 용량","GB"),("form_factor","형태","","DIMM|SO-DIMM|온보드|CAMM2"),("channel","채널 구성"),
        ("slots","장착 위치"),("ecc","ECC","",YES),("cl","CAS 지연 시간","CL")],
 "board":[("socket","CPU 소켓","",SOCKETS),("chipset","칩셋"),("form_factor","크기","",BOARD),("memory_types","지원 메모리","",MEMORY),
        ("dimm_slots","메모리 슬롯","개"),("max_memory_gb","최대 메모리","GB"),("memory_speed_max","최대 전송 속도","MT/s"),
        ("pcie","PCIe 세대","",PCI),("pcie_x16_physical","PCIe x16 슬롯","개"),("m2_slots","M.2 슬롯","개"),
        ("sata_ports","SATA 포트","개"),("bios","BIOS 버전"),("bios_date","BIOS 날짜"),("eps_connectors","CPU 보조 전원")],
 "ssd":[("type","주 저장장치","",DISK),("capacity_gb","주 용량","GB"),("interface","연결 규격","","SATA II|SATA III|SAS|USB|"+PCI),
        ("size","크기","","3.5인치|2.5인치|M.2 2230|M.2 2242|M.2 2280|M.2 22110"),
        ("free","여유 공간","GB"),("second","추가 저장장치","",DISK),("second_gb","추가 용량","GB"),("extra","그 밖의 드라이브")],
 "psu":[("wattage_w","정격 출력","W"),("form_factor","규격","","ATX|SFX|SFX-L|TFX|Flex ATX"),("power_pin","그래픽 보조 전원","",POWER),
        ("eps","CPU 보조 전원"),("efficiency","효율 등급"),("atx","ATX 버전"),("length","길이","mm")],
 "case":[("type","형태","",CASE_TYPES),("board","지원 보드","",BOARD),("max_gpu_length_mm","GPU 최대 길이","mm"),
        ("max_cooler_mm","쿨러 최대 높이","mm"),("psu","지원 파워"),("radiator","라디에이터 지원"),("fans","시스템 팬","개")],
 "cooler":[("type","방식","","공랭|일체형 수랭|커스텀 수랭|번들(박스)|무팬"),("height_mm","높이","mm"),("socket","지원 소켓","",SOCKETS),
        ("radiator","라디에이터","mm"),("fans","팬 수","개"),("fan_mm","팬 크기","mm")],
 "display":[("resolution","해상도","","1024×768|1366×768|1600×900|1680×1050|1920×1080|1920×1200|2560×1440|2560×1600|3440×1440|3840×2160|5120×2880|7680×4320"),
        ("hz","주사율","Hz"),("size","화면 크기","인치"),("panel","패널","","TN|IPS|VA|OLED|QD-OLED"),("port","연결 단자","","VGA|DVI|HDMI|DisplayPort|USB-C"),
        ("count","모니터 수","대"),("secondary","보조 모니터")],
 "system":[("device","기기 유형","","데스크톱|노트북|미니 PC|일체형|워크스테이션"),("os","운영체제","","Windows 7|Windows 8|Windows 8.1|Windows 10|Windows 11|Linux|macOS|기타"),
        ("version","에디션 · 버전"),("arch","아키텍처","","32비트|64비트|ARM64"),("build","빌드 번호"),("battery","배터리","Wh")],
}
FIELDS["cpu"] += [("min_bios","해당 보드 최소 BIOS"),("memory_speed_max","메모리 공식 속도","MT/s"),("max_memory_gb","최대 메모리","GB"),("box_cooler","쿨러 포함","","포함|미포함")]
FIELDS["board"] += [("cpu_families","지원 CPU 세대"),("ram_form","메모리 형태","","DIMM|SO-DIMM"),("power_limit","CPU 전력 한계","W"),("m2_specs","M.2 지원 규격"),("lane_sharing","레인 공유 메모")]
FIELDS["case"] += [("expansion_slots","확장 슬롯","개")]
FIELDS["cooler"] += [("rated_tdp_w","방열 등급","W"),("width_mm","폭","mm"),("depth_mm","깊이","mm"),
                     ("radiator_thickness_mm","라디에이터 두께","mm"),("ram_clearance_mm","램 클리어런스","mm"),
                     ("fan_rpm_max","최대 팬 속도","RPM"),("noise_dba_max","최대 소음","dBA"),
                     ("pump","펌프"),("weight_g","무게","g"),("rgb","RGB")]
FIELDS["ssd"] += [("m2_count","M.2 장치 수","개")]
FIELDS["ram"] += [("mixed","기존 램과 혼용","","예|아니요")]
FIELD_NAMES={"cpu":"CPU","gpu":"그래픽카드","ram":"메모리","board":"메인보드","ssd":"저장장치",
             "psu":"파워","case":"케이스","cooler":"쿨러","display":"디스플레이","system":"운영체제 · 본체"}
YEAR=date.today().year
SCHEMA=[{"kind":k,"name":FIELD_NAMES[k],"fields":[
    {"key":f[0],"label":f[1],"maxLength":4096 if (k=="display" and f[0]=="secondary") or (k=="board" and f[0] in ("m2_specs","lane_sharing")) else 160,
     "unit":f[2] if len(f)>2 else "","options":f[3].split("|") if len(f)>3 else []}
    for f in [("label","제품명 · 메모"),*fields,("year","출시 연도","년","|".join(map(str,range(YEAR,2009,-1))))]]}
    for k,fields in FIELDS.items()]


def visible(values):
    """Keep older saved records intact, exposing only current spec groups."""
    return {k:d for k,d in values.items() if k in FIELDS}


def validate(data):
    if not isinstance(data,list) or len(data)!=2:
        raise Clarify("비교할 두 구성을 확인하세요.")
    saved=[]
    for i,group in enumerate(data):
        values={}
        for g in SCHEMA:
            k=g["kind"]
            dest={}
            for field in g["fields"]:
                key=field["key"]
                raw=str(group.get("values",{}).get(k,{}).get(key,"")).strip()
                if not raw:
                    continue
                if len(raw)>field["maxLength"]:
                    raise Clarify(f"사양 한 칸에 {field['maxLength']}자까지 입력할 수 있습니다.")
                if key=="year" and (not raw.isdigit() or not 2010<=int(raw)<=YEAR):
                    raise Clarify(f"출시 연도는 2010~{YEAR}년으로 입력하세요. 모르면 비워 두세요.")
                dest[key]=raw
            if dest:
                values[k]=dest
        saved.append({"title":str(group.get("title","")).strip()[:30] or ("내 PC" if not i else "비교 PC"),"values":values})
    return saved


def number(raw,unit):
    """Exact comparable dimensions only. Keep approximate descriptions as supplied."""
    s=clean(raw).replace(",","").replace(" ","")
    m=re.fullmatch(r"(\d+(?:\.\d+)?)(.*)",s)
    if not m:
        return
    suffix=m[2]
    if suffix in ("",clean(unit)):
        factor=1
    elif (unit,suffix) in {("GB","tb"),("Mbps","gbps")}:
        factor=1000
    elif unit=="GHz" and suffix=="mhz":
        factor=Decimal("0.001")
    elif unit=="mm" and suffix=="cm":
        factor=10
    elif unit=="GB" and suffix in ("mb","kb","b"):
        factor=Decimal({"mb":"0.001","kb":"0.000001","b":"0.000000001"}[suffix])
    else:
        return
    try:
        return Decimal(m[1])*factor
    except InvalidOperation:
        return


def storage_text(raw,*,compact=False):
    """Format decimal GB, with or without an explicit storage unit."""
    n=number(str(raw),"GB")
    if n is None:
        return str(raw)
    if not n:
        return "0 B" if not compact else "0B"
    for factor,unit in (("1000","TB"),("1","GB"),("0.001","MB"),("0.000001","KB"),("0.000000001","B")):
        scale=Decimal(factor)
        if n>=scale or unit=="B":
            amount=n/scale
            if amount.adjusted()>20:
                return str(raw)
            shown=amount.quantize(Decimal("0.01"),rounding=ROUND_HALF_UP)
            if shown==1000 and amount<1000:
                shown=amount
            text=format(shown,"f")
            if "." in text:
                text=text.rstrip("0").rstrip(".")
            return text+("" if compact else " ")+unit


def comparison(data,catalog=None):
    from .comparison import compare
    return compare(data,catalog)
