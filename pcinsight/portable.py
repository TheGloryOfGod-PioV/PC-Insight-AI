"""Portable user data. Never load another machine's database, credentials or device permissions."""
from datetime import datetime
from decimal import Decimal, DecimalException
from pathlib import Path
import json
import os
import re

from . import documents, specs, estimates
from .assistant import fingerprint, revision, write
from .catalog import KINDS, make_part
from .commands import VIEWS
from .engine import STORES, dumps, generic, now
from .money import CURRENCIES, Clarify, budget_value, convert
from .studio import uid

FORMAT="PCInsightAI/1"
LIMIT=32*1024*1024
BAD="PC Insight AI 백업 파일의 형식이나 내용이 올바르지 않습니다."


def check(test):
    if not test:raise Clarify(BAD)


def text(v,n=160):
    check(isinstance(v,str) and len(v)<=n)
    v.encode("utf8")
    return documents.mask(v)


def date(v):
    datetime.fromisoformat(text(v,40))
    return v


def record_id(v):
    check(re.fullmatch("[a-f0-9]{20}",v))
    return v


def fields(v):
    check(isinstance(v,dict))
    return specs.validate([dict(values={k:{key:text(str(val),2000) for key,val in d.items()} for k,d in v.items() if k in specs.FIELDS}),{}])[0]["values"]


def quote(q):
    currency=q["currency"]
    check(currency in CURRENCIES and q["shop"] in STORES)
    check(type(q["qty"]) is int and 1<=q["qty"]<=999)
    check(all(re.fullmatch(r"\d{1,14}(?:\.\d{1,10})?",q[key]) for key in ("lo","hi","rate")))
    check(Decimal(q["hi"])>=Decimal(q["lo"]) and (currency!="KRW" or Decimal(q["rate"])==1))
    value=convert(dict(currency=currency,lo=q["lo"],hi=q["hi"],qty=q["qty"],shop=q["shop"],
                       date=date(q["date"]),rateDate=text(q["rateDate"],40),rateSource=text(q["rateSource"])),q["rate"])
    check((q["low"],q["high"])==(value["low"],value["high"]))
    return value


def export(s):
    e=s.e
    threads=s.rows("dialog")
    # A report ID cannot be used on a different PC. Preserve its conversational context instead.
    for t in threads:
        for msg in t["messages"]:
            msg.pop("reportId",None)
            msg.pop("undoId",None)
    active=s.one("activeChat","main",{}).get("thread")
    doc=e.doc
    book={key:doc[key] for key in ("budget","rates","profiles","slots","extra","focus","estimates","estimateId","quoteSpecs","compareRefs","draft","quoteSource")}
    entries=[json.loads(row[0]) for row in e.db.execute("SELECT body FROM entries ORDER BY id")]
    values=fields(s.machine()["values"])
    payload=dict(book=book,threads=threads,active=active,entries=entries,theme=s.config["theme"],
                 saved=[dict(x,values=fields(x["values"])) for x in s.rows("saved")],
                 pc=values)
    # Mask credentials if a user pasted them into a name or memo, too.
    def scrub(x):
        if isinstance(x,dict):return {k:scrub(v) for k,v in x.items()}
        if isinstance(x,list):return [scrub(v) for v in x]
        return documents.mask(x) if isinstance(x,str) else x
    payload=scrub(payload)
    data=dumps(dict(format=FORMAT,created=now(),contents=payload,sha256=fingerprint(payload))).encode("utf8")
    if len(data)>LIMIT:raise Clarify("백업이 32MB를 넘습니다. 필요한 기록을 확인해 주세요.")
    return data


