"""Resolve product names in a comparison without turning real machines into examples."""
import re

from . import commands as cmd, desktop_example as sample
from .catalog import KINDS
from .conversation import CATEGORY
from .game_ratings import exact
from .money import Clarify

# Board-partner variants of the two reference GPUs used in commands.example.
CARDS={
    "NVIDIA GeForce RTX 4060":"MSI GeForce RTX 4060 VENTUS 2X BLACK 8G OC",
    "NVIDIA GeForce RTX 4070 SUPER":"MSI GeForce RTX 4070 SUPER 12G VENTUS 2X OC",
}
# Only for explicit requests to name the example PSU/case when absent from the catalog.
# https://prod.danawa.com/info/?pcode=14677028
# https://prod.danawa.com/info/?pcode=21206882
# https://prod.danawa.com/info/?pcode=12454490
EXTRAS={
    "psu":(
        dict(label="마이크로닉스 Classic II 풀체인지 600W 80PLUS브론즈 230V EU",wattage_w="600",
             form_factor="ATX",efficiency="80 PLUS Bronze",length="140",power_pin="6+2핀 × 2"),
        dict(label="MSI MAG A750GL 80PLUS골드 풀모듈러 ATX3.1",wattage_w="750",form_factor="ATX",
             efficiency="80 PLUS Gold",length="140",atx="3.1",power_pin="12V-2x6 × 1, 6+2핀 × 3"),
    ),
    "case":(dict(label="DAVEN FT305 강화유리 (블랙)",type="미들타워",board="ATX / M-ATX / M-ITX",
                 max_gpu_length_mm="360",max_cooler_mm="160",psu="ATX",fans="3"),),
}
BOTH=re.compile(r"양쪽|양편|둘다|두(?:구성|쪽|대)(?:다|모두)?|왼쪽.*오른쪽|오른쪽.*왼쪽|기본형.*게임용|게임용.*기본형")
OTHER=re.compile(r"(?:왼쪽|오른쪽|기본형|게임용|첫번째|두번째)(?:도|도똑같이|도그렇게)(?:해줘|요)?$")
ALL=re.compile(r"(?:아니|응|네)?(?:둘다|양쪽(?:다|모두)?|두대다|전부다?|전체|모두|다)(?:요|해줘|넣어줘|채워줘)?$")


def product_request(q):
    return bool(sample.PRODUCT.search(q) or re.search(r"(?:모델|제품|부품)(?:의)?이름",q))


def context(thread):
    """An old two-PC comparison recorded only 'b' as focus. Use the last relevant turn."""
    previous=""
    history=thread.get("messages",[])[-16:]
    for i in reversed(range(len(history))):
        m=history[i]
        if not m["me"]:
            if m.get("view"):
                if m["view"]!="compare":
                    break
                prev=sample.compact(history[i-1]["body"]) if i and history[i-1]["me"] else ""
                return True,previous or (prev if product_request(prev) or ALL.fullmatch(prev) or OTHER.fullmatch(prev) else "")
            if m.get("reportId"):
                break
            continue
        line=sample.compact(m["body"])
        if ALL.fullmatch(line) or line in ("적용","응","네","확인"):
            continue
        if not product_request(line) or re.search("가격|추천|검색|지마|지말|[?？]",line):
            break
        previous=previous or line
    return False,previous


def followup(text,thread,pending=False):
    q=sample.compact(text)
    continuation=ALL.fullmatch(q) or OTHER.fullmatch(q)
    if not (product_request(q) or continuation):
        return
    if sample.DESKTOP.search(q) or cmd.PART_NAMES.search(text) or re.search(
            r"견적|예산|가격|원짜리|저장해|삭제|지워|비워|초기화|검색|추천|제외|빼고|수집|인식|분석|취소|"
            r"지않|지는마|지는말|하지|절대|말아|[?？]|\d+(?:만|원|기가|gb|tb|w|와트)",q):
        return
    # "사양 말고 실제 부품명으로" is a correction. "실제 부품명으로 바꾸지 말고" is not.
    intent=re.sub(r"(?:사양|스펙|규격|칩셋|수치|이름)(?:만|으로|으로만)?말고","",q)
    if cmd.QUESTION.search(intent.replace("알려줘","")):
        return
    if sample.EXAMPLE.search(q) and "비교" in q:
        return  # A fresh comparison belongs to the normal command planner.
    compared,previous=context(thread)
    if not (pending or compared or "비교표" in q):
        return
    if continuation and not previous:
        return
    if not (continuation or sample.FILL.search(q) or re.search(
            r"보여|알려|적어|표시|비교해|(?:명|이름|모델|부품|제품|상품)들?(?:까지|도|만|으로|로)?"
            r"(?:다시)?(?:요|해|해줘|해봐|하라고|해달라고|부탁)?$",q)):
        return
    side=cmd.side(q)
    if "기본형" in q:side="a"
    if "게임용" in q:side="b"
    if BOTH.search(q):
        side=""
    scope=previous if OTHER.fullmatch(q) else q
    kinds=[k for k,pattern in CATEGORY.items() if re.search(pattern,scope,re.I)]
    action=previous if continuation else q
    return dict(op="comparisonModels",target=side or "both",kinds=kinds or list(KINDS),
                readOnly=bool(re.search("보여|알려",action) and not (sample.FILL.search(action) or "로보여" in action)))


def is_example(profile,ref):
    return not ref and bool(re.fullmatch(r"(?:기본형|게임용|목표 [\d,]+원) 예시",profile["title"]))


def complete(catalog,profile,kinds):
    """Enrich existing example slots only. Keep edited values and already chosen products."""
    values=profile["values"]
    for kind in kinds:
        existing=values.get(kind)
        if not existing:
            continue
        name=existing.get("label")
        if kind=="gpu" and name in CARDS:
            reference=exact(catalog,kind,name)
            card=exact(catalog,kind,CARDS[name])
            if card and reference and existing==cmd.fields(kind,reference):
                values[kind]=cmd.fields(kind,card)
            continue
        if name or kind not in ("ram","ssd","psu","case"):
            continue
        part=sample.pick(catalog,kind,existing)
        if not part:
            part=next((x for x in EXTRAS.get(kind,()) if sample.matches(kind,existing,x)),None)
        if not part:
            continue
        # The catalogue may know a more specific type or additional compatible board sizes.
        if any(k not in sample.MATCH[kind] and k in part and part[k]!=v for k,v in existing.items()):
            continue
        values[kind]={**existing,**part}


def describe(book,step):
    indices=[i for i,target in enumerate(cmd.SIDES) if step["target"] in ("both",target)]
    profiles=[book["profiles"][i] for i in indices]
    if not any(p["values"] for p in profiles):
        raise Clarify("비교표가 비어 있어요. ‘실제 부품명으로 예시 두 대를 비교해 줘’라고 해 보세요.")
    lines=[" ↔ ".join(p["title"] for p in profiles)]
    for k in step["kinds"]:
        values=[p["values"].get(k,{}) for p in profiles]
        if not any(values):
            continue
        names=[]
        for v in values:
            label=v.get("label")
            if not label or label==KINDS[k]:
                label="모델 미지정" if v else "—"
            if k=="ram" and v.get("total_gb"):
                label+=f' ({v["total_gb"]} GB)' if v["total_gb"].isdigit() else f' ({v["total_gb"]})'
            names.append(label)
        pair=names[0]+" (공통)" if len(names)==2 and names[0]==names[1] else " → ".join(names)
        lines.append(KINDS[k]+" · "+pair)
    if len(lines)==1:
        lines.append("해당 부품은 아직 비교표에 없어요.")
    return "\n".join(lines)
