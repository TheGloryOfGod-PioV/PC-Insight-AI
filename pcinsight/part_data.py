"""Adapt the supplied PC Insight CSV schemas without changing the source files."""
from collections import Counter,defaultdict
import re

from .money import Clarify
from .specs import YEAR,storage_text

REFERENCE_TABLES={
    "chipset_spec":"칩셋",
    "gpu_gen_display_encoder":"외장그래픽",
    "cpu_igpu_display_encoder":"내장그래픽",
    "ram_jedec":"메모리",
}

DETAILS={
    "model_kind":"자료 구분","part_number":"품번","series":"시리즈","chip":"GPU 기준 모델",
    "architecture":"아키텍처","gpu_die":"GPU 다이","shaders":"셰이더","base_mhz":"기본 클럭 (MHz)",
    "boost_mhz":"부스트 클럭 (MHz)","vram_type":"VRAM 종류","bus":"메모리 버스 (bit)",
    "bandwidth_gbs":"대역폭 (GB/s)","power":"소비 전력 (W)","power_pin":"보조 전원","slots":"두께 (슬롯)",
    "lanes":"PCIe 레인","height_mm":"높이 (mm)","thickness_mm":"두께 (mm)","ports":"출력 단자",
    "ref_length_mm":"기준 길이 (mm)","ref_slot_width":"기준 두께 (슬롯)","directx":"DirectX",
    "max_power_w":"최대 전력 (W)","unlocked":"배수 해제","igpu_group":"내장 그래픽 계열",
    "chipset_families":"칩셋 지원 계열","memory_speed_max":"최대 메모리 속도 (MT/s)",
    "pcie_x16_physical":"물리 x16 슬롯","pcie_x16_lanes":"슬롯별 레인","m2_specs":"M.2 규격",
    "video_outputs":"영상 출력","eps_connectors":"CPU 보조 전원","lane_sharing":"레인 공유",
    "modules":"모듈 수","per_module":"모듈당 용량 (GB)","cl":"CAS 지연 시간 (CL)",
    "jedec_speed_mts":"JEDEC 기본 속도 (MT/s)","jedec_standard":"JEDEC 속도 등급",
    "timings":"타이밍","voltage":"전압 (V)","profile":"프로필","ecc":"ECC","ranks":"랭크",
    "rgb":"RGB","heatsink":"방열판","interface":"인터페이스","protocol":"프로토콜",
    "controller":"컨트롤러","nand":"낸드","dram":"DRAM","seq_read_mbs":"순차 읽기 (MB/s)",
    "seq_write_mbs":"순차 쓰기 (MB/s)","rand_read_kiops":"랜덤 읽기 (kIOPS)",
    "rand_write_kiops":"랜덤 쓰기 (kIOPS)","tbw":"TBW","warranty_years":"보증 (년)","power_w":"전력 (W)",
    "generation":"출력·인코더 기준 세대","max_displays":"최대 화면 수","max_resolution":"최대 해상도",
    "hdmi_version":"HDMI 버전","dp_version":"DP 버전","enc_engine":"인코더","enc_h264":"H.264 인코딩",
    "enc_hevc":"HEVC 인코딩","enc_av1":"AV1 인코딩","dec_av1":"AV1 디코딩",
    "width_mm":"폭 (mm)","depth_mm":"깊이 (mm)","radiator":"라디에이터 (mm)",
    "radiator_thickness_mm":"라디에이터 두께 (mm)","fan_mm":"팬 크기 (mm)","fans":"팬 수",
    "fan_rpm_max":"최대 팬 속도 (RPM)","rated_tdp_w":"정격 TDP (W)","ram_clearance_mm":"램 클리어런스 (mm)",
    "pump":"펌프","weight_g":"무게 (g)","noise_dba_max":"최대 소음 (dBA)","source_http":"출처 원문 (HTTP)",
    "notes":"비고","source_type":"출처 유형",
}

REFERENCE_LABELS={
    **DETAILS,"vendor":"제조사","brand":"제조사","chipset":"칩셋","socket":"소켓","release":"출시",
    "tier":"등급","cpu_families":"CPU 계열","memory_types":"지원 메모리","cpu_oc":"CPU 오버클럭",
    "memory_oc":"메모리 오버클럭","chipset_pcie":"칩셋 PCIe","cpu_pcie_gpu":"CPU 직결 GPU",
    "cpu_pcie_m2":"CPU 직결 M.2","sata_ports":"SATA 포트","usb":"USB","multi_gpu":"다중 GPU",
    "display_support":"영상 출력 지원","igpu":"내장 그래픽","outputs":"출력 단자","type":"종류",
    "speed_name":"속도 등급","module_name":"모듈 등급","speed_mts":"속도 (MT/s)",
    "cas_latency":"CAS 지연 시간 (CL)","pins":"핀 수","source":"출처",
}


