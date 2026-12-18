"""Independent, explicitly saved estimates in the same transaction as the working book."""
from copy import deepcopy
import hashlib
import json
import re
import secrets
import unicodedata

from . import specs
from .catalog import KINDS, norm
from .money import Clarify

FIELDS=("slots","budget","quoteSpecs","focus")


def initialize(book):
    book.setdefault("estimates",{})
    book.setdefault("estimateId","")
    book.setdefault("quoteSpecs",{})
    book.setdefault("compareRefs",["",""])
    book.setdefault("draft",None)
    book.setdefault("quoteSource",None)


def named(key):
    return isinstance(key,str) and key.startswith("q_")


def key_for(name):
    return re.sub(r"\s+","",unicodedata.normalize("NFKC",name).casefold())


def title(value):
    if not isinstance(value,str) or not 1<=len(value.strip())<=30 or any(ord(c)<32 for c in value):
        raise Clarify("견적 이름을 1~30자로 입력하세요.")
    return value.strip()


def lookup(book,key):
    if key=="draft" and book.get("draft"):
        return dict(book["draft"],name="작성 중인 견적")
    if key not in book["estimates"]:
        raise Clarify("저장한 견적을 찾을 수 없습니다. 목록에서 다시 선택하세요.")
    return book["estimates"][key]


def resolve(book,value):
    if named(value) and value in book["estimates"]:
        return value
    if isinstance(value,str):
        return next((key for key,row in book["estimates"].items() if key_for(row["name"])==key_for(value)),"")
    return ""


def mentions(book,text):
    """Resolve whole saved titles, favoring the longest in overlapping spans."""
    q=unicodedata.normalize("NFKC",text).casefold()
    found=[]
    for key,item in sorted(book["estimates"].items(),key=lambda p:-len(key_for(p[1]["name"]))):
        term=key_for(item["name"])
        pattern=r"(?<![a-z0-9가-힣])"+r"\s*".join(map(re.escape,term))+r"(?![a-z0-9])"
        for m in re.finditer(pattern,q):
            if any(a<m.end() and m.start()<b for a,b,_ in found):
                continue
            if not re.match(r"(?:$|[^가-힣]|견적|구성|으로|이랑|하고|랑|와|과|을|를|로|은|는|의|에|도|만|불러|열어|분석|삭제|호환|좀)",q[m.end():]):
                continue
            found.append((*m.span(),key))
            break
    return [key for _,_,key in sorted(found)]


def unique(book,base):
    candidate=base[:30]
    i=1
    while resolve(book,candidate):
        i+=1
        suffix=" "+str(i)
        candidate=base[:30-len(suffix)]+suffix
    return candidate


def fingerprint(data):
    return hashlib.sha256(json.dumps(data,sort_keys=True,ensure_ascii=False).encode()).hexdigest()


def contents(book):
    return {k:deepcopy(book[k]) for k in FIELDS}


def signature(book):
    return fingerprint({k:book[k] for k in FIELDS if k!="focus"})


def empty():
    return dict(slots={},budget=None,quoteSpecs={},focus="")


def is_draft(book):
    return not book["estimateId"] and not book.get("quoteSource")


def restore_draft(book):
    book.update(book.get("draft") or empty(),estimateId="",quoteSource=None,draft=None)
    book["compareRefs"]=["quote" if key=="draft" else key for key in book["compareRefs"]]


def checkout_source(studio,book,key):
    """Copy purchasable fields only, without guessing prices or touching the source."""
    from .engine import generic
    from .commands import fields
    if key in ("a","b"):
        i=int(key=="b")
        if current_refs(studio,book)[i]:
            raise Clarify("연결된 견적이나 구성을 목록에서 직접 선택하세요.")
        book["compareRefs"][i]=""
        profile_data=book["profiles"][i]
    elif key=="pc" or isinstance(key,str) and re.fullmatch("[0-9a-f]{20}",key):
        profile_data=profile(studio,book,key)
    else:
        raise Clarify("견적으로 가져올 구성을 선택하세요.")
    item=empty()
    for k,values in profile_data["values"].items():
        if k not in KINDS or not values:
            continue
        label=values.get("label","")
        part=generic(k)
        if label and len(label)<=150 and norm(label):
            match=studio.e.catalog.resolve(k,label)
            if match["status"]=="exact":
                part=studio.e.catalog.parts[match["items"][0]["id"]]
        item["slots"][k]=dict(kind=k,part=deepcopy(part),qty=1,prices={},active=part["preferred"])
        base=fields(k,part) if part["origin"]!="모델 미지정" else {}
        edits={f:v for f,v in values.items() if v!=base.get(f)}
        if edits:
            item["quoteSpecs"][k]=edits
    if not item["slots"]:
        raise Clarify("견적에 담을 부품이 없습니다.")
    source=dict(key=key,title=profile_data["title"],original=fingerprint(profile_data),initial=signature(item))
    return item,source


