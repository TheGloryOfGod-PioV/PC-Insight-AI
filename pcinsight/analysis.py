"""Single-run graph using the plan's four local tools. No synthetic run events."""
import re
import time
import copy
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from langgraph.graph import StateGraph,START,END

from . import estimates
from .catalog import KINDS, grade, norm
from .alternatives import prepare_report
from .compat import check, get, num, BAD, CHECK, NA, OK
from .evidence import compare_game,search
from .game_data import GAMES,find_game,find_edition
from .money import Clarify,budget_value

TITLES={"game":"게임 성능","upgrade":"업그레이드 분석","quote":"견적서 분석","compat":"호환성 검사","guide":"지식 검색"}
PURPOSES=["게임","영상 편집","사무","개발","3D","AI","영상 시청"]


def route(text):
    game=find_game(text)
    m=re.search(r"(\d{2,3})\s*(?:hz|fps|프레임|헤르츠)",text,re.I)
    r=re.search(r"(?<![a-z0-9])(fhd|qhd|uhd|4k)",text,re.I)
    purposes=[p for p in PURPOSES if p.replace(" ","").lower() in text.replace(" ","").lower()]
    if game and "게임" not in purposes:
        purposes.append("게임")
    upgrade=bool(re.search(r"업그레이드|바꾸|바꿀|교체|새로|병목|업글|유지하면서|성능 개선|얼마.*예산|신규",text))
    if re.search(r"견적(서)?.*(평가|분석|괜찮|적당|검토|불필요|확인|어때|어떤)|불필요한 지출",text):
        kind="quote"
    elif upgrade or (game and re.search(r"만원|만 원|예산",text)):
        kind="upgrade"
    elif not game and re.search(r"호환|조립 가능|맞을까|궁합",text) and not re.search(r"(?:rtx|gtx|ryzen|라이젠|i[3579]-)\s*\d{3,}",text,re.I):
        kind="compat"
    elif game or re.search(r"게임.*(성능|사양|가능|돌아|원활)|프레임.*(가능|나와)",text):
        kind="game"
    elif re.search("컴퓨터.*느|프리징|렉이|끊겨|버벅|너무 느|컴퓨터.*느려",text):
        kind="upgrade"
    elif re.search("무슨 뜻|설명해|뭐야|무엇|알려줘|추천해|방법|가이드|근거|왜 |어떻게",text) and not re.search(r"가격|시세|링크|최저가|[a-zA-Z]{2,}\s*\d{3,}",text):
        kind="guide"
    else:
        return None
    b=re.search(r"\d[\d,.]*\s*만(?:\s*\d+천)?\s*원?|\d[\d,]{4,}\s*원",text)
    target="quote" if "견적" in text else "pc"
    if target=="quote" and re.search(r"첨부|올린|붙여\s*넣은",text):
        target="invoice"
    return dict(kind=kind,game=game,edition=find_edition(game,text),purposes=purposes,resolution=r[1].upper() if r else "",fps=int(m[1]) if m else None,
                budget=b[0] if b else "",target=target,
                strategy="CPU만 교체" if re.search(r"CPU만|시피유만|프로세서만",text,re.I) else "그래픽카드만 교체" if "그래픽카드만" in text else "신규와 비교" if re.search("새로|신규",text) else "전체",
                noBios=bool(re.search(r"바꾸지|업데이트.*(없이|싫|안)|BIOS.*유지",text,re.I)))


def from_part(p):
    spec=p["specs"]
    return dict(spec,label=p["name"],_grade=grade(spec),_source=p["origin"])


def quote_values(slots):
    v={}
    for s in slots:
        if s["part"]["origin"]=="모델 미지정":
            v[s["kind"]]={"label":KINDS[s["kind"]],"_source":"가격만 입력"}
        else:
            v[s["kind"]]=from_part(s["part"])
        if s["kind"]=="ram":
            ram=v["ram"]
            if num(ram.get("total_gb")):
                ram["total_gb"]=str(num(ram["total_gb"])*s["qty"])
            if num(ram.get("modules")):
                ram["modules"]=str(num(ram["modules"])*s["qty"])
    return v


