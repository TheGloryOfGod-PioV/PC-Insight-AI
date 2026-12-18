"""Resolve an illustrative desktop and its follow-ups without inventing hardware or prices."""
import re

from . import specs
from .catalog import KINDS, norm
from .commands import fields, side, PART_NAMES
from .conversation import CATEGORY
from .game_ratings import exact
from .money import Clarify

DESKTOP=re.compile(r"내pc|내컴(?:퓨터)?|현재pc|데스크[탑톱]|내사양|본체사양")
EXAMPLE=re.compile(r"아무거나|임의|예시|예제|샘플|알아서|적당히|적절히|가상|랜덤")
PRODUCT=re.compile(r"(?:실제|실존|시판|구체적(?:인)?|진짜)(?:로)?(?:있는|판매(?:하는|중인))?(?:제품|부품|모델|상품)|제품명|모델명|부품명|실제품")
FILL=re.compile(r"넣|채워|채우|입력|바꿔|바꾸|교체|적용|반영|등록|구성해|만들어|맞춰|짜줘|작성해|세팅")
ALL=re.compile(r"(?:그냥|아니|응|네)?(?:전부|모두|전체|다)(?:다|요|해줘|넣어|넣어줘|채워줘|적용해줘)?$")
# One sample configuration. Listed parts are resolved against this workspace's catalog at use time.
PREFERRED={
    "cpu":"AMD Ryzen 5 5600", "board":"ASUS PRIME B550-PLUS",
    "gpu":"NVIDIA GeForce RTX 4060 Ti 8GB GDDR6", "ram":"Corsair CMK32GX4M2E3200C16",
    "ssd":"Samsung 970 EVO Plus 1TB", "cooler":"DeepCool AG400",
}
# Only used for an explicit request for actual products in the example, never as a catalog or a price feed.
# https://prod.danawa.com/info/?pcode=15283025  https://www.msi.com/Power-Supply/MAG-A650BN/Specification
# https://prod.danawa.com/info/?pcode=6683047   https://www.zalman.com/EN/Product/ProductDetail.do?productSeq=937
ENCLOSURE={
    "psu":dict(label="MSI MAG A650BN",wattage_w="650",form_factor="ATX",efficiency="80 PLUS Bronze",
               power_pin="6+2핀 × 2",eps="1",length="140"),
    "case":dict(label="잘만 S2 풀 아크릴",type="미들타워",board="ATX / M-ATX / Mini-ITX",
                max_gpu_length_mm="330",max_cooler_mm="156",psu="ATX",expansion_slots="7"),
}
REQUIREMENTS={
    "psu":dict(wattage_w="650",form_factor="ATX"),
    "case":dict(type="미들타워",board="ATX",max_gpu_length_mm="330"),
}


def compact(text):
    return re.sub(r"\s+","",text).casefold().strip(".!~…")


def request(text,thread):
    q=compact(text)
    all_parts=ALL.fullmatch(q)
    products=bool(PRODUCT.search(q))
    example=bool(EXAMPLE.search(q) and DESKTOP.search(q))
    if not (example or products or all_parts):
        return
    if (side(q) or PART_NAMES.search(text) or re.search(
            r"견적|비교|삭제|지워|초기화|저장해|방법|가정|지마|지말|하지않|넣으면|바꾸면|예를들어|추천|검색|가격|예산|"
            r"하지는마|지않|제외|빼고|실제사양|자동수집|실제장착|인식해|수집해|[?？]",q)
            or re.search(r"\d+(?:만원|기가|gb|tb|와트|w)|rtx\d|라이젠\d|ryzen\d",q)):
        return
    if "사양만" in q and not products:
        return
    if not all_parts and not FILL.search(q) and not (products and q.endswith(("으로","로","로해줘","로하라고"))):
        return
    focus=thread.get("focus",{})
    prior=[compact(m["body"]) for m in thread.get("messages",[])[-16:] if m.get("me")]
    prior=[line for line in prior if not ALL.fullmatch(line) and line not in ("적용","네","응","확인","진행해","좋아")]
    last=prior[-1] if prior else ""
    # Old chats kept only the last component as focus. Recover scope from the preceding user requests.
    earlier_example=next((x for x in reversed(prior) if DESKTOP.search(x) and EXAMPLE.search(x) and FILL.search(x)),None)
    if all_parts:
        if re.search("지마|지말|하지않|넣으면|바꾸면|추천|견적|비교|가격|[?？]",last):
            return
        if not PRODUCT.search(last) or not (FILL.search(last) or last.endswith(("으로","로","로해줘","로하라고"))):
            return
        products=True
    if not example and not DESKTOP.search(q):
        if focus.get("target") not in ("pc",None) or not (earlier_example or focus.get("target")=="pc" or DESKTOP.search(last)):
            return
        if not (EXAMPLE.search(last) or PRODUCT.search(last) or (DESKTOP.search(last) and FILL.search(last))):
            return
    kinds=[k for k,pattern in CATEGORY.items() if re.search(pattern,q,re.I)]
    if not kinds:
        kinds=list(KINDS)
        if not (example or all_parts or re.search("전부|모두|전체",q)):
            if focus.get("desktop"):
                kinds=focus["desktop"]
            elif not earlier_example and focus.get("target")=="pc" and focus.get("kind") in KINDS:
                kinds=[focus["kind"]]
    return dict(op="desktopExample",kinds=kinds,products=products,fresh=example,
                example=bool(example or earlier_example or focus.get("desktop")))


