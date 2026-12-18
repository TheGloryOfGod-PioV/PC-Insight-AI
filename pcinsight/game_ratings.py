"""Coarse game tiers, independent of catalogue metadata verification.

These are local estimates, not benchmark scores or FPS. See docs/game-sources.md
for the comparison sources behind each group. Never fuzzy-match a performance tier.
"""
import re

from .catalog import norm
from .compat import get,num

CPU=(
    # Desktop anchors and related models. A CPU suffix remains part of its identity.
    (1,"i3530 i3540 i3550 i3560 i5650 i5660 i5670 i5680 athlon2x4620 athloniix4620"),
    (2,"i32100 i32120 i33220 i33210 i33225 i33240 i33245 i33250 i5750 i5760 i7860 i7870 i7875k i7880 i7930 fx4100 fx4350 athlon200ge"),
    (3,"i34130 i34150 i34160 i34170 i34330 i34340 i34350 i34360 i34370 i52300 i52310 i52320 i52400 i52500 i52500k i52550k fx6300 fx6350 fx8120"),
    (4,"i53330 i53450 i53470 i53550 i53570 i53570k i54430 i54440 i54460 i54570 i54590 i54670 i54670k i54690 i54690k i72600 i72600k i72700k fx8300 fx8350 1200 1300x"),
    (5,"i36100 i36300 i37100 i56300 i56400 i56500 i56600 i57400 i57500 i73770 i73770k i37300 i37320 i36320 i55675c 1400 2200g 3200g"),
    (6,"i38100 i38300 i56600k i57600 i57600k i74770 i74771 i75775c i74770k i74790 i74790k 1500x 1600 1600x 1700 1700x 1800x 2400g 3400g"),
    (7,"i39100 i39300 i58400 i58500 i58600 i59400 i76700 i76700k i77700 i77700k 2300x 2500x 2600 2600x 2700 2700x 3100"),
    (8,"i310100 i310300 i58600k i59500 i59600 i59600k i310105 i510400 i510500 i78700 3300x 3500 3500x 4100 4500 4600g"),
    (9,"i510600 i511400 i511500 i78086k i78700k i79700 3600 3600x 3600xt 3700x 3800x 3800xt 3900x 3900xt 3950x 5300g 5500"),
    (10,"i312100 i313100 i314100 i510600k i511600 i79700k i710700 i711700 i99900 i99900ks i910900 5500gt 5600g 5600gt 5700 5700g"),
    (11,"i511600k i512400 i512500 i512600 i710700k i711700k i99900k i910850k i910900k i911900 i911900k 5600 5600x 5700x 5800x 5900x 5950x 8400f 8500g 8600g 8700g 8700f"),
    (12,"i512600k i513400 i513500 i514400 i514500 i712700 5600xt 5800xt 5900xt 7500f"),
    (13,"i712700k i912900 i912900k 7600 7600x 7700 7700x 7900 7900x 7950x 9600 ultra5225 ultra5235"),
    (14,"i513600 i513600k i514600 i514600k i713700 i714700 5600x3d 5700x3d 5800x3d 9600x 9700x 9900x 9950x ultra5245k ultra7265 ultra7265k ultra9285 ultra9285k"),
    (15,"i713700k i714700k i913900 i914900 7600x3d 7900x3d"),
    (16,"i913900k i913900ks i914900k i914900ks 7950x3d"),
    (17,"7800x3d 9900x3d"),
    (18,"9800x3d 9950x3d"),
)
MOBILE=(
    (3,"i76500u"),
    (4,"i58250 i58250u i58350u i78550u 2500u 3500u"),
    (6,"i58300h i59300h i78750h i79750h 3550h 3750h 4500u"),
    (7,"i510300h i710750h i51135g7 i71165g7 4600h 4700u 4800h 5500u"),
    (8,"i511400h i711800h 5600u 5600h 5700u 5800u 5800h 6600h"),
    (9,"i512450h i512500h i71260p 6800u 6800h 6800hs 7735hs 7535hs 7530u"),
    (10,"i712700h i912900h i513420h i513500h 7640hs 7840u 8840u 8645hs ultra5125h ultra7155h"),
    (11,"i713620h i713700h i913900h i714650hx 7840hs 7940hs 8840hs 8845hs 8845h 8945hs"),
    (12,"i713700hx i913900hx i714700hx i914900hx"),
)
GPU=(
    (1,"gt430 hd5670 7600gt 8600gt 8800gt 9600gt 6600gt 940m hd8570d uhd610 hd2600xt hd3000 hd5450 hd5550 hd5570 hd6350 hd6450 hd6670 hd6570 hd7570 hd4000 r5220 gt610 gt710 gt720"),
    (2,"gtx260 gtx650 gts250 hd5770 hd4870 vega3 hd4600 hd530 hd630 uhd620 uhd630 uhd730 uhd750 uhd770 r7240 r7250 gt730 gt740 gts450"),
    (3,"gtx560ti hd7750 gtx460 gtx550ti gtx560 gt1030 hd6850 hd6870 hd6950 hd6970 hd7770 rx550 vega7 vega8 vega11 irisxe irisxeg7"),
    (4,"gtx570 gtx580 gtx650ti gtx660 gtx660ti gtx750 gtx750ti gtx1630 hd7790 hd7850 hd7870 rx460 rx560 r7260x arca310 660m 760m"),
    (5,"gtx670 gtx680 gtx760 gtx770 gtx950 gtx960 gtx1050 gtx1050ti hd7950 hd7970 r7370 r9270 r9270x r9380 r9380x r9280 r9280x r9285 arca380 680m 780m"),
    (6,"gtx780 gtx780ti gtx970 gtx1650 r9290 r9290x r9390 r9390x rx470 rx570 rx6400 rx6500xt 880m 890m"),
    (7,"gtx980 gtx1060 gtx1650super rx5500 rx480 rx580 rx590 rx5500xt"),
    (8,"gtx980ti gtx1660 gtx1660super gtx1660ti gtx1070 rtx3050 rxvega56 rx5600xt"),
    (9,"gtx1070ti gtx1080 rtx2060 rxvega64 rx5700 rx6600 arca580"),
    (10,"gtx1080ti rtx2060super rtx2070 rtx3060 rx5700xt rx6600xt rx6650xt arca750 arca770"),
    (11,"rtx2070super rtx2080 rtx2080super rtx3060ti rtx4060 rx6700 rx7600 rx7600xt arcb570 arcb580"),
    (12,"rtx2080ti rtx3070 rtx3070ti rtx4060ti rtx5060 rx6700xt rx6750xt"),
    (13,"rtx3080 rtx4070 rtx5060ti rx6800 rx7700xt rx9060xt"),
    (14,"rtx3080ti rtx3090 rtx4070super rtx5070 rx6800xt rx6900xt rx7800xt rx7900gre"),
    (15,"rtx3090ti rtx4070ti rtx4070tisuper rx6950xt rx7900xt rx9070"),
    (16,"rtx4080 rtx4080super rtx5070ti rx7900xtx rx9070xt"),
    (17,"rtx5080"),
    (18,"rtx4090"),
    (20,"rtx5090"),
)
LAPTOP_GPU=(
    (5,"gtx1050 gtx1050ti"),(6,"gtx1650 gtx1060"),(7,"rtx3050 rtx3050ti"),
    (8,"gtx1660ti rtx2060"),(9,"rtx3060 rtx4050"),(10,"rtx3070 rtx3070ti rtx4060"),
    (11,"rtx3080 rtx3080ti rtx4070"),(13,"rtx4080"),(14,"rtx4090"),
)