def diagnose(v,session,o,game):
    flags=[]
    add=flags.append
    stats=session.get("stats",{}) if session else {}
    valid=bool(session and session["seconds"]>=300 and session["count"]>=240)
    if valid:
        stats={k:x for k,x in stats.items() if x["count"]>=240}
        g,peak=stats.get("gpu"),stats.get("peak")
        if g and peak and g["p95"]>=95 and peak["p95"]<85:
            add(f"GPU 사용률 p95 {g['p95']}% · 그래픽카드가 성능을 제한할 가능성이 큽니다.")
        if g and peak and peak["p95"]>=95 and g["mean"]<80:
            add("가장 바쁜 CPU 코어 사용률이 높습니다. 단일 코어 성능을 확인하세요.")
        if stats.get("cpu",{}).get("p95",0)>=90:
            add("CPU 전체 사용률이 높습니다. 멀티코어 작업 여유를 확인하세요.")
        if stats.get("ram",{}).get("above90",0)>=.2:
            add("메모리 사용률이 90% 이상인 구간이 전체의 20% 이상입니다.")
        if stats.get("vram",{}).get("p95",0)>=95:
            add("그래픽 메모리가 부족할 수 있습니다. 텍스처 품질을 낮춰 비교하세요.")
        if g and peak and g["max"]<70 and peak["max"]<70:
            add("부품 교체 전에 프레임 제한과 수직 동기화를 확인하세요.")
    hz=num(v.get("display",{}).get("hz"),"Hz")
    if hz and o.get("fps") and o["fps"]>hz and "게임" in o["purposes"]:
        if v["display"].get("secondary"):
            add(f"주 모니터의 주사율은 {hz:g}Hz입니다. 게임을 실행할 모니터의 주사율이 목표 프레임을 지원하는지 확인하세요.")
        else:
            add(f"화면 주사율 {hz:g}Hz가 목표 프레임보다 낮습니다. 모니터 설정부터 확인하세요.")
    ram=v.get("ram",{})
    if num(ram.get("modules"),"개")==1:
        add("메모리 모듈이 하나입니다. 보드 지원 규격과 듀얼 채널 구성을 확인하세요.")
    if get(v.get("ssd",{}),"type")=="HDD":
        add("주 저장장치가 HDD입니다. SSD 교체를 검토하세요."+(" 디스크 사용률도 높습니다." if valid and stats.get("disk",{}).get("p95",0)>=90 else ""))
    if "게임" in o["purposes"] and get(v.get("gpu",{}),"type")=="내장":
        add("내장 그래픽의 지원 범위와 외장 GPU 장착 가능 여부를 먼저 확인하세요.")
    if game and game.get("actionable",True):
        for r in game["rows"]:
            if r.get("target") in ("미달","근접"):
                add(f"{r['label']} · 현재 {r['current']}, {game['targetLabel']} 기준 {r['targetSpec']} · {r['target']}")
            elif r["status"] in ("최소 미달","최소 근접","권장 미달") or (r["status"]=="최소 충족" and r["recommended"]!="—"):
                target=("권장 "+r["recommended"]) if r["recommended"]!="—" else ("최소 "+r["minimum"])
                add(f"{r['label']} · {r['status']} · 현재 {r['current']}, {target} · {r['why']}")
    if get(v.get("system",{}),"device")=="노트북":
        add("노트북은 메모리와 SSD의 교체 가능 여부부터 확인하세요.")
    if o.get("strategy")=="CPU만 교체":
        add("보드와 메모리를 유지하고 소켓, CPU 세대 및 최소 BIOS를 함께 검사합니다.")
    if not valid:
        add("측정 근거 부족 · 같은 작업을 5분 이상 기록하고 240개 이상 표본을 선택하세요. 지금은 사양만 사용했습니다.")
    if not flags or not v:
        add("제한 부품을 특정할 근거가 부족합니다. 실제 작업 중 기록과 사양을 추가하세요.")
    return flags


