"""Conversation log, guarded workspace edits and continuations for the desktop chat."""
import copy
import hashlib
import json
import re
import threading

from . import commands as cmd, documents, specs, estimates, desktop_example, comparison_models
from .analysis import quote_values, route, GAMES
from .game_data import find_game, find_edition
from .catalog import KINDS, norm
from .engine import dumps, now, generic, totals
from .money import Clarify, budget_value
from .studio import uid, validate_values, MODELS


def fingerprint(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False).encode()).hexdigest()


def response(body,view="",**extra):
    return dict(type="action",body=body,view=view,**extra)


def blank():
    return dict(id=uid(),at=now(),title="새 대화",messages=[],focus={})


def write(db,kind,item):
    db.execute("INSERT OR REPLACE INTO studio VALUES(?,?,?,?)",
               (kind,item.get("id","main"),item.get("at",now()),dumps(item)))


def record(thread,body,me=False,**links):
    line=dict(me=me,body=documents.mask(str(body))[:16000],at=now())
    line.update({k:v for k,v in links.items() if v})
    if me and not thread["messages"]:
        thread["title"]=" ".join(line["body"].split())[:46]
    thread["messages"].append(line)
    thread["at"]=line["at"]


def amount(n):
    return f"{n:,}원"


def spec_text(kind,field,value):
    """Show a unit for both numeric fields and strings that already carry their unit."""
    unit=field["unit"]
    value=str(value)
    if kind=="ssd" and unit=="GB":
        value=specs.storage_text(value)
    elif unit and re.fullmatch(r"\d[\d,]*(?:\.\d+)?",value):
        value+=" "+unit
    return field["label"]+" "+value


def summary(book):
    t=totals(list(book["slots"].values()),book.get("budget"))
    if not t["priced"]:return "아직 입력한 가격은 없습니다."
    return "입력한 금액 합계 "+amount(t["low"])+(" ~ "+amount(t["high"]) if t["high"]!=t["low"] else "")


def state(s):
    return dict(book=s.e.doc,manual=s.one("manual","main",{}).get("values",{}),
                saved={x["id"]:x for x in s.rows("saved")},theme=s.config["theme"])


def revision(s):
    snapshot=state(s)
    snapshot["book"]={k:v for k,v in snapshot["book"].items() if k!="extra"}
    return fingerprint([snapshot,s.e.invoice,{k:s.config[k] for k in ("mode","model","live","permission","unlimitedTokens")},s.one("scan","main",{}).get("at")])


def commit(s,old,next_state,entries,undo):
    """Commit the changed records, quote prices and undo token in one SQLite transaction."""
    e=s.e
    settings={**s.config,"theme":next_state["theme"]}
    with e.db:
        if old["book"]!=next_state["book"]:
            e.db.execute("INSERT OR REPLACE INTO book VALUES(1,?)",(dumps(next_state["book"]),))
        if old["theme"]!=next_state["theme"]:write(e.db,"config",settings)
        if old["manual"]!=next_state["manual"]:write(e.db,"manual",dict(values=next_state["manual"]))
        for key,item in next_state["saved"].items():
            if old["saved"].get(key)!=item:write(e.db,"saved",item)
        for key in old["saved"].keys()-next_state["saved"].keys():
            e.db.execute("DELETE FROM studio WHERE kind='saved' AND id=?",(key,))
        for x in entries:
            e.db.execute("INSERT INTO entries(model,body) VALUES(?,?)",(x["id"],dumps(x)))
        write(e.db,"undo",undo)
    e.doc=next_state["book"]
    s.config=settings


def reference(s,book,key):
    if key in (*cmd.TARGETS,"sample1","sample2"):
        return key
    quote=estimates.resolve(book,key)
    saved=[x for x in s.rows("saved") if key in (x["name"],x["id"])]
    if quote and (not saved or key==quote):
        return quote
    if not quote and len(saved)==1:
        return saved[0]["id"]
    raise Clarify("견적 또는 구성 이름을 정확히 한 가지로 지정해 주세요.")


def source(s,book,key,budget=""):
    if key in ("sample1","sample2"):
        profile=cmd.example(s,key,budget)
        comparison_models.complete(s.e.catalog,profile,("gpu","ram","ssd"))
        return profile
    if key in cmd.SIDES:return copy.deepcopy(book["profiles"][int(key=="b")])
    return estimates.profile(s,book,key)


