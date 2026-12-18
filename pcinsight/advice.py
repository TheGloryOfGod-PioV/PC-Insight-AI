"""Chat answers use the current build, short conversation context and local checks."""
import json
import re
import time

from . import documents, estimates
from .alternatives import public_report
from .analysis import from_part, route
from .game_data import GAMES, find_edition, game_names
from .evidence import compare_game
from .conversation import CAT, PRICE, infer
from .money import Clarify, parse_money
from .documents import clean, hardware


def turns(history,*,limit=6):
    if not isinstance(history,list):
        return []
    return [{"역할":"사용자" if m.get("me") is True else "상담","내용":clean(m["body"],350)}
            for m in history[-limit:] if isinstance(m,dict) and isinstance(m.get("body"),str)]


def is_price(text):
    if re.fullmatch(r"(?:총\s*)?예산(?:은|이|을)?\s*(?:설정|변경)?[.?! ]*",text):
        return True
    try:
        parse_money(text)
        return True
    except Clarify:
        return False


QUESTION=re.compile(r"[?？]|가능|어때|어떤|뭐|왜|추천|설명|알려|어떻|어떡|어떻게|괜찮|좋을|좋아|적당|낫나|충분|돌아|돌릴|될까|맞아|맞을|쓸까|호환|비교|문제|이유|필요|부족|차이|나아|사양|스펙|분석|확인해|평가|성능|느려|빠르|업글|업그레이드|병목")
FOLLOWUP=re.compile(r"그럼|그러면|그거|거기|그건|그렇게|아까|방금|위에|그대로|이거|이건|이대로|이대로면|같은 조건|이 경우|바꾸면|(?:qhd|fhd|uhd|4k|해상도|프레임|fps|hz|헤르츠|옵션|화질)",re.I)
# Identify common component names embedded in a sentence without treating Hz,
# capacities or money as parts. Full model/alias matches still take precedence.
MODELS=re.compile(r"(?P<gpu>(?:rtx|gtx|rx)\s*[- ]?\d{3,4}(?:\s*(?:ti|xtx|xt|super))*[a-z]{0,3}(?:\s*\d+\s*gb)?)(?![a-z0-9])"
                  r"|(?P<cpu>i[3579][ -]?\d{4,5}[a-z]{0,3}|(?:amd\s*)?(?:ryzen|라이젠)\s*[3579]?\s*\d{4}[a-z0-9]{0,4}|\d{4}(?:x3d|[xg][et]?))"
                  r"(?![a-z0-9])",re.I)


def local_action(text,reply,previous):
    """Keep explicit searches and edits in their existing confirmation flows."""
    intent=reply.get("intent",{})
    if intent.get("kind")=="products" and intent.get("choices"):
        return not re.search(r"(?:내|현재|지금|사용 중|쓰는).*(?:모델|제품).*(?:뭐|확인|알려)",text)
    if intent.get("kind")=="specs":
        return False
    if previous.get("options",{}).get("game") and re.fullmatch(r"4k[?.! ]*",text,re.I):
        return False
    if re.search(r"바꾸면|바꾼다면|교체하면|하면\s*어때|라면|가정|한다고\s*치면|수정하지\s*마|반영하지\s*마",text):
        return False
    query=bool(QUESTION.search(text))
    if reply["type"]=="budget":
        return not query or is_price(reply["value"])
    if reply["type"]=="ask":
        return is_price(text) or bool(PRICE.search(text) and not query and not re.search("4k",text,re.I))
    if reply["type"] not in ("links","rows"):
        return False
    if re.search(r"가격|시세|최저가|얼마(?:야|예요|인가|인지)|구매처|검색|링크|견적에|추가해|담아|반영해|등록해",text) and not re.search(r"성능|차이|호환|충분|가능|부족|왜|괜찮|비교",text):
        return True
    if query:
        return False
    if reply["type"]=="links":
        return True
    return any(r.get("missing") or (r.get("text") and is_price(r["text"])) or
               (r.get("model") and (r["match"]["status"]!="none" or infer(r["model"]) or
                (CAT.match(text) and re.search(r"[a-zA-Z].*\d",r["model"]))))
               for r in reply["rows"])