def quotation(v,totals,o,compat):
    flags=[]
    c,g,p,r=[v.get(k,{}) for k in ("cpu","gpu","psu","ram")]
    if get(c,"igpu","has_igpu").lower() in ("없음","false","0") and not g:
        flags.append("이 CPU는 화면을 출력하려면 별도 그래픽카드가 필요합니다. 보유한 카드를 재사용할 수 있습니다.")
    if get(c,"box_cooler")=="미포함" and not v.get("cooler"):
        flags.append("CPU에 쿨러가 포함되지 않습니다. 기존 쿨러를 쓰면 소켓 호환성을 확인하세요.")
    purpose=set(o["purposes"])
    if purpose and (num(r.get("total_gb"),"GB") or 0)>=64 and not purpose.intersection(["영상 편집","3D","AI","개발"]):
        flags.append("메모리 64GB 이상이 필요한 작업이 있는지 확인하세요.")
    watts=num(get(p,"wattage_w","watt"),"W")
    goal=compat["power"]["recommended"]
    if goal and watts and watts>=max(1000,1.8*goal):
        flags.append("정격 출력이 권장의 1.8배 이상입니다. 다음 업그레이드 계획을 확인하세요.")
    if get(v.get("board",{}),"chipset").upper()[:1] in ("X","Z") and get(c,"unlocked") in ("0","false","아니요"):
        flags.append("오버클럭 지원 보드를 선택한 이유와 필요한 확장 단자를 확인하세요.")
    a,b=num(c.get("perf_band")),num(g.get("perf_band"))
    if a and b and "게임" in purpose and a-b>=6:
        flags.append("CPU와 GPU의 성능 등급 차이가 큽니다. 그래픽 예산 배분을 검토하세요.")
    if b and b>=12 and purpose and purpose.issubset({"사무","영상 시청"}):
        flags.append("주 용도 대비 GPU 등급이 높습니다. 고사양 작업이 있는지 확인하세요.")
    if "수랭" in get(v.get("cooler",{}),"type") and 0<(num(c.get("max_power_w"),"W") or 999)<=65:
        flags.append("저전력 CPU에서 수랭을 선택한 소음·공간상의 이유를 확인하세요.")
    if "사무" in purpose and (num(v.get("ssd",{}).get("capacity_gb"),"GB") or 0)>=4000:
        flags.append("저장공간 4TB 이상이 필요한지 확인하세요.")
    if purpose.intersection({"사무","게임"}) and "5.0" in get(v.get("ssd",{}),"interface"):
        flags.append("PCIe 5.0 저장장치가 필요한 연속 전송 작업이 있는지 확인하세요.")
    declared=o.get("declared")
    if declared:
        lo,hi=totals["low"],totals["high"]
        if totals["unknown"] or not totals["priced"]:
            flags.append(f"표기 합계 {declared:,}원은 가격을 입력하지 않은 품목이 있어 검증 대기 중입니다.")
        elif lo==hi==declared:
            flags.append("표기 합계와 일치합니다.")
        elif lo<=declared<=hi:
            flags.append(f"표기 합계 {declared:,}원은 입력한 가격 범위 안에 있습니다.")
        else:
            flags.append(f"표기 합계 {declared:,}원이 입력한 금액보다 {max(lo-declared,declared-hi):,}원 "+("높습니다." if declared>hi else "낮습니다."))
    return flags


def quote_summary(values,prices):
    parts=[f"입력한 품목 {len(values)}종"]
    if prices["priced"]:
        lo,hi=prices["low"],prices["high"]
        amount=f"{lo:,}원" if lo==hi else f"{lo:,}~{hi:,}원"
        parts.append(("가격 확인분 " if prices["unknown"] else "합계 ")+amount)
    else:
        parts.append("가격 미입력")
    return " · ".join(parts)