def join(*items):
    return " ".join(x for x in items if x)


def sources(value):
    # Some source cells contain several independent URLs. Don't open a combined URL.
    result=[]
    for entry in re.split(r";|\s+\+\s+",value):
        # A legacy datasheet ID may follow the URL. Spaces in model query values are part of it.
        url=re.sub(r"\s+\(datasheet PDF ID [^)]+\)$","",entry.strip())
        if url.startswith("https://"):
            result.append(url.replace(" ","%20"))
    return result


def _copy(row,mapping):
    for dest,src in mapping.items():
        if row.get(src):
            row.setdefault(dest,row[src])


def _pin(text):
    if text.lower()=="none":
        return "없음"
    m=re.fullmatch(r"(\d+)\s*[x×]\s*(6|8)-pin",text,re.I)
    if m:
        return m[2]+"핀"+(" × "+m[1] if m[1]!="1" else "")
    return text


def _chip_base(name):
    # The reference list includes both names with a VRAM suffix and names without it.
    return re.sub(r"\s+(?:\d+(?:\.\d+)?\s*GB|GDDR\dX?)$","",name,flags=re.I)


def _generation(row,generations):
    """Resolve only unambiguous generation records, including split chip families."""
    arch=row.get("architecture","")
    die=row.get("gpu_die","")
    if not arch:
        return None
    if arch=="Maxwell":
        arch="Maxwell 1세대" if die=="GM107" else "Maxwell 2세대" if die.startswith("GM20") else ""
    elif arch=="Turing":
        arch="Turing (TU10x)" if die.startswith("TU10") else "Turing (TU11x)" if die.startswith("TU11") else ""
    elif arch=="RDNA 2":
        arch="RDNA 2 (Navi 24)" if die=="Navi 24" else "RDNA 2 (Navi 21/22/23)" if die in ("Navi 21","Navi 22","Navi 23") else ""
    elif arch=="RDNA":
        arch="RDNA 1"
    elif arch in ("TeraScale 2","TeraScale 3"):
        arch={"Radeon HD 5000":"TeraScale 2","Radeon HD 6000":"TeraScale 2/3"}.get(row.get("series"),"")
    elif "Alchemist" in arch:
        arch="Arc Alchemist"
    elif "Battlemage" in arch:
        arch="Arc Battlemage"
    if not arch:
        return None
    matches=[r for r in generations if r.get("brand")==row.get("brand")
             and (r.get("generation")==arch or r.get("generation","").startswith(arch+" ("))]
    return matches[0] if len(matches)==1 else None


def _encoder(row,ref):
    if not ref:
        return
    for k in ("generation","max_displays","max_resolution","outputs","hdmi_version","dp_version",
              "enc_engine","enc_h264","enc_hevc","enc_av1","dec_av1"):
        if ref.get(k):
            row.setdefault("ports" if k=="outputs" else k,ref[k])
    if ref.get("source"):
        row["encoder_source"]=ref["source"]