def _index(groups):
    return {key:tier for tier,keys in groups for key in keys.split()}


_CPUS=_index(CPU+MOBILE)
_MOBILE=_index(MOBILE)
_GPUS=_index(GPU)
_LAPTOPS=_index(LAPTOP_GPU)
# Broad designations in publisher requirements are thresholds, never a user model.
_GENERIC={"corei3":1,"corei7":6,"ryzen5":6,"phenomx38650":1,
          "corei5":2,"i3":1,"i5":2,"i7":6,"ryzen3":4,"ryzen7":6,"ryzen5cpu":6,
          "phenom7950quadcore":1,"fx6350sixcore":3,"pentiumdualcore급":1,"pentiumgold":1,
          "corei31세대":1,"i34세대":3,"i58세대":7,"6thgenerationcorei5":5,"7thgenerationcorei7":7,
          "core7thgeni5":5,"core10thgeni7":10,"corecoffeelake":6,"ryzenzen2":8,"ryzenzen5":13,
          "ryzen55600시리즈":10,"ryzen52000시리즈":7,
          "gtx10시리즈":5,"rtx40시리즈":11,"gtx9xx":5,"gtx9xx시리즈":5,"rdna1시리즈":7,"rdna3":11,
          "geforce9시리즈":1,"geforce6800":1,"geforce7600급":1,"geforce8800급":1,
          "intel펜티엄4급":1,"intelpentiumd":1,"코어2듀오6300":1,"core2duo":1,"core2duoe6300":1,"core2duoe6600":1,"core2duoe8400":1,"pentium4":1,
          "corei3dualcore":1,"corei5hexacore":6,"i7quadcore":2,
          "gtx600series":4,"hd7000series":4,"geforce400series":1,
          "gtx600시리즈":4,"hd7000시리즈":4,"geforce400시리즈":1,"hd8800":5}