def mentioned(engine,text,reply,selected,missing=None):
    """Only use a component as evidence after an unambiguous local match."""
    parts=[]
    # Recheck each choice against the corresponding candidate list in question order.
    choices=iter(selected if isinstance(selected,list) else [])
    def add(match):
        if match["status"]=="exact":
            parts.append(match["items"][0])
            return None
        choice=next(choices,None) if match["items"] else None
        if missing is not None and (not match["items"] or choice=="@none"):
            name=clean(match["query"],150)
            if name and name not in missing:
                missing.append(name)
            return None
        if chosen:=next((part for part in match["items"] if part["id"]==choice),None):
            parts.append(chosen)
            return None
        return dict(type="clarifyModel",match=match,question=text)
    for row in reply.get("rows",[]):
        match=row.get("match")
        if match and match["status"]!="none":
            if pending:=add(match):
                return [],pending
    if not parts and not missing:
        for m in MODELS.finditer(text):
            if pending:=add(engine.resolve(m.lastgroup,m[0])):
                return [],pending
        if not parts and not missing:
            for row in reply.get("rows",[]):
                name=row.get("model","")
                if name and re.search(r"[a-zA-Z][a-zA-Z -]*\d{3,}",name) and (infer(name) or CAT.match(text)):
                    return [],add(row["match"])
    return parts,None


REUSE_CONDITIONS=re.compile(
    r"(?:똑같은|같은|동일한?|그|이|기존|직전|이전)\s*(?:조건|설정|해상도|목표|옵션|기준)|"
    r"(?:조건|설정|해상도|목표|옵션|기준)(?:은|는|도)?\s*그대로|게임만\s*바")
RECALL=re.compile(r"아까|전에|처음|이전|말했던|말한|지난|정정한|다시\s*돌아|앞서|앞에서|그때")
MONEY_CONTEXT=re.compile(r"예산|금액|비용|구입비|비상금|가격|단가|얼마|\d\s*(?:만|천|원|달러|위안)|[₩$€]")


def chat_context(text,history):
    """Keep the recent exchange plus a bounded set of relevant, older turns in time order."""
    result={"최근 대화":turns(history)}
    if not isinstance(history,list) or len(history)<=6 or not RECALL.search(text):
        return result
    older=history[:-6]
    keywords=set(re.findall(r"[가-힣a-z0-9]{2,}",text.lower()))
    money=MONEY_CONTEXT.search(text)
    ranked=[]
    for i,m in enumerate(older):
        if not isinstance(m,dict) or m.get("me") is not True or not isinstance(m.get("body"),str):
            continue
        message=m["body"].lower()
        score=sum(word in message for word in keywords)
        if money and MONEY_CONTEXT.search(message):
            score+=3
        if not ranked and "처음" in text:
            score+=len(keywords)+4
        ranked.append((score,i))
    if not ranked:
        return result
    # Include corrections even when '처음' selects a different starting message.
    chosen=sorted(ranked,reverse=True)[:4]
    selected=[i for score,i in chosen if score or i==chosen[0][1]]
    reference=[]
    for i in sorted(selected):
        reference.append(older[i])
        if i+1<len(older) and isinstance(older[i+1],dict) and not older[i+1].get("me"):
            reference.append(older[i+1])
    result["이전 대화 참고"]=[{**m,"내용":m["내용"][:220]} for m in turns(reference,limit=8)]
    return result


def analysis_options(text,intent,previous,pc,budget):
    """Use explicit targets first. Do not copy the analysis form's demo defaults."""
    opts=dict(intent) if intent.get("kind") in ("game","compat","quote","upgrade") else {}
    last=previous.get("options",{})
    follow=bool(previous and (FOLLOWUP.search(text) or find_edition(last.get("game"),text)))
    if not opts and follow and last.get("kind")=="game" and not re.search("견적|호환|업그레이드|업글",text):
        opts=route(last["game"]+" "+text) or {}
    if not opts:
        return None
    if follow and last.get("game") and not opts.get("game") and opts["kind"] in ("game","upgrade"):
        opts["game"]=last["game"]
        if "게임" not in opts["purposes"]:
            opts["purposes"]=[*opts["purposes"],"게임"]
    if opts["kind"]=="game" and not opts.get("game"):
        return None
    if (follow or "이 견적" in text) and last.get("target") in ("quote","invoice") and opts.get("target")!="invoice":
        if not re.search(r"내\s*(?:pc|컴|견적)|현재\s*(?:pc|사양)",text,re.I):
            opts["target"]=last["target"]
    opts["question"]=clean(text,650)
    opts["budget"]=opts.get("budget") or (last.get("budget") if follow else None) or budget
    if opts.get("game"):
        display=pc.get("display",{})
        previous_game=follow and last.get("game")==opts["game"]
        same_conditions=previous_game or (last.get("game") and REUSE_CONDITIONS.search(text))
        opts["edition"]=find_edition(opts["game"],text) or (last.get("edition") if previous_game else "") or ""
        opts["resolution"]=opts.get("resolution") or (last.get("resolution") if same_conditions else None) or display.get("resolution","")
        opts["fps"]=opts.get("fps") or (last.get("fps") if same_conditions else None) or None
    return opts


