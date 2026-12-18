"""Workflows persisted in the current web workspace."""
from datetime import datetime,timedelta
import copy
import json
import re
import secrets
import threading
import time

from . import ai_tools, documents, hardware, services, specs, estimates
from .alternatives import prepare_report, requested_kind, requirements
from .analysis import TITLES, PURPOSES, GAMES, route, analyze, quote_values, from_part
from .catalog import KINDS, norm
from .game_data import GAME_MENU, find_game
from .game_ratings import exact, memory_gb
from .conversation import CATEGORY,CAT,catalog_query,infer,priced_part
from .evidence import GUIDES
from .engine import dumps,now,KST
from .money import Clarify,budget_value,clean

MODELS=["gpt-6-luna","gpt-6.2-sol","gpt-6.3-astra"]


def uid():
    return secrets.token_hex(10)


def validate_values(data):
    profile=specs.validate([{"values":data},{}])[0]["values"]
    for k,v in profile.items():
        for key,val in v.items():
            if key in ("wattage_w","length_mm","max_gpu_length_mm","max_cooler_mm","height_mm","radiator_mm","rated_tdp_w","power_limit"):
                n=specs.number(val,"mm" if key.endswith("_mm") else "W")
                if n is None or not 0<n<=10000:
                    raise Clarify("출력과 길이는 0보다 크고 10,000 이하인 숫자로 입력하세요.")
    return profile


