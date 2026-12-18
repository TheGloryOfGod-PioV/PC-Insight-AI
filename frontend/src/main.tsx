import {useEffect,useLayoutEffect,useRef,useState,ReactNode} from "react"
import {createRoot} from "react-dom/client"
import {ArrowDown,ArrowUp,ArrowUpRight,ArrowLeft,ArrowLeftRight,ChevronRight,Plus,Check,Search,ReceiptText,MessageSquareText,History as Past,Settings,Monitor,SquarePen,X,BookOpen,ImagePlus} from "lucide-react"
import {rpc,Payload,State,Match,Part,Row,Shop,Slot,RecordRow,store,shops,num,won,span,time} from "./types"
import Specs,{Kind} from "./specs"
import {PriceForm} from "./prices"
import {ChartNoAxesColumn,ArrowUpFromLine,Gamepad2,Combine} from "lucide-react"
import {useStudio,call,Item} from "./useStudio"
import {Dashboard,MyPC,TopActions} from "./dashboard"
import {AnalysisPage,Reports,Dialogs} from "./analysis"
import Preferences,{QuotaNotice} from "./settings"
import Manual from "./manual"
import {Offer,Product,ProductList,Recommendations,SearchDialog} from "./partSearch"
import type {Alternative,Report,Info,Quota} from "./useStudio"
import {ActionMessage,ChatHistory,Dialogue,MessageLinks} from "./ChatHistory"
import "./style.css"
import "./studio.css"
import "./quote.css"
import "./web.css"
import {ChatReply,ChatWelcome,Thinking} from "./ChatReply"
import "./interaction.css"

const pages:Record<number,[string,typeof Monitor]>={
 5:["내 PC",Monitor],1:["내 견적",ReceiptText],7:["분석·비교",ChartNoAxesColumn],
 2:["AI 상담",MessageSquareText],12:["사용설명서",BookOpen],4:["설정",Settings],
}
const analysisTools=[[7,"업그레이드",ArrowUpFromLine],[9,"게임 성능",Gamepad2],[10,"호환성",Combine],[0,"사양 비교",ArrowLeftRight]] as const
type Dialog="pick"|"match"|"price"|"confirm"|"detect"|"budget"|"detail"|"ask"|"none"|"verify"|"products"
type Message=ActionMessage&{me?:boolean,body:string,analysisTarget?:string,kind?:string,products?:Product[],reportId?:string,waitingId?:string,
 offer?:Offer,budget?:string,ticket?:string,question?:string,pick?:string,match?:Match,rows?:Row[],picked?:Pick<Part,"id"|"name">[]}
type Detected={kind:string,name:string,match:Match}
type Result={name:string,summary:string,sources:string[]}
type Query={type:string,intent?:any,body:string,fallback?:boolean,report?:Report,match?:Match,question?:string,ticket?:string,value:string,kind:string,text:string,query:string,rows:Row[]}
type Prompt={title:string,body:string,label:string,run:()=>Promise<void>}
const blank:Match={kind:"cpu",query:"",status:"none",items:[]}
type Startup={state:State,lab:Info,quota:Quota|null,dialogue:Dialogue}
type CatalogPage={items:Pick<Part,"id"|"name"|"info">[],total:number}

function PartChoices({kind,query,pick,fail}:{kind:string,query:string,pick:(name:string)=>void,fail:(e:any)=>void}){
 const [page,setPage]=useState<CatalogPage>({items:[],total:0})
 const [loading,setLoading]=useState(false)
 const pending=useRef<AbortController|undefined>(undefined)
 const more=async()=>{
  if(pending.current)return
  const controller=new AbortController()
  pending.current=controller
  setLoading(true)
  try{
   const result=await rpc<CatalogPage>("browse",{kind,query,offset:page.items.length},controller.signal)
   if(!controller.signal.aborted)setPage({total:result.total,items:[...page.items,...result.items]})
  }catch(e){if(!controller.signal.aborted)fail(e)}
  finally{
   if(pending.current===controller){pending.current=undefined;setLoading(false)}
  }
 }
 // The parent keys this list by the exact search, so old pages cannot leak into a new query.
 useEffect(()=>{
  const timer=window.setTimeout(more,query?150:0)
  return ()=>{window.clearTimeout(timer);pending.current?.abort();pending.current=undefined}
 },[])
 if(!page.items.length)return null
 return <div className="choices">
  {page.items.map(p=><button key={p.id} onClick={()=>pick(p.name)}><div><b>{p.name}</b><div className="hint">{p.info}</div></div><ChevronRight/></button>)}
  {page.items.length<page.total&&<button disabled={loading} onClick={more}>더 보기　{page.items.length.toLocaleString()} / {page.total.toLocaleString()}</button>}
 </div>
}

