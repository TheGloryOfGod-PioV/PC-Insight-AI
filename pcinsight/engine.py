"""Local quote workspace. All numbers, model resolution and consent gates live here."""
import copy
from datetime import datetime
from .chat_limit import TokenBudget, KST
import json
from pathlib import Path
import re
import secrets
import sqlite3
from threading import RLock

from . import services, specs, estimates
from .alternatives import public_report
from .catalog import KINDS, CatalogSource, make_part, public, shopping, checks, norm
from .conversation import classify
from .money import CURRENCIES, Clarify, parse_money, convert, budget_value

STORES={"danawa":"다나와","ali":"알리익스프레스"}


def now():
    return datetime.now(KST).isoformat(timespec="seconds")


def dumps(x):
    return json.dumps(x,ensure_ascii=False,allow_nan=False)


def generic(k):
    return make_part(k,KINDS[k],origin="모델 미지정")


def totals(slots,budget):
    low=high=0
    unknown=[]
    comparison={"danawa":[0,0],"ali":[0,0],"count":0}
    tips=[]
    for s in slots:
        k=s["kind"]
        qty=s["qty"]
        prices=s["prices"]
        if (q:=prices.get(s["active"])):
            low+=q["low"]*qty
            high+=q["high"]*qty
        else:
            unknown.append(KINDS[k])
        if all(store in prices for store in STORES):
            comparison["count"]+=1
            for store in STORES:
                for i,field in enumerate(("low","high")):
                    comparison[store][i]+=prices[store][field]*qty
            other="ali" if s["active"]=="danawa" else "danawa"
            if q and (diff:=q["low"]-prices[other]["high"])>0:
                tips.append(f"{KINDS[k]} 가격을 {STORES[other]} 기준으로 바꾸면 최소 {diff*qty:,}원 줄어듭니다.")
    if budget and slots:
        if low>budget:
            tips.insert(0,f"입력한 금액만으로 예산을 최소 {low-budget:,}원 초과합니다.")
        elif high>budget:
            tips.insert(0,f"가격 범위 상단에서는 예산보다 {high-budget:,}원 더 필요합니다.")
        elif unknown:
            tips.insert(0,f"남은 부품에는 최대 {budget-low:,}원을 배정할 수 있습니다.")
        else:
            tips.insert(0,f"선택한 구성은 예산 안에 들어옵니다. 최대 가격 기준 {budget-high:,}원이 남습니다.")
    if unknown:
        tips.append("가격 미입력 · "+", ".join(unknown))
    return dict(low=low,high=high,unknown=unknown,comparison=comparison,tips=tips,priced=len(slots)-len(unknown))