def analyze(s,step,text,search=False):
    target=step.get("target","pc")
    target=reference(s,s.e.doc,target)
    if target in ("sample1","sample2"):
        raise Clarify("비교할 예시를 먼저 만들어 주세요.")
    task=step.get("task")
    if task not in ("game","quote","upgrade","compat"):raise Clarify("분석 종류를 확인해 주세요.")
    opts=route(text) or {}
    item=estimates.lookup(s.e.doc,target) if estimates.named(target) else s.e.doc
    opts.update(kind=task,target=target,question=text,budget=opts.get("budget") or item.get("budget"))
    if task=="game":
        game=opts.get("game") or find_game(str(step.get("game") or ""))
        if game not in GAMES:raise Clarify("확인할 게임 이름을 알려 주세요.")
        opts.update(game=game,edition=find_edition(game,text),purposes=["게임"],resolution=opts.get("resolution") or s.target(target).get("display",{}).get("resolution",""))
    report=s.run({"options":opts,"consent":search},conversation=True)["report"]
    if search and s.e.web:
        report=s.act("explain",dict(id=report["id"],consent=True))
    return response(report.get("explanation") or s.target_label(target)+" · "+report["summary"],reportId=report["id"])


class Assistant:
    def __init__(self,studio):
        self.s=studio
        self.e=studio.e
        self.busy=threading.Lock()
        self.pending=None
        self.model_question=None

    def current(self):
        key=self.s.one("activeChat","main",{}).get("thread")
        thread=self.s.one("dialog",key,{}) if key else {}
        return thread or blank()

    def persist(self,t):
        with self.e.db:
            if t["messages"]:write(self.e.db,"dialog",t)
            write(self.e.db,"activeChat",dict(thread=t["id"]))

    def history(self,p):
        action=p.get("action","list")
        thread=self.current()
        if action=="open":
            thread=self.s.one("dialog",p["id"])
        elif action=="delete":
            if p.get("confirmed") is not True:raise Clarify("삭제할 대화를 확인하세요.")
            self.s.one("dialog",p["id"])
            with self.e.db:
                self.e.db.execute("DELETE FROM studio WHERE kind='dialog' AND id=?",(p["id"],))
                if self.s.one("undo","main",{}).get("thread")==p["id"]:
                    self.e.db.execute("DELETE FROM studio WHERE kind='undo'")
            if thread["id"]==p["id"]:thread=blank()
        elif action=="new":thread=blank()
        elif action!="list":raise Clarify("대화 기록 동작을 확인하세요.")
        if action!="list":
            self.model_question=None
            self.pending=None
            self.s.chat_specs=None
            self.persist(thread)
        undo=self.s.one("undo","main",{})
        if undo.get("thread")==thread["id"] and thread["messages"] and undo.get("after")==fingerprint(state(self.s)):
            thread["messages"][-1]["undoId"]=undo["key"]
        return dict(active=thread["id"],messages=thread["messages"],threads=[
            dict(id=x["id"],title=x["title"],at=x["at"],count=len(x["messages"])) for x in self.s.rows("dialog")])

    def undo(self,t,key=None):
        u=self.s.one("undo","main",{})
        if u.get("thread")!=t["id"] or key and key!=u.get("key"):raise Clarify("이 대화에서 되돌릴 작업이 없습니다.")
        old=state(self.s)
        if fingerprint(old)!=u["after"]:raise Clarify("이후에 직접 수정한 내용이 있어 되돌리지 않았습니다.")
        commit(self.s,old,{**old,**u["before"]},[],{})
        t["focus"]=u["focus"]
        return response("직전 변경을 되돌렸습니다.",u["view"])

    def pause(self,t,request,body,match=None):
        key=uid()
        self.pending=dict(key=key,thread=t["id"],request=request,match=match,revision=revision(self.s))
        return response(body,match=match,actionKey=key)

    def resume(self,t,p):
        item=self.pending
        self.pending=None
        if not item or not item.get("request") or p.get("key")!=item["key"] or item["thread"]!=t["id"] or item["revision"]!=revision(self.s):
            raise Clarify("작업 대상이 달라졌어요. 다시 요청해 주세요.")
        if p.get("cancel") is True:return response("취소했습니다.")
        req=item["request"]
        if match:=item["match"]:
            selected=p.get("selected")
            if selected not in [x["id"] for x in match["items"]]:
                part=self.e.doc["extra"].get(selected)
                if not part or part["kind"]!=match["kind"] or not p.get("manual"):
                    raise Clarify("표시된 후보 중에서 선택해 주세요.")
            req.setdefault("chosen",{})[req["index"]]=selected
        elif p.get("confirmed") is not True:raise Clarify("변경 내용을 확인해 주세요.")
        else:req["confirmed"]=True
        return self.execute(t,req)

    def setting(self,t,req,step):
        key,val=step["key"],step["value"]
        names={"model":"AI 모델","unlimitedTokens":"토큰 사용량 무제한","permission":"시작할 때 사양 수집","live":"실시간 사용량 측정"}
        if key not in names or (key=="model" and val not in MODELS):
            raise Clarify("이 설정은 설정 화면에서 확인해 주세요.")
        if key in ("live","permission","unlimitedTokens") and type(val)!=bool:raise Clarify("켜거나 끌 설정을 확인하세요.")
        if key=="live" and val and not self.s.config["permission"]:
            return response("먼저 설정에서 이 PC의 사양 수집을 허용해 주세요.","settings")
        if self.s.config[key]==val:return response("이미 그렇게 설정되어 있습니다.","settings")
        label=names[key]+" · "+(("켜기" if val else "끄기") if type(val)==bool else str(val))
        if not req.get("confirmed"):
            warning=" API 토큰이 과도하게 사용되어 요금이 늘어날 수 있습니다." if key in ("model","unlimitedTokens") and val is not False else ""
            return self.pause(t,req,label+"\n이 설정을 변경할까요?"+warning)
        self.s.act("configure",{key:val,"confirmUnlimited":True})
        return response("설정을 변경했습니다. "+label,"settings")

    def execute(self,t,req):
        steps=req["steps"]
        text=req["text"]
        s,e=self.s,self.e
        op=steps[0]["op"]
        if len(steps)==1:
            if op=="undo" and not req.get("ai"):return self.undo(t)
            if op=="setting" and steps[0].get("key")!="theme":return self.setting(t,req,steps[0])
            if op=="view" and steps[0]["view"] in cmd.VIEWS:
                view=steps[0]["view"]
                if view=="compare" and specs.comparison(e.doc["profiles"]):
                    return response(cmd.comparison(s,e.doc["profiles"]),view)
                return response("아래에서 바로 열 수 있습니다.",view)
            if op=="analysisTarget":
                key=estimates.resolve(e.doc,steps[0].get("target"))
                item=estimates.lookup(e.doc,key)
                t["focus"]=dict(target=key)
                return response(f"분석 대상으로 ‘{item['name']}’ 견적을 선택했습니다.","analysis",analysisTarget=key)
            if op=="estimateList":
                target=steps[0].get("target")
                key=estimates.resolve(e.doc,target) if target else ""
                if target and not key:raise Clarify("저장한 견적 이름을 확인해 주세요.")
                items=[x for k,x in e.doc["estimates"].items() if not key or k==key]
                if not items:return response("저장한 견적이 없습니다. ‘내 견적’에서 견적을 저장하세요.","quote")
                return response("\n".join(f"{x['name']} · {summary(x)}" for x in items),"quote")
            if op=="analyze":
                result=analyze(s,steps[0],text,req.get("search",False))
                t["focus"]=dict(target=reference(s,e.doc,steps[0].get("target","pc")))
                return result
        old=state(s)
        new=copy.deepcopy(old)
        # Stage edits off the live book. A bad final item must not apply earlier ones.
        staged=copy.copy(e)
        staged.doc=book=new["book"]
        entries=[]
        profiles=book["profiles"]
        changes=[]
        confirm=[]
        focus=dict(t["focus"])
        view=""
        report=None
        models=req.get("models")
        for i,step in enumerate(steps):
            op=step["op"]
            k=step.get("kind")
            target=step.get("target","quote")
            ix=int(target=="b")
            if op in ("price","quantity","part","remove","spec") and k not in KINDS:raise Clarify("부품 종류를 확인해 주세요.")
            if op in ("price","quantity","budget","remove") and target!="quote":raise Clarify("가격과 수량은 내 견적에서만 변경할 수 있습니다.")
            if op=="comparisonModels" and not req.get("ai"):
                models=step
                view="compare"
                continue
            if op=="desktopExample" and not req.get("ai"):
                chosen,skipped=desktop_example.build(e.catalog,new["manual"],step)
                new["manual"].update(validate_values(chosen))
                focus=dict(target="pc",desktop=step["kinds"])
                view="pc"
                changes.append("내 PC에 사용할 예시 구성입니다.")
                for kind,data in chosen.items():
                    label=data.get("label")
                    if not label:
                        label=data.get("wattage_w","")+"W ATX" if kind=="psu" else "ATX 미들타워"
                    changes.append(f"{KINDS[kind]} · {label}")
                if skipped:
                    changes.append("조건에 맞는 모델이 없어 유지 · "+", ".join(skipped))
                confirm.append("내 PC의 직접 입력값을 변경합니다.")
                continue
            if op=="analyze" and i==len(steps)-1:
                report=step
                continue
            if op=="setting" and step["key"]=="theme":
                theme=step["value"]
                new["theme"]=theme
                changes.append({"dark":"다크","light":"라이트","system":"시스템"}[theme]+" 테마")
                view="settings"
                continue
            if op=="save" and step.get("target")=="quote":
                op="estimateSave"
            if op in ("estimateDraft","estimateSource","estimateDiscard"):
                action={"estimateDraft":"draft","estimateSource":"source","estimateDiscard":"discard"}[op]
                if action=="discard":
                    if req.get("ai") or target not in cmd.SIDES or not re.search("삭제|지워",text):
                        raise Clarify("삭제할 비교 구성을 이름으로 알려 주세요.")
                    if (estimates.current_source(book) or {}).get("key")!=target:
                        index=int(target=="b")
                        if book["compareRefs"][index]:
                            raise Clarify("저장한 견적을 이름으로 선택하세요.")
                        changes.append("‘"+profiles[index]["title"]+"’ 비교 구성 삭제")
                        estimates.compare_side(s,book,index,"")
                        confirm.append("사양 비교에서 해당 구성을 비웁니다.")
                        view="compare"
                        continue
                    confirm.append("현재 예시와 사양 비교의 해당 구성을 삭제합니다.")
                if action!="source" or (estimates.current_source(book) or {}).get("key")!=target:
                    changes.append(estimates.apply(s,book,action,key=target,confirmed=True))
                focus=dict(target="quote")
                view="quote"
                continue
            if op in ("estimateNew","estimateSave","estimateLoad","estimateRename","estimateDelete"):
                action=op.removeprefix("estimate").lower()
                name=documents.clean(step.get("name",""),31).strip()
                key=estimates.resolve(book,target)
                if action in ("load","rename","delete") and not key:
                    raise Clarify("저장한 견적 이름을 확인하세요.")
                if action=="save":
                    if step.get("source")=="invoice":
                        action="invoice"
                    elif not name or estimates.resolve(book,name)==book["estimateId"]:
                        key=book["estimateId"]
                        if not key and not name:raise Clarify("저장할 견적 이름을 알려 주세요.")
                    else:
                        key=""
                if action=="delete":
                    confirm.append("저장한 견적을 삭제합니다.")
                elif action=="save" and key and len(steps)>1:
                    confirm.append("수정한 견적을 저장합니다.")
                elif req.get("ai") and action in ("save","rename") and key:
                    confirm.append("저장된 견적을 변경합니다.")
                changes.append(estimates.apply(s,book,action,name=name,key=key,confirmed=True,invoice=e.invoice))
                focus=dict(target="quote")
                view="quote"
                continue
            if op in ("compare","copy"):
                if not models and comparison_models.product_request(desktop_example.compact(text)):
                    models=dict(target="both" if op=="compare" else target,kinds=list(KINDS))
                if op=="compare":
                    keys=[reference(s,book,step[z]) for z in ("left","right")]
                    pair=[source(s,book,key,step.get("budget","") if j else "") for j,key in enumerate(keys)]
                    previous=book["compareRefs"]
                    book["compareRefs"]=[previous[int(key=="b")] if key in cmd.SIDES else
                                         "" if key in ("sample1","sample2") else estimates.ref_for(book,key) for key in keys]
                    if any(x["values"] for x in profiles):confirm.append("기존 비교표 양쪽을 교체합니다.")
                    profiles[:]=specs.validate(pair)
                    if step.get("budget"):changes.append("예산 기준 예시이며 실제 구매 가격은 확인하지 않았습니다.")
                    target="b"
                else:
                    if target not in cmd.SIDES:raise Clarify("비교표의 왼쪽이나 오른쪽을 선택하세요.")
                    if profiles[ix]["values"]:confirm.append(cmd.SIDES[target]+" 구성을 교체합니다.")
                    key=reference(s,book,step["source"])
                    profiles[ix]=specs.validate([source(s,book,key),{}])[0]
                    book["compareRefs"][ix]=(book["compareRefs"][int(key=="b")] if key in cmd.SIDES else
                                              "" if key in ("sample1","sample2") else estimates.ref_for(book,key))
                view="compare"
                focus=dict(target=target)
                continue
            if op=="clear":
                if target=="quote":
                    book.update(slots={},focus="",quoteSpecs={})
                    view="quote"
                    changes.append("내 견적의 모든 품목 삭제")
                elif target in ("both","a","b"):
                    for j in range(2):
                        if target=="both" or ix==j:
                            profiles[j]=specs.validate([{},{}])[j]
                            book["compareRefs"][j]=""
                    changes.append("비교표 "+cmd.SIDES.get(target,"양쪽")+" 비우기")
                    view="compare"
                else:raise Clarify("이 항목은 채팅에서 삭제할 수 없습니다.")
                confirm.append("기존 입력값을 지웁니다.")
                continue
            if op=="save":
                name=documents.clean(step["name"],45).strip()
                if not name:raise Clarify("구성 이름을 알려 주세요.")
                item=dict(id=uid(),name=name,values=source(s,book,reference(s,book,target))["values"],at=now())
                new["saved"][item["id"]]=item
                view="saved"
                changes.append(name+" 구성 저장")
                continue
            if op=="budget":
                n=budget_value(step["value"])
                if not n:raise Clarify("예산을 원화로 알려 주세요.")
                changes.append("예산 "+amount(n))
                book["budget"]=n
                view="quote"
                continue
            if op not in ("spec","part","price","quantity","remove") or target not in ("pc","a","b","quote"):
                raise Clarify("지원하지 않는 작업이 포함되어 있어 변경하지 않았습니다.")
            values=profiles[ix]["values"] if target in cmd.SIDES else new["manual"] if target=="pc" else quote_values(book["slots"].values())
            slot=book["slots"].get(k)
            if target in cmd.SIDES:book["compareRefs"][ix]=""
            focus=dict(target=target,kind=k)
            view="compare" if target in cmd.SIDES else target
            if op=="spec":
                if target=="quote":raise Clarify("견적에는 부품 모델 또는 가격과 수량을 지정하세요.")
                attrs=step["fields"]
                allowed={f["key"]:f for g in specs.SCHEMA if g["kind"]==k for f in g["fields"]}
                if not isinstance(attrs,dict) or not attrs or not set(attrs)<=allowed.keys()-{"label"} or not all(type(v) in (int,float,str) and str(v).strip() for v in attrs.values()):raise Clarify("지원하는 사양 항목을 확인하세요.")
                data=validate_values({k:{**values.get(k,{}),**attrs}})[k]
                if k=="ram" and "total_gb" in attrs and "per_module" not in attrs:
                    data.pop("per_module",None)
                if (target in cmd.SIDES and comparison_models.is_example(profiles[ix],book["compareRefs"][ix])
                        and any(values.get(k,{}).get(a)!=data[a] for a in attrs if a in desktop_example.MATCH[k])):
                    data.pop("label",None)
                values[k]=data
                changes.append(cmd.SIDES.get(target,"내 PC")+" "+KINDS[k]+" "+", ".join(spec_text(k,allowed[a],v) for a,v in attrs.items()))
                if target=="pc":confirm.append("내 PC 직접 입력값을 변경합니다.")
            elif op=="part":
                name=step["model"]
                if name=="@faster":
                    name=cmd.faster(e.catalog,k,values.get(k,{}),values.get("board",{}))
                if chosen:=req.get("chosen",{}).get(i):part=e.catalog.parts[chosen]
                else:
                    match=e.resolve(k,name)
                    if match["status"]!="exact":
                        req["index"]=i
                        return self.pause(t,req,"이 중에 찾는 부품이 있나요?" if match["items"] else name+"의 사양을 검색합니다.",match)
                    part=e.catalog.parts[match["items"][0]["id"]]
                if part["kind"]!=k:raise Clarify("부품 종류가 다릅니다.")
                if target=="quote":
                    if slot and slot["part"]["origin"]=="모델 미지정":
                        slot["part"]=part
                        book["quoteSpecs"].pop(k,None)
                    elif slot and slot["part"]["id"]!=part["id"] and slot["prices"]:
                        confirm.append(slot["part"]["name"]+"의 기존 가격은 이전 가격에 남고 합계에서 빠집니다.")
                    staged.slot(part)
                else:
                    values[k]=cmd.fields(k,part)
                    if target=="pc":confirm.append("내 PC 직접 입력값을 변경합니다.")
                changes.append(cmd.SIDES.get(target,"내 PC" if target=="pc" else "내 견적")+" "+KINDS[k]+" → "+part["name"])
            elif op=="remove":
                if not slot and k not in book["quoteSpecs"]:raise Clarify("해당 부품이 견적에 없습니다.")
                staged.edit("remove",k,{})
                changes.append(KINDS[k]+" 빼기")
                confirm.append("기존 품목을 삭제합니다.")
            elif op=="quantity":
                if type(step["qty"])!=int or not 1<=step["qty"]<=999:raise Clarify("수량은 1~999개로 입력해 주세요.")
                (slot or staged.slot(generic(k)))["qty"]=step["qty"]
                changes.append(KINDS[k]+f' {step["qty"]}개')
            elif op=="price":
                item=staged.preview([dict(kind=k,text=step["value"])])[0]
                if item.get("error"):raise Clarify(item["error"])
                if item["missing"]:raise Clarify("적용할 가격을 알려 주세요.")
                slot=slot or staged.slot(generic(k),item["shop"])
                q=dict(item["quote"],date=now())
                slot["prices"][q["shop"]]=q
                slot.update(qty=q["qty"],active=q["shop"])
                book["focus"]=k
                entries.append(dict(kind=k,name=slot["part"]["name"],id=slot["part"]["id"],quote=q))
                changes.append(KINDS[k]+" 단가 "+amount(q["low"])+(" ~ "+amount(q["high"]) if q["high"]!=q["low"] else ""))
        if not view:raise Clarify("실행할 작업을 확인하지 못했습니다.")
        if req.get("ai") and re.search(r"따로저장|복사본|원본(?:은|을)?(?:유지|그대로)|다른이름으로저장",estimates.key_for(text)):
            originals=old["book"]["estimates"]
            if any(book["estimates"].get(key)!=item for key,item in originals.items()):
                raise Clarify("원본을 변경하지 않았습니다. 복사본에 사용할 새 견적 이름을 알려 주세요.")
        if view=="compare" and models:
            for j,side in enumerate(cmd.SIDES):
                if (not models.get("readOnly") and models["target"] in ("both",side)
                        and comparison_models.is_example(profiles[j],book["compareRefs"][j])):
                    comparison_models.complete(e.catalog,profiles[j],models["kinds"])
            profiles[:]=specs.validate(profiles)
            changes.append(comparison_models.describe(book,models))
            if models["target"] in cmd.SIDES:
                focus=dict(target=models["target"])
        elif view=="compare" and any(x["op"] in ("compare","copy") for x in steps):
            changes.append(cmd.comparison(s,profiles,book))
        if view=="quote" and op not in ("estimateDelete","estimateRename"):changes.append(summary(book))
        if req.get("ai") and any(x["op"] in ("price","budget","quantity") for x in steps):
            confirm.append("해석한 가격과 수량을 확인해 주세요.")
        if req.get("ai") and len(steps)>1 and not confirm:
            confirm.append("여러 작업을 한 번에 반영합니다.")
        body="\n".join(changes)
        if old==new:
            if models:return response(body,view)
            return response("이미 적용된 상태입니다.\n"+body,view)
        if confirm and not req.get("confirmed"):
            return self.pause(t,req,body+"\n"+"\n".join(dict.fromkeys(confirm))+"\n계속할까요?")
        before={key:val for key,val in old.items() if val!=new[key]}
        undo=dict(key=uid(),thread=t["id"],before=before,after=fingerprint(new),focus=t["focus"],view=view)
        commit(s,old,new,entries,undo)
        t["focus"]=focus
        message="반영했습니다.\n"+body
        if op=="desktopExample":
            message=f"내 PC에 예시 부품 {len(chosen)}개를 반영했습니다."
            if skipped:message+=" 변경하지 않은 항목 · "+", ".join(skipped)
        result=response(message,view,undoId=undo["key"])
        if report:
            try:
                analysis=analyze(s,report,text,req.get("search",False))
                result.update(body=result["body"]+"\n"+analysis["body"],reportId=analysis["reportId"])
            except Clarify as err:result["body"]+="\n분석을 마치지 못했습니다. "+str(err)
        return result

    def request(self,t,p):
        from .advice import consult
        e,s=self.e,self.s
        text=p["text"]
        ai=p.get("consent") is True and e.has_key
        if p.get("ticket"):return e.dispatch("chatContinue",p)
        plan=[]
        if not p.get("selected"):
            with e.lock:
                example=comparison_models.followup(text,t) or desktop_example.request(text,t)
                plan=[example] if example else cmd.direct_plan(s,text,t.get("focus",{}),ai)
        generated=False
        if plan is None and ai:
            with e.lock:stamp=revision(s)
            plan=cmd.interpret(s,p,t)
            generated=True
        if plan:
            checked=e.web and not generated and plan[0]["op"] not in ("analyze","undo")
            if checked:
                with e.lock:stamp=revision(s)
                cmd.verify_plan(s,p,t,plan)
            with e.lock:
                if (generated or checked) and revision(s)!=stamp:raise Clarify("작업 중 구성이 바뀌었습니다. 다시 요청해 주세요.")
                return self.execute(t,dict(steps=plan,text=text,ai=generated,search=ai))
        if plan is None and re.search(r"바꿔|변경|입력|수정|설정해|저장해|비워|복사|삭제",text):
            return response("원하는 변경을 한 가지씩 알려 주세요.","settings")
        history=t["messages"]
        prev=next((m["reportId"] for m in reversed(history) if m.get("reportId")),None)
        args={**p,"history":history,"report":p.get("report") or prev,"contextTarget":t.get("focus",{}).get("target"),"priorGame":t.get("gameContext")}
        if ai:return consult(s,args)
        if args["report"] and not s.one("run",args["report"],{}):args["report"]=None
        return e.dispatch("chat",args)

    def continuation(self,t,text):
        item=self.pending
        if not item or not item.get("request") or item["thread"]!=t["id"]:return None
        q=re.sub(r"\s+","",text).strip(".!~")
        args=dict(key=item["key"])
        if q in ("취소","취소해","취소해줘","아니","아니요","그만","하지마","됐어"):
            return self.resume(t,dict(args,cancel=True))
        if match:=item["match"]:
            number=re.fullmatch(r"(\d+|첫|두|세|네)(?:번|번째|번째거|번으로|번으로해줘|번선택)?",q)
            if number:
                n=int(number[1]) if number[1].isdigit() else " 첫두세네".index(number[1])
                if 1<=n<=len(match["items"]):
                    return self.resume(t,dict(args,selected=match["items"][n-1]["id"]))
                return response("목록에 있는 번호를 골라 주세요.",match=match,actionKey=item["key"])
            if q in ("없어","없어요","없음","이중에없음","이중에없어","다아니야"):
                return response("이 제품의 사양을 검색합니다.",match={**match,"status":"none","items":[]},actionKey=item["key"])
        elif q in ("네","예","응","좋아","확인","적용","적용해","적용해줘","진행","진행해","진행해줘","그래"):
            return self.resume(t,dict(args,confirmed=True))
        else:
            req=item["request"]
            steps=req["steps"]
            if (len(steps)==1 and steps[0]["op"] in ("compare","copy")
                    and any(steps[0].get(k) in ("sample1","sample2") for k in ("left","right","source"))):
                models=comparison_models.followup(text,t,pending=True)
                if models and not models["readOnly"]:
                    if item["revision"]!=revision(self.s):
                        self.pending=None
                        raise Clarify("작업 대상이 달라졌어요. 다시 요청해 주세요.")
                    return self.execute(t,dict(req,models=models))
        return None

    def handle(self,action,p):
        if not self.busy.acquire(blocking=action=="chatNote"):raise Clarify("진행 중인 상담이 끝난 뒤 다시 시도하세요.")
        try:
            with self.e.lock:
                if action=="dialogue":return self.history(p)
                if action=="backup":
                    from .portable import backup
                    return backup(self,p)
                t=self.current()
                if action=="chatNote":
                    if p.get("body"):
                        record(t,p["body"],reportId=p.get("reportId"))
                        self.persist(t)
                    return True
                if action=="assist":
                    question=str(p.get("text","")).strip()
                    if "image" in p:
                        self.s.require_ai(p)
                        question=question or "이 사진을 보고 설명해 줘."
                    if not 1<=len(question)<=2500:raise Clarify("질문을 1~2,500자로 입력해 주세요.")
                    p={**p,"text":question}
                    prior=self.model_question
                    self.model_question=None
                    if prior and prior["thread"]==t["id"] and "image" not in p and not p.get("selected"):
                        q=re.sub(r"\s+","",question).strip(".!~")
                        choice=None
                        if q in ("없어","없어요","없음","이중에없음","이중에없어","다아니야"):
                            choice="@none"
                        elif number:=re.fullmatch(r"(\d{1,3})(?:번|번째)?",q):
                            index=int(number[1])-1
                            if 0<=index<len(prior["items"]):choice=prior["items"][index]["id"]
                        if choice:
                            p.update(text=prior["text"],kind=prior["kind"],selected=[*prior["selected"],choice])
                else:
                    question="실행 취소" if p.get("undoId") else "취소" if p.get("cancel") else "적용" if not p.get("selected") else "선택한 부품으로 진행"
            try:
                if action=="assist" and "image" in p:
                    # A photo belongs only to this turn. Never treat its caption as a pending confirmation.
                    from .advice import consult
                    self.pending=None
                    reply=consult(self.s,{**p,"history":t["messages"],"contextTarget":t.get("focus",{}).get("target")})
                elif action=="assist":
                    with self.e.lock:
                        reply=self.continuation(t,question)
                        if reply is None:self.pending=None
                    if reply is None:reply=self.request(t,p)
                else:
                    with self.e.lock:
                        reply=self.undo(t,p["undoId"]) if p.get("undoId") else self.resume(t,p)
            except Clarify as exc:
                reply=response(str(exc))
            except (TypeError,ValueError,KeyError,IndexError,AttributeError):
                reply=response("요청한 항목이나 값을 확인할 수 없습니다. 모델명과 바꿀 값을 알려 주세요.")
            with self.e.lock:
                if action=="assist" and "image" in p:record(t,"[사진] "+question,True)
                elif not p.get("ticket"):record(t,question,True)
                if reply["type"] in ("answer","action"):
                    report=reply.get("report") or {}
                    report_id=reply.get("reportId") or report.get("id")
                    if report_id:
                        options=(report or self.s.one("run",report_id,{})).get("options",{})
                        if estimates.named(options.get("target")):
                            t["focus"]=dict(target=options["target"])
                            reply["analysisTarget"]=options["target"]
                        if options.get("game"):
                            t["gameContext"]={key:options.get(key) for key in ("game","edition","target","kind","resolution","fps")}
                        else:t.pop("gameContext",None)
                    record(t,reply["body"],view=reply.get("view"),reportId=report_id)
                elif reply.get("match"):
                    if reply["type"]=="clarifyModel":
                        self.model_question=dict(thread=t["id"],text=reply["question"],kind=reply["match"]["kind"],
                                                 items=reply["match"]["items"],selected=p.get("selected") or [])
                    record(t,"부품 선택 · "+reply["match"]["query"])
                elif reply.get("type")=="rows":
                    match=next((x["match"] for x in reply["rows"] if x.get("match")),None)
                    record(t,"부품 선택 · "+match["query"] if match else "견적에 반영할 가격을 확인해 주세요.")
                elif reply.get("type")=="budget":
                    record(t,"견적에 반영할 예산을 확인해 주세요.")
                elif reply.get("type")=="ask":
                    record(t,reply["text"])
                self.persist(t)
            return reply
        finally:self.busy.release()