class PartData:
    def __init__(self,read,norm):
        self.norm=norm
        self.tables={k:list(read(k)) for k in REFERENCE_TABLES}
        self.chipsets={(norm(r.get("chipset","")),norm(r.get("socket",""))):r
                       for r in self.tables["chipset_spec"]}
        self.igpu={r.get("igpu_ref",f"G{i:02}"):r for i,r in enumerate(self.tables["cpu_igpu_display_encoder"],1)}
        self.jedec=defaultdict(list)
        for r in self.tables["ram_jedec"]:
            self.jedec[(r.get("type"),r.get("speed_mts"))].append(r)
        self.chips=defaultdict(list)

    def describe(self,title):
        stem=next((key for key,label in REFERENCE_TABLES.items() if label==title),None)
        if not stem:
            raise Clarify("참조표를 선택해 주세요.")
        result=[]
        for i,row in enumerate(self.tables[stem],1):
            name=join(*(row.get(k) for k in ("vendor","brand","chipset","socket","igpu","generation",
                                             "speed_name","module_name")))
            if stem=="cpu_igpu_display_encoder":
                name=join(row.get("igpu_ref",f"G{i:02}"),name,row.get("cpu_families"))
            details=[[REFERENCE_LABELS.get(k,k),v] for k,v in row.items() if v]
            result.append(dict(name=name,details=details))
        return result

    def _gpu_reference(self,row):
        group=self.chips.get(self.norm(_chip_base(row.get("chip",""))),[])
        matches=[r for r in group if all(not r.get(k) or not row.get(k) or
                 self.norm(r[k])==self.norm(row[k]) for k in ("vram_gb","vram_type"))]
        # Dimensions, clocks and power of a reference design are not board measurements.
        for key in ("architecture","gpu_die","series","bus_bits","shaders","directx","generation",
                    "max_displays","max_resolution","hdmi_version","dp_version","enc_engine",
                    "enc_h264","enc_hevc","enc_av1","dec_av1","encoder_source","source"):
            vals={r.get(key) for r in matches}
            if len(vals)==1 and (value:=vals.pop()):
                row.setdefault("chip_source" if key=="source" else key,value)

    def _ram(self,row,aliases):
        _copy(row,{"manufacturer":"brand","total_gb":"kit_gb","per_module":"module_gb",
                   "memory_speed":"speed_mts","cl":"cas_latency"})
        brand,series=row.get("brand",""),row.get("series","")
        pn=row.get("part_number","")
        typ=row.get("type","")
        speed=row.get("memory_speed","")
        rating="-".join(v for v in (typ,speed) if v)
        size=row.get("total_gb","")
        cap=size+"GB" if size else ""
        if pn:
            aliases.extend((pn,join(series,pn),join(brand,series,pn)))
        if series:
            aliases.extend((series,join(brand,series)))
        if rating and cap:
            for prefix in ("",brand,series,join(brand,series)):
                aliases.extend([join(prefix,rating,cap),join(prefix,cap,rating)])
        # XMP/EXPO speed is not evidence of a JEDEC default or a particular timing.
        refs=self.jedec.get((typ,row.get("jedec_speed_mts")),[])
        if refs:
            names=list(dict.fromkeys(r["module_name"] for r in refs if r.get("module_name")))
            if names:
                row["jedec_standard"]=" / ".join(names)
            row["jedec_source"]=refs[0].get("source","")

    def _ssd(self,row,aliases,model,variant):
        brand=row.get("brand","")
        pn=row.get("part_number")
        aliases.extend([model,join(brand,model)])
        if pn:
            aliases.extend([pn,join(brand,pn),join(model,pn)])
        size=row.get("capacity_gb")
        if size:
            capacity=storage_text(size,compact=True)
            for unit in (size+"GB",capacity):
                aliases.extend([join(model,unit),join(brand,model,unit)])
            model=join(model,capacity)
            if variant:
                model=join(model,pn or "품번 미기재")
        _copy(row,{"size":"form_factor"})
        bus=row.get("interface","")
        m2=row.get("form_factor","").startswith("M.2")
        if m2 or row.get("form_factor") in ("2.5in","PCIe AIC (HHHL)"):
            row.setdefault("m2_count","1" if m2 else "0")
        if bus=="PCIe" and row.get("pcie_gen"):
            row["interface"]=join("PCIe",row["pcie_gen"],"x"+row["pcie_lanes"] if row.get("pcie_lanes") else "")
        if m2 or bus=="SATA" or row.get("protocol")=="NVMe":
            row.setdefault("type",join("M.2" if m2 else "","NVMe" if row.get("protocol")=="NVMe" else "SATA" if bus=="SATA" else "","SSD"))
        return model

    def models(self,kind,filename,rows):
        def identity(r):
            return (r.get("brand"),r.get("model"),r.get("capacity_gb"))
        counts=Counter(map(identity,rows))
        cooler_models={self.norm(r.get("model","")) for r in rows} if kind=="cooler" else set()
        families=Counter(_chip_base(r.get("model","")) for r in rows) if filename=="gpu_chip_spec" else {}
        for row in rows:
            brand=row.get("brand") or row.get("vendor","")
            model=row.get("model") or row.get("name") or row.get("part_number","")
            if not model:
                continue
            aliases=[x.strip() for x in row.get("aliases","").split(";") if x.strip()]
            variant=counts[identity(row)]>1
            if m:=re.match(r"^(\d{4})\b",row.get("release","")):
                if 2010<=int(m[1])<=YEAR:
                    row.setdefault("year",m[1])
            if kind=="cpu":
                ref=self.igpu.get(row.get("igpu_ref"))
                if ref and ref.get("brand")==brand:
                    row["igpu_group"]=ref.get("igpu","")
                    _encoder(row,ref)
                if speed:=re.fullmatch(r"(?:DDR\dL?-)?(\d+)",row.get("memory_speed","")):
                    row.setdefault("memory_speed_max",speed[1])
            elif kind=="board":
                _copy(row,{"pcie":"pcie_gen_cpu"})
                ref=self.chipsets.get((self.norm(row.get("chipset","")),self.norm(row.get("socket",""))))
                if ref and ref.get("cpu_families"):
                    row["chipset_families"]=ref["cpu_families"]
                    row["chipset_source"]=ref.get("source","")
            elif kind=="gpu":
                if filename=="gpu_chip_spec":
                    row["model_kind"]="GPU 기준 모델"
                    _encoder(row,_generation(row,self.tables["gpu_gen_display_encoder"]))
                    base=_chip_base(model)
                    self.chips[self.norm(base)].append(row)
                    for value in (model,base):
                        short=re.sub(r"^(?:GeForce|Radeon)\s+","",value,flags=re.I)
                        aliases.extend((join(brand,value),value,short))
                        if row.get("vram_gb"):
                            for prefix in (join(brand,base),base,short):
                                aliases.append(join(prefix,row["vram_gb"]+"GB"))
                    if families.get(base,0)>1:
                        model=join(base,row.get("vram_gb","")+"GB" if row.get("vram_gb") else "",row.get("vram_type"))
                        if variant:
                            model=join(model,row.get("gpu_die"),row.get("release"))
                elif filename=="gpu_card_spec":
                    row["model_kind"]="판매 카드"
                    self._gpu_reference(row)
                _copy(row,{"pcie":"pcie_gen","lanes":"pcie_lanes","bus":"bus_bits","slots":"slot_width",
                           "ports":"outputs","power":"board_power_w"})
                if row.get("power_connectors"):
                    row.setdefault("power_pin",_pin(row["power_connectors"]))
                if row.get("model_kind"):
                    row.setdefault("type","외장")
            elif kind=="ram":
                self._ram(row,aliases)
            elif kind=="cooler":
                _copy(row,{"socket":"sockets","radiator":"radiator_mm","fans":"fan_count","fan_mm":"fan_size_mm"})
                types={"air":"공랭","aio":"일체형 수랭","stock":"번들(박스)"}
                if row.get("type") in types:
                    row["type"]=types[row["type"]]
                legacy=[u.strip() for u in row.get("source","").split(";") if u.strip().startswith("http://")]
                if legacy:
                    row["source_http"]=" · ".join(legacy)
                if " (" in model:
                    short=model.split(" (",1)[0]
                    # An annotated variant must not shadow an existing model of the same name.
                    if self.norm(short) not in cooler_models:
                        aliases.extend([short,join(brand,short)])
            elif kind=="ssd":
                model=self._ssd(row,aliases,model,variant)
            name=model if not brand or self.norm(model).startswith(self.norm(brand)) else join(brand,model)
            if brand:
                aliases.append(model)
            yield name,row,list(dict.fromkeys(a for a in aliases if a and a!=name))