def select_candidate(e,base,o,failed,game,report):
    v=base
    incompatible=any(r["status"]==BAD for r in report["rows"])
    if o.get("strategy")=="CPU만 교체":
        kinds=["cpu"]
    elif o.get("strategy")=="그래픽카드만 교체":
        kinds=["gpu"]
    else:
        issues={r["code"].split("-")[0] for r in report["rows"] if r["status"]==BAD}
        kinds=[k for code,k in (("MEM","ram"),("PSU","psu"),("CPU","cpu"),("GPU","gpu"),("COOL","cooler"),("CASE","case"),("STO","ssd")) if code in issues]
        if not kinds:
            kinds=["gpu","cpu"] if "게임" in o["purposes"] else ["cpu","ram"]
    for k in kinds:
        old=v.get(k,{})
        score=num(old.get("perf_band"))
        choices=[]
        old_name=norm(get(old,"label"))
        for part in e.catalog.verified[k]:
            if part["id"] in failed or norm(part["name"])==old_name:
                continue
            d=part["specs"]
            rank=num(d.get("perf_band"))
            if k in ("cpu","gpu") and not incompatible and (not score or not rank or rank<=score):
                continue
            if k=="ram" and not d.get("total_gb"):
                continue
            choices.append((rank or 0,part["name"],part))
        for rank,_,part in sorted(choices,key=lambda x:(-x[0],x[1])):
            prior=e.history(part["id"])
            price=prior[0]["quote"]["high"] if prior else None
            if price and o.get("budget") and price>o["budget"]:
                continue
            return dict(id=part["id"],kind=k,name=part["name"],price=price,before=score,after=rank or None,grade=grade(part["specs"]))
    return None


def analysis_plan(o):
    kind=o["kind"]
    run_game=bool(o.get("game")) and (kind=="game" or kind in ("upgrade","quote") and "게임" in o["purposes"])
    plan=[]
    if run_game:
        plan.append("game")
    if kind in ("upgrade","quote"):
        plan.append(kind)
    if kind in ("upgrade","compat","quote"):
        plan.append("compat")
    if kind=="guide":
        plan.append("guide")
    return plan


def strategies(values,slots,options):
    """Only use figures entered by the user. Unknown expenses keep their own count."""
    from .engine import totals
    budget=options.get("budget")
    result=[]
    def option(label,desc,amount=None):
        cost="가격 미입력"
        if amount and amount["priced"]:
            lo,hi=amount["low"],amount["high"]
            cost=f"{lo:,}원" if lo==hi else f"{lo:,}~{hi:,}원"
            if amount["unknown"]:
                cost+=f" · 미입력 {len(amount['unknown'])}개"
            elif budget:
                cost+=f" · 예산 {abs(budget-hi):,}원 "+("초과" if hi>budget else "여유")
        result.append(dict(title=label,body=desc,cost=cost))
    specified=options.get("strategy")
    focus={"CPU만 교체":"cpu","그래픽카드만 교체":"gpu"}.get(specified)
    replace=[]
    uncertain=[]
    for k,slot in slots.items():
        if focus and k!=focus:
            continue
        current=values.get(k,{}).get("label")
        if not current or slot["part"]["origin"]=="모델 미지정":
            uncertain.append(k)
        elif norm(current)!=norm(slot["part"]["name"]):
            replace.append(k)
    if focus and not replace:
        result.append(dict(title=specified,body="현재 모델과 교체할 모델을 내 PC와 내 견적에 각각 지정하세요.",cost="모델 확인 필요"))
    elif replace:
        desc=", ".join(KINDS[x] for x in replace)+" 모델이 다릅니다. 재사용 부품을 포함해 호환성을 재검사하세요."
        if uncertain:
            desc+=" 비교 보류 · "+", ".join(KINDS[k] for k in uncertain)
        option("다른 부품만 교체",desc,totals([slots[k] for k in replace],budget))
    else:
        option("부분 업그레이드","현재 사양과 교체 후보를 내 PC와 내 견적에 입력하면 서로 다른 모델의 가격만 합산합니다.")
    if not focus:
        if slots:
            option("견적 전체 구매","현재 견적에 담은 품목만 계산했습니다. 재사용할 부품과 필수 구성 누락을 확인하세요.",totals(list(slots.values()),budget))
        else:
            option("신규 구성","CPU와 보드, 메모리를 함께 교체할 예정이라면 신규 견적 전체 금액과 비교하세요.")
    if len(result)<2:
        result.append(dict(title="현재 구성 유지",body="실제 작업을 기록한 다음 부하가 높은 항목부터 확인하세요.",cost="추가 구매 없음"))
    return result