def clean_dialog(row):
    messages=[]
    check(isinstance(row["messages"],list))
    for m in row["messages"]:
        check(type(m["me"])==bool)
        line=dict(me=m["me"],body=text(m["body"],16000),at=date(m["at"]))
        if m.get("view") in VIEWS:line["view"]=m["view"]
        messages.append(line)
    f=row.get("focus",{})
    focus={}
    if f.get("target") in ("pc","quote","a","b") or re.fullmatch("q_[0-9a-f]{20}",f.get("target","")):focus["target"]=f["target"]
    if f.get("kind") in KINDS:focus["kind"]=f["kind"]
    game=row.get("gameContext",{})
    result=dict(id=record_id(row["id"]),at=date(row["at"]),title=text(row["title"],80),messages=messages,focus=focus)
    if game:
        from .analysis import GAMES
        if game.get("game") in GAMES and (game.get("target") in ("pc","a","b","quote") or re.fullmatch("q_[0-9a-f]{20}",game.get("target",""))):
            result["gameContext"]=dict(game=game["game"],target=game["target"],kind="game",
                fps=int(game.get("fps") or 0),resolution=text(game.get("resolution") or "",50))
            if game.get("edition") in GAMES[game["game"]].profiles:
                result["gameContext"]["edition"]=game["edition"]
            check(0<=result["gameContext"]["fps"]<=1000)
    return result


def decode(s,data):
    try:
        check(len(data)<=LIMIT)
        raw=json.loads(data.decode("utf-8-sig"))
        check(raw["format"]==FORMAT)
        doc=raw["contents"]
        check(fingerprint(doc)==raw["sha256"])
        b=doc["book"]
        check(len(b["extra"])<=10000 and len(doc["entries"])<=100000)
        profiles=specs.validate([dict(title=text(x["title"],30),values=fields(x["values"])) for x in b["profiles"]])
        budget=b["budget"]
        if budget is not None:check(type(budget)==int and budget>0 and budget_value(budget)==budget)
        book=dict(slots={},profiles=profiles,budget=budget,focus=b["focus"],rates={},extra=dict(s.e.doc["extra"]))
        check(book["focus"] in ("",*KINDS))
        for currency,item in b["rates"].items():
            check(currency in CURRENCIES and currency!="KRW")
            rate=text(item["rate"],20)
            check(re.fullmatch(r"\d{1,7}(?:\.\d{1,8})?",rate) and .000001<=float(rate)<=1000000)
            book["rates"][currency]=dict(rate=rate,date=text(item["date"],40),source=text(item["source"],100))
        def part(kind,p):
            check(kind in KINDS and p["kind"]==kind)
            if p.get("origin")=="모델 미지정":
                base=generic(kind)
            else:
                base=make_part(kind,text(p["name"],150),prefer=p["preferred"])
                known=s.e.catalog.parts.get(base["id"])
                if known:
                    check(known["id"]==p["id"])
                    return known
                # Unrecognized items stay user-entered. No runnable links or invented verification grades.
                if p.get("specs",{}).get("summary"):
                    base["specs"]["summary"]=text(p["specs"]["summary"],3000)
                book["extra"][base["id"]]=base
            check(base["id"]==p["id"])
            return base
        for obj in b["extra"].values():part(obj["kind"],obj)
        def slots(data):
            result={}
            for kind,x in data.items():
                check(x["kind"]==kind and type(x["qty"])==int and 1<=x["qty"]<=999 and x["active"] in STORES)
                prices={k:quote(q) for k,q in x["prices"].items()}
                check(all(k==q["shop"] for k,q in prices.items()) and (not prices or x["active"] in prices))
                result[kind]=dict(kind=kind,part=part(kind,x["part"]),qty=x["qty"],active=x["active"],prices=prices)
            return result
        def edits(data):
            check(all(k in KINDS for k in data))
            return fields(data)
        estimates.initialize(book)
        book["slots"]=slots(b["slots"])
        book["quoteSpecs"]=edits(b.get("quoteSpecs",{}))
        for key,item in b.get("estimates",{}).items():
            check(re.fullmatch("q_[0-9a-f]{20}",key))
            value=item["budget"]
            check(value is None or type(value)==int and value>0 and budget_value(value)==value)
            check(item["focus"] in ("",*KINDS))
            name=estimates.title(text(item["name"],30))
            check(not estimates.resolve(book,name))
            book["estimates"][key]=dict(name=name,at=date(item["at"]),budget=value,focus=item["focus"],
                                        slots=slots(item["slots"]),quoteSpecs=edits(item.get("quoteSpecs",{})))
        book["estimateId"]=b.get("estimateId","")
        check(book["estimateId"]=="" or book["estimateId"] in book["estimates"])
        source=b.get("quoteSource")
        if source is not None:
            check(not book["estimateId"] and isinstance(source,dict))
            check(source["key"] in ("a","b","pc") or re.fullmatch("[0-9a-f]{20}",source["key"]))
            check(all(re.fullmatch("[0-9a-f]{64}",source[k]) for k in ("original","initial")))
            book["quoteSource"]=dict(key=source["key"],title=estimates.title(text(source["title"],30)),
                                     original=source["original"],initial=source["initial"])
        draft=b.get("draft")
        if draft is not None:
            check(not estimates.is_draft(book) and isinstance(draft,dict))
            value=draft["budget"]
            check(value is None or type(value)==int and value>0 and budget_value(value)==value)
            check(draft["focus"] in ("",*KINDS))
            book["draft"]=dict(budget=value,focus=draft["focus"],slots=slots(draft["slots"]),quoteSpecs=edits(draft["quoteSpecs"]))
        refs=b.get("compareRefs",["",""])
        check(isinstance(refs,list) and len(refs)==2)
        check(all(v in ("","pc","quote","invoice","draft") or v in book["estimates"] or re.fullmatch("[0-9a-f]{20}",v) for v in refs))
        book["compareRefs"]=["" if v=="invoice" else v for v in refs]
        entries=[]
        for row in doc["entries"]:
            x=make_part(row["kind"],text(row["name"],150))
            check(x["id"]==row["id"])
            entries.append(dict(kind=x["kind"],id=x["id"],name=x["name"],quote=quote(row["quote"])))
        saved=[dict(id=record_id(x["id"]),at=date(x["at"]),name=text(x["name"],100),values=fields(x["values"])) for x in doc["saved"]]
        pc=fields(doc["pc"])
        if pc:
            saved.append(dict(id=fingerprint(pc)[:20],at=date(raw["created"]),name="이전 PC · "+raw["created"][:10],values=pc))
        check(doc["theme"] in ("light","dark","system"))
        threads=[clean_dialog(x) for x in doc["threads"]]
        return dict(book=book,entries=entries,saved=saved,threads=threads,active=doc["active"],theme=doc["theme"])
    except (TypeError,ValueError,KeyError,IndexError,AttributeError,RecursionError,OverflowError,DecimalException):
        raise Clarify(BAD) from None


