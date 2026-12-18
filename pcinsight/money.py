"""Deterministic money lexer. Nothing is committed by the parser."""
from __future__ import annotations

from decimal import Decimal as D, InvalidOperation, ROUND_HALF_UP
import re
import unicodedata


class Clarify(ValueError):
    """Input needs a user decision."""


def clean(s: str) -> str:
    return unicodedata.normalize("NFKC", str(s)).strip().lower()


SMALL = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
EN = {w:i for i,w in enumerate(SMALL)}
EN.update({w:i*10 for i,w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)})
KOR = {w:i for i,w in enumerate("영일이삼사오육칠팔구")}
KOR["공"] = 0
SCALES = {"십":10, "백":100, "천":1000, "만":10000, "억":100000000, "k":1000, "m":1000000}
CURRENCIES = {
    "USD": r"us\$|\$|(?:usd|u\.?s\.?\s*dollars?|dollars?|bucks?)(?![a-z])|미국\s*달러|미화|달러|불(?=\s|$|이|입|에)",
    "CNY": r"(?:cny|rmb|yuan)(?![a-z])|위안(?:화)?|인민폐",
    "JPY": r"(?:jpy|yen)(?![a-z])|엔(?:화)?",
    "EUR": r"€|(?:eur|euros?)(?![a-z])|유로",
    "KRW": r"₩|(?:krw|won)(?![a-z])|원(?:화)?",
}
CURRENCY_RE = re.compile("|".join(f"(?P<{k}>{v})" for k,v in CURRENCIES.items()))
MAX_WON = 999_999_999_999
KWORD = r"[영공일이삼사오육칠팔구십백천만억]+"
ENUM = r"(?:\b(?:" + "|".join(EN) + r"|hundred|thousand|million|and)\b[ -]*)+"
DIGITS = r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"
PIECE = rf"(?:{DIGITS}\s*(?:[십백천만억]|[km](?![a-z]))?|{KWORD})"
QTY = r"(\d{1,3}|한|하나|두|둘|세|셋|네|넷|다섯|여섯|일곱|여덟|아홉|열)"
QTYWORDS = dict(zip("한 하나 두 둘 세 셋 네 넷 다섯 여섯 일곱 여덟 아홉 열".split(),(1,1,2,2,3,3,4,4,5,6,7,8,9,10)))
ROUTE = r"(중국산\s*저가형?|다나와|danawa|국내(?:가| 구매)?|알리(?:익스프레스)?|aliexpress|ali\b|직구|해외(?:가| 구매)?)"
WORDS = r"(?:달러|만원|천원|엔|위안|원)"


def _english(s: str) -> int:
    words = re.findall("[a-z]+",s)
    total = group = 0
    last_scale = 10**9
    previous = ""
    for w in words:
        if w == "and":
            continue
        if w in EN:
            if previous in EN and not (EN[previous] >= 20 and 0 < EN[w] < 10):
                raise Clarify("영문 금액을 숫자와 통화로 다시 적어 주세요.")
            group += EN[w]
        elif w == "hundred" and 0 < group < 10:
            group *= 100
        elif w in ("thousand","million"):
            scale = {"thousand":1000,"million":1000000}[w]
            if not group or scale >= last_scale:
                raise Clarify("영문 금액의 단위를 확인해 주세요.")
            total += group*scale
            group = 0
            last_scale = scale
        else:
            raise Clarify("영문 금액을 숫자와 통화로 다시 적어 주세요.")
        previous = w
    return total + group


def _number(s: str) -> D:
    s = re.sub(r"\s+","",s)
    if not s or len(s) > 45:
        raise Clarify("금액을 확인해 주세요.")
    if re.fullmatch(DIGITS,s):
        return D(s.replace(",",""))
    if re.fullmatch(r"[영공일이삼사오육칠팔구]+",s):
        return D("".join(str(KOR[x]) for x in s))
    if s[-1:] in ("k","m") and re.fullmatch(DIGITS,s[:-1]):
        return D(s[:-1].replace(",",""))*SCALES[s[-1]]
    if re.search("[km]",s):
        raise Clarify("단위가 모호합니다. 숫자와 통화를 입력해 주세요.")
    tokens = re.findall(DIGITS+r"|.",s)
    total = group = D(0)
    large,small = 10**12,10000
    num = None
    for token in tokens:
        if token in SCALES:
            scale = SCALES[token]
            if scale >= 10000:
                if scale >= large:
                    raise Clarify("만·억 단위의 순서를 확인해 주세요.")
                multiplier=group+(num if num is not None else (0 if group or small<10000 else 1))
                total += multiplier*scale
                large,small,group = scale,10000,D(0)
            else:
                if scale >= small:
                    raise Clarify("천·백·십 단위의 순서를 확인해 주세요.")
                group += (1 if num is None else num)*scale
                small = scale
            num = None
        else:
            if num is not None:
                raise Clarify("금액을 하나로 정리해 주세요.")
            num = D(KOR[token]) if token in KOR else D(token.replace(",",""))
    return total + group + (num or 0)