class Workflow:
    def __init__(self,engine,options,values,usage,run_id,stamp):
        self.e=engine
        self.options=options
        self.v=copy.deepcopy(values)
        self.usage=usage
        target=options.get("target")
        named=estimates.snapshot(target)
        book=estimates.lookup(engine.doc,target) if named else engine.doc
        self.slots=copy.deepcopy(engine.invoice if target=="invoice" else book["slots"])
        if options["kind"]=="quote" or named:
            # Only prices for this selection and the same model may enter the subtotal.
            if not named and target not in ("quote","invoice"):
                self.slots={}
            else:
                for k,d in self.v.items():
                    if k not in KINDS:
                        continue
                    slot=self.slots.get(k)
                    if slot:
                        original=slot["part"]["name"]
                        if target!="invoice":
                            original=book["quoteSpecs"].get(k,{}).get("label") or original
                        if norm(original)==norm(d.get("label","")):
                            slot["part"]["name"]=original
                            continue
                    self.slots[k]=dict(kind=k,part={"name":d.get("label") or KINDS[k]},qty=1,active="",prices={})
        self.report=dict(id=run_id,kind=options["kind"],title=TITLES[options["kind"]],at=stamp,options=options,
                         values=values,usage=usage,events=[],notes=[],refs=[],candidates=[],rejected=[],summary="",tokens=0,calls=0)
        self.tried=[]
    def step(self,title,tool,fn):
        start=time.perf_counter()
        event=dict(title=title,tool=tool,ms=0,state="실행 중")
        self.report["events"].append(event)
        try:
            result=fn()
            event["state"]="완료"
            return result
        except Exception:
            event["state"]="오류"
            raise
        finally:
            event["ms"]=round((time.perf_counter()-start)*1000,2)
    def plan(self):
        o=self.options
        report=self.report
        report["plan"]=self.step("작업 계획","supervisor",lambda:analysis_plan(o))
        if "game" in report["plan"]:
            report["title"]=o["game"]+" · "+report["title"]
        query=o.get("question") or report["title"]
        report["refs"]=self.step("근거 검색","search_knowledge_base",lambda:search(query))
        # A category used for pricing alone cannot establish a working graphics output.
        specs={k:d for k,d in self.v.items() if d.get("_source")!="가격만 입력"}
        self.base=self.step("현재 구성 검사","run_compatibility_suite",lambda:check(specs,o.get("noBios")))
        from .engine import totals
        report["prices"]=totals(list(self.slots.values()),o.get("budget"))
        report["allocation"]=[dict(kind=k,name=s["part"]["name"],qty=s["qty"],shop=s["active"],quote=s["prices"].get(s["active"])) for k,s in self.slots.items()]
        return {"flow":self}
    def execute(self):
        o,r=self.options,self.report
        def game():
            from .evidence import GAMES
            if o["game"] not in GAMES:
                r["game"]=dict(name=o["game"],rows=[],date="",summary="웹 검색으로 확인한 게임 성능",
                               note="공식 PC 요구 사양과 비교",sources=[])
                return
            r["game"]=self.step("게임 성능","compare_to_requirements",lambda:compare_game(self.v,o["game"],o["resolution"],o["fps"],self.e.catalog,o.get("edition","")))
        def quote():
            r["notes"]+=self.step("입력한 금액과 사양 확인","review_quotation",lambda:quotation(self.v,r["prices"],o,self.base))
        if "quote" in r["plan"] and "game" in r["plan"]:
            with ThreadPoolExecutor(max_workers=2) as pool:
                tasks=[pool.submit(fn) for fn in (game,quote)]
                for t in tasks:
                    t.result()
        elif "game" in r["plan"]:
            game()
        elif "quote" in r["plan"]:
            quote()
        if "upgrade" in r["plan"]:
            r["notes"]+=self.step("업그레이드 진단","analyze_bottleneck",lambda:diagnose(self.v,self.usage,o,r.get("game")))
            if o.get("strategy")=="신규와 비교":
                r["notes"].append("신규 견적과 부분 교체 비용은 같은 모델을 재사용한다고 가정해 비교합니다.")
        if "compat" in r["plan"]:
            r["compat"]=self.base
        return {"flow":self}
    def retry(self):
        return ("propose" if (self.options["kind"]=="upgrade" or self.report.get("compat",{}).get("overall")==BAD)
                and len(self.tried)<3 and not self.report["candidates"] and not getattr(self,"exhausted",False) else "final")
    def propose(self):
        r=self.report
        if self.tried:
            self.step(f"재계획 {len(self.tried)}/2 · 이전 후보 제외","exclude_rejected",lambda:list(self.tried))
        candidate=self.step("대체 후보 확인","search_component_specs",lambda:select_candidate(self.e,self.v,self.options,self.tried,r.get("game"),self.base))
        if not candidate:
            self.exhausted=True
            # Product names are offered only through a separate, explicit chat request.
            return {"flow":self}
        k=candidate["kind"]
        self.tried.append(candidate["id"])
        new={**self.v,k:from_part(self.e.catalog.parts[candidate["id"]])}
        if k=="cpu" and "board" in new:
            # Support list entries and minimum BIOS belong to the original CPU/board pair.
            new["board"]={field:value for field,value in new["board"].items() if field not in ("cpu_support","min_bios")}
        test=self.step("후보 호환성 재검사","run_compatibility_suite",lambda:check(new,self.options.get("noBios")))
        failures=[x["code"]+" "+x["why"] for x in test["rows"] if x["status"]==BAD]
        if failures:
            r["events"][-1]["state"]="부적합"
            r["rejected"].append(dict(**candidate,why=failures))
        else:
            r["candidates"].append(dict(**candidate,status=test["overall"],checks=test))
        return {"flow":self}
    def finish(self):
        r=self.report
        kind=r["kind"]
        if kind=="game":
            r["summary"]=r["game"]["summary"]
        elif kind=="guide":
            r["summary"]=r["refs"][0]["body"] if r["refs"] else "보유 지식 자료에서 일치하는 내용을 찾지 못했습니다."
        elif kind=="compat":
            r["summary"]=self.base["overall"]
        elif kind=="quote":
            r["summary"]=quote_summary(self.v,r["prices"])
        else:
            r["summary"]=r["notes"][0] if self.v else "분석할 PC 사양이 필요합니다. 내 PC에서 자동 수집하거나 아는 항목만 입력하세요."
        if kind=="upgrade":
            r["strategies"]=self.step("예산별 전략","compare_upgrade_costs",lambda:strategies(self.v,self.slots,self.options))
        if kind in ("upgrade","quote"):
            r["notes"]+=r["prices"]["tips"]
        if "compat" in r:
            self.step("대체 사양 정리","replacement_specs",lambda:prepare_report(r))
        self.step("근거·미확인 항목 정리","finalize",lambda:len(r["refs"]))
        return {"flow":self}


@lru_cache(maxsize=1)
def graph():
    graph=StateGraph(dict)
    for name,method in [("supervisor","plan"),("tools","execute"),("propose","propose"),("final","finish")]:
        graph.add_node(name,lambda s,method=method:getattr(s["flow"],method)())
    graph.add_edge(START,"supervisor")
    graph.add_edge("supervisor","tools")
    for source in ("tools","propose"):
        graph.add_conditional_edges(source,lambda state:state["flow"].retry(),["propose","final"])
    graph.add_edge("final",END)
    return graph.compile()


def analyze(engine,options,v,usage,uid,stamp):
    workflow=Workflow(engine,options,v,usage,uid,stamp)
    graph().invoke({"flow":workflow})
    return workflow.report