# Use supplied dimensions to select the variant. Rating, memory size and socket are not interchangeable.
MATCH={
    "cpu":("socket","cores","threads","base_ghz","boost_ghz"),
    "board":("socket","chipset","form_factor","memory_types","dimm_slots"),
    "gpu":("vram_gb","vram_type","bus","power"),
    "ram":("type","total_gb","modules","memory_speed","per_module"),
    "ssd":("capacity_gb","interface","size","type"),
    "cooler":("type","socket","height_mm"),
    "case":("type","board","max_gpu_length_mm","max_cooler_mm"),
    "psu":("wattage_w","form_factor","efficiency"),
}
UNITS={f["key"]:f["unit"] for group in specs.SCHEMA for f in group["fields"] if f["unit"]}


def matches(kind,desired,part):
    for field in MATCH[kind]:
        want=desired.get(field)
        if not want:
            continue
        value=part.get(field) or part.get({"power":"board_power_w","bus":"bus_bits"}.get(field,""))
        if not value:
            return False
        unit=UNITS.get(field,"")
        if field=="bus":
            want=re.sub(r"[- ]*(?:bits?|비트)$","",str(want),flags=re.I)
        if field=="memory_speed":
            want=re.sub(r"mhz$","MT/s",str(want),flags=re.I)
        n=specs.number(str(want),unit)
        if n is not None:
            if specs.number(str(value),unit)!=n:
                return False
        elif field in ("memory_types","board") or (field=="socket" and kind=="cooler"):
            if norm(want) not in {norm(x) for x in re.split(r"[;/,|]",str(value))}:
                return False
        elif field=="type" and kind in ("ssd","cooler"):
            if not (norm(want) in norm(value) or norm(value) in norm(want)):
                return False
        elif norm(want)!=norm(value):
            return False
    return True


def pick(catalog,kind,desired):
    if kind in PREFERRED:
        preferred=exact(catalog,kind,PREFERRED[kind])
        if preferred and matches(kind,desired,preferred["specs"]):
            return fields(kind,preferred)
    for part in catalog.by_kind[kind].values():
        if not part["specs"] or re.search(r"laptop|mobile|노트북",part["name"],re.I):
            continue
        if matches(kind,desired,part["specs"]):
            return fields(kind,part)
    if kind in ENCLOSURE and matches(kind,desired,ENCLOSURE[kind]):
        return dict(ENCLOSURE[kind])


def build(catalog,manual,step):
    chosen={}
    skipped=[]
    for kind in step["kinds"]:
        desired={} if step["fresh"] else manual.get(kind,{})
        if not desired and not step["example"]:
            skipped.append(KINDS[kind])
            continue
        if desired.get("label") and desired["label"] not in (KINDS[kind],desired.get("type")):
            chosen[kind]=dict(desired)
            continue
        if kind in REQUIREMENTS and not step["products"]:
            chosen[kind]=dict(REQUIREMENTS[kind])
            continue
        desired=dict(desired)
        cpu=chosen.get("cpu",manual.get("cpu",{}))
        board=chosen.get("board",manual.get("board",{}))
        if kind in ("board","cooler") and cpu.get("socket"):
            desired.setdefault("socket",cpu["socket"])
        if kind=="ram":
            memory=board.get("memory_types","").split(";")[0]
            if memory:desired.setdefault("type",memory)
        part=pick(catalog,kind,desired)
        if not part:
            skipped.append(KINDS[kind])
            continue
        chosen[kind]=part
    if not chosen and not manual and not step["example"]:
        raise Clarify("입력된 사양이 없어요. 실제 모델로 예시를 만들려면 ‘내 PC를 실제 제품 예시로 채워줘’라고 해 주세요.")
    if not chosen:
        raise Clarify("현재 조건과 맞는 제품을 찾지 못했어요. "+", ".join(skipped)+" 규격을 확인해 주세요.")
    return chosen,skipped