def canonical(kind,label):
    if kind=="cpu":
        label=re.split(r"\s+(?:\d+-Core|@|(?:with|w/)\s+Radeon|Processor)",label,flags=re.I)[0]
        label=re.sub(r"\s+CPU\s*$","",label,flags=re.I)
        key=re.sub(r"^(?:\d+(?:st|nd|rd|th)gen)?(?:intel|amd)?(?:core|ryzen[3579](?:pro)?)?","",norm(label))
        if re.fullmatch(r"i[3579]\d{4,5}k?f",key):
            key=key[:-1]
        return key
    key=re.sub(r"^(?:nvidia|amd|intel)?(?:geforce|radeon)?","",norm(label))
    key=re.sub(r"(?:laptopgpu|notebook|mobile|maxq(?:design)?|series|graphics|gpu)$","",key)
    # Match the chip before stripping a capacity, including strings like RTX40608GB.
    if "gb" in key or "gddr" in key:
        for base in _GPUS:
            if key.startswith(base) and re.fullmatch(r"(?:\d{1,2}gb)?(?:g?ddr\d\w*)?",key[len(base):]):
                return base
    key=re.sub(r"^(hd|uhd|irisxe)graphics",r"\1",key)
    return {"560":"gtx560","760":"gtx760","1080ti":"gtx1080ti","a310":"arca310"}.get(key,key)


def memory_gb(value):
    """Binary units for RAM and VRAM. Disk quantities use the separate storage formatter."""
    match=re.fullmatch(r"([\d.]+)\s*(mib|mb|gib)",str(value).strip(),re.I)
    if match:
        size=num(match[1])
        return size if not size or match[2].lower()=="gib" else size/1024
    return num(value,"GB")


def gpu_specs(catalog,part):
    """When a chip has variants, use only properties shared by all matched variants."""
    label=get(part,"label")
    memory=memory_gb(part.get("vram_gb"))
    found=exact(catalog,"gpu",label,memory)
    if found:
        return [found["specs"]]
    matches=catalog.exact["gpu"].get(norm(label),[])
    return [p["specs"] for p in matches if memory is None or memory_gb(p["specs"].get("vram_gb"))==memory]


def compare_directx(catalog,part,required=11):
    """Prefer a declared hardware feature level over the installed runtime."""
    versions=[get(part,"directx")] if part.get("directx") else [get(p,"directx") for p in gpu_specs(catalog,part)]
    def feature(s):
        m=re.search(r"(\d{2})_[0-9]",s) or re.match(r"(?:DirectX\s*)?(\d{1,2})\b",s,re.I)
        return int(m[1]) if m else None
    levels=[feature(s) for s in versions]
    if levels and all(levels):
        if min(levels)>=required:
            return "최소 충족","그래픽카드 사양의 DirectX "+versions[levels.index(min(levels))]+" 기준입니다."
        if max(levels)<required:
            return "최소 미달",f"DirectX {required} 기능 수준이 필요합니다."
    return "DirectX 확인",f"dxdiag의 디스플레이 탭에서 기능 수준 {required}_0 이상인지 확인하세요."


def exact(catalog,kind,label,memory=None):
    """Use actual capacity to disambiguate chips such as RTX 5060 Ti 8/16GB."""
    if not label:
        return {}
    hits=catalog.exact[kind].get(norm(label),[])
    if kind=="gpu" and memory is not None:
        variants=[p for p in hits if memory_gb(p["specs"].get("vram_gb"))==memory]
        if len(variants)==1:
            return variants[0]
        if not hits:
            hits=catalog.exact[kind].get(norm(f"{label} {memory:g}GB"),[])
        if any((size:=memory_gb(p["specs"].get("vram_gb"))) and size!=memory for p in hits):
            return {}
    return hits[0] if len(hits)==1 else {}