def _scalar(s: str, explicit: bool) -> D:
    s = s.strip(" \t\n=:~")
    if re.fullmatch(ENUM,s) and s.strip()!="and":
        return D(_english(s))
    if re.search(r"\d\s+\d",s):
        if re.fullmatch(r"\d{1,3}(?: \d{3})+",s):
            s=s.replace(" ","")
        elif not re.search(r"[만천억]",s):
            raise Clarify("금액이 여러 개입니다. 최종 금액 하나를 입력해 주세요.")
    if re.fullmatch(r"\d+\.\d{3}(?:\.\d{3})*,\d{1,2}",s):
        s = s.replace(".","").replace(",",".")
    if (not s or re.search(r"[^0-9,.\s영공일이삼사오육칠팔구십백천만억km]", s)
        or re.search(r"(?<!\d),|,(?!\d{3}(?!\d))|(?<!\d)\.|\.(?!\d)",s)):
        raise Clarify("금액을 읽기 어렵습니다. 예를 들어 ‘24만 5천원’처럼 적어 주세요.")
    number=_number(s)
    if not explicit and not re.search(r"[만천백억km]",s) and (number<1000 or "." in s):
        raise Clarify("단위를 확인해 주세요. 24.5만원, 245000원 또는 USD 24.50처럼 적어 주세요.")
    return number


def _quantity(text: str) -> tuple[str,int|None]:
    text=re.sub(r"(?:한\s*개|1개|하나|한\s*장|1장|개)당|(?:한\s*개|하나|1개)에|each\b|per unit\b"," ",text)
    # Do not interpret 5600X, 2TB or 16GB as quantities.
    pattern=rf"(?<![a-z0-9]){QTY}\s*(?:개|장|세트|pcs?|units?|ea)(?:를|로|씩|이야|입니다)?"
    matches=list(re.finditer(pattern,text))
    mult=re.search(r"(?:\s[x×*]|[×*]|(?<=원)x)\s*(\d{1,3})\s*$",text)
    if len(matches)+bool(mult)>1 or ((matches or mult) and re.search("합계|총액|합쳐|총 |total",text)):
        raise Clarify("수량과 금액을 구분해 주세요. 부품 한 개의 가격과 수량을 적어 주세요.")
    m=matches[0] if matches else mult
    if not m:
        return text,None
    w=m.group(1)
    n=int(w) if w.isdigit() else QTYWORDS[w]
    if not 1<=n<=999:
        raise Clarify("수량은 1~999개만 가능합니다.")
    return (text[:m.start()]+" "+text[m.end():]).strip(),n