class Engine:
    def __init__(self,directory:Path | CatalogSource,db_path,offline=False,*,token_dir=None,allow_hardware=True,web=False):
        self.lock=RLock()
        self.offline=offline
        self.web=web
        self.allow_hardware=allow_hardware
        if token_dir is None and str(db_path)!=":memory:":
            token_dir=Path(db_path).parent/"token-usage"
        self.token_budget=TokenBudget(token_dir)
        self.chat_pending={}
        self.db=sqlite3.connect(str(db_path),check_same_thread=False,timeout=5)
        self.db.execute("CREATE TABLE IF NOT EXISTS book(id integer primary key, body text not null)")
        self.db.execute("CREATE TABLE IF NOT EXISTS entries(id integer primary key, model text, body text not null)")
        self.db.execute("CREATE INDEX IF NOT EXISTS model_idx ON entries(model,id)")
        row=self.db.execute("SELECT body FROM book WHERE id=1").fetchone()
        self.doc=json.loads(row[0]) if row else dict(slots={},budget=None,rates={},focus="",extra={})
        estimates.initialize(self.doc)
        self.source=directory if isinstance(directory,CatalogSource) else CatalogSource(directory)
        self.catalog=self.source.create(self.doc["extra"].values())
        for slot in self.doc["slots"].values():
            if slot["part"]["origin"]=="모델 미지정":
                continue
            self.catalog.add(slot["part"])
            slot["part"]=self.catalog.parts[slot["part"]["id"]]
        self.doc.setdefault("profiles",specs.validate([{},{}]))
        self.invoice={}
        self.pending={}
        self.has_key=False if offline else bool(services.api_key())
        from .studio import Studio
        self.studio=Studio(self)

    def close(self):
        with self.lock:
            self.studio.close()
            self.db.close()

    def get(self,k):
        slot=self.doc["slots"].get(k)
        if not slot:
            raise Clarify("견적에서 부품을 먼저 골라 주세요.")
        return slot

    def slot(self,part,shop=""):
        k=part["kind"]
        s=self.doc["slots"].get(k)
        if not s or s["part"]["id"]!=part["id"]:
            if s or part["origin"]!="모델 미지정":
                self.doc["quoteSpecs"].pop(k,None)
            s=dict(kind=k,part=part,prices={},active=part["preferred"],qty=1)
            self.doc["slots"][k]=s
        if shop in STORES and not s["prices"]:
            s["active"]=shop
        self.doc["focus"]=k
        return s

    def history(self,model=None):
        rows=(self.db.execute("SELECT id,body FROM entries WHERE model=? ORDER BY id DESC LIMIT 1",(model,))
              if model else self.db.execute("SELECT id,body FROM entries ORDER BY id DESC LIMIT 150"))
        return [dict(json.loads(body),entry=i) for i,body in rows]

    def state(self):
        parts={}
        slots=[]
        for k in KINDS:
            s=self.doc["slots"].get(k)
            if s:
                parts[k]=p=s["part"]
                recent=self.history(p["id"])
                slots.append(dict(s,part=public(p),last=recent[0] if recent else None))
        invoice=[dict(s,part=public(s["part"])) for s in self.invoice.values()]
        profiles=[dict(p,values=specs.visible(p["values"])) for p in self.doc["profiles"]]
        refs=estimates.current_refs(self.studio,self.doc)
        return dict(estimates=estimates.menu(self.doc),estimateId=self.doc["estimateId"],
                    quoteSpecs=self.doc["quoteSpecs"],estimateDirty=estimates.changed(self.doc),
                    quoteSource=estimates.current_source(self.doc),draftBudget=(self.doc.get("draft") or {}).get("budget"),
                    hasDraft=bool(self.doc.get("draft")),
                    compareRefs=refs,comparePrices=estimates.compare_prices(self.studio,self.doc,refs),
                    kinds=KINDS,dark=self.doc.get("dark",False),schema=specs.SCHEMA,year=specs.YEAR,profiles=profiles,comparison=specs.comparison(profiles,self.catalog),
                    invoice=dict(slots=invoice,totals=totals(invoice,None)),slots=slots,focus=self.doc["focus"],budget=self.doc["budget"],
                    checks=checks(parts,self.catalog),totals=totals(slots,self.doc["budget"]),
                    rates=self.doc["rates"],hasKey=self.has_key,history=self.history(),
                    counts={k:len(d) for k,d in self.catalog.by_kind.items()},
                    directory="data/parts",references=self.catalog.sheet_counts,warnings=self.catalog.warnings[:5])

    def resolve(self,k,query):
        result=self.catalog.resolve(k,query.strip())
        if result["status"]!="exact":
            nonce=secrets.token_urlsafe(20)
            if len(self.pending)>=64:
                self.pending.pop(next(iter(self.pending)))
            self.pending[nonce]=dict(kind=k,query=query.strip(),unlisted=result["status"]=="none")
            result["token"]=nonce
        return result

    def after_local(self,a,p):
        token=p.get("token")
        item=self.pending.get(token)
        if not item or p.get("none") is not True:
            raise Clarify("보유 목록을 먼저 확인하고 ‘이 중에 없음’을 선택하세요.")
        k,q=item["kind"],item["query"]
        if self.catalog.resolve(k,q)["status"]=="exact":
            raise Clarify("보유 자료에 일치하는 모델이 있습니다. 다시 검색하세요.")
        if a=="external":
            self.studio.require_ai(p)
            if "found" not in item:
                from .compat_search import search_part
                item["found"]=search_part(self.studio,k,q)
            return item["found"]
        if a=="confirmExternal":
            if not (r:=item.get("found")) or p.get("verified") is not True:
                raise Clarify("먼저 출처와 모델명을 확인하세요.")
            part=make_part(k,r["name"],{**r["specs"],"summary":r["summary"]},r["sources"][0],
                           "외부 검색 · 사용자 확인",[q],p.get("preferred",""))
            part["sources"]=r["sources"]
        else:
            part=make_part(k,q,prefer=p.get("preferred",""))
        # A better spelling from the web may itself be in the CSV.
        existing=self.catalog.resolve(k,part["name"])
        if existing["status"]=="exact":
            part=self.catalog.parts[existing["items"][0]["id"]]
        else:
            self.doc["extra"][part["id"]]=part
            self.catalog.add(part)
        del self.pending[token]
        return public(part)

    def preview(self,rows):
        if not rows or len(rows)>16:
            raise Clarify("가격은 한 번에 1~16개까지 입력해 주세요.")
        out=[]
        seen=set()
        for row in rows:
            k=row["kind"]
            if k not in KINDS:
                raise Clarify("부품 종류를 확인해 주세요.")
            invoice=row.get("invoice") is True
            slot=None if invoice else self.doc["slots"].get(k)
            part=slot["part"] if slot else generic(k)
            if row.get("model") and not row.get("id"):
                # Only an empty local candidate list permits keeping an unverified name.
                pending=self.pending.get(row.get("unlisted"),{})
                if not (invoice and pending.get("unlisted") and pending["kind"]==k and pending["query"]==row["model"]):
                    raise Clarify("먼저 모델을 확인하세요.")
                part=make_part(k,row["model"])
            if row.get("id"):
                part=self.catalog.parts.get(row["id"])
                if not part or part["kind"]!=k:
                    raise Clarify("선택한 모델을 다시 확인해 주세요.")
                if slot and slot["part"]["id"]!=part["id"]:
                    slot=None
            shop=row.get("shop") or (slot["active"] if slot else part["preferred"])
            qty=slot["qty"] if slot else 1
            item=dict(kind=k,part=part["name"],id=part["id"],shop=shop,qty=qty,missing=False)
            out.append(item)
            try:
                text=(row["text"].strip() or "미정") if invoice else row["text"]
                val=parse_money(text,row.get("currency",""))
                if val.get("shop"):
                    shop=item["shop"]=val["shop"]
                if shop not in STORES or (k,shop) in seen:
                    raise Clarify("같은 부품과 판매처가 중복되었습니다. 최종 금액을 한 번만 입력하세요.")
                seen.add((k,shop))
                if val.get("missing"):
                    if row.get("qty") is not None:
                        if type(row["qty"]) is not int or not 1<=row["qty"]<=999:
                            raise Clarify("수량은 1~999개로 입력하세요.")
                        item["qty"]=row["qty"]
                    item["missing"]=True
                    continue
                currency=val["currency"]
                override=row.get("qty")
                if override is not None and (type(override) is not int or not 1<=override<=999):
                    raise Clarify("수량은 1~999개로 입력하세요.")
                item.update(currency=currency,qty=val["qty"] or override or qty)
                rate=self.doc["rates"].get(currency)
                if currency=="KRW":
                    rate={"rate":"1","source":"원화","date":""}
                if not rate:
                    item["needRate"]=currency
                    raise Clarify(f"{currency} 환율을 입력하거나 원화 결제액을 적어 주세요.")
                item["quote"]=dict(convert(val,rate["rate"]),shop=shop,qty=item["qty"],rateDate=rate["date"],
                                   rateSource=rate["source"])
            except Clarify as exc:
                item["error"]=str(exc)
        return out

    def invoice_slots(self,rows):
        """Prepare an attachment without merging prices or saving models in the quote book."""
        if any(row.get("invoice") is not True for row in rows):
            raise Clarify("첨부한 견적의 품목을 확인하세요.")
        slots={}
        for row,item in zip(rows,self.preview(rows)):
            k=item["kind"]
            if item.get("error"):
                raise Clarify(item["error"])
            if k in slots:
                raise Clarify("같은 종류는 한 모델만 선택하세요.")
            part=self.catalog.parts.get(item["id"])
            if not part:
                part=make_part(k,item["part"]) if row.get("unlisted") else generic(k)
            prices={}
            if not item["missing"]:
                prices[item["shop"]]=dict(item["quote"],date=now())
            slots[k]=dict(kind=k,part=part,qty=item["qty"],active=item["shop"],prices=prices)
        return slots

    def edit_model(self,k,text):
        """Free-form quote lines belong to this estimate, never the parts catalogue."""
        if k not in ("psu","case") or not isinstance(text,str):
            raise Clarify("파워나 케이스의 모델명 또는 규격을 입력하세요.")
        label=" ".join(text.split())
        if label and (len(label)>150 or not norm(label) or "://" in label):
            raise Clarify("모델명 또는 규격을 150자 이내로 입력하세요.")
        slot=self.doc["slots"].get(k)
        edits=self.doc["quoteSpecs"]
        prior=edits.get(k,{})
        original=prior.get("label") or (slot["part"]["name"] if slot and slot["part"]["origin"]!="모델 미지정" else "")
        if label==original:
            return
        # An inline correction keeps the quantity and offers, but a new model
        # must not inherit the previous model's dimensions or electrical limits.
        if slot:
            slot["part"]=generic(k)
        if not label:
            edits.pop(k,None)
            if slot and not slot["prices"] and slot["qty"]==1:
                self.edit("remove",k,{})
            return
        values=dict(prior) if not original or norm(original)==norm(label) else {}
        if k=="psu" and (m:=re.fullmatch(r"([0-9]{2,5})\s*(?:W|와트)?",label,re.I)):
            if not 0<int(m[1])<=10000:
                raise Clarify("파워 용량을 와트 단위로 확인하세요.")
            values["wattage_w"]=str(int(m[1]))
            label=values["wattage_w"]+"W"
        if k=="case" and label.replace(" ","").upper() in specs.CASE_TYPES.split("|"):
            values["type"]=label.replace(" ","").upper()
        self.slot(generic(k))
        edits[k]=dict(values,label=label)

    def edit_line(self,k,p):
        """An inline edit affects one category and its selected seller only."""
        if k not in KINDS:
            raise Clarify("부품 종류를 확인하세요.")
        if "model" in p:
            return self.edit_model(k,p["model"])
        slot=self.doc["slots"].get(k)
        if "qty" in p:
            qty=p["qty"]
            if type(qty) is not int or not 1<=qty<=999:
                raise Clarify("수량은 1~999개로 입력하세요.")
            if slot or qty!=1:
                (slot or self.slot(generic(k)))["qty"]=qty
            return
        text=p["text"].strip()
        item=self.preview([dict(kind=k,text=text or "미정")])[0]
        if item.get("error"):
            raise Clarify(item["error"])
        if item["missing"]:
            if not slot:
                return
            slot["prices"].pop(item["shop"],None)
            if slot["prices"] and slot["active"] not in slot["prices"]:
                slot["active"]=next(iter(slot["prices"]))
            if not slot["prices"] and slot["part"]["origin"]=="모델 미지정" and slot["qty"]==1 and k not in self.doc["quoteSpecs"]:
                self.edit("remove",k,{})
            return
        self.record(slot or self.slot(generic(k),item["shop"]),item["quote"])

    def record(self,s,q):
        k=s["kind"]
        q=dict(q,date=now())
        s["prices"][q["shop"]]=q
        s["active"]=q["shop"]
        s["qty"]=q["qty"]
        self.db.execute("INSERT INTO entries(model,body) VALUES(?,?)",
                        (s["part"]["id"],dumps(dict(kind=k,name=s["part"]["name"],id=s["part"]["id"],quote=q))))

    def dispatch(self,a,p):
        if a.startswith("lab."):
            return self.studio.act(a[4:],p)
        with self.lock:
            if a=="state":
                return self.state()
            k=p.get("kind","")
            if k and k not in KINDS:
                raise Clarify("부품 종류를 확인하세요.")
            if a=="reference":
                return self.catalog.describe_sheet(p["table"])
            if a=="specLookup":
                from .spec_lookup import lookup
                return lookup(self.catalog,k,p.get("query"),p.get("offset",0))
            if a=="browse":
                return self.catalog.browse(k,p["query"],p.get("offset"))
            if a=="resolve":
                return self.resolve(k,p["query"])
            if a=="chatStatus":
                return self.token_budget.status()
            if a in ("chat","chatContinue"):
                if a=="chat":
                    text=str(p.get("text") or "").strip()
                    if not 1<=len(text)<=2500:
                        raise Clarify("질문을 1~2,500자로 입력하세요.")
                    intent=self.studio.act("route",dict(text=text,report=p.get("report"),kind=k))
                    if intent:
                        return dict(type="intent",intent=intent)
                else:
                    text=self.chat_pending.pop(p.get("ticket"),None)
                    if not k or not text:
                        raise Clarify("어떤 부품인지 묻는 상담에서 다시 선택하세요.")
                if re.fullmatch(r"(?:내 |지금 |현재 )?(?:예산|호환성|견적|사양|가격 비교|추천)(?:은|이|이야| 알려줘| 분석| 확인| 분석해줘| 어때| 괜찮아)?[?. ]*",text):
                    return {"type":"analysis"}
                rows=classify(text,k or self.doc["focus"],{j:s["part"] for j,s in self.doc["slots"].items()},
                              self.catalog.infer_kind)
                if rows["type"]=="ask" and a=="chat":
                    ticket=secrets.token_urlsafe(24)
                    self.chat_pending={ticket:text}
                    rows["ticket"]=ticket
                if rows["type"]=="rows":
                    for r in rows["rows"]:
                        if r["model"]:
                            r["match"]=self.resolve(r["kind"],r["model"])
                return rows
            if a=="invoice":
                self.invoice=self.invoice_slots(p["rows"])
                return self.state()
            if a=="preview":
                return self.preview(p["rows"])
            if a=="external":
                return self.after_local(a,p)
            if a=="open":
                if self.offline:
                    raise Clarify("오프라인 테스트 중입니다.")
                if p.get("shop") in STORES:
                    part=self.catalog.parts.get(p.get("id")) or self.doc["slots"].get(k,{}).get("part") or generic(k)
                    if k in ("psu","case") and part["origin"]=="모델 미지정" and (label:=self.doc["quoteSpecs"].get(k,{}).get("label")):
                        part={**part,"name":label}
                    url=shopping(part)[p["shop"]]
                elif p.get("token") in self.pending:
                    url=self.pending[p["token"]]["found"]["sources"][int(p["index"])]
                else:
                    part=self.catalog.parts[p["id"]]
                    urls=part.get("sources") or [part["source"]]
                    index=int(p.get("index",0))
                    if not 0<=index<len(urls):
                        raise Clarify("사양 출처를 다시 선택해 주세요.")
                    url=urls[index]
                return services.browser_link(url)
            if a=="detect":
                if not self.allow_hardware or not self.studio.config["permission"]:
                    raise Clarify("내 PC에서 사양 수집을 허용한 뒤 이용하세요.")
                if self.offline:
                    raise Clarify("오프라인 테스트 중입니다.")
                return [{**item,"match":self.resolve(item["kind"],item["name"])} for item in services.detect()]
            # Line edits change the working quote only. Keep the saved snapshots
            # out of this rollback copy, even when switching shops or quantities.
            memo={}
            if a in ("editLine","qty","activate","remove","budget","choose","quoteSpec"):
                saved=self.doc["estimates"]
                memo[id(saved)]=saved
            old=copy.deepcopy(self.doc,memo)
            try:
                with self.db:
                    result=self.edit(a,k,p)
                    self.db.execute("INSERT OR REPLACE INTO book VALUES (1,?)",(dumps(self.doc),))
                if a=="estimate":
                    return dict(self.state(),estimateNotice=result)
                return result if result is not None else self.state()
            except Exception:
                self.doc=old
                if a in ("manual","confirmExternal") or a=="commit" and any(r.get("unlisted") for r in p.get("rows",[])):
                    self.catalog=self.source.create(self.doc["extra"].values())
                raise

    def edit(self,a,k,p):
        if a in ("manual","confirmExternal"):
            return self.after_local(a,p)
        if a=="estimate":
            return estimates.apply(self.studio,self.doc,p["op"],name=p.get("name",""),key=p.get("id",""),
                                   confirmed=p.get("confirmed") is True,invoice=self.invoice)
        if a=="compareSource":
            estimates.compare_side(self.studio,self.doc,p["index"],p["target"])
            return
        if a=="quoteSpec":
            from .studio import validate_values
            if k not in KINDS:
                raise Clarify("견적 부품을 선택해 주세요.")
            data=validate_values({k:p["values"]}).get(k)
            edits=self.doc["quoteSpecs"]
            if not data:
                edits.pop(k,None)
                return
            slot=self.doc["slots"].get(k)
            if slot and data.get("label"):
                old=edits.get(k,{}).get("label") or (slot["part"]["name"] if slot["part"]["origin"]!="모델 미지정" else "")
                if old and norm(old)!=norm(data["label"]):
                    self.doc["slots"].pop(k)
                    self.slot(generic(k))
            edits[k]=data
            return
        if a=="theme":
            self.doc["dark"]=bool(p["dark"])
        elif a=="profiles":
            next_profiles=specs.validate(p["profiles"])
            for i,profile in enumerate(next_profiles):
                if profile!=self.doc["profiles"][i]:
                    self.doc["compareRefs"][i]=""
            self.doc["profiles"]=next_profiles
        elif a=="choose":
            part=self.catalog.parts[p["id"]]
            if part["kind"]!=k:
                raise Clarify("부품 종류가 일치하지 않습니다.")
            current=self.doc["slots"].get(k)
            if p.get("keepEstimate") is True and current and current["part"]["origin"]=="모델 미지정":
                # Naming an already priced row keeps its quantity and per-seller prices.
                current["part"]=part
                self.doc["quoteSpecs"].pop(k,None)
            self.slot(part,p.get("shop",""))
        elif a=="editLine":
            self.edit_line(k,p)
        elif a=="commit":
            proposals=self.preview(p["rows"])
            if any(r.get("error") for r in proposals):
                raise Clarify("확인이 필요한 금액이 남아 있습니다.")
            for row,item in zip(p["rows"],proposals):
                if row.get("unlisted") and not row.get("id") and row.get("model"):
                    saved=self.after_local("manual",dict(token=row["unlisted"],none=True,preferred=item["shop"]))
                    part=self.catalog.parts[saved["id"]]
                else:
                    part=self.catalog.parts.get(item["id"]) or generic(item["kind"])
                if row.get("invoice") is True:
                    # A fresh line replaces the active offer. Price history stays in entries.
                    self.doc["slots"].pop(item["kind"],None)
                    self.doc["quoteSpecs"].pop(item["kind"],None)
                s=self.slot(part,item["shop"])
                if not item["missing"]:
                    self.record(s,item["quote"])
                elif not s["prices"]:
                    s["qty"]=item["qty"]
        elif a=="budget":
            self.doc["budget"]=budget_value(p["value"])
        elif a=="activate":
            s=self.get(k)
            if p["shop"] not in s["prices"]:
                raise Clarify("선택할 가격을 먼저 입력하세요.")
            s["active"]=p["shop"]
            self.doc["focus"]=k
        elif a=="qty":
            if not 1<=int(p["qty"])<=999 or int(p["qty"])!=p["qty"]:
                raise Clarify("수량은 1~999개만 가능합니다.")
            self.get(k)["qty"]=p["qty"]
        elif a=="remove":
            self.doc["quoteSpecs"].pop(k,None)
            self.doc["slots"].pop(k,None)
            if self.doc["focus"]==k:
                self.doc["focus"]=""
        elif a=="recall":
            e=json.loads(self.db.execute("SELECT body FROM entries WHERE id=?",(int(p["entry"]),)).fetchone()[0])
            existing=self.doc["slots"].get(e["kind"])
            if existing and p.get("priceOnly") is True:
                s=self.slot(existing["part"])
            else:
                part=self.catalog.parts.get(e["id"]) or generic(e["kind"])
                if part["id"]!=e["id"]:
                    raise Clarify("현재 자료에서 모델을 찾지 못했습니다. 부품을 다시 확인하세요.")
                s=self.slot(part)
            q=e["quote"]
            s["qty"],s["active"]=q["qty"],q["shop"]
            s["prices"][q["shop"]]=q
        elif a=="setRate":
            u=p["unit"]
            value=str(p["value"]).replace(",","").strip()
            if u not in CURRENCIES or u=="KRW" or not re.fullmatch(r"\d{1,7}(?:\.\d{1,8})?",value) or not 0.000001<=float(value)<=1000000:
                raise Clarify("외화 1단위당 원화 금액을 입력하세요. 소수점 8자리까지 가능합니다.")
            self.doc["rates"][u]={"rate":value,"date":now()[:10],"source":"직접 입력"}
        elif a=="fx" and not self.offline:
            self.doc["rates"].update(services.ecb_rates())
        elif a=="key" and not self.offline:
            services.configure_key(p["value"].strip())
            self.has_key=bool(services.api_key())
        else:
            raise Clarify("사용할 수 없는 동작입니다.")


class Bridge:
    def __init__(self,engine):
        self._engine=engine

    def call(self,action,payload=None):
        try:
            if self._engine.web:
                if action in ("chat","chatContinue"):
                    raise Clarify("AI 상담에서 질문을 보내세요.")
                if action in ("lab.assist","lab.run","lab.consult"):
                    self._engine.studio.require_ai(payload or {})
            if action=="lab.route":
                raise Clarify("상담 입력창에서 질문을 보내세요.")
            result=self._engine.dispatch(action,payload or {})
            if action=="lab.run" and "report" in result:
                result={**result,"report":public_report(result["report"])}
            elif action in ("lab.get","lab.explain"):
                result=public_report(result)
            return {"ok":True,"data":result}
        except Clarify as e:
            return {"ok":False,"error":str(e)}
        except sqlite3.Error:
            return {"ok":False,"error":"기록을 저장할 수 없습니다. 저장 공간과 다른 실행 창을 확인하세요."}
        except Exception:
            return {"ok":False,"error":"요청을 처리하지 못했습니다. 입력과 연결 상태를 확인해 주세요."}