function App(){
 const [s,state]=useState<State>()
 const [page,pageTo]=useState(5)
 const [lastAnalysis,remember]=useState(7)
 const [dialog,setDialog]=useState<Dialog>()
 const [error,setError]=useState("")
 const [busy,setBusy]=useState("")
 const [kind,setKind]=useState("cpu")
 const [query,setQuery]=useState("")
 const [continuation,setContinuation]=useState<string>()
 const [pref,setPref]=useState<Shop>("danawa")
 const [match,setMatch]=useState<Match>(blank)
 const [result,setResult]=useState<Result>()
 const [queue,setQueue]=useState<Row[]>([])
 const [part,setPart]=useState<Part>()
 const [found,setFound]=useState<Detected[]>([])
 const [budget,setBudget]=useState("")
 const [key,setKey]=useState("")
 const [prompt,setPrompt]=useState<Prompt>()
 const [text,setText]=useState("")
 const [photo,setPhoto]=useState("")
 const [reading,setReading]=useState(false)
 const photoInput=useRef<HTMLInputElement>(null)
 const reader=useRef<FileReader|null>(null)
 const [scope,setScope]=useState("")
 const [market,setMarket]=useState<Shop|"">("")
 const [offer,setOffer]=useState<Offer>()
 const [messages,setMessages]=useState<Message[]>([])
 const [thinking,setThinking]=useState(false)
 const sending=useRef(false)
 const [compareResult,showCompare]=useState(false)
 const fromFile=useRef<{total:string}|null>(null)
 const log=useRef<HTMLDivElement>(null)
 const [showLatest,setShowLatest]=useState(false)
 const follow=useRef(true)
 const atLatest=()=>{
  const el=log.current
  if(!el)return
  follow.current=el.scrollHeight-el.clientHeight-el.scrollTop<44
  setShowLatest(!follow.current)
 }
 const content=useRef<HTMLDivElement>(null)
 const saveNote=(body:string,reportId?:string)=>call("chatNote",{body,reportId}).catch(fail)
 const say=(body:string,k?:string)=>{setMessages(ms=>[...ms,{body,kind:k}]);saveNote(body)}
 const fail=(e:any)=>setError(e?.message||String(e))
 const close=()=>{setDialog(undefined);setError("");fromFile.current=null}
 const go=(n:number)=>{
  close()
  showCompare(false)
  if(analysisTools.some(([id])=>id===n))remember(n)
  if(n===2&&page!==2)u.note("")
  pageTo(n)
  content.current?.scrollTo(0,0)
 }
 const doWork=async(fn:()=>Promise<any>,msg="처리 중")=>{
  if(busy)return
  setBusy(msg);setError("")
  try{await fn()}catch(e){fail(e)}finally{setBusy("")}
 }
 const change=async(a:string,p:Payload={})=>{
  const data=await rpc<State>(a,p)
  if(a==="estimate"){setScope(data.focus||"");setMarket(data.slots.find(sl=>sl.kind===data.focus)?.active||"")}
  state(data)
  return data
 }
 const u=useStudio(s,go,fail,change)
 const clearPhoto=()=>{
  reader.current?.abort();reader.current=null
  setReading(false);setPhoto("")
 }
 const attachPhoto=(files:File[])=>{
  if(sending.current||!files.length)return
  clearPhoto();setError("")
  if(files.length>1){setError("사진을 한 장씩 첨부해 주세요.");return}
  const file=files[0]
  if(!/^image\/(jpeg|png|webp)$/.test(file.type)){setError("JPG, PNG, WebP 사진을 선택하세요.");return}
  if(!file.size||file.size>10*1024*1024){setError("10MB 이하 사진을 선택하세요.");return}
  const task=new FileReader()
  reader.current=task;setReading(true)
  task.onload=()=>{setPhoto(String(task.result));setReading(false)}
  task.onerror=()=>{clearPhoto();setError("사진을 읽지 못했어요.")}
  task.readAsDataURL(file)
 }
 const loadConversation=(d:Dialogue)=>{
  clearPhoto()
  follow.current=true;setMessages(d.messages);setText("");setScope("");setMarket("")
  u.setReport(undefined);u.setWait(undefined);setOffer(undefined)
 }
 const restore=async()=>{
  await change("state");await u.refresh()
  u.setAnalysisTarget("pc")
  u.setReceipt({target:"quote",total:""})
  loadConversation(await call<Dialogue>("dialogue"))
 }
 useEffect(()=>{
  const controller=new AbortController()
  rpc<Startup>("bootstrap",{},controller.signal).then(data=>{
   if(controller.signal.aborted)return
   state(data.state)
   setMessages(data.dialogue.messages)
   u.initialize(data.lab,data.quota)
  }).catch(e=>{if(!controller.signal.aborted)fail(e)})
  return ()=>controller.abort()
 },[])
 useLayoutEffect(()=>{
  const el=log.current
  if(!el){follow.current=true;return}
  if(follow.current){
   // Reveal the start of a tall answer. Never move the page or the composer.
   const reply=el.querySelector<HTMLElement>(".message:last-of-type")
   const top=reply&&reply.offsetHeight>el.clientHeight-32?reply.offsetTop-12:el.scrollHeight
   el.scrollTop=top
  }
  atLatest()
 },[messages,page,thinking])
 useEffect(()=>{
  const el=log.current
  if(!el)return
  const observer=new ResizeObserver(()=>{
   if(follow.current)el.scrollTop=el.scrollHeight
   atLatest()
  })
  observer.observe(el)
  return ()=>observer.disconnect()
 },[page])
 useEffect(()=>{
  const esc=(e:KeyboardEvent)=>{if(e.key==="Escape"&&!busy)close()}
  window.addEventListener("keydown",esc)
  return ()=>window.removeEventListener("keydown",esc)
 },[busy])
 if(!s||!u.lab)return <div className="load">{error?<div>{error} <button onClick={()=>location.reload()}>다시 연결</button></div>:"PC Insight AI　·　저장된 구성 확인 중"}</div>
 const slot=(k:string)=>s.slots.find(x=>x.kind===k)
 const picker=(k="cpu")=>{setKind(k);setQuery("");setPref("danawa");setQueue([]);setDialog("pick")}
 const price=(r:Row[])=>{setQueue(r);setDialog("price")}
 const askBudget=(v?:string)=>{setBudget(v??(s.budget?String(s.budget):""));setDialog("budget")}
 const confirm=(p:Prompt)=>{setPrompt(p);setDialog("confirm")}
 const recall=(r:RecordRow)=>confirm({title:"이전 가격 다시 사용",body:`${r.name} · ${store[r.quote.shop]} · ${time(r.quote.date)}\n${span(r.quote.low,r.quote.high)} × ${r.quote.qty}개\n${slot(r.kind)?"현재 모델은 유지하고 가격과 수량을 바꿉니다.":"이 품목을 견적에 다시 담습니다."}`,label:"견적에 반영",run:async()=>{await change("recall",{entry:r.entry,priceOnly:true});close()}})
 const remove=(sl:Slot)=>confirm({title:"견적에서 빼기",body:sl.part.name+"\n입력했던 가격은 이 부품의 이전 가격에서 다시 쓸 수 있습니다.",label:"빼기",run:async()=>{await change("remove",{kind:sl.kind});close()}})
 const selectPart=async(p:Part,shop?:Shop,pending=queue,selected=match)=>{
  const rows=pending.map(r=>r.match===selected?{...r,id:p.id,model:p.name,shop:r.shop||shop||p.preferred,match:undefined}:r)
  const next=rows.find(r=>r.match)
  if(next?.match){
   setPref(next.shop||"danawa")
   if(next.match.status==="none")await searchPart(next.match,rows)
   else showMatch(next.match,rows)
   return
  }
  if(rows.some(r=>r.invoice)){price(rows);return}
  if(rows.some(r=>r.text)){
   if(rows.some(r=>!r.text))rows.forEach(r=>{if(!r.text)r.text="미정"})
   price(rows);return
  }
  if(rows.length>1){price(rows.map(r=>({...r,text:"미정"})));return}
  const data=await change("choose",{id:p.id,kind:p.kind,shop:shop||p.preferred,keepEstimate:true})
  const sl=data.slots.find(x=>x.kind===p.kind)!
  setScope(p.kind);setMarket(sl.active);setPart(p)
  if(page===2){say(`${p.name}을(를) 선택했습니다.\n${p.info?p.info+"\n":""}얼마인지 제게 알려주시면 반영하겠습니다.`,p.kind);close()}
  else{
   if(u.receipt.target!=="quote")u.setReceipt({target:"quote",total:""})
   if(page!==1)go(1)
   else close()
   u.note(p.name+" 추가됨")
  }
 }
 const showMatch=(r:Match,rows:Row[]=[])=>{setMatch(r);setQueue(rows);setResult(undefined);setDialog("match")}
 const searchPart=async(hit:Match,rows:Row[]=[])=>{
  setMatch(hit);setQueue(rows);setResult(undefined)
  if(!s.hasKey||!u.canUseAI){setDialog("none");return}
  try{
   const res=await u.metered(rpc<Result>("external",{token:hit.token,none:true,consent:true}))
   setResult(res);setDialog("verify")
  }catch(e){setDialog("none");fail(e)}
 }
 const resolve=(name=query)=>doWork(async()=>{
  const hit=await rpc<Match>("resolve",{kind,query:name})
  if(hit.status==="exact"&&page!==2)await selectPart(hit.items[0],pref==="ali"?"ali":hit.items[0].preferred,[])
  else if(hit.status==="none")await searchPart(hit)
  else showMatch(hit)
 })
 const proceed=async(items:Item[],total:string)=>{
  const rows=await Promise.all(items.map(async (r):Promise<Row>=>{
   const row={...r,model:r.model.trim(),text:r.text.trim(),invoice:true}
   if(!row.model)return row
   const hit=await rpc<Match>("resolve",{kind:row.kind,query:row.model})
   if(hit.status==="exact"){
    const p=hit.items[0]
    return {...row,id:p.id,model:p.name,shop:p.preferred}
   }
   if(hit.status==="none")return {...row,unlisted:hit.token}
   return {...row,match:hit}
  }))
  const first=rows.find(r=>r.match)
  fromFile.current={total}
  setPref("danawa")
  if(first?.match)showMatch(first.match,rows)
  else price(rows)
 }
 const scan=()=>doWork(async()=>{setFound(await rpc<Detected[]>("detect"));setDialog("detect")},"Windows에서 부품명 확인 중")
 const useResolved=async(p:Part)=>{
  const pending=messages.at(-1)
  if(page===2&&pending?.actionKey&&pending.match?.token===match.token){
   close()
   await resume({key:pending.actionKey,selected:p.id,manual:true})
  }else await selectPart(p,pref)
 }
 const manual=()=>doWork(async()=>{
  const p=await rpc<Part>("manual",{token:match.token,none:true,preferred:pref})
  await change("state");await useResolved(p)
 })
 const external=()=>doWork(()=>searchPart(match,queue),"제품 사양을 검색하고 있습니다")
 const review=()=>doWork(async()=>{
  const p=await rpc<Part>("confirmExternal",{token:match.token,none:true,verified:true,preferred:pref})
  await change("state");await useResolved(p)
 })
 const open=async(r:Row,x:Shop)=>{
  try{await rpc("open",{kind:r.kind,id:r.id,shop:x});setScope(r.kind);setMarket(x)}catch(e){fail(e)}
 }
 const showAnalysis=()=>{
  const t=s.totals
  const lines=[t.priced?`입력된 부품 합계　${span(t.low,t.high)}`:"아직 입력한 가격이 없습니다.",s.budget?"예산　"+won(s.budget):"예산 미설정",...t.tips,...s.checks.map(c=>c.title+"　"+c.description)]
  say(lines.join("\n"))
 }
 const specs=(items:Alternative[])=>items.map(a=>[a.title+"　"+a.criteria.join(" · "),a.note].filter(Boolean).join("\n"))
 const products=(kind:string)=>doWork(async()=>{
  close()
  const {products,spec}=await u.metered(call<Recommendations>("products",{kind,ticket:offer?.ticket,consent:true}))
  const body=spec.title+" · "+spec.criteria.join(" · ")+"\n"+(products.length?
   "사양에 맞는 추천 제품 "+products.length+"개입니다."+(products.length<3?" 나머지는 다나와에서 사양과 출처를 확인하지 못했습니다.":""):
   "다나와에서 사양과 출처를 함께 확인한 제품이 없습니다.")
  setMessages(ms=>[...ms,{body,products}])
  saveNote([body,...products.map(x=>x.name)].join("\n"))
 },"다나와에서 사양에 맞는 제품을 찾고 있습니다")
 const openResult=(view:string)=>{
  if(view==="compare"){go(0);showCompare(true)}
  else if(view==="quote"){u.setReceipt({...u.receipt,target:"quote"});go(1)}
  else if(view==="settings"||view==="backup"){u.configPage(1);go(4)}
  else if(view==="monitor"||view==="saved")u.pc(view==="monitor"?1:4)
  else go(({pc:5,analysis:7,manual:12,history:11} as Record<string,number>)[view])
 }
 const applied=async(m:Message)=>{
  setMessages(ms=>[...ms,m])
  const data=await change("state")
  if(m.analysisTarget)u.setAnalysisTarget(m.analysisTarget)
  else if(u.analysisTarget.startsWith("q_")&&!data.estimates.some(x=>x.id===u.analysisTarget))u.setAnalysisTarget("pc")
  if(m.view==="quote"){
   setScope(data.focus||"");setMarket(data.slots.find(sl=>sl.kind===data.focus)?.active||"")
   u.setReceipt({...u.receipt,target:"quote"})
  }
  if(m.match?.status==="none"&&m.actionKey)await searchPart(m.match)
  if(m.reportId)u.setReport(await call<Report>("get",{id:m.reportId}))
 }
 const resume=async(p:Payload)=>{
  if(sending.current)return
  sending.current=true;follow.current=true;setThinking(true)
  try{await applied(await u.metered(call<Message>("actOnChat",{...p,consent:true})))}
  catch(e){fail(e)}
  finally{sending.current=false;setThinking(false)}
 }
 const photoAI=s.hasKey
 const sendDraft=()=>{
  if(reading||!s.hasKey||!u.canUseAI)return
  void send(text,scope,undefined,[],photo)
 }
 const send=async(v:string,k=scope,ticket?:string,picked:Pick<Part,"id"|"name">[]=[],image="")=>{
  const input=v.trim()||(image?"이 사진을 보고 설명해 줘.":""),chosen=picked.at(-1)
  if(!input||busy||u.running||sending.current)return
  if(!s.hasKey){u.configPage(0);go(4);return}
  sending.current=true
  follow.current=true
  setThinking(true)
  if(!ticket)setMessages(ms=>[...ms,{me:true,body:image?"[사진] "+input:chosen?.name||input}])
  if(!ticket&&!chosen)setText("")
  close()
  const respond=(m:Message)=>setMessages(ms=>[...ms,m])
  try{
   const data={text:input,kind:k,report:u.report?.id}
   await u.readyForChat()
   const reply=await u.metered(call<Query&Message>("assist",{...data,ticket,selected:picked.map(p=>p.id),consent:true,image:image?image.split(",")[1]:undefined}))
   if(image){
    if(reply.fallback)setText(v)
    else clearPhoto()
   }
   if(reply.type==="action"){await applied(reply);return}
   if(reply.type==="answer"){
    if(reply.analysisTarget)u.setAnalysisTarget(reply.analysisTarget)
    if(reply.report)u.setReport(reply.report)
    respond({body:reply.body,reportId:reply.report?.id})
    return
   }
   const intent=reply.intent
   if(intent?.kind==="specs"){
    say([intent.message,...specs(intent.choices)].filter(Boolean).join("\n")||"최근 분석에 대체 사양이 없습니다. 부품 규격을 입력한 뒤 다시 검사해 주세요.")
    return
   }
   if(intent?.kind==="products"){
    if(!intent.choices.length)say(intent.message)
    else{
     const body=specs(intent.choices).join("\n")
     respond({body,offer:intent});saveNote(body)
    }
    return
   }
   if(intent){
    const res=await u.analyze({...u.defaults(intent.kind),...intent,declared:intent.target==="invoice"?u.receipt.total:"",budget:intent.budget||s.budget||"",question:input},false)
    if(res.report){
     const body=[res.report.summary,...specs(res.report.requirements||[]),...specs(res.report.alternatives||[])].join("\n")
     respond({body,reportId:res.report.id});saveNote(body,res.report.id)
    }else if(res.waiting){
     const body=res.waiting.need.join(", ")+" 정보를 알려주세요."
     respond({body,waitingId:res.waiting.id});saveNote(body)
    }
    return
   }
   if(reply.type==="analysis"){showAnalysis();return}
   if(reply.type==="budget"){respond({body:"견적에 반영할 예산을 확인해 주세요.",budget:reply.value});return}
   if(reply.type==="ask"){respond({body:reply.text,ticket:reply.ticket,question:input});return}
   if(reply.type==="links"){
    const sl=slot(reply.kind)
    if(!sl){const body=s.kinds[reply.kind]+" 모델을 먼저 선택해 주세요.";respond({body,pick:reply.kind});saveNote(body);return}
    setScope(reply.kind);setMarket(sl.active)
    say(sl.part.name+"\n"+(sl.part.details.map(x=>x.join(" ")).join(" · ")||sl.part.info||"")+"\n얼마인지 제게 알려주시면 반영하겠습니다.",reply.kind)
    return
   }
   const rows=(reply.rows||[]).map(r=>({...r,shop:r.shop||(r.kind===scope?market:"")}))
   const hit=reply.match||rows.find(r=>r.match)?.match
   if(hit){
    if(hit.status==="none"&&!reply.question){
     setPref(rows.find(r=>r.match===hit)?.shop||"danawa")
     await searchPart(hit,rows)
     return
    }
    const body=hit.status==="exact"?"일치하는 부품을 찾았습니다.":hit.items.length?"이 중에 찾는 부품이 있나요?":hit.query+"과 일치하는 부품을 찾지 못했습니다."
    respond({body,match:hit,question:reply.question,rows,picked})
   }else respond({body:"견적에 반영할 가격을 확인해 주세요.",rows})
  }catch(e:any){
   if(image)setText(v)
   say(e?.message||"답변을 불러오지 못했습니다. 다시 시도해 주세요.")
  }finally{
   sending.current=false
   setThinking(false)
  }
 }
 const openComparisonQuote=(i:number)=>u.task("견적을 여는 중",async()=>{
  const id=s.compareRefs[i]||(i?"b":"a")
  if(id!=="quote"&&id!==s.estimateId&&id!==s.quoteSource?.key){
   const op=id==="draft"?"draft":id.startsWith("q_")?"load":"source"
   const data=await change("estimate",{op,id})
   if(data.estimateNotice?.includes("보관했습니다"))u.note(data.estimateNotice)
  }
  u.setReceipt({...u.receipt,target:"quote"})
  go(1)
 })
 const chatActions=(m:Message)=>{
  const hit=m.match
  if(m.actionKey&&!hit)return <div className="row approval"><button onClick={()=>resume({key:m.actionKey,cancel:true})}>취소</button>
   <button className="solid" onClick={()=>resume({key:m.actionKey,confirmed:true})}>확인하고 적용</button></div>
  if(hit)return <div className="chat-matches">
   {!!hit.items.length&&<div className="choices">{hit.items.map(p=><button key={p.id} onClick={()=>{
    if(m.actionKey){resume({key:m.actionKey,selected:p.id});return}
    if(m.question){send(m.question,hit.kind,undefined,[...m.picked||[],p]);return}
    const shop=m.rows?.find(r=>r.match===hit)?.shop||p.preferred
    setPref(shop)
    doWork(()=>selectPart(p,shop,m.rows,hit))
   }}><div><b>{p.name}</b><div className="hint">{p.info}</div></div><strong>{p.score}%</strong><ChevronRight/></button>)}</div>}
   {hit.status!=="exact"&&<div className="row"><button onClick={()=>setText(hit.query)}>다시 입력</button>
    <button onClick={()=>{
     if(m.question){send(m.question,hit.kind,undefined,[...m.picked||[],{id:"@none",name:"이 중에 없음"}]);return}
     setPref(m.rows?.find(r=>r.match===hit)?.shop||"danawa")
     doWork(()=>searchPart(hit,m.rows),"제품 사양을 검색하고 있습니다")
    }}>{hit.items.length?"이 중에 없음":"사양 다시 검색"}</button></div>}
  </div>
  if(m.offer)return <button className="bare link" onClick={()=>{setOffer(m.offer);setDialog("products")}}>다나와에서 제품 찾기<ChevronRight/></button>
  if(m.budget!==undefined)return <button onClick={()=>askBudget(m.budget)}>예산 확인</button>
  if(m.ticket)return <button onClick={()=>{setContinuation(m.ticket);setKind("cpu");setQuery(m.question||"");setDialog("ask")}}>부품 종류 선택</button>
  if(m.pick)return <button onClick={()=>picker(m.pick)}>부품 찾기</button>
  if(m.rows)return <button onClick={()=>price(m.rows!)}>가격 확인</button>
  if(m.kind)return promptShop(m.kind)
 }
 const done=(data:State,invoice:boolean)=>{
  if(fromFile.current){
   u.setReceipt({target:invoice?"invoice":"quote",total:invoice?fromFile.current.total:""})
   go(1)
   u.note(invoice?"첨부한 품목만 불러왔습니다.":"내 견적에 반영했습니다.")
   return
  }
  close();setScope(data.focus);setMarket(data.slots.find(sl=>sl.kind===data.focus)?.active||"")
  const t=data.totals
  if(page===2)say([t.priced?`반영했습니다. 입력된 부품 합계는 ${span(t.low,t.high)}입니다.`:"가격을 미입력으로 남겼습니다.",...t.tips].join("\n"))
  else go(1)
 }
 const promptShop=(k:string)=>{const sl=slot(k);return sl?<div className="row wrap chat-links">{[sl.part.preferred,...shops.filter(x=>x!==sl.part.preferred)].map(x=><button key={x} onClick={()=>open({kind:k,text:""},x)}>{store[x]} 검색<ArrowUpRight/></button>)}<button className="solid" onClick={()=>price([{kind:k,shop:scope===k&&market?market:sl.active,text:""}])}>가격 입력</button></div>:null}
 const selectKind=<select aria-label="부품 종류" value={kind} onChange={e=>setKind(e.target.value)}>{Object.entries(s.kinds).map(([v,n])=><option key={v} value={v}>{n}</option>)}</select>
 const storeChoice=<label className="line-check"><input type="checkbox" checked={pref==="ali"} onChange={e=>setPref(e.target.checked?"ali":"danawa")}/>중국산 저가형 · 알리익스프레스 우선</label>
 const keyInput=<div className="row wrap"><input type="password" placeholder={s.hasKey?"새 키로 교체":"OpenAI API 키"} autoComplete="off" value={key} onChange={e=>setKey(e.target.value)}/><button disabled={!key.trim()} onClick={()=>doWork(async()=>{await change("key",{value:key});setKey("")})}>키 저장</button></div>
 const info=(p:Part)=><><span className="eyebrow">{p.origin}　/　{s.kinds[p.kind]}</span><h2>{p.name}</h2>
   {p.details.length>0?<dl>{p.details.map(([k,v])=><div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>:<p>등록된 상세 사양이 없습니다.</p>}
   {(p.sources?.length?p.sources:[p.source]).map((url,index,all)=>url.startsWith("https://")&&<button className="bare link" key={index} title={url} onClick={()=>rpc("open",{id:p.id,index}).catch(fail)}>사양 출처{all.length>1?" "+(index+1):""}<ArrowUpRight/></button>)}
   {promptShop(p.kind)}
  </>
 let modal:ReactNode=null
 if(dialog==="products"&&offer)modal=<SearchDialog u={u} offer={offer} close={close} search={products}/>
 if(dialog==="pick")modal=<><h2>부품 찾기</h2>
  <form onSubmit={e=>{e.preventDefault();resolve()}} className="row inputs">{selectKind}<input autoFocus aria-label="모델명" maxLength={150} value={query} onChange={e=>setQuery(e.target.value)} placeholder="제조사 또는 모델명"/><button className="solid" disabled={!query.trim()}><Search/>찾기</button></form>
  {storeChoice}
  <small>목록에 없는 제품은 AI가 사양을 검색합니다. API 요금이 발생할 수 있습니다.</small>
  {s.counts[kind]>0&&<PartChoices key={JSON.stringify([kind,query,s.counts[kind]])} kind={kind} query={query} pick={resolve} fail={fail}/>}
  <footer>{s.web.localHardware&&u.cfg.permission&&<button className="bare" onClick={scan}><Monitor/>내 PC에서 확인</button>}{page!==1&&<button onClick={()=>price([{kind,text:"",shop:pref}])}>{slot(kind)?"현재 부품 가격 입력":"모델 없이 가격 입력"}</button>}</footer>
 </>
 if(dialog==="match")modal=<><div className="eyebrow">{s.kinds[match.kind]}　/　{match.query}</div>
  <h2>{match.status==="exact"?"일치하는 부품을 찾았습니다":match.items.length?"이 중에 찾는 부품이 있나요?":"일치하는 부품이 없습니다"}</h2>
  {match.items.length>0&&<div className="choices">{match.items.map(p=><button key={p.id} onClick={()=>doWork(()=>selectPart(p,pref==="ali"?"ali":p.preferred))}>
   <div><b>{p.name}</b><div className="hint">{p.origin}　{p.info}</div></div><strong>{p.score}%</strong><ChevronRight/>
  </button>)}</div>}
  {match.status!=="exact"&&<footer>{!fromFile.current&&<button onClick={()=>{setKind(match.kind);setQuery(match.query);setDialog("pick")}}>다시 입력</button>}<button className="solid" onClick={external}>이 중에 없음<ChevronRight/></button></footer>}
 </>
 if(dialog==="none")modal=<><span className="eyebrow">{s.kinds[match.kind]}　/　보유 자료 확인 완료</span><h2>{match.query}</h2>
   {storeChoice}
   <button className="solid full" onClick={manual}><SquarePen/>이 이름으로 직접 추가</button>
   <div className="ruled"><h3>외부 사양 검색</h3><p>부품 종류와 모델명만 OpenAI에 전송합니다. 검색 비용이 발생할 수 있습니다.</p>
    {!s.hasKey&&keyInput}
    <p className="chat-quota">{u.quotaText}</p>
    <button disabled={!s.hasKey||!u.canUseAI} onClick={external}><Search/>사양 검색</button>
   </div></>
 if(dialog==="verify"&&result)modal=<><span className="eyebrow">외부 검색　/　사양 확인 필요</span><h2>{result.name}</h2><p>{result.summary}</p>
  {result.sources.map((url,i)=><button className="bare link source" key={i} onClick={()=>rpc("open",{token:match.token,index:i}).catch(fail)}>{url}<ArrowUpRight/></button>)}
  <footer><button onClick={()=>setDialog("none")}>돌아가기</button><button className="solid" onClick={review}>확인하고 저장</button></footer></>
 if(dialog==="price")modal=<PriceForm s={s} change={change} onError={fail} initial={queue} done={done} open={open} close={close}/>
 if(dialog==="detail"&&part)modal=info(part)
 if(dialog==="confirm"&&prompt)modal=<><h2>{prompt.title}</h2><p className="pre">{prompt.body}</p><footer><button onClick={close}>취소</button><button className="solid" onClick={()=>doWork(prompt.run)}>{prompt.label}</button></footer></>
 if(dialog==="detect")modal=<><h2>내 PC에서 견적에 담을 부품 선택</h2>
  <div className="choices">{found.map((r,i)=><button key={i} onClick={()=>{setPref("danawa");showMatch(r.match)}}><Kind kind={r.kind}/><div>{s.kinds[r.kind]}　{r.name}<div className="hint">{r.match.status==="exact"?"보유 자료 일치":`90% 이상 후보 ${r.match.items.length}개`}</div></div><ChevronRight/></button>)}</div>
  {!found.length&&<p>읽을 수 있는 장치를 찾지 못했습니다.</p>}<footer><button onClick={()=>picker()}>직접 입력</button></footer></>
 if(dialog==="ask")modal=<><h2>어떤 부품에 대한 내용인가요?</h2><p>{query}</p><div className="row">{selectKind}<button className="solid" onClick={()=>{setScope(kind);send(query,kind,continuation)}}>이 부품으로 계속</button></div></>
 if(dialog==="budget")modal=<><h2>예산 설정</h2>
  <form onSubmit={e=>{e.preventDefault();doWork(async()=>{const data=await change("budget",{value:budget});close();if(page===2)say((data.budget?"예산을 "+won(data.budget)+"으로 설정했습니다.":"예산을 해제했습니다.")+"\n"+data.totals.tips.join("\n"))})}}>
  <input className="full" autoFocus value={budget} onChange={e=>setBudget(e.target.value)} aria-label="예산" placeholder="예) 150만 원 · 비우면 해제"/><footer><button className="solid">저장</button></footer></form></>
 const analysis=analysisTools.some(([id])=>id===page)
 const section=page===6?5:analysis||page===11?7:page
 const navButton=(i:number)=>{
  const [title,Icon]=pages[i]
  return <button key={i} data-page={i} aria-current={section===i?"page":undefined} className={"nav "+(section===i?"current":"")} onClick={()=>go(i===7?lastAnalysis:i)}><Icon/>{title}{i===1&&s.slots.length>0&&<small>{s.slots.length}</small>}</button>
 }
 return <div className={"app "+(u.isDark?"dark":"")}>
  <nav>
   <div className="brand"><svg viewBox="0 0 31 30" width="29" height="28" fill="currentColor" aria-hidden="true"><path d="M2 23V12l6-3v11zm9 0V7l6-3v16zm9 0V12l6-3v11z"/><path d="M2 26h24" stroke="currentColor" strokeWidth="2"/><circle fill="var(--hot)" cx="23" cy="4.6" r="3.2"/></svg>PC Insight AI</div>
   <div className="nav-pages"><div className="navset">{[5,1,7,2].map(navButton)}</div></div>
   <div className="navset set3">{navButton(12)}{navButton(4)}</div>
  </nav>
  <div className="main">
   {(page===5||page===6||page===2)&&<header>
    {page===6?<button className="bare" onClick={()=>go(5)}><ArrowLeft/>내 PC</button>:<h1>{pages[page][0]}</h1>}
    <TopActions u={u} page={page}/>
   </header>}
   <div ref={content} className="content"><div key={page} className={"inner "+(page===2?"chat-page":"")}>
    {page===5&&<Dashboard u={u} send={input=>{go(2);send(input)}}/>}
    {page===6&&<MyPC u={u} pick={picker} detect={scan}/>}
    {analysis&&<>
     <div className="between page-title"><h1>분석·비교</h1><button onClick={()=>go(11)}><Past/>분석 기록</button></div>
     <div className="analysis-tools">{analysisTools.map(([id,label,Icon])=><button key={id} data-tool={id} aria-pressed={page===id} onClick={()=>go(id)}><Icon/>{label}</button>)}</div>
     {page!==0&&<AnalysisPage key={page} u={u} page={page} pick={picker}/>}
    </>}
    {page===11&&<button className="bare report-back" onClick={()=>go(lastAnalysis)}><ArrowLeft/>분석·비교</button>}
    {page===11&&<Reports u={u}/>}
    {page===12&&<Manual u={u}/>}
    {page===0&&<Specs u={u} initialReport={compareResult}/>}
    {page===1&&<AnalysisPage key={page} u={u} page={page} pick={picker}
     controls={{pick:picker,price,recall,remove,detail:sl=>{setPart(sl.part);setDialog("detail")}}}/>}
    {page===2&&<>
     <div className="between wrap chat-head">
      <div role="status" className="chat-quota">{u.quotaText}</div>
      <div className="row chat-history-actions">
       <button className="jump-chat" title="최신 답변으로" aria-label="최신 답변으로" style={{visibility:showLatest?"visible":"hidden"}} onClick={()=>{
        const el=log.current
        if(el)el.scrollTop=el.scrollHeight
       }}><ArrowDown/></button>
       <ChatHistory u={u} load={loadConversation} disabled={thinking||!!busy}/></div>
     </div>
     <div className="chat-stage">
     <div ref={log} className="log" role="log" aria-label="상담 대화" onScroll={atLatest}>
      {!messages.length&&<ChatWelcome send={send}/>}
      {messages.map((m,i)=>{
       const wait=m.waitingId&&u.lab.waiting.find(x=>x.id===m.waitingId)
       const prior=messages[i-1]?.me?messages[i-2]:messages[i-1]
       return <article aria-label={m.me?"내 질문":"AI 답변"} className={"message "+(m.me?"me":"reply")} key={i}>
        {m.me?<div className="bubble">{m.body}</div>:<ChatReply text={m.body} previous={prior?.body}
         profiles={s.profiles} openQuote={i===messages.length-1&&!thinking&&m.view==="compare"&&!m.actionKey&&!s.compareRefs.includes("invoice")?openComparisonQuote:undefined}/>}
        {m.products&&<ProductList u={u} items={m.products}/>}

        <MessageLinks m={m} last={i===messages.length-1&&!thinking} open={openResult} undo={()=>resume({undoId:m.undoId})}/>
        {m.reportId&&u.lab.history.some(r=>r.id===m.reportId)&&<button className="bare link" onClick={()=>u.open(m.reportId!)}>보고서 보기<ChevronRight/></button>}
        {wait&&<button className="bare link" onClick={()=>u.setWait(wait)}>추가 조건 입력<ChevronRight/></button>}
        {i===messages.length-1&&!thinking&&chatActions(m)}
       </article>
      })}
      {thinking&&<Thinking/>}
      {!thinking&&(!messages.length||messages.at(-1)?.reportId===u.report?.id)&&[...u.report?.alternatives||[],...u.report?.requirements||[]].some(a=>a.criteria.length>0)&&<button className="bare link" onClick={()=>send("이 사양에 맞는 구체적인 제품을 추천해 줘")}>대체 사양으로 제품 추천받기<ChevronRight/></button>}
      {!thinking&&u.report&&!messages.some(m=>m.reportId===u.report?.id)&&<button className="bare link" onClick={()=>u.show(true)}>최근 분석 근거와 보고서<ChevronRight/></button>}
     </div>
     </div>
     <div className="composer" onDragOver={e=>{if(e.dataTransfer.types.includes("Files"))e.preventDefault()}}
      onDrop={e=>{e.preventDefault();attachPhoto(Array.from(e.dataTransfer.files))}}
      onPaste={e=>{
       const files=Array.from(e.clipboardData.files)
       if(files.length){e.preventDefault();attachPhoto(files)}
      }}>
      {reading&&<small role="status">사진 준비 중…</small>}
      {photo&&<div className="chat-photo">
       <img src={photo} alt="첨부 사진 미리보기" onError={()=>{clearPhoto();setError("사진을 열 수 없어요. 다른 사진을 선택하세요.")}}/>
       {!photoAI&&<button className="bare link" onClick={()=>{u.configPage(0);go(4)}}>API 키 등록<ChevronRight/></button>}
       <button className="icon-btn" disabled={thinking} aria-label="사진 삭제" onClick={clearPhoto}><X/></button>
      </div>}
      <textarea rows={1} readOnly={thinking&&!!photo} value={text} onChange={e=>setText(e.target.value)} aria-label="상담 입력" maxLength={2500} placeholder={photo?"사진에 대해 물어보세요":"질문하거나 작업을 요청하세요"} onKeyDown={e=>{if(e.key==="Enter"&&!e.shiftKey&&!e.nativeEvent.isComposing){e.preventDefault();sendDraft()}}}/>
      <div className="between"><div className="row">
       <input type="file" ref={photoInput} hidden aria-label="상담 사진 선택" accept="image/jpeg,image/png,image/webp"
        onChange={e=>{attachPhoto(Array.from(e.target.files||[]));e.target.value=""}}/>
       <button className="bare photo-attach" title="사진 첨부" disabled={thinking} onClick={()=>photoInput.current?.click()}><ImagePlus/>{photo?"사진 변경":"사진 첨부"}</button>
       <select value={scope} aria-label="상담 부품" onChange={e=>{setScope(e.target.value);setMarket("")}}><option value="">부품 자동 인식</option>{Object.entries(s.kinds).map(([k,n])=><option key={k} value={k}>{n}</option>)}</select>
       <button className="bare" onClick={()=>picker(scope||"cpu")}><Plus/>부품 찾기</button>
       {market&&scope&&<small>{store[market]} 기준</small>}
      </div><button aria-label="보내기" className="solid send" onClick={sendDraft} disabled={reading||!s.hasKey||!u.canUseAI||(!photo&&!text.trim())||!!busy||thinking||!!u.running}><ArrowUp/></button></div>
     </div>
     {!s.hasKey?keyInput:<div className="disclaimer">{photo&&"사진·"}질문·최근 대화·관련 사양을 OpenAI에 전송합니다. 비용이 발생할 수 있습니다.</div>}
    </>}
    {page===4&&<Preferences u={u} onRestore={restore} pick={()=>picker()} auth={<>{keyInput}{s.hasKey&&<button className="bare link" onClick={()=>confirm({title:"저장된 키 지우기",body:"이 웹 작업 공간에 저장한 키를 지웁니다.",label:"키 지우기",run:async()=>{await change("key",{value:""});close()}})}>저장된 키 지우기</button>}</>}/>}
   </div></div>
  </div>
  <Dialogs u={u} proceed={proceed}/>
  {dialog&&<div className="veil" onMouseDown={e=>{if(e.target===e.currentTarget&&!busy)close()}}>
    <section role="dialog" aria-modal="true" className={"modal "+(dialog==="price"?"prices":"")}><button className="icon-btn exit" aria-label="닫기" onClick={close}><X/></button>{modal}</section>
  </div>}
  {u.showQuotaNotice&&!busy&&<QuotaNotice u={u}/>}
  {busy&&<div className="busy">{busy}</div>}
  {error&&<button role="alert" onClick={()=>setError("")} className="error">{error}<X/></button>}
 </div>
}
createRoot(document.getElementById("root")!).render(<App/>)