def game_context(text,pc,catalog,report,intent):
    """Only send additional local comparisons when asked about more than one game."""
    names=game_names(text)
    options=report["options"] if report else intent
    primary=options.get("game")
    recommend=not names and re.search(
        r"(?:무슨|어떤|추천할|가능한|할\s*만한|돌아가는|돌릴\s*수\s*있는)\s*게임|게임\s*(?:좀\s*)?(?:추천|목록|뭐|뭔)",text)
    if not recommend and len(names)<2:
        return {}
    values=report["values"] if report else pc
    resolution=options.get("resolution") or values.get("display",{}).get("resolution","")
    fps=options.get("fps")
    genre=re.search(r"mmorpg|rpg|(?<!\d)fps(?!\s*\d)|슈팅|스포츠|전략|레이싱|액션",re.sub(r"(\d)\s+fps",r"\1fps",text,flags=re.I),re.I) if recommend else None
    candidates=[]
    for name in GAMES if recommend else names:
        game=GAMES[name]
        if name==primary:
            continue
        if recommend:
            if game.info.get("status") not in ("서비스 중","얼리 액세스") or not game.profile():
                continue
            if genre and genre[0].lower() not in game.info.get("genre","").lower():
                continue
        result=compare_game(values,name,resolution,fps,catalog,find_edition(name,text))
        rows=result["rows"]
        if recommend and (not result.get("actionable",True)
                          or not all(x["status"].endswith("충족") for x in rows[:3])
                          or any("미달" in x["status"] or x.get("target") in ("미달","근접") for x in rows)):
            continue
        item={"게임":name,"판정":result["summary"],"장르":game.info.get("genre","")}
        if result["edition"]:
            item["버전"]=result["edition"]
        if not recommend:
            item["비교"]=[x["label"]+" "+x["status"] for x in rows]
            item["조건"]=result["note"]
        candidates.append(item)
        if recommend and len(candidates)==5:
            break
    if recommend:
        return {"보유 자료에서 CPU·GPU·메모리 기준을 통과한 게임 예시":candidates}
    return {"함께 물어본 게임":candidates} if candidates else {}