def summary(kind,row):
    def units(key,suffix):
        return row[key]+suffix if row.get(key) else ""
    if kind=="gpu":
        items=[row.get("model_kind"),row.get("chip") or row.get("architecture"),
               units("vram_gb","GB"),row.get("vram_type"),units("length_mm","mm"),units("power","W")]
    elif kind=="ram":
        typ="-".join(x for x in (row.get("type"),row.get("memory_speed")) if x)
        items=[row.get("series"),typ,units("total_gb","GB"),units("modules","개"),row.get("profile")]
    elif kind=="cooler":
        items=[row.get("type"),"높이 "+units("height_mm","mm") if row.get("height_mm") else "",
               "라디에이터 "+units("radiator","mm") if row.get("radiator") else "",
               join(units("fan_mm","mm"),"팬" if row.get("fan_mm") or row.get("fans") else "",units("fans","개")),
               units("rated_tdp_w","W")]
    elif kind=="ssd":
        items=[row.get("type"),row.get("interface"),row.get("form_factor"),row.get("part_number")]
    else:
        items=[row.get(k) for k in ("socket","chipset","form_factor","memory_types","family","release")]
        if kind=="cpu":
            items.extend([units("cores","코어"),units("threads","스레드")])
    return " · ".join(str(v) for v in (*items,row.get("summary")) if v)[:110]