def band(catalog,kind,part,reference=False):
    label=get(part,"label")
    memory=memory_gb(part.get("vram_gb"))
    model=exact(catalog,kind,label,memory) if catalog is not None else {}
    spec=model.get("specs",{})
    for data in (part,spec):
        grade=get(data,"_grade","verify_level","grade","data_grade")
        score=num(data.get("perf_band"))
        if grade in ("A","B") and score and 1<=score<=20:
            return int(score),"등록 등급"
    if reference and norm(label) in _GENERIC:
        return _GENERIC[norm(label)],"요구 범주"
    name=get(spec,"chip","model") or get(part,"chip") or label
    key=canonical(kind,name)
    if kind=="cpu":
        if key not in _CPUS and re.fullmatch(r"i[3579]\d{4,5}[st]|\d{4}ge",key) and key[:-1] in _CPUS:
            return max(1,_CPUS[key[:-1]]-1),"저전력 CPU"
        return _CPUS.get(key),"모바일 CPU" if key in _MOBILE else "CPU"
    if re.search("laptop|notebook|mobile|max.?q|노트북",label,re.I):
        return _LAPTOPS.get(key),"노트북 GPU"
    return _GPUS.get(key),"GPU"


def reference_model(text):
    """Strip only descriptive suffixes on published examples, never on user input."""
    label=re.sub(r"\s*(?:이상 권장|내장 그래픽)$","",text,flags=re.I)
    label=re.sub(r"\s*(?:\([^)]*(?:GHz|[0-9]C/|Gen|MB|GB)[^)]*\)|동급|또는 동등품|equivalent|권장)\s*$","",label,flags=re.I)
    label=re.sub(r"\s+\d{1,2}G(?:B)?$","",label,flags=re.I)
    return re.sub(r"\s+(?:Six-Core|CPU)$","",label,flags=re.I)


def compare_model(catalog,kind,part,thresholds):
    """Compare the lowest rated alternative at each tier. No inference from a fuzzy hit."""
    current=get(part,"label")
    score,source=band(catalog,kind,part)
    limits=[]
    matches=[]
    for text in thresholds:
        options=[reference_model(m.strip().split(" · ")[0]) for m in text.split(" / ")]
        levels=[band(catalog,kind,{"label":m},True)[0] for m in options if m!="—"]
        limits.append(min(filter(None,levels),default=None))
        matches.append(bool(canonical(kind,current)) and any(canonical(kind,current)==canonical(kind,m) for m in options if m!="—"))
    low,high=limits
    if tuple(thresholds)==("—","—"):
        return "별도 기준 없음","공개된 모델 기준이 없습니다."
    if not current and not score:
        return "모델명 필요",kind.upper()+" 모델명을 입력하세요."
    if matches[1] and norm(current) not in _GENERIC and not re.search("laptop|mobile|notebook|max.?q",current,re.I):
        return "권장 충족","권장 모델과 일치합니다."
    if score and high and not low:
        if score>=high:
            return "권장 충족",f"{source} {score}/20 · 권장 {high} (등급 기반 추정)"
        if thresholds[0]=="—":
            return "권장 미달",f"{source} {score}/20 · 권장 {high} (등급 기반 추정)"
    if score and low:
        if score>=low and not high and thresholds[1]!="—":
            return "권장 확인",f"{source} {score}/20 · 최소 {low} 충족 예상 · 권장 모델 등급 미확인"
        if high and score>=high and score>=low:
            status="권장 충족"
        elif score>=low:
            status="최소 충족"
        elif score==low-1:
            status="최소 근접"
        else:
            status="최소 미달"
        why=f"{source} {score}/20 · 최소 {low}"+(f" · 권장 {high}" if high else "")+" (등급 기반 추정)"
        if high and score==high-1 and score>=low:
            why+=" · 권장에 근접"
        return status,why
    if matches[0] and norm(current) not in _GENERIC and not re.search("laptop|mobile|notebook|max.?q",current,re.I):
        return "최소 충족","최소 모델과 일치합니다."
    if score:
        return "모델 비교 보류","공개 사양에 성능을 대조할 구체적인 모델이 없습니다."
    return "모델 비교 보류","비교할 성능 등급이 없는 모델입니다. 세부 모델명을 확인하세요."