def source_side(book):
    source=book.get("quoteSource")
    if not source or source["key"] not in ("a","b"):
        return None
    i=int(source["key"]=="b")
    if not book["compareRefs"][i] and fingerprint(book["profiles"][i])==source["original"]:
        return i
    return None


def current_source(book):
    source=book.get("quoteSource")
    if source and source["key"] in ("a","b") and source_side(book) is None:
        # A later comparison replaced the original. Keep the editor copy independent.
        return dict(source,key="detached")
    return source


def snapshot(key):
    return named(key) or key=="draft"


def changed(book):
    if source:=book.get("quoteSource"):
        return signature(book)!=source["initial"]
    saved=book["estimates"].get(book["estimateId"])
    if not saved:
        return bool(book["slots"] or book["budget"] or book["quoteSpecs"])
    return any(book[k]!=saved[k] for k in FIELDS if k!="focus")


def working_title(book):
    item=book["estimates"].get(book["estimateId"])
    if source:=book.get("quoteSource"):
        return source["title"]+(" (수정 중)" if changed(book) else "")
    if not item:
        return "작성 중인 견적"
    return item["name"]+(" (수정 중)" if changed(book) else "")


def save(book,name,key="",source=None):
    from .engine import now
    name=title(name)
    if key and (key!=book["estimateId"] or key not in book["estimates"]):
        raise Clarify("저장할 견적을 먼저 열어 주세요.")
    if resolve(book,name) not in ("",key):
        raise Clarify("같은 이름의 견적이 있습니다. 다른 이름을 입력하세요.")
    key=key or "q_"+secrets.token_hex(10)
    source=source or book
    item={k:deepcopy(source[k]) for k in FIELDS}
    book["estimates"][key]=dict(item,name=name,at=now())
    return key