def merge(s,kind,records):
    known={x["id"]:x for x in s.rows(kind)}
    different={fingerprint({k:v for k,v in x.items() if k!="id"}):x["id"] for x in known.values()}
    mapping={}
    for item in records:
        key=item["id"]
        signature=fingerprint({k:v for k,v in item.items() if k!="id"})
        if signature in different:
            mapping[key]=different[signature]
            continue
        if key in known:item=dict(item,id=uid())
        write(s.db,kind,item)
        different[signature]=mapping[key]=item["id"]
        known[item["id"]]=item
    return mapping


def merge_estimates(book,existing,threads):
    """Retain local named estimates, including an earlier revision of a restored ID."""
    local=dict(existing)
    redirects={}
    for key,item in book["estimates"].items():
        original=key
        while key in local:
            other=local[key]
            # A previous restore may have appended a numeric suffix to avoid a name collision.
            base,_,suffix=other["name"].rpartition(" ")
            renamed=suffix.isdecimal() and base==item["name"][:29-len(suffix)]
            if other==item or (renamed and {**other,"name":item["name"]}==item):
                break
            key="q_"+fingerprint([key,item])[:20]
        if original!=key:
            redirects[original]=key
        if key in local:
            continue
        name=estimates.unique({"estimates":local},item["name"])
        local[key]=dict(item,name=name)
    book["estimates"]=local
    book["estimateId"]=redirects.get(book["estimateId"],book["estimateId"])
    for i,ref in enumerate(book["compareRefs"]):
        ref=redirects.get(ref,ref)
        book["compareRefs"][i]=ref
        if ref in local:
            book["profiles"][i]["title"]=local[ref]["name"]
    for thread in threads:
        for section in ("focus","gameContext"):
            d=thread.get(section,{})
            target=d.get("target")
            if estimates.named(target):
                d["target"]=redirects.get(target,target)
                if d["target"] not in local:
                    thread.pop(section,None)


