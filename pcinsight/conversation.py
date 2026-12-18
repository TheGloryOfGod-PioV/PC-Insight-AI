"""Local price intent and model-name extraction for the chat composer."""
import re
from .catalog import KINDS, norm
from .money import clean, parse_money, Clarify, ROUTE

CATEGORY = {
    "cpu":r"(?:cpu|프로세서|씨피유|시피유)(?!\s*(?:쿨러|cooler))",
    "gpu":r"gpu|그래픽\s*카드|그래픽|글카|vga",
    "board":r"메인\s*보드|마더보드|보드|mainboard|motherboard|mobo",
    "ram":r"메모리|램|ram",
    "ssd":r"저장\s*장치|스토리지|ssd|hdd|하드디스크",
    "psu":r"파워(?:서플라이)?|전원공급장치|psu",
    "case":r"케이스|case|섀시",
    "cooler":r"(?:(?:cpu|프로세서|씨피유|시피유)\s*)?(?:쿨러(?!\s*마스터)|cooler(?!\s*master))",
}
CAT_PATTERN = "|".join(f"(?P<{key}>{pat})" for key,pat in CATEGORY.items())
CAT=re.compile(rf"^(?:{CAT_PATTERN})(?=$|[^a-z])",re.I)
# A card name can include a SKU in parentheses, e.g. "(MBA; Sapphire SKU ...)".
SEP = re.compile(r"\n+|;(?![^()\n]*\))|，|,(?![^()\n]*\))(?!(?:\d{3})(?!\d))|(?:이고|하고|그리고|이랑| and )\s*(?="+
                 "|".join(CATEGORY.values())+r")",re.I)
PRICE = re.compile(r"[$₩¥€]|\d\s*(?:원|만|천|위안|달러|엔|불|유로|k\b)|(?:krw|usd|jpy|cny|eur|dollars?|won)\b|[천만백]원|모르|미정|몰라|미입력",re.I)


def infer(s):
    if re.search(r"cooler\s*master|쿨러\s*마스터",s,re.I):
        return "cooler"
    if re.search(r"rtx|gtx|geforce|지포스|radeon|라데온|\brx\s*\d",s,re.I):
        return "gpu"
    if re.search(r"ryzen|라이젠|intel core|인텔 코어|\bi[3579][- ]?\d{4}",s,re.I):
        return "cpu"
    if re.search(r"\b(?:a[356]|b[3456789]|h[4567]|z[46789]|x[356789])\d\d",s,re.I):
        return "board"
    if re.search(r"ddr[345]",s,re.I):
        return "ram"
    return None


def model_text(s):
    s=re.sub(r"^(?:내가 쓰는|내|사용 중인|혹시|이거|가격|부품)\s+","",s.strip())
    s=re.split(r"\s*(?:으로|로)\s*(?:바꾸|교체|업그레이드|설정)|\s*(?:가격|얼마|검색|사양|스펙|찾아|알려|호환|추천|어때|어떨까|견적에|추가해|가격표|구매처|최저가|링크|보고싶)",s)[0]
    s=re.sub(r"(?:[이가은는을를]|인데|이에요|입니다|이야|어때|인가요|있나요|쓸래|넣어줘|로|으로)$","",s.strip(" .?!:"))
    return s.strip(" ,:=")


def catalog_query(text,lookup):
    """A known part number can identify its category even without 'SSD' or 'RAM'."""
    candidate=model_text(text)
    if not lookup or not candidate or len(candidate)>150 or candidate.replace(",","").isdigit():
        return None
    return lookup(candidate)


def priced_part(s,lookup,kind=None):
    """Match the longest known model before an amount, including capacity suffixes."""
    for cut in reversed(list(re.finditer(r"\s+|[:=]",s[:156]))):
        left,right=s[:cut.start()],s[cut.end():].strip()
        if not PRICE.search(right) and not re.fullmatch(r"\d[\d,]{3,}",right):
            continue
        left=re.sub(r"\s*가격[은이]?$","",left)
        if "가격" in left or re.match(r"\d+(?:\.\d+)?\s*[gmt]b\b",right,re.I):
            continue
        found=catalog_query(left,lookup)
        if found and (not kind or kind==found):
            return found,model_text(left),right
    return None