def apply(studio,book,op,*,name="",key="",confirmed=False,invoice=None):
    """Return a human-readable description. Caller commits or discards the entire book."""
    from .engine import now
    items=book["estimates"]
    if op in ("load","rename","delete") and not named(key):
        raise Clarify("저장한 견적을 선택하세요.")
    if op=="save":
        side=source_side(book)
        if key:
            name=lookup(book,key)["name"]
        book["estimateId"]=save(book,name,key)
        book["quoteSource"]=None
        if side is not None and set(book["profiles"][side]["values"])<=KINDS.keys():
            compare_side(studio,book,side,book["estimateId"])
        if key:
            for i,ref in enumerate(book["compareRefs"]):
                if ref==key:
                    # A manual comparison edit clears its reference and must stay independent.
                    compare_side(studio,book,i,key if book["slots"] or book["quoteSpecs"] else "")
        return f"‘{working_title(book)}’ 견적 저장"
    if op=="rename":
        item=lookup(book,key)
        name=title(name)
        if resolve(book,name) not in ("",key):
            raise Clarify("같은 이름의 견적이 있습니다. 다른 이름을 입력하세요.")
        old=item["name"]
        item.update(name=name,at=now())
        for i,ref in enumerate(book["compareRefs"]):
            if ref==key:
                book["profiles"][i]["title"]=name
        return f"견적 이름 변경 · {old} → {name}"
    if op=="delete":
        if not confirmed:
            raise Clarify("삭제할 견적을 확인하세요.")
        item=lookup(book,key)
        if key==book["estimateId"]:
            if changed(book) and (book["slots"] or book["quoteSpecs"] or book["budget"]):
                if book.get("draft"):
                    save(book,unique(book,item["name"][:24]+" 수정본"))
                    restore_draft(book)
                else:
                    book["estimateId"]=""
            else:
                restore_draft(book)
        del items[key]
        for i,ref in enumerate(book["compareRefs"]):
            if ref==key:
                compare_side(studio,book,i,"")
        return f"‘{item['name']}’ 견적 삭제"
    if op=="discard":
        if not confirmed:
            raise Clarify("비울 견적을 확인하세요.")
        if is_draft(book) and key=="draft":
            book.update(empty())
            return "작성 중인 견적을 비웠습니다."
        current=current_source(book)
        if not current or current["key"]!=key:
            raise Clarify("선택한 구성이 변경됐습니다. 다시 확인하세요.")
        if key in ("a","b"):
            compare_side(studio,book,int(key=="b"),"")
        restore_draft(book)
        return f"‘{current['title']}’ 견적 삭제"
    if op not in ("load","new","invoice","source","draft"):
        raise Clarify("견적 작업을 확인하세요.")
    source=None
    if op=="load":
        item=lookup(book,key)
    elif op=="source":
        item,source=checkout_source(studio,book,key)
        key=""
    elif op=="draft":
        if is_draft(book):
            return "작성 중인 견적"
    else:
        if op=="invoice" and not invoice:
            raise Clarify("먼저 견적서를 불러오세요.")
        item=empty()
        if op=="invoice":
            item["slots"]=invoice
        key=save(book,name,source=item) if name or op=="invoice" else ""
    message=""
    if changed(book) and (book["slots"] or book["quoteSpecs"] or book["budget"]):
        if is_draft(book) and (key or source):
            book["draft"]=contents(book)
            book["compareRefs"]=["draft" if ref=="quote" else ref for ref in book["compareRefs"]]
        else:
            current=items.get(book["estimateId"])
            base_name=current["name"] if current else (book.get("quoteSource") or {}).get("title")
            auto=unique(book,base_name[:24]+" 수정본" if base_name else "임시 견적")
            save(book,auto)
            message=f"작성하던 내용은 ‘{auto}’에 보관했습니다.\n"
    if op=="draft":
        restore_draft(book)
        return message+"작성 중인 견적 열기"
    if not key and not source and book.get("draft"):
        save(book,unique(book,"임시 견적"),source=book["draft"])
        book["draft"]=None
    book.update(contents(item),estimateId=key,quoteSource=source)
    return message+(f"‘{working_title(book)}’ 견적 열기" if key or source else "새 견적 시작")


def values(studio,book,key):
    from .analysis import quote_values
    item=book if key=="quote" else lookup(book,key)
    result=quote_values(item["slots"].values())
    for k,data in item["quoteSpecs"].items():
        fields={**result.get(k,{}),**data,"_source":"견적 직접 입력"}
        result[k]=studio.with_specs(k,fields)
    return result


def menu(book):
    from .engine import totals
    result=[]
    for key,item in book["estimates"].items():
        slots=list(item["slots"].values())
        t=totals(slots,item["budget"])
        result.append(dict(id=key,name=item["name"],at=item["at"],budget=item["budget"],
                           count=len(item["slots"].keys()|item["quoteSpecs"].keys()),
                           low=t["low"],high=t["high"],priced=t["priced"],partial=bool(t["unknown"] or item["quoteSpecs"].keys()-item["slots"].keys())))
    return sorted(result,key=lambda x:x["at"],reverse=True)


def profile(studio,book,key):
    if key=="quote" or snapshot(key):
        parts=values(studio,book,key)
        name=working_title(book) if key=="quote" else lookup(book,key)["name"]
    else:
        parts=studio.target(key)
        name=studio.target_label(key) if key in ("pc","invoice") else studio.one("saved",key)["name"]
    if not parts:
        raise Clarify(f"‘{name}’에 입력한 사양이나 가격이 없습니다.")
    return specs.validate([dict(title=name,values=parts),{}])[0]


def ref_for(book,key):
    if key=="quote" and book["estimateId"] and not changed(book):
        return book["estimateId"]
    return key


def compare_side(studio,book,index,key):
    if type(index)!=int or index not in (0,1):
        raise Clarify("비교할 구성을 선택하세요.")
    entry=profile(studio,book,key) if key else specs.validate([{},{}])[index]
    book["profiles"][index]=entry
    book["compareRefs"][index]=ref_for(book,key)


