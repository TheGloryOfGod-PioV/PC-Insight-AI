import {useEffect,useRef,useState,ReactNode} from "react"
import {ArrowRight,ArrowUpRight,Check,ChevronDown,ChevronRight,FileUp,Minus,Plus,Trash2,Save,Ellipsis,Copy,SquarePen} from "lucide-react"
import {State,Slot,Row,RecordRow,Quote,Shop,shops,store,span,won,time,foreign,rpc} from "./types"
import {Kind} from "./specs"
import {Studio,Dict} from "./useStudio"
import {SelectTarget,Overlay,summary} from "./dashboard"

export type QuoteControls={
 pick:(k:string)=>void,price:(rows:Row[])=>void,remove:(sl:Slot)=>void,
 recall:(r:RecordRow)=>void,detail:(sl:Slot)=>void
}
type Props={
 u:Studio,controls:QuoteControls,options:Dict,conditions:ReactNode,source:ReactNode,
 select:(target:string)=>void,editSpecs:(k:string)=>void
}

function offerText(q?:Quote){
 if(!q)return ""
 return span(q.low,q.high)
}

function Offers({u,kind,slot,controls,editSpecs}:{u:Studio,kind:string,slot?:Slot,controls:QuoteControls,editSpecs:()=>void}){
 const name=u.s.kinds[kind]
 const previous=u.s.history.filter(x=>x.kind===kind)
 return <div className="offers">
  <div className="between wrap">
   <div className="row wrap">
    {slot&&slot.part.origin!=="모델 미지정"&&<button onClick={()=>controls.detail(slot)}>모델 정보</button>}
    <button onClick={editSpecs}>사양 직접 입력</button>
   </div>
   {slot&&<button className="bare muted" aria-label={name+" 빼기"} onClick={()=>controls.remove(slot)}><Trash2/>견적에서 빼기</button>}
  </div>
  {shops.map(shop=>{
   const q=slot?.prices[shop]
   const active=slot?.active===shop&&!!q
   return <div className="offer-line" key={shop}>
    <button className="bare link" title={name+" 검색 결과 열기"} onClick={()=>rpc("open",{kind,shop,id:slot?.part.id}).catch(u.fail)}>{store[shop]}<ArrowUpRight/></button>
    <span>{q?offerText(q):"—"}{q&&<small>{foreign(q)||q.date.slice(0,10)}</small>}</span>
    {q&&!active?<button onClick={()=>u.change("activate",{kind,shop}).catch(u.fail)}>이 가격 적용</button>:<span className="positive">{active&&<><Check/>적용 중</>}</span>}
    <button onClick={()=>controls.price([{kind,shop,text:""}])}>{q?"수정":"가격 입력"}</button>
   </div>
  })}
  {!!previous.length&&<details className="past-offers">
   <summary>이전에 입력한 가격 · {previous.length}건</summary>
   <div>{previous.map(x=><div key={x.entry} className="offer-line">
    <span>{x.name}<small>{time(x.quote.date)} · {store[x.quote.shop]}</small></span>
    <b>{offerText(x.quote)} × {x.quote.qty}</b>
    <button onClick={()=>controls.recall(x)}>다시 사용</button>
   </div>)}</div>
  </details>}
 </div>
}

type Draft={text:string,error?:string}
type BookField={name:string,value:string,modelId?:string,placeholder?:string,number?:boolean,save:(text:string)=>Promise<unknown>,fix?:(text:string)=>void}
function Field({name,value,modelId,placeholder,number,save,fix}:BookField){
 const [draft,set]=useState<Draft>()
 const current=useRef<Draft|undefined>(undefined)
 const submitted=useRef<Draft|undefined>(undefined)
 const update=(next?:Draft)=>{current.current=next;set(next)}
 const commit=()=>{
  const d=current.current
  if(!d||submitted.current===d)return
  if(d.text.trim()===value){update();return}
  submitted.current=d
  save(d.text.trim()).then(()=>{if(current.current===d)update()}).catch(err=>{
   if(current.current===d)update({text:d.text,error:err.message})
  }).finally(()=>{if(submitted.current===d)submitted.current=undefined})
 }
 return <div className="book-field">
  <input id={modelId} aria-label={name} aria-invalid={!!draft?.error} value={draft?.text??value}
   inputMode={number?"numeric":"text"} maxLength={modelId?150:number?3:350} placeholder={placeholder}
   onFocus={e=>e.currentTarget.select()} onChange={e=>update({text:e.target.value})}
   onBlur={commit} onKeyDown={e=>{
    if(e.nativeEvent.isComposing)return
    if(e.key==="Escape"){update();e.currentTarget.blur()}
    if(e.key==="Enter"){
     e.preventDefault()
     commit()
     if(modelId){
      e.currentTarget.closest(".book-line")?.querySelector<HTMLInputElement>(".line-price input")?.focus()
      return
     }
     const fields=Array.from(document.querySelectorAll<HTMLInputElement>(".line-price input"))
     const next=fields.indexOf(e.currentTarget)
     if(next>=0&&fields[next+1])fields[next+1].focus()
     else e.currentTarget.blur()
    }
   }}/>
  {draft?.error&&<div className="field-problem" role="alert">{draft.error}
   {fix&&<button className="bare link" onMouseDown={e=>e.preventDefault()} onClick={()=>{update();fix(draft.text)}}>통화·환율 확인</button>}
   <button className="bare" onMouseDown={e=>e.preventDefault()} onClick={()=>update()}>취소</button>
  </div>}
 </div>
}