def classify(text, focus, parts,lookup=None):
    """Return editable rows. A new model never borrows the old model's prices."""
    if not text.strip() or len(text)>2500:
        raise Clarify("부품명이나 가격을 2,500자 이내로 입력해 주세요.")
    original=text
    text=clean(text)
    text=re.sub(r"([원엔안])에\s+(?=(?:"+CAT_PATTERN+r")(?=[^a-z]|$))",r"\1, ",text,flags=re.I)
    if re.fullmatch(r"(?:총\s*)?예산.*",text):
        return {"type":"budget","value":re.sub(r"^(?:총\s*)?예산(?:은|이)?\s*[:=]?\s*","",text)}
    text=re.sub(r"(?<=[원만천엔러안])\s+(?=(?:"+CAT_PATTERN+r")(?=[^a-z]|$))",", ",text,flags=re.I)
    clauses=[c.strip() for c in SEP.split(text) if c.strip()]
    if len(clauses)>len(KINDS)*2:
        raise Clarify("한 번에 16개 항목까지 입력해 주세요.")
    rows=[]
    for raw in clauses:
        store=re.search(ROUTE,raw)
        shop="ali" if store and re.match("알리|ali|직구|해외|중국산",store[0]) else ("danawa" if store else "")
        s=re.sub(ROUTE+r"(?:에서|는|은|가|로|에)?"," ",raw).strip()
        s=re.sub(r"\s+"," ",s)
        if re.match(r"^(?:아까|전에)\s*",s):
            s=re.sub(r"^(?:아까|전에)\s*","",s)
        m=CAT.match(s)
        k=m.lastgroup if m else infer(s)
        if m:
            s=re.sub(r"^(?:은|는|가|이(?![영공일이삼사오육칠팔구십백천만억원])|를|을)?\s*[:=]?\s*","",s[m.end():])
        s=re.sub(r"(?:이고|이며|입니다)$","",s).strip()
        local=catalog_query(s,lookup)
        if not m and local:
            k=local
        prefix=None
        if lookup and (not local or "가격" in s):
            prefix=priced_part(s,lookup,k if m else None)
            if prefix:
                k=prefix[0]
        if not k:
            # A selected model stated in full is stronger evidence than an old focus.
            for key,p in parts.items():
                if norm(s).startswith(norm(p["name"])):
                    k=key
                    break
        if not k:
            k=focus
        if k not in KINDS:
            return {"type":"ask","text":"부품 종류를 선택해 주세요. 모델 검색과 가격 입력에 같은 부품을 사용합니다.","query":s}
        row={"kind":k,"text":s,"shop":shop,"currency":"","model":""}
        if not s or re.fullmatch(r"(?:가격|시세|얼마|최저가|링크|가격 알려줘|가격 검색|어때|검색|사양|호환성|스펙)(?:이야|이요|줘| 알려줘| 보여줘| 알려 줘|[?!. ]*)",s):
            if len(clauses)==1:
                return {"type":"links","kind":k}
            continue
        if re.search("미정|모르|미입력|몰라|나중에",s):
            row["missing"]=True
            rows.append(row)
            continue
        if prefix:
            row["model"],row["text"]=prefix[1:]
            rows.append(row)
            continue
        model=model_text(s)
        # A CPU suffix like 14700K belongs to the model, not a price in thousands.
        cpu_suffix=k=="cpu" and re.search(r"\bi[3579][ -]?\d{4,5}k[fst]?$",model,re.I)
        if (local==k or cpu_suffix) and not PRICE.search(s[len(model):]):
            row["model"],row["text"]=model,""
            rows.append(row)
            continue
        # Preserve the stated model for resolution when a price follows it.
        try:
            parse_money(s)
            looks_model=(k in ("cpu","gpu") and not PRICE.search(s) and re.fullmatch(r"\d{4,5}",s) and not parts.get(k))
            if looks_model:
                row["model"]=s
                row["text"]=""
            rows.append(row)
            continue
        except Clarify:
            pass
        split=None
        for cut in re.finditer(r"(?:이|가|은|는|를|을|가격|한 개에|단가)?\s+|[:=]|(?:이|가|은|는)(?=\d)",s):
            left=model_text(s[:cut.start()])
            right=s[cut.end():].strip()
            if not left or not right or not re.search(r"\d",left):
                continue
            if re.search(r"[$₩¥€]|[만천원]|(?:usd|krw|jpy|cny|eur)\b",left):
                continue
            if re.search(r"\b(?:rtx|gtx|rx|ryzen|i[3579]|라이젠)\s*$",left) or re.fullmatch(r"(?:amd\s+)?(?:ryzen|라이젠)\s*[3579]",left):
                continue
            try:
                parse_money(right)
            except Clarify:
                if not PRICE.search(right):
                    continue
                if not re.match(r"[$₩¥€\d]|usd|jpy|cny|eur",right):
                    continue
            split=(left,right)
            break
        if split:
            row["model"],row["text"]=split
        elif PRICE.search(s) or re.match(r"^\d+(?:\.\d+)?(?:\s*정도)?$|^[¥$₩€]|^(?:usd|krw|eur|jpy|cny)\b",s):
            if not PRICE.search(s) and not parts.get(k) and re.fullmatch(r"\d{4,5}",s):
                row["model"],row["text"]=s,""
        else:
            row["model"],row["text"]=model_text(s),""
        rows.append(row)
    if not rows:
        raise Clarify("부품과 가격을 다시 입력해 주세요.")
    for row in rows:
        if row["model"] and (verbatim:=re.search(re.escape(row["model"]),original,re.I)):
            row["model"]=verbatim[0]
    return {"type":"rows","rows":rows}