def current_refs(studio,book):
    """A hand-edited or outdated profile cannot inherit unrelated prices."""
    result=[]
    for i,key in enumerate(book["compareRefs"]):
        if key:
            try:
                if profile(studio,book,key)!=book["profiles"][i]:
                    key=""
            except Clarify:
                key=""
        result.append(key)
    return result


def cost_lines(book,key,invoice):
    if key=="invoice":
        item={"slots":invoice,"quoteSpecs":{}}
    elif key=="quote" or snapshot(key):
        item=book if key=="quote" else lookup(book,key)
    else:
        return {}
    result={k:dict(qty=1,low=None,high=None) for k in item["quoteSpecs"]}
    for k,s in item["slots"].items():
        q=s["prices"].get(s["active"])
        qty=s["qty"]
        result[k]=dict(qty=qty,low=q["low"]*qty if q else None,high=q["high"]*qty if q else None)
    return result


def price_range(lines):
    priced=[x for x in lines.values() if x["low"] is not None]
    return tuple(sum(x[field] for x in priced) for field in ("low","high")) if priced else None


def by_price(studio,book,*,expensive):
    """Use only the two live comparison sources and strictly ordered, complete amounts."""
    refs=current_refs(studio,book)
    sides=[cost_lines(book,key,studio.e.invoice) for key in refs]
    if not all(sides) or any(x["low"] is None for side in sides for x in side.values()):
        raise Clarify("비교 중인 두 견적에 가격이 모두 있어야 합니다. 검사할 견적 이름을 알려 주세요.")
    left,right=map(price_range,sides)
    if left[1]<right[0]:
        cheaper,higher=refs
    elif right[1]<left[0]:
        higher,cheaper=refs
    else:
        raise Clarify("두 견적의 금액이 같거나 범위가 겹칩니다. 검사할 견적 이름을 알려 주세요.")
    return higher if expensive else cheaper


def compare_prices(studio,book,refs):
    lines=[cost_lines(book,key,studio.e.invoice) for key in refs]
    if not any(lines):
        return []
    def amount(pair):
        if not pair or pair[0] is None:
            return ""
        return f"{pair[0]:,}원"+(f" ~ {pair[1]:,}원" if pair[0]!=pair[1] else "")
    result=[]
    def append(k,label,a,b,complete=True):
        delta="—"
        if complete and amount(a) and amount(b):
            low,high=b[0]-a[1],b[1]-a[0]
            delta="동일" if high==low==0 else f"{low:+,}원"+(f" ~ {high:+,}원" if high!=low else "")
        side=""
        if delta=="—":
            verdict="가격 미입력" if complete else "일부 가격이 없어 합계 비교 불가"
        elif a==b:
            delta="동일"
            verdict="동일" if a[0]==a[1] else "같은 가격 범위"
        elif high<0 or low>0:
            side="right" if high<0 else "left"
            gap=min(abs(low),abs(high))
            verdict=("최소 " if low!=high else "")+f"{gap:,}원 저렴"
        else:
            verdict="가격 범위가 겹침"
        result.append(dict(kind=k,group=KINDS.get(k,"견적"),label=label,left=amount(a),right=amount(b),delta=delta,
                           field="price" if k else "total",side=side,verdict=verdict))
    incomplete=any(x["low"] is None for side in lines for x in side.values())
    append("","입력한 금액" if incomplete else "견적 합계",price_range(lines[0]),price_range(lines[1]),not incomplete)
    for k in KINDS:
        x,y=(side.get(k,{}) for side in lines)
        if not (x or y):
            continue
        a,b=x.get("qty"),y.get("qty")
        if a!=b or (a or 0)>1:
            result.append(dict(kind=k,group=KINDS[k],label="수량",left=f"{a}개" if a else "",right=f"{b}개" if b else "",
                               field="qty",side="" if not a or not b or a==b else "left" if a>b else "right",
                               verdict="한쪽 미입력" if not a or not b else "동일" if a==b else f"{abs(b-a)}개 더 포함",
                               delta="—" if not a or not b else "동일" if a==b else f"{b-a:+}개"))
        if x.get("low") is not None or y.get("low") is not None:
            append(k,"금액",(x.get("low"),x.get("high")),(y.get("low"),y.get("high")))
    return result