class Studio:
    def __init__(self,e):
        self.e=e
        self.db=e.db
        self.db.execute("CREATE TABLE IF NOT EXISTS studio(kind TEXT, id TEXT, at TEXT, body TEXT, PRIMARY KEY(kind,id))")
        self.db.execute("CREATE INDEX IF NOT EXISTS studio_timeline ON studio(kind,at)")
        self._summaries={"run":{}, "session":{}}
        self.config={"permission":None,"mode":"ai","theme":"dark" if e.doc.get("dark") else "system",
                     "retention":90,"model":MODELS[0],"live":False,"unlimitedTokens":False,"tokens":0,"requests":0,"usage":{}}
        self.config.update(self.one("config","main",{}))
        self.config["mode"]="ai"  # Migrate older profiles without changing keys or usage.
        self.monitor=hardware.Monitor(self.queue_sample)
        self.samples=[]
        self.preview=None
        self.preview_kind=""
        self.chat_searches={}
        self.chat_specs=None
        from .assistant import Assistant
        self.assistant=Assistant(self)
        if not e.allow_hardware:
            self.config.update(permission=False,live=False)
        if not e.offline and self.config["permission"] and self.config["live"]:
            self.monitor.start()
        self.purge()

    def purge(self):
        with self.db:
            for kind,days in (("run",self.config["retention"]),("waiting",7)):
                cutoff=(datetime.now(KST)-timedelta(days=days)).isoformat()
                self.db.execute("DELETE FROM studio WHERE kind=? AND at<?",(kind,cutoff))

        self._summaries["run"].clear()

    def queue_sample(self,row):
        self.samples.append(row)

    def flush(self):
        while self.samples:
            x=self.samples.pop(0)
            self.put("session",dict(x,id=uid(),at=now()))

    def close(self):
        self.monitor.close()
        self.flush()

    def put(self,kind,item):
        with self.db:
            key=item.get("id","main")
            self.db.execute("INSERT OR REPLACE INTO studio VALUES(?,?,?,?)",(kind,key,item.get("at",now()),dumps(item)))
        if kind in self._summaries:
            self._summaries[kind].pop(key,None)

    @staticmethod
    def read_item(kind,body):
        item=json.loads(body)
        if "values" in item:
            item["values"]=specs.visible(item["values"])
        options=item.get("options",{})
        if "changes" in options:
            options["changes"]=specs.visible(options["changes"])
        return prepare_report(item) if kind=="run" else item

    def one(self,kind,key,default=None):
        row=self.db.execute("SELECT body FROM studio WHERE kind=? AND id=?",(kind,key)).fetchone()
        if row:
            return self.read_item(kind,row[0])
        if default is not None:
            return default
        raise Clarify("기록을 찾지 못했습니다. 목록을 새로고침하세요.")

    def rows(self,kind):
        return [self.read_item(kind,x[0]) for x in self.db.execute("SELECT body FROM studio WHERE kind=? ORDER BY at DESC,rowid DESC",(kind,))]

    def delete(self,kind,key):
        if kind not in ("session","run","saved","waiting","scan","manual"):
            raise Clarify("삭제할 수 없는 항목입니다.")
        with self.db:
            self.db.execute("DELETE FROM studio WHERE kind=? AND id=?",(kind,key))
        if kind in self._summaries:
            self._summaries[kind].pop(key,None)

    def with_specs(self,k,d):
        label=d.get("label","")
        if k not in KINDS or len(label)>150 or not norm(label):
            return d
        # Model enrichment must never overwrite an observed or manually supplied value.
        item=exact(self.e.catalog,k,label,memory_gb(d.get("vram_gb")))
        if not item:
            return d
        part=from_part(item)
        if k=="gpu" and part.get("vram_gb") and not d.get("vram_gb"):
            part["_vram_catalog"]="1"
        return {**part,**d}

    def machine(self):
        scan=self.one("scan","main",{})
        manual=self.one("manual","main",{}).get("values",{})
        values=copy.deepcopy(scan.get("values",{}))
        # Pre-0.2.2 scans chose an arbitrary first disk. Only the volume is reliable
        # until a new consented scan links C: to its physical drive.
        if "mainDrive" not in scan and "ssd" in values:
            volume=next((v for v in scan.get("drives",[]) if v["letter"].upper()=="C:"),{})
            values["ssd"]={k:str(volume[f]) for k,f in (("capacity_gb","gb"),("free","free")) if f in volume}
            scan["values"]["ssd"]=values["ssd"].copy()
        for k,d in manual.items():
            if k in KINDS and d.get("label") and norm(d["label"])!=norm(values.get(k,{}).get("label","")):
                values[k]={}
                if k=="gpu":
                    adapters=[a for a in scan.get("gpuAdapters",[]) if norm(a["label"])==norm(d["label"])]
                    if len(adapters)==1:
                        values[k]={f:adapters[0][f] for f in ("type","driver","vram_gb") if f in adapters[0]}
            values.setdefault(k,{}).update(d)
        for k,d in values.items():
            values[k]=self.with_specs(k,d)
        return dict(scan=scan,manual=manual,values=values)

    def target(self,key):
        if key=="pc":
            return self.machine()["values"]
        if key in ("a","b"):
            return copy.deepcopy(specs.visible(self.e.doc["profiles"][int(key=="b")]["values"]))
        if key=="invoice":
            return quote_values(self.e.invoice.values())
        if key=="quote" or estimates.snapshot(key):
            return estimates.values(self,self.e.doc,key)
        return self.one("saved",key)["values"]

    def target_label(self,key):
        if key in ("a","b"):
            profile=self.e.doc["profiles"][int(key=="b")]
            return profile["title"]
        if estimates.snapshot(key):
            return estimates.lookup(self.e.doc,key)["name"]
        if key=="invoice":
            return "첨부한 견적서"
        if key in ("pc","quote"):
            return "현재 PC" if key=="pc" else estimates.working_title(self.e.doc)
        return "저장한 구성 · "+self.one("saved",key)["name"]

    def summaries(self,kind):
        # Keep only the list fields. Full reports (including legacy verdict
        # upgrades) and monitoring series are decoded once per changed row.
        cache=self._summaries[kind]
        columns="id,rowid" if cache else "id,rowid,body"
        rows=self.db.execute(f"SELECT {columns} FROM studio WHERE kind=? ORDER BY at DESC,rowid DESC",(kind,))
        current={}
        for row in rows:
            key,version=row[:2]
            previous=cache.get(key)
            if previous and previous[0]==version:
                current[key]=previous
                continue
            item=self.read_item(kind,row[2]) if len(row)==3 else self.one(kind,key)
            if kind=="run":
                data={k:item[k] for k in ("at","id","title","kind","summary","tokens")}
                data["recorded"]=bool(item.get("explanation"))
            else:
                data={k:v for k,v in item.items() if k!="series"}
            current[key]=(version,data)
        self._summaries[kind]=current
        return [copy.deepcopy(data) for _,data in current.values()]

    def status(self):
        self.flush()
        sessions=self.summaries("session")
        history=self.summaries("run")
        inventory={k:v.copy() for k,v in self.e.catalog.inventory.items()}
        return dict(**self.machine(),config=self.config,models=MODELS,games=list(GAMES),gameMenu=GAME_MENU,sessions=sessions,
                    saved=self.rows("saved"),history=history,waiting=self.rows("waiting"),inventory=inventory,
                    knowledge=len(GUIDES))

    def usage(self,feature):
        def charge(tokens):
            with self.e.lock:
                self.config["tokens"]+=tokens
                self.config["requests"]+=1
                row=self.config["usage"].setdefault(feature,{"requests":0,"tokens":0})
                row["tokens"]+=tokens
                row["requests"]+=1
                self.put("config",self.config)
        return services.measure(charge,self.e.token_budget,unlimited=self.config["unlimitedTokens"] is True)

    def build_question(self,p):
        """Resolve PSU and case questions locally before considering a product search."""
        text=p["text"]
        q=re.sub(r"\s+","",clean(text))
        ident=p.get("report")
        previous=self.chat_specs
        self.chat_specs=None
        if re.search(r"가격|시세|최저가|구매링크|몇원|만원|미정|예산|원대|\d원|견적(?:서)?(?:분석|평가|검토)",q):
            return None
        kinds=[k for k in ("psu","case") if re.search(CATEGORY[k],q)]
        other=infer(text) or any(re.search(pat,q) for k,pat in CATEGORY.items() if k not in ("psu","case"))
        if not kinds and other:
            return None
        if not kinds and p.get("kind") in ("psu","case"):
            kinds=[p["kind"]]
        explicit=re.search(r"제품|상품|모델|품번|다나와|구체적|실제부품|살만한|상위[123]|top[123]|[세3]개|뭘사|뭐사|뭐살|어떤거사",q)
        negative=re.search(r"(?:제품|모델|상품)(?:은|는)?말고|(?:추천|검색|찾아|말해|알려|보여|골라|뽑아)(?:하지)?(?:말|마)|(?:사양|스펙|규격)만",q)
        watt=re.search(r"(?<!\d)(\d{3,4})(?:w|와트)",q)
        tower=re.search(r"빅타워|미들타워|미니타워|슬림|sff",q)
        board=re.search(r"micro-?atx|m-?atx|mini-?itx|e-?atx|atx",q)
        ask=re.search(r"필요|규격|사양|스펙|몇와트|몇w|얼마나|크기|공간|높이|길이|정격|용량|출력|사이즈|어떤|추천|알려|맞는|골라|뭐가|충분|어때|어떻게",q)
        if not kinds:
            if not (previous and previous[0]==ident and explicit and not negative):
                return None
            choices=previous[1]
        else:
            if not ask and not explicit and not re.fullmatch(r"(?:파워|케이스|psu|case)(?:는|은)?\??",q):
                return None
            if re.search(r"\d{3,}(?!\d|w|와트|mm)",q):
                return None  # Named components still go through local model matching.
            if ident and "내pc" not in q and "견적" not in q:
                v=self.one("run",ident)["values"]
            else:
                v=self.target("quote" if "견적" in q else "pc")
                if not v and "내pc" not in q and "견적" not in q:
                    v=self.target("quote")
            form=""
            if board and "case" in kinds and not v.get("board",{}).get("form_factor"):
                name=board[0].replace("-","")
                form={"matx":"M-ATX","microatx":"M-ATX","miniitx":"Mini-ITX","eatx":"E-ATX"}.get(name,"ATX")
            requested_watt=int(watt[1]) if watt and (explicit or re.search("추천|골라|찾아",q)) else 0
            specs=requirements(v,requested_watt,tower[0].upper() if tower else "",form)
            choices=[x for x in specs if x["kind"] in kinds]
            if not choices:
                return dict(kind="specs",choices=[],message="노트북은 해당 모델의 전원 어댑터와 전용 본체 규격을 확인하세요.")
        self.chat_specs=(ident,choices)
        wants_product=not negative and (explicit or ((watt or tower or board) and re.search("추천|골라|찾아",q)))
        if wants_product:
            valid=[x for x in choices if (x["limits"].get("wattage") if x["kind"]=="psu" else x["criteria"])]
            if valid:
                return self.product_offer(ident,valid)
            return dict(kind="specs",choices=choices,message="제품을 찾으려면 아래 정보를 먼저 알려 주세요.")
        return dict(kind="specs",choices=choices)

    def product_offer(self,report_id,choices):
        ticket=uid()
        if len(self.chat_searches)>=16:
            self.chat_searches.pop(next(iter(self.chat_searches)))
        self.chat_searches[ticket]=(report_id,choices)
        return dict(kind="products",choices=choices,ticket=ticket)

    def offer(self,text,report_id):
        kind=requested_kind(text)
        if kind is None:
            return None
        if not report_id:
            return dict(kind="products",choices=[],message="먼저 업그레이드나 호환성 분석에서 대체 사양을 확인해 주세요.")
        with self.e.lock:
            report=self.one("run",report_id)
            options=report.get("alternatives",[])+report.get("requirements",[])
            choices=[x for x in options if x["criteria"] and (not kind or x["kind"]==kind)
                     and (x["kind"]!="psu" or x["limits"].get("wattage"))]
            if not choices:
                return dict(kind="products",choices=[],message="이 분석에는 해당 부품의 검색 조건이 없습니다. 부품 사양을 보완해 다시 분석해 주세요.")
            return self.product_offer(report_id,choices)

    def search_products(self,p):
        self.require_ai(p)
        with self.e.lock:
            item=self.chat_searches.pop(p.get("ticket"),None)
            if not item:
                raise Clarify("상담에서 제품 추천을 다시 요청해 주세요.")
            ident,choices=item
            if ident:
                self.one("run",ident)
            spec=next((x for x in choices if x["kind"]==p.get("kind")),None)
            if not spec:
                raise Clarify("제시된 사양에서 부품을 선택하세요.")
        with self.usage("다나와 검색"):
            products=ai_tools.danawa(spec,self.config["model"])
        return dict(products=products,spec=spec)

    def require_ai(self,p):
        if self.e.offline or not self.e.has_key:
            raise Clarify("설정에서 OpenAI API 키를 등록해 주세요.")
        if p.get("consent") is not True:
            raise Clarify("AI에 보낼 정보를 확인하고 전송해 주세요.")

    @staticmethod
    def add_answer(r,answer,cost,model,title,elapsed):
        r["tokens"]+=cost
        r["calls"]+=1
        r["explanation"]=documents.mask(answer)
        r["events"].append(dict(title=title,state="완료",tool=model,ms=elapsed))

    def record_answer(self,ident,answer,cost,model,title,elapsed):
        with self.e.lock:
            r=self.one("run",ident)
            self.add_answer(r,answer,cost,model,title,elapsed)
            self.put("run",r)
            return r

    def run(self,p,*,conversation=False):
        o=copy.deepcopy(p["options"])
        ident=o.get("id")
        if ident:
            original=self.one("waiting",ident)
            o={**original["options"],**o}
        else:
            ident=uid()
        kind=o["kind"]
        if kind=="quote":
            o.setdefault("target","quote")
        if kind not in TITLES or o.get("target") is None:
            raise Clarify("분석 종류와 대상 구성을 확인하세요.")
        o["question"]=documents.mask(o.get("question","")[:650])
        if kind=="compat" or kind=="guide" or (kind!="game" and "게임" not in o.get("purposes",[])):
            o["game"]=""
        o["purposes"]=[z for z in o.get("purposes",[]) if z in PURPOSES]
        if o.get("game") and o["game"] not in GAMES:
            name=documents.clean(o["game"],80).strip()
            o["game"]=find_game(name) or (name if self.e.web and name and "[가림]" not in name else "")
        if o.get("game") in GAMES:
            o["edition"]=GAMES[o["game"]].edition(o.get("edition",""))
        else:
            o.pop("edition",None)
        if kind=="game" and not o["purposes"]:
            o["purposes"]=["게임"]
        if not conversation and not o.get("skip"):
            need=[]
            if kind=="upgrade" and not o["purposes"]:
                need.append("사용 목적")
            if kind=="game" or "게임" in o["purposes"] and kind=="upgrade" and o.get("strategy") not in ("CPU만 교체","신규와 비교"):
                if not o.get("game"):
                    need.append("게임")
                if not o.get("resolution") or not o.get("fps"):
                    need.append("해상도와 목표 FPS")
            if need:
                item=dict(id=ident,at=now(),options=o,need=need)
                self.put("waiting",item)
                return {"waiting":item}
        if kind=="game" and not o.get("game"):
            raise Clarify("제공된 게임 중 비교할 게임을 선택하세요.")
        if not o.get("game"):
            o["game"]=""
        o["fps"]=int(o.get("fps") or 0)
        if not 0<=o["fps"]<=1000:
            raise Clarify("목표 FPS를 확인하세요.")
        o["resolution"]=o.get("resolution") or "해상도 미정"
        selected=estimates.lookup(self.e.doc,o["target"]) if estimates.snapshot(o["target"]) else None
        if selected and not o.get("budget"):
            o["budget"]=selected["budget"]
        for key in ("budget","declared"):
            value=o.get(key)
            if kind=="quote" and (str(value).strip() in ("미정","모름","미입력") or key=="declared" and not selected and o["target"] not in ("quote","invoice")):
                value=None
            o[key]=budget_value(value) if value else None
        v=self.target(o["target"])
        o["targetLabel"]=self.target_label(o["target"])
        if kind=="quote" and not selected and o["target"] not in ("pc","quote","invoice"):
            v={k:self.with_specs(k,d) for k,d in v.items()}
        if o.get("changes"):
            for k,d in validate_values(o["changes"]).items():
                changed=copy.deepcopy(v.get(k,{}))
                if "label" in o["changes"][k] and norm(d.get("label",""))!=norm(changed.get("label","")):
                    changed={}
                if k=="gpu" and "vram_gb" in d and d["vram_gb"]!=changed.get("vram_gb"):
                    if changed.get("_grade"):
                        changed={key:changed[key] for key in ("label","driver","type") if key in changed}
                    changed.pop("_vram_catalog",None)
                allowed=next(g for g in specs.SCHEMA if g["kind"]==k)
                for f in allowed["fields"]:
                    if f["key"] in o["changes"][k] and f["key"] not in d:
                        changed.pop(f["key"],None)
                updated={**changed,**d}
                v[k]=self.with_specs(k,updated) if kind=="quote" or k in ("gpu","cpu") else updated
                v[k]["_source"]="검사용 입력"
            o.pop("changes",None)
        if kind=="quote" and not conversation:
            if not v:
                raise Clarify("견적을 첨부하거나 사양을 한 가지 이상 입력해 주세요.")
            source=self.e.invoice if o["target"]=="invoice" else (selected or self.e.doc)["slots"]
            placeholders=all(d.get("_source")=="가격만 입력" for d in v.values())
            if placeholders and not o["declared"] and not any(s["prices"] for s in source.values()):
                raise Clarify("견적서에서 부품명, 사양, 가격 중 하나만 입력해 주세요.")
        usage=self.one("session",o["session"]) if o.get("session") else None
        lookup=None
        if kind in ("compat","quote","upgrade","game"):
            # Compare a snapshot. Neither local enrichment nor search writes into the active PC or quote.
            v=copy.deepcopy(v)
            for k,d in list(v.items()):
                if k not in KINDS or d.get("_source")=="가격만 입력":
                    continue
                full=self.with_specs(k,d)
                if "_grade" not in d:
                    full.pop("_grade",None)
                v[k]=full
            if p.get("consent") is True and self.e.has_key and not self.e.offline:
                from . import compat_search
                lookup=compat_search.supplement(self,v,o.get("noBios",False),task=kind if self.e.web else "")
        result=analyze(self.e,o,v,usage,ident,now())
        if lookup:
            compat_search.annotate(result,lookup)
        if o.get("skip"):
            result["notes"].append("입력하지 않은 조건은 가정하지 않고 해당 분석을 생략했습니다.")
        if o.get("id"):
            result["events"].insert(0,dict(title="추가 정보 확인 후 재개",tool="resume_run",state="완료",ms=0))
        if self.e.web and not conversation:
            self.explain(result)
        self.put("run",result)
        self.delete("waiting",ident)
        return {"report":result}

    def explain(self,report):
        start=time.perf_counter()
        quote=report["kind"]=="quote"
        model=self.config["model"]
        with self.usage("견적 평가" if quote else "분석 설명"):
            payload=documents.ai_input(report)
            payload["게임 조건"]={k:documents.clean(report["options"].get(k,"")) for k in ("game","resolution","fps")}
            payload["구성 사양"]=documents.hardware(report["values"])
            answer,cost=documents.completion(dumps(payload),model,quote=quote,search=documents.need_search(report))
        self.add_answer(report,answer,cost,model,"AI 견적 평가" if quote else "AI 설명",round((time.perf_counter()-start)*1000))

    def act(self,a,p):
        if a in ("assist","actOnChat","dialogue","chatNote","backup"):
            return self.assistant.handle(a,p)
        if not self.e.allow_hardware and (a in ("scan","metrics","start","stop") or
                (a=="configure" and (p.get("permission") or p.get("live")))):
            raise Clarify("자동 수집과 실시간 측정은 이 PC에서 Windows용 웹 서버를 실행할 때 사용할 수 있습니다.")
        if a=="metrics":
            return self.monitor.read()
        if a=="scan":
            if not self.config["permission"] or self.e.offline:
                raise Clarify("내 PC 수집에 먼저 동의해 주세요.")
            snap=hardware.scan()
            with self.e.lock:
                if self.config["permission"]:
                    self.put("scan",dict(snap,at=now()))
                return self.status()
        if a=="saveFile":
            from .webfiles import Download
            with self.e.lock:
                r=self.one("run",p["id"])
            fmt=p["format"]
            if fmt not in ("pdf","json","csv"):
                raise Clarify("저장 형식을 확인하세요.")
            return Download(f"PC-Insight-{r['at'][:10]}-{r['id'][:5]}.{fmt}",documents.export(r,fmt))
        if a=="prepare":
            self.preview=None
            self.preview_kind=""
            result=documents.attachment(p)
            self.preview_kind="power" if p.get("purpose")=="power" else "quote"
            if self.preview_kind=="power" and not result.get("preview"):
                raise Clarify("파워 라벨 사진을 선택해 주세요.")
            self.preview=result.get("preview")
            return result
        if a=="extract":
            return documents.extract(p["text"])
        if a=="consult":
            from .advice import consult
            return consult(self,p)
        if a=="route":
            with self.e.lock:
                if answer:=self.build_question(p):
                    return answer
            if p.get("report") and re.search(r"대체\s*(사양|규격|스펙)|(?:사양|규격|스펙)만",p["text"]):
                if not re.search(r"(제품|모델|상품|부품).*(추천|찾아|검색|골라)",p["text"]):
                    with self.e.lock:
                        recent=self.one("run",p["report"])
                    return dict(kind="specs",choices=recent.get("alternatives",[]))
            if offer:=self.offer(p["text"],p.get("report")):
                return offer
            intent=route(p["text"])
            if intent and (intent["kind"] in ("guide","compat") or intent["game"]):
                # A game abbreviation can be part of a model number (e.g. CS2241).
                query=CAT.sub("",p["text"].strip(),count=1).strip(" :")
                lookup=self.e.catalog.infer_kind
                if catalog_query(query,lookup) or (intent["game"] and priced_part(query,lookup)):
                    return None
                if intent["kind"]=="guide" and infer(query) and re.search(r"\d{3,}",query):
                    return None
            return intent
        if a=="aiTest":
            self.require_ai(p)
            services.request("https://api.openai.com/v1/models/"+self.config["model"],token=services.api_key())
            return True
        if a=="products":
            return self.search_products(p)
        if a=="productLink":
            code=ai_tools.product_code(p.get("url"))
            if not code or self.e.offline:
                raise Clarify("다나와 출처를 열 수 없습니다.")
            return services.browser_link("https://prod.danawa.com/info/?pcode="+code)
        if a in ("vision","powerLabel"):
            self.require_ai(p)
            power=a=="powerLabel"
            with self.e.lock:
                if not self.preview or self.preview_kind!=("power" if power else "quote"):
                    raise Clarify("이미지를 다시 첨부하세요.")
                image=self.preview
                self.preview=None
            with self.usage("파워 라벨" if power else "견적 이미지"):
                if power:
                    return ai_tools.power_label(image,self.config["model"])
                txt,_=documents.completion([dict(role="user",content=[dict(type="input_image",image_url=image)])],self.config["model"],True)
                return txt
        if a=="compare":
            from .compat_search import supplement
            self.require_ai(p)
            with self.e.lock:
                profiles=copy.deepcopy(self.e.doc["profiles"])
                sources=[]
                inputs=[]
                for profile in profiles:
                    values={k:self.with_specs(k,d) for k,d in profile["values"].items()}
                    found=supplement(self,values,False,task="draft") or {}
                    sources.extend(found.get("sources",{}).values())
                    inputs.append(dict(name=documents.clean(profile["title"]),values=documents.hardware(values)))
                    profile["values"]=validate_values(values)
                rows=specs.comparison(profiles,self.e.catalog)
                prices=estimates.compare_prices(self,self.e.doc,estimates.current_refs(self,self.e.doc))
                payload=dict(구성=inputs,가격=prices,요청="두 구성을 용도별로 비교하고 어떤 쪽이 왜 유리한지 수치와 함께 간결하게 설명하세요. 한쪽에만 적힌 항목은 성능 우열을 단정하지 마세요.")
                with self.usage("사양 비교"):
                    answer,_=documents.completion(dumps(payload),self.config["model"],search="auto")
                return dict(rows=rows,answer=documents.mask(answer),sources=list(dict.fromkeys(sources)))
        if a=="enrich":
            from .compat_search import enrich
            with self.e.lock:
                return enrich(self,p)
        if a=="explain":
            self.require_ai(p)
            with self.e.lock:
                r=self.one("run",p["id"])
                self.explain(r)
                self.put("run",r)
                return r
        with self.e.lock:
            self.flush()
            if a=="status":
                return self.status()
            if a=="configure":
                if any(type(p[k])!=bool for k in ("permission","live") if k in p):
                    raise Clarify("수집 설정을 확인하세요.")
                proposed={**self.config,**{k:v for k,v in p.items() if k in {"mode","theme","retention","permission","model","live"}}}
                if "unlimitedTokens" in p:
                    if not isinstance(p["unlimitedTokens"],bool):
                        raise Clarify("토큰 사용량 설정을 확인하세요.")
                    if p["unlimitedTokens"] and not self.config["unlimitedTokens"] and p.get("confirmUnlimited") is not True:
                        raise Clarify("무제한 사용으로 API 요금이 늘어날 수 있습니다. 경고를 확인해 주세요.")
                    proposed["unlimitedTokens"]=p["unlimitedTokens"]
                if proposed["mode"]!="ai" or proposed["theme"] not in ("light","dark","system") or proposed["model"] not in MODELS or proposed["retention"] not in (30,90,180,365):
                    raise Clarify("설정값을 확인하세요.")
                if proposed["permission"] is not True:
                    proposed["live"]=False
                if proposed["live"] is True and not self.e.offline:
                    self.monitor.start()
                else:
                    self.monitor.close()
                self.put("config",proposed)
                self.config=proposed
                self.purge()
            elif a=="start":
                self.monitor.begin(documents.mask(p["label"]),int(p["minutes"]))
            elif a=="stop":
                self.monitor.finish()
            elif a=="manual":
                self.put("manual",{"values":validate_values(p["values"])})
            elif a=="save":
                name=documents.mask(p["name"].strip())[:45]
                if not name:
                    raise Clarify("구성 이름을 입력하세요.")
                self.put("saved",dict(name=name,id=uid(),at=now(),values=self.target(p["target"])))
            elif a=="apply":
                j=0 if p["slot"]=="a" else 1
                item=self.one("saved",p["id"])
                profiles=copy.deepcopy(self.e.doc["profiles"])
                profiles[j]={"title":item["name"],"values":item["values"]}
                self.e.dispatch("profiles",dict(profiles=profiles))
            elif a=="delete":
                if p.get("confirmed") is not True:
                    raise Clarify("삭제할 기록을 확인하세요.")
                self.delete(p["kind"],p["id"])
            elif a=="run":
                return self.run(p)
            elif a=="get":
                return self.one("run",p["id"])
            elif a=="payload":
                return documents.ai_input(self.one("run",p["id"]))
            elif a=="source":
                if not self.e.offline and p["name"] in GAMES:
                    links=GAMES[p["name"]].links(p.get("edition",""))
                    index=p.get("index",0)
                    if type(index) is int and 0<=index<len(links):
                        return services.browser_link(links[index])
                raise Clarify("브라우저를 열 수 없습니다.")
            elif a=="discard":
                if self.preview_kind==p.get("purpose","quote"):
                    self.preview=None
                    self.preview_kind=""
                return True
            elif a=="values":
                return self.target(p["target"])
            else:
                raise Clarify("동작을 확인하세요.")
            return self.status()