def consult(studio,p):
    """Resolve candidates before requesting a grounded answer."""
    engine=studio.e
    image=None
    if "image" in p:
        studio.require_ai(p)
        image=documents.attachment({"data":p["image"]},image_only=True)["preview"]
    with engine.lock:
        studio.require_ai(p)
        text=str(p.get("text") or "").strip()
        if not 1<=len(text)<=2500:
            raise Clarify("질문을 1~2,500자로 입력하세요.")
        previous=studio.one("run",p["report"],{}) if p.get("report") else {}
        if not previous and p.get("priorGame"):
            previous={"options":p["priorGame"],"title":p["priorGame"]["game"],"summary":"이전 대화에서 선택한 게임"}
        parts,intent,missing=[],{},[]
        if not image:
            data=dict(text=text,kind=p.get("kind",""),report=previous.get("id"))
            try:
                local=engine.dispatch("chat",data)
            except Clarify:
                # A long conversational question is not an invalid model number.
                if not QUESTION.search(text):
                    raise
                local={"type":"ask"}
            if local_action(text,local,previous):
                return local
            parts,pending=mentioned(engine,text,local,p.get("selected"),missing if engine.web else None)
            if pending:
                return pending
            intent=local.get("intent",{})
        pc=studio.machine()["values"]
        keys=estimates.mentions(engine.doc,text)
        focus=p.get("contextTarget")
        from .commands import explicit
        target=explicit(re.sub(r"\s+","",text.lower()))
        if not target and (FOLLOWUP.search(text) or re.search("이 구성|그 구성|고른|지금 것",text)):
            target=focus
        if len(keys)==1:
            target=keys[0]
        elif not keys and not target and FOLLOWUP.search(text):
            prior=previous.get("options",{}).get("target")
            if prior in engine.doc["estimates"]:
                target=prior
        if estimates.named(target) and target not in engine.doc["estimates"]:
            raise Clarify("저장한 견적을 다시 선택해 주세요.")
        selected=engine.doc["estimates"].get(target)
        budget=(selected or engine.doc).get("budget")
        if selected and intent.get("kind") not in ("quote","game","upgrade","compat"):
            intent={**intent,"kind":"quote","target":target,"purposes":[]}
        options=None if image else analysis_options(text,intent,previous,pc,budget)
        if selected and options:
            options.update(target=target,budget=intent.get("budget") or budget)
        elif target in ("a","b") and options:
            options["target"]=target
        if len(keys)>1:
            options=None
            budget=None
        report=None
        if options:
            report=studio.run({"options":options,"consent":engine.web or options["kind"]=="compat" and p.get("compatSearch") is True},conversation=True)["report"]
        context={"질문":clean(text,2500),"현재 PC":hardware(pc),**chat_context(text,p.get("history"))}
        if target in ("a","b") or (focus in ("a","b") and re.search(r"비교|두 가지|어느 쪽|둘 중|둘중|둘이|어느 게",text)):
            context["사양 비교표"]=[{"이름":clean(x["title"]),"사양":hardware(x["values"])} for x in engine.doc["profiles"]]
            prices=estimates.compare_prices(studio,engine.doc,estimates.current_refs(studio,engine.doc))
            if prices:context["비교 금액"]=prices
            if target in ("a","b"):context["질문 대상"]="왼쪽" if target=="a" else "오른쪽"
        if budget:
            context["저장한 예산 원"]=budget
        if missing:
            context["웹에서 확인할 모델"]=missing
        if parts:
            context["질문에 언급된 부품"]=[hardware({item["kind"]:from_part(item)}) for item in parts]
        if report:
            facts=documents.ai_input(report)
            facts["구성 사양"]=hardware(report["values"])
            facts.pop("질문",None)
            facts["게임"]=[{k:clean(v) for k,v in row.items()} for row in facts["게임"]]
            if report["kind"]=="game":
                facts.pop("가격",None)
            context["로컬 분석"]={"대상":clean(selected["name"]) if selected else options["target"],"해상도":options.get("resolution"),"목표 FPS":options.get("fps"),**facts}
        context.update(game_context(text,pc,engine.catalog,report,intent))
        if intent.get("kind")=="specs":
            context["필요 규격"]=[{"이름":x["title"],"조건":[clean(c) for c in x["criteria"]],"참고":clean(x["note"],300)} for x in intent["choices"]]
        if previous and (FOLLOWUP.search(text) or re.search("분석 결과|보고서|방금",text)):
            context["직전 분석"]={"주제":clean(previous["title"]),"결론":clean(previous["summary"],300),
                               "대상":previous["options"].get("target") if previous["options"].get("target") in ("pc","quote","invoice","a","b") else "저장 구성"}
        if keys or selected:
            context["저장한 견적"]=[]
            for key in keys or [target]:
                item=engine.doc["estimates"][key]
                context["저장한 견적"].append({"이름":clean(item["name"]),"예산 원":item["budget"],
                    "사양":hardware(studio.target(key)),"품목별 수량과 소계 원":estimates.cost_lines(engine.doc,key,{})})
        elif options and options.get("target")=="invoice":
            context["첨부한 견적서"]=hardware(studio.target("invoice"))
            context["견적 수량"]={k:s["qty"] for k,s in engine.invoice.items()}
        elif "견적" in text or (options and options.get("target")=="quote") or (not pc and engine.doc["slots"]) or (engine.doc["slots"] and re.search("가격|단가|예산",text)):
            context["내 견적"]=hardware(studio.target("quote"))
            context["견적 수량"]={k:s["qty"] for k,s in engine.doc["slots"].items()}
            context["입력 단가 원"]={k:[price["low"],price["high"]] for k,s in engine.doc["slots"].items()
                                  if (price:=s["prices"].get(s["active"]))}
        model=studio.config["model"]
        payload=json.dumps(context,ensure_ascii=False,separators=(",",":"))
    if image:
        payload=[dict(role="user",content=[dict(type="input_text",text=payload),dict(type="input_image",image_url=image)])]
    start=time.perf_counter()
    try:
        with studio.usage("AI 상담"):
            search=""
            if engine.web:
                search="required" if missing else (documents.need_search(report) if report else "")
                if not search and (not report or re.search(r"검색|찾아|공식|최신|성능|스펙|사양|비교",text)):
                    search="auto"
            answer,cost=documents.completion(payload,model,chat=True,search=search)
    except Clarify as exc:
        if report:
            with engine.lock:
                studio.delete("run",report["id"])
        return dict(type="answer",body=str(exc),fallback=True,report=None)
    answer=re.sub(r"\*\*([^*\n]+)\*\*",r"\1",answer)
    if report:
        report=studio.record_answer(report["id"],answer,cost,model,"AI 상담",round((time.perf_counter()-start)*1000))
    return dict(type="answer",body=documents.mask(answer),report=public_report(report) if report else None)