def _windows_io_name(absolute,*,reserve=0):
    """Use the extended path form only for long, already resolved Windows paths."""
    if absolute.startswith(("\\\\?\\", "\\\\.\\")):
        return absolute
    # Win32 counts UTF-16 units, including the terminating NUL in its 260-unit limit.
    if len(absolute.encode("utf-16-le", errors="surrogatepass")) + 2 * reserve < 2 * 260:
        return absolute
    if absolute.startswith("\\\\"):
        return "\\\\?\\UNC\\" + absolute[2:]
    return "\\\\?\\" + absolute


def _safety_file(db_name,name):
    check(isinstance(name,str) and re.fullmatch(r"PC-Insight-before-restore-[0-9a-f]{20}\.json",name))
    path=Path(db_name).resolve().parent/name
    return Path(_windows_io_name(str(path))) if os.name=="nt" else path


def restore(s,prepared):
    e=s.e
    book=prepared["book"]
    merge_estimates(book,e.doc["estimates"],prepared["threads"])
    catalog=e.source.create(book["extra"].values())
    for x in book["slots"].values():
        if x["part"]["origin"]!="모델 미지정":catalog.add(x["part"])
    config={**s.config,"theme":prepared["theme"]}
    safety=""
    db_name=e.db.execute("PRAGMA database_list").fetchone()[2]
    if db_name:
        data=export(s)
        try:
            path=_safety_file(db_name,"PC-Insight-before-restore-"+uid()+".json")
            with path.open("xb") as fh:fh.write(data)
            if path.read_bytes()!=data:raise Clarify("복원 전 백업을 확인하지 못했습니다.")
        except OSError as exc:
            raise Clarify("기존 데이터를 백업할 수 없어 복원을 중단했습니다. 저장 공간과 폴더 권한을 확인해 주세요.") from exc
        safety=str(path)
    with e.db:
        e.db.execute("INSERT OR REPLACE INTO book VALUES(1,?)",(dumps(book),))
        write(e.db,"config",config)
        merge(s,"saved",prepared["saved"])
        threads=merge(s,"dialog",prepared["threads"])
        if prepared["active"] in threads:write(e.db,"activeChat",dict(thread=threads[prepared["active"]]))
        e.db.execute("DELETE FROM studio WHERE kind='undo'")
        existing={fingerprint(json.loads(x[0])) for x in e.db.execute("SELECT body FROM entries")}
        for row in prepared["entries"]:
            if fingerprint(row) not in existing:
                e.db.execute("INSERT INTO entries(model,body) VALUES(?,?)",(row["id"],dumps(row)))
    e.doc,e.catalog,s.config=book,catalog,config
    e.pending.clear()
    e.chat_pending.clear()
    s.chat_searches.clear()
    s.chat_specs=None
    return dict(restored=True,safety=safety)


def backup(assistant,p):
    """Preview uploaded bytes and bind confirmation to this browser and workspace revision."""
    from .webfiles import Download
    s=assistant.s
    action=p.get("action")
    if action=="restore":
        item=assistant.pending
        assistant.pending=None
        if not item or not item.get("import") or item["key"]!=p.get("key") or p.get("confirmed") is not True or item["revision"]!=revision(s):
            raise Clarify("백업 파일을 다시 선택하고 복원할 내용을 확인해 주세요.")
        result=restore(s,item["import"])
        result["safety"]=Path(result["safety"]).name if result["safety"] else ""
        return result
    if action=="save":
        return Download("PC-Insight-"+now()[:10]+"-"+uid()[:5]+".json",export(s))
    if action=="previous":
        name=p.get("name","")
        db=s.e.db.execute("PRAGMA database_list").fetchone()[2]
        check(db)
        path=_safety_file(db,name)
        check(path.is_file() and not path.is_symlink() and path.stat().st_nlink==1 and path.stat().st_size<=LIMIT)
        return Download(name,path.read_bytes())
    check(action=="preview" and isinstance(p.get("upload"),bytes))
    prepared=decode(s,p["upload"])
    key=uid()
    assistant.pending={"key":key,"revision":revision(s),"import":prepared}
    return dict(key=key,threads=len(prepared["threads"]),parts=len(prepared["book"]["slots"]),saved=len(prepared["saved"]),estimates=len(prepared["book"]["estimates"]))