export function QuoteBook({u,controls,options:o,conditions,source,select,editSpecs}:Props){
 const s=u.s
 const book=o.target==="quote",invoice=o.target==="invoice"
 const {totals:t,slots}=invoice?s.invoice:s
 const [expanded,expand]=useState("")
 const reviewPanel=useRef<HTMLElement>(null)
 const [saving,setSaving]=useState(0)
 const pending=useRef<Promise<State>|null>(null)
 const [lastError,reportError]=useState("")
 const [reviewing,setReviewing]=useState(false)
 useEffect(()=>{reportError("")},[s.slots,o.changes])
 const ready=s.hasKey
 const active=s.estimates.find(x=>x.id===s.estimateId)
 const [panel,showPanel]=useState("")
 const [name,setName]=useState("")
 const [issue,setIssue]=useState("")
 const [switching,setSwitching]=useState(false)
 const busy=useRef(false)
 const dialog=(op:string)=>{
  setName(op==="rename"?active?.name||"":op==="save"?s.quoteSource?.title||"":"")
  setIssue("");showPanel(op)
 }
 const perform=async(op:string,id="",title="")=>{
  if(busy.current)return
  busy.current=true
  setSwitching(true)
  try{
   if(pending.current)await pending.current
   const invalid=document.querySelector<HTMLInputElement>('.book-field input[aria-invalid="true"]')
   if(invalid){showPanel("");invalid.focus();return}
   const data=await u.change("estimate",{op,id,name:title,confirmed:op==="delete"||op==="discard"})
   showPanel("");expand("");reportError("")
   if((op==="delete"||op==="discard")&&u.analysisTarget===id)u.setAnalysisTarget("pc")
   select("quote")
   u.note(data.estimateNotice||"견적을 저장했습니다.")
  }catch(err){
   if(panel)setIssue((err as Error).message)
   else u.fail(err)
  }finally{busy.current=false;setSwitching(false)}
 }
 const choose=(target:string)=>{
  if(target==="invoice"||target===(s.estimateId||s.quoteSource?.key||"draft")){
   expand("");reportError("");select(target==="invoice"?"invoice":"quote");return
  }
  perform(target==="draft"?"draft":target.startsWith("q_")?"load":"source",target)
 }
 const sourceKey=s.quoteSource?.key
 const hasName=!!(active||sourceKey)
 const resetLabel=hasName?"견적 삭제":"비우기"
 const rowFor=(k:string)=>s.slots.find(x=>x.kind===k)
 const write=(action:string,p:Dict)=>{
  setSaving(n=>n+1)
  reportError("")
  const job=(pending.current||Promise.resolve()).catch(()=>undefined).then(()=>u.change(action,p))
  pending.current=job
  const finish=()=>{
   setSaving(n=>n-1)
   if(pending.current===job)pending.current=null
  }
  job.then(finish,finish)
  return job
 }
 const line=(kind:string,data:Dict)=>write("editLine",{kind,...data})
 const adjust=(kind:string,qty:number)=>line(kind,{qty}).catch(u.fail)
 const review=async()=>{
  if(reviewing||u.running)return
  setReviewing(true)
  try{
   const latest=await pending.current?.catch(()=>null)
   if(latest===null)return
   const invalid=document.querySelector<HTMLInputElement>('.book-field input[aria-invalid="true"]')
   if(invalid){invalid.focus();return}
   const data=latest||s
   const options={...o,budget:book?(data.budget??""):o.budget}
   if(book&&!data.slots.length&&!Object.keys(data.quoteSpecs).length&&!Object.values(o.changes||{}).some((d:any)=>Object.values(d).some(Boolean))){
    reportError("모델을 선택하거나 가격을 한 칸만 입력하세요.")
    document.querySelector<HTMLInputElement>(".line-price input")?.focus()
    return
   }
   reportError("")
   await u.run(options)
  }finally{setReviewing(false)}
 }
 const remaining=s.budget==null?null:s.budget-t.high
 const compare=s.totals.comparison
 return <div className="book">
  <div className="book-heading between wrap">
   <div className="row wrap"><h1>내 견적</h1>
    <SelectTarget u={u} invoice value={o.target} on={choose}/>
    {book&&active&&<button className="bare icon-btn" aria-label="견적 관리" title="다른 이름으로 저장 · 이름 변경 · 삭제" onClick={()=>dialog("manage")}><Ellipsis/></button>}
   </div>
   <div className="row wrap estimate-actions">
    <button onClick={()=>dialog("new")} disabled={switching}><Plus/>새 견적</button>
    {(book||invoice)&&<button className="solid" disabled={switching} onClick={()=>invoice?dialog("invoice"):active?perform("save",active.id):dialog("save")}><Save/>견적 저장</button>}
    {book&&(hasName||s.estimateDirty)&&<button className="bare remove-quote" disabled={switching} onClick={()=>dialog("delete")}><Trash2/>{resetLabel}</button>}
    <button className="import-quote bare" aria-label="견적서 불러오기" onClick={()=>u.setAttach(true)}><FileUp/>견적서 불러오기</button>
   </div>
  </div>
  {panel&&<Overlay title={panel==="manage"?active?.name||"견적 관리":panel==="new"?"새 견적":panel==="rename"?"견적 이름 변경":panel==="delete"?resetLabel:panel==="save"&&active?"다른 이름으로 저장":"견적 저장"} close={()=>{if(!switching)showPanel("")}}>
   {panel==="manage"?<div className="estimate-menu">
    <button onClick={()=>dialog("save")}><Copy/>다른 이름으로 저장</button>
    <button onClick={()=>dialog("rename")}><SquarePen/>이름 변경</button>
    <button className="accent" onClick={()=>dialog("delete")}><Trash2/>견적 삭제</button>
   </div>:panel==="delete"?<>
    <p>{hasName?"‘"+(active?.name||s.quoteSource?.title)+"’ 견적을 삭제할까요?":"작성 중인 견적을 비울까요?"}</p>
    {(sourceKey==="a"||sourceKey==="b"||active&&s.compareRefs.includes(active.id))&&<p>사양 비교에서 이 구성도 비워집니다.</p>}
    {sourceKey&&sourceKey!=="a"&&sourceKey!=="b"&&<p>가져온 원본 사양은 유지됩니다.</p>}
    <footer><button onClick={()=>showPanel("")}>취소</button><button disabled={switching} className="solid" onClick={()=>perform(active?"delete":"discard",s.estimateId||sourceKey||"draft")}>{hasName?"삭제":"비우기"}</button></footer>
   </>:<form onSubmit={e=>{e.preventDefault();perform(panel,panel==="rename"?s.estimateId:"",name.trim())}}>
    <label className="field">견적 이름<input aria-label="견적 이름" autoFocus maxLength={30} placeholder="예) 게임용 PC" value={name} onChange={e=>{setName(e.target.value);setIssue("")}}/></label>
    {(panel==="new"||panel==="invoice")&&s.estimateDirty&&<small>저장하지 않은 내용은 별도 견적으로 보관합니다.</small>}
    <footer><button type="button" onClick={()=>showPanel("")}>취소</button><button className="solid" disabled={switching||!name.trim()}>{panel==="new"?"만들기":"저장"}</button></footer>
   </form>}
   {issue&&<p role="alert" className="accent">{issue}</p>}
  </Overlay>}
  {(book||invoice)&&<button className="review-shortcut" onClick={()=>reviewPanel.current?.scrollIntoView({block:"start"})}>
   <span>{t.priced?(t.unknown.length?"입력한 금액":"합계"):"예산과 평가 조건"} {t.priced>0&&<b>{span(t.low,t.high)}</b>}</span>
   <span>견적 확인<ChevronDown/></span>
  </button>}
  <div className="book-layout" key={o.target+(s.estimateId||sourceKey||"draft")}>
   <section className="book-items">
    {book?<div className="quote-table" aria-label="견적 품목">
     <div className="book-line book-labels"><span>부품</span><span>모델 <small>선택 사항</small></span><span>수량</span><span>개당 가격</span><span>금액</span><span/></div>
     {Object.entries(s.kinds).map(([k,name])=>{
      const sl=rowFor(k),qty=sl?.qty??1
      const q=sl?.prices[sl.active]
      const model=s.quoteSpecs[k]?.label||o.changes[k]?.label||(sl&&sl.part.origin!=="모델 미지정"?sl.part.name:summary(k,s.quoteSpecs[k]))
      const direct=k==="psu"||k==="case"
      const open=k===expanded
      const priceOptions=(text:string)=>controls.price([{kind:k,text,shop:sl?.active}])
      const action=name+" 판매처와 이전 가격"
      return <div className={"book-row"+(open?" open":"")} data-kind={k} key={k}>
       <div className="book-line">
        {direct?<label className="line-kind" htmlFor={"quote-"+k}><Kind kind={k}/>{name}</label>:
         <button className="bare line-kind" onClick={()=>controls.pick(k)}><Kind kind={k}/>{name}</button>}
        {direct?<div className="line-model direct-model">
         <Field name={name+" 모델명"} modelId={"quote-"+k} value={model}
          placeholder={k==="psu"?"모델명 또는 용량":"모델명 또는 크기"} save={model=>line(k,{model})}/>
        </div>:
        <button className={"bare line-model"+(model?"":" blank")} aria-label={name+" 모델 선택"} title={model||"모델 선택"} onClick={()=>controls.pick(k)}>
         {model?<span>{model}</span>:<><Plus/>모델 선택</>}
        </button>}
        <div className="counter">
         <button aria-label={name+" 수량 줄이기"} disabled={qty<=1} onClick={()=>adjust(k,qty-1)}><Minus/></button>
         <Field name={name+" 수량"} number value={String(qty)} save={value=>line(k,{qty:Number(value)})}/>
         <button aria-label={name+" 수량 늘리기"} disabled={qty>=999} onClick={()=>adjust(k,qty+1)}><Plus/></button>
        </div>
        <div className="line-price" title={q?store[sl!.active]+" "+foreign(q):undefined}>
         <Field name={name+" 가격"} placeholder="가격 입력" value={offerText(q)} save={text=>line(k,{text})} fix={priceOptions}/>
        </div>
        <div className="line-sum">{q?<><b>{span(q.low*qty,q.high*qty)}</b>{Object.keys(sl!.prices).length>1&&<small>{store[sl!.active]}</small>}</>:<span>—</span>}</div>
        <button className="icon-btn line-toggle" title={action} aria-label={action} aria-expanded={open} onClick={()=>expand(open?"":k)}><ChevronDown/></button>
       </div>
       {open&&<Offers u={u} kind={k} slot={sl} controls={controls} editSpecs={()=>editSpecs(k)}/>}
      </div>
     })}
    </div>:invoice?<div className="invoice-summary">
      <div className="between"><h2>첨부한 품목</h2><button className="bare link" onClick={()=>select("quote")}>내 견적으로 돌아가기<ChevronRight/></button></div>
      {slots.map(sl=>{const q=sl.prices[sl.active];return <div className="between bill-line" key={sl.kind}><Kind kind={sl.kind}/><span className="grow">{sl.part.name}</span><small>{sl.qty}개</small><b>{q?span(q.low*sl.qty,q.high*sl.qty):"미정"}</b></div>})}
    </div>:<section>{source}</section>}
    {(book||invoice)&&<details className="fold book-specs"><summary>사양 직접 입력·수정{Object.keys(o.changes).length?" · "+Object.keys(o.changes).length+"개 수정":""}</summary>{source}</details>}
    {book&&compare.count>0&&<div className="compare-offers"><b>두 판매처 모두 입력한 {compare.count}종</b>
      {shops.map(x=><span key={x}>{store[x]}　{span(...compare[x])}</span>)}
    </div>}
   </section>
   <aside className="book-review" ref={reviewPanel}>
    {(book||invoice)&&<div className="book-totals">
     <div className="between"><b>{t.unknown.length?"입력한 금액":"견적 합계"}</b><small>{saving?"저장 중":t.priced?t.priced+"개 품목":""}</small></div>
     <strong aria-live="polite">{t.priced?span(t.low,t.high):"—"}</strong>
     {book&&<div className="book-budget"><label>예산<Field name="예산" placeholder="예산 입력" value={s.budget?won(s.budget):""} save={value=>write("budget",{value})}/></label>
      {remaining!=null&&!!t.priced&&<><div className="bar"><i className={remaining<0?"over":""} style={{width:Math.min(100,t.high/s.budget!*100)+"%"}}/></div>
       <div className={"right "+(remaining<0?"accent":"positive")}>{won(Math.abs(remaining))} {remaining<0?"초과":"남음"}</div></>}
     </div>}
     {t.unknown.length>0&&<small>가격 미정　{t.unknown.join(", ")}</small>}
    </div>}
    <details className="review-options"><summary>평가 조건 <small>선택 사항</small><ChevronDown/></summary>{conditions}</details>
    <div className="review-buttons">
     {ready?<><button className="solid" disabled={reviewing||!u.canUseAI} onClick={review}>AI 견적 평가<ArrowRight/></button>
       <small>{u.canUseAI?"사양 검색과 평가에 API 요금이 발생할 수 있습니다.":u.quotaText}</small></>:
       <button className="bare muted" onClick={()=>{u.configPage(0);u.go(4)}}>API 키 등록<ChevronRight/></button>}
     {lastError&&<small className="accent">{lastError}</small>}
    </div>
   </aside>
  </div>
 </div>
}