def parse_money(value: str, currency: str = "") -> dict:
    """Return per-unit decimal strings. Preserve ranges and never silently pick a currency."""
    s=clean(value)
    if len(s)>350 or not s:
        raise Clarify("가격을 입력해 주세요.")
    if currency and currency not in CURRENCIES:
        raise Clarify("KRW, USD, JPY, CNY, EUR 중 통화를 선택해 주세요.")
    if re.search("아직|미정|모르|몰라|모름|미입력|나중에|unknown",s):
        return {"missing":True}
    # Only take the replacement in an explicit correction.
    s=re.split(r"(?:이라고|라고)?\s*했는데|말고|아니라|정정(?:할게)?\s*[:：]?|->|→",s)[-1]
    stores=re.findall(ROUTE,s)
    markets={"ali" if re.match(r"알리|ali|직구|해외|중국산",m) else "danawa" for m in stores}
    if len(markets)>1:
        raise Clarify("한 번에 한 판매처의 최종 금액만 입력해 주세요.")
    s=re.sub(ROUTE+r"(?:에서|는|은|가|로|에)?"," ",s).strip()
    s,qty=_quantity(s)
    s=re.sub(r"^(?:아까|가격(?:은|이)?|최종\s*금액(?:은)?|단가(?:는)?|한\s*개에|each|price(?: is)?|is|it costs|약)\s*","",s)
    s=re.sub(r"(?:이라고|인데|이에요|이네요|입니다|예요|이었어|이야|이네|이래|정도|에요|이요|였어|에|씩|로|으로|야|네|해요|로\s*수정|으로\s*변경|로\s*바꿔줘|로\s*반영해줘)[.! ]*$","",s.strip().rstrip(".! "))
    s=s.strip(" :=\t")
    if re.search(r"\b(?:cad|aud|hkd|sgd|gbp)\b|£|캐나다|호주|홍콩|싱가포르|파운드",s):
        raise Clarify("지원하지 않는 통화입니다. 실제 결제 원화를 입력해 주세요.")
    s=re.sub(r"(?<=[\d만천원엔러안])\s*-\s*(?=[$€₩¥]?\s*\d)","~",s)
    if re.search(r"[+%]|[-−]\s*\d|배송|쿠폰|할인|관세|부가세|세금",s):
        raise Clarify("부품 한 개의 최종 가격만 입력해 주세요.")
    if re.search(r"(?<![a-z])(?:usd|us\$|\$|달러|dollars?)\s*(?:and\s+)?\d+\s*(?:센트|cents?)",s):
        s=re.sub(r"(\d+)\s*(?:미국\s*)?(?:달러|dollars?)\s*(?:and\s+)?(\d{1,2})\s*(?:센트|cents?)",
                 lambda m:m.group(1)+"."+m.group(2).zfill(2)+" usd",s)
    # Do not mistake 한글 '원' in unrelated words for an amount.
    found={m.lastgroup for m in CURRENCY_RE.finditer(s)}
    if "¥" in s:
        if not (found|{currency}) & {"CNY","JPY"}:
            raise Clarify("¥는 엔화와 위안화 모두 씁니다. JPY 또는 CNY를 선택해 주세요.")
        s=s.replace("¥","")
    if len(found)>1 or (currency and found and currency not in found):
        raise Clarify("통화가 서로 다릅니다. 통화를 하나만 지정해 주세요.")
    unit=next(iter(found),currency or "KRW")
    if any(re.search(r"\d",s[:m.start()]) and re.search(r"\d",s[m.end():]) for m in CURRENCY_RE.finditer(s)) and not re.search(r"~|∼|–|부터|to\b",s):
        raise Clarify("여러 금액이 보입니다. 부품 한 개의 최종 금액만 적어 주세요.")
    s=CURRENCY_RE.sub(" ",s).strip()
    parts=re.split(r"\s*(?:~|∼|–|부터|to\b)\s*",s)
    if len(parts)>2:
        raise Clarify("가격 범위는 두 값으로 입력해 주세요.")
    if len(parts)==2:
        parts[1]=re.sub("까지$","",parts[1]).strip()
        trailing=re.search(r"(만|천|억|k)$",parts[1])
        if trailing and re.fullmatch(r"\d{1,3}(?:\.\d+)?",parts[0]):
            parts[0]+=trailing.group(1)
    try:
        vals=[_scalar(part,bool(currency or found)) for part in parts]
    except (InvalidOperation, KeyError, OverflowError):
        raise Clarify("가격을 읽기 어렵습니다. 통화와 숫자를 확인해 주세요.") from None
    if min(vals)<=0 or max(vals)>MAX_WON or vals[0]>vals[-1]:
        raise Clarify("양수 금액이나 낮은 가격부터 시작하는 범위를 적어 주세요.")
    precision=0 if unit in ("KRW","JPY") else 2
    if any(x.quantize(D(1).scaleb(-precision))!=x for x in vals):
        raise Clarify("해당 통화의 소수점과 자릿수를 확인해 주세요.")
    return {"currency":unit,"lo":format(vals[0],"f"),"hi":format(vals[-1],"f"),
            "qty":qty,"shop":next(iter(markets),None)}


def convert(price:dict, rate) -> dict:
    rate=D(str(rate))
    if not rate.is_finite() or not D("0.000001")<=rate<=1000000:
        raise Clarify("외화 한 단위에 대한 원화 환율을 입력해 주세요.")
    def krw(n):
        v=int((D(n)*rate).quantize(D("1"),rounding=ROUND_HALF_UP))
        if not 0<v<=MAX_WON:
            raise Clarify("환산 금액을 확인해 주세요.")
        return v
    return dict(price,rate=format(rate,"f"),low=krw(price["lo"]),high=krw(price["hi"]))


def budget_value(s):
    if not str(s).strip():
        return None
    value=parse_money(str(s),"KRW")
    if value.get("missing") or value.get("qty") or value["lo"]!=value["hi"]:
        raise Clarify("예산을 원화 단일 금액으로 입력해 주세요.")
    return int(D(value["lo"]))
