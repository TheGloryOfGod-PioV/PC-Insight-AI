import {Explanation} from "./ExplanationBody"
import {ReactNode,useEffect,useId,useLayoutEffect,useRef,useState} from "react"
import {ArrowRight,ArrowUp,ArrowUpRight,ChevronRight,ChevronUp,ChevronDown,MessageSquareText,Download,Check,ClipboardCheck,Plus,Trash2,RefreshCw,SquarePen,PanelRight,ShieldCheck,X,FileUp} from "lucide-react"
import {Row,span,won,time,store,Shop} from "./types"
import {Props,Dict,Studio,Item,call,tools,headings,Values,Report,metrics} from "./useStudio"
import {Overlay,SelectTarget,Tabs,summary} from "./dashboard"
import {SpecEditor} from "./SpecEditor"
import {Kind} from "./specs"
import {QuoteBook,QuoteControls} from "./QuoteBook"

function Choices({options,selected,on}:{options:(string|number)[],selected:(string|number)[],on:(v:any)=>void}){
 return <div className="row wrap">{options.map(x=><button key={x} aria-pressed={selected.includes(x)} className={selected.includes(x)?"chosen":""} onClick={()=>on(x)}>{x}</button>)}</div>
}
const resolutions=["FHD","QHD","UHD"]
const frameRates=[30,60,75,120,144,165,240,360]
function GamePicker({u,options,update}:{u:Studio,options:Dict,update:(v:Dict)=>void}){
 const [open,toggle]=useState(false)
 const [query,search]=useState("")
 const [active,highlight]=useState(0)
 const list=useRef<HTMLDivElement>(null)
 const id=useId()
 const {games,gameMenu}=u.lab
 const selected=options.game||""
 const menu=gameMenu[selected]
 const norm=(s:string)=>s.normalize("NFKC").toLowerCase().replace(/[^가-힣a-z0-9]/g,"")
 const key=norm(query)
 const terms=(name:string)=>[name,...gameMenu[name].aliases].map(norm)
 const exact=(name:string)=>!!gameMenu[name]&&terms(name).includes(key)
 const matches=games.filter(name=>!key||terms(name).some(t=>t.includes(key)))
 if(key&&!matches.length)matches.push(query.trim().slice(0,80))
 if(key)matches.sort((a,b)=>Number(exact(b))-Number(exact(a)))
 const choose=(game:string)=>{
  if(game!==selected)update({game,edition:gameMenu[game]?.editions[0]||""})
  toggle(false)
  search("")
  highlight(0)
 }
 const show=()=>{if(!open){toggle(true);highlight(0);search("")}}
 useEffect(()=>{if(open)list.current?.children[active]?.scrollIntoView({block:"nearest"})},[open,active])
 return <>
  <div className="game-picker" onBlur={e=>{
   if(e.currentTarget.contains(e.relatedTarget))return
   if(key)choose(matches.length===1||matches[0]&&exact(matches[0])?matches[0]:"")
   else toggle(false)
  }}>
   <input type="text" role="combobox" aria-label="목표 게임" autoComplete="off" aria-expanded={open}
    aria-controls={id} aria-autocomplete="list" aria-activedescendant={open&&matches[active]?id+"-"+active:undefined}
    placeholder={open?"게임 이름 또는 별명 검색":"게임 검색"} value={open?query:selected}
    onFocus={show} onClick={show} onChange={e=>{search(e.target.value);highlight(0);toggle(true)}}
    onKeyDown={e=>{
     if(e.nativeEvent.isComposing)return
     if(e.key==="Escape"&&open){e.stopPropagation();search("");toggle(false)}
     if(e.key==="Enter"&&open&&matches[active]){e.preventDefault();choose(matches[active])}
     if(e.key==="ArrowDown"||e.key==="ArrowUp"){
      e.preventDefault()
      if(!open)show()
      else highlight(Math.max(0,Math.min(matches.length-1,active+(e.key==="ArrowDown"?1:-1))))
     }
    }}/>
   {selected&&<button type="button" aria-label="게임 선택 해제" className="bare" onClick={()=>choose("")}><X/></button>}
   {open&&<div id={id} className="game-options" ref={list} role="listbox" aria-label="게임 검색 결과">
    {matches.map((name,i)=>{
     const item=gameMenu[name]
     return <button key={name} type="button" role="option" id={id+"-"+i} aria-selected={name===selected} tabIndex={-1}
      className={(active===i?"highlight ":"")+(item?.hasPC?"":"unrated")} onMouseDown={e=>e.preventDefault()} onClick={()=>choose(name)}>
      <span>{name}</span>{!item?<small>AI 웹 검색</small>:item.label&&<small>{item.label}</small>}
     </button>
    })}

   </div>}
  </div>
  {!!menu?.editions.length&&<select aria-label="게임 버전" value={options.edition||menu.editions[0]} onChange={e=>update({edition:e.target.value})}>
   {menu.editions.map(t=><option key={t}>{t}</option>)}
  </select>}
  {menu?.label&&<small>{menu.label}</small>}
 </>
}

export function Form({u,options:o,set,missing,source}:Props&{options:Dict,set:(v:Dict)=>void,missing?:string[],source?:ReactNode}){
 const update=(v:Dict)=>set({...o,...v})
 const kind=o.kind
 const showGame=kind==="game"||o.purposes.includes("게임")&&kind!=="compat"
 const extra=<>
  {kind==="upgrade"&&<div><b>사용량 기록</b><div className="row wrap"><select aria-label="사용량 기록" value={o.session||""} onChange={e=>update({session:e.target.value})}><option value="">사양만 사용</option>{u.lab.sessions.map(x=><option key={x.id} value={x.id}>{x.label} · {time(x.at)} · {x.seconds}초</option>)}</select><button className="bare link" onClick={()=>u.pc(1)}>새로 기록</button></div></div>}
  {["compat","upgrade"].includes(kind)&&<div><b>BIOS</b><label className="line-check"><input type="checkbox" checked={!!o.noBios} onChange={e=>update({noBios:e.target.checked})}/>업데이트 없이 현재 버전 유지</label></div>}
 </>
 return <><div className="questions">
  {missing&&<p className="softbox">필요한 정보　{missing.join(", ")}</p>}
  {(kind!=="quote"||missing)&&<div><b>분석 대상</b><SelectTarget u={u} value={o.target} on={target=>update({target,budget:u.budgetFor(target)})}/></div>}
  {["upgrade","quote"].includes(kind)&&<>
  <div><b>사용 목적</b><Choices options={["게임","영상 편집","사무","개발","3D","AI","영상 시청"]} selected={o.purposes} on={x=>update({purposes:o.purposes.includes(x)?o.purposes.filter((p:string)=>p!==x):[...o.purposes,x]})}/></div>
  {(kind!=="quote"||o.target!=="quote"||missing)&&<div><b>예산</b><input aria-label="분석 예산" value={typeof o.budget==="number"?won(o.budget):o.budget||""} onFocus={e=>e.currentTarget.select()} placeholder="선택 사항 · 예) 70만원" onChange={e=>update({budget:e.target.value})}/></div>}
  </>}
  {kind==="upgrade"&&<div><b>교체 범위</b><Choices options={["전체","CPU만 교체","그래픽카드만 교체","신규와 비교"]} selected={[o.strategy]} on={x=>update({strategy:x})}/></div>}
  {showGame&&<>
  <div><b>목표 게임</b><div className="row wrap">
   <GamePicker u={u} options={o} update={update}/>
   {kind==="upgrade"&&o.game&&<>
    <select aria-label="해상도" value={o.resolution} onChange={e=>update({resolution:e.target.value})}>{resolutions.map(x=><option key={x}>{x}</option>)}</select>
    <select aria-label="목표 프레임" value={o.fps} onChange={e=>update({fps:Number(e.target.value)})}>{frameRates.map(x=><option key={x} value={x}>{x} FPS</option>)}</select>
   </>}
  </div></div>
  {kind!=="upgrade"&&<>
   <div><b>해상도</b><Choices options={resolutions} selected={[o.resolution]} on={x=>update({resolution:kind==="quote"&&o.resolution===x?"":x})}/></div>
   <div><b>목표 프레임</b><Choices options={frameRates} selected={[o.fps]} on={x=>update({fps:kind==="quote"&&o.fps===x?0:x})}/></div>
  </>}
  </>}
  {kind==="quote"&&["quote","invoice"].includes(o.target)&&<div><b>견적서 표기액</b><input aria-label="표기 합계" value={o.declared||""} placeholder="합계 검증용 · 선택 사항" onChange={e=>update({declared:e.target.value})}/></div>}
  {!source&&extra}
 </div>
 {source&&<details className="fold">
  <summary>{kind==="game"?"사양 확인·수정":"세부 설정"}　<small>{kind==="upgrade"?"부품 사양 · 사용량 기록 · BIOS":kind==="compat"?"부품 사양 · BIOS":"이번 분석에만 적용"}</small></summary>
  {kind!=="game"&&<div className="questions">{extra}</div>}
  {source}
 </details>}
 </>
}

export function AnalysisPage({u,page,pick,controls}:Props&{page:number,pick:(k:string)=>void,controls?:QuoteControls}){
 const kind=tools[page]
 const [o,set]=useState<Dict>(()=>{
  const base=u.defaults(kind)
  const target=u.analysisTarget
  if(kind!=="quote"&&(["a","b","pc","quote","invoice"].includes(target)||target==="draft"&&u.s.hasDraft||u.lab.saved.some(x=>x.id===target)||u.s.estimates.some(x=>x.id===target))){
   base.target=target
   base.budget=u.budgetFor(target)
  }
  return base
 })
 const [values,fill]=useState<Values>({})
 const [group,edit]=useState("")
 const [temp,draft]=useState<Record<string,string>>({})
 const [changes,stage]=useState<Values>({})
 const quote=kind==="quote"
 const compat=kind==="compat"
 const lastSlots=useRef(u.s.slots)
 useEffect(()=>{
  const previous=lastSlots.current
  lastSlots.current=u.s.slots
  if(!quote||o.target!=="quote")return
  // A replacement model must not be evaluated using the old model's overrides.
  stage(current=>{
   const next={...current}
   let changed=false
   for(const k of Object.keys(current)){
    const before=previous.find(x=>x.kind===k),after=u.s.slots.find(x=>x.kind===k)
    if((before&&!after)||(after&&after.part.origin!=="모델 미지정"&&before?.part.id!==after.part.id)){
     delete next[k]
     changed=true
    }
   }
   return changed?next:current
  })
 },[quote,o.target,u.s.slots])
 // Price and seller changes do not alter a model's specifications. A RAM
 // quantity change does, even when the model stays the same.
 const slots=o.target==="invoice"?u.s.invoice.slots:o.target==="quote"?u.s.slots:null
 const inputs=slots?JSON.stringify([slots.map(x=>[x.kind,x.part.id,x.qty]),
    o.target==="quote"?u.s.quoteSpecs:null,u.s.counts]):u.s
 const pc=o.target==="pc"?u.lab.values:null
 useEffect(()=>{
  if(pc){fill(pc);return}
  let alive=true
  call<Values>("values",{target:o.target}).then(x=>{if(alive)fill(x)}).catch(e=>{if(alive)u.fail(e)})
  return()=>{alive=false}
 },[o.target,inputs,pc])
 useEffect(()=>{
  if(quote){set(prev=>({...prev,target:u.receipt.target,declared:u.receipt.target==="invoice"?u.receipt.total:"",budget:u.receipt.target==="invoice"?"":u.s.budget||""}));stage({})}
 },[u.receipt])
 const select=(target:string)=>{
  stage({});fill({})
  if(quote&&(target==="quote"||target==="invoice"))u.setReceipt({...u.receipt,target})
  set({...o,target,declared:target==="invoice"?u.receipt.total:"",budget:u.budgetFor(target)})
 }
 const editSpecs=(k:string)=>{draft(changes[k]||values[k]||{});edit(k)}
 const applySpec=(reset=false)=>u.task("부품 사양 확인 중",async()=>{
  const filled=reset?{}:(await u.enrich({[group]:temp},{...values,...changes}))[group]
  if(quote&&o.target==="quote"){
   try{await u.change("quoteSpec",{kind:group,values:filled})}catch(e){u.fail(e);return}
  }else{
   const next={...changes}
   if(reset)delete next[group]
   else next[group]=filled
   stage(next)
  }
  edit("")
 })
 const source=Object.keys(u.s.kinds).map(k=>{
  const d=changes[k]||values[k]||{}
  return <button key={k} className="pick-row" onClick={()=>editSpecs(k)}>
   <Kind kind={k}/><b>{u.s.kinds[k]}</b><span className="ellipsis">{d.label||summary(k,d)||"사양 입력"}</span>{changes[k]&&<small>수정</small>}<ChevronRight/></button>
 })
 return <>
  {quote&&controls?<QuoteBook u={u} controls={controls} options={{...o,changes}} select={select} editSpecs={editSpecs}
    source={source} conditions={<Form u={u} options={o} set={set}/>}/>:<>
   <section className="sheet analysis-setup">
    <Form u={u} options={o} source={source} set={next=>{if(o.target!==next.target){stage({});fill({});u.setAnalysisTarget(next.target)}set(next)}}/>
    <div className="between wrap">
     {o.target==="pc"?<button className="bare muted" onClick={()=>u.pc(0)}>내 PC 사양 보기<ChevronRight/></button>:
       o.target==="quote"?<button className="bare muted" onClick={()=>u.go(1)}>내 견적 수정<ChevronRight/></button>:
       (o.target==="draft"||o.target.startsWith("q_"))?<button className="bare muted" onClick={()=>u.task("견적을 여는 중",async()=>{
        const data=await u.change("estimate",{op:o.target==="draft"?"draft":"load",id:o.target})
        u.setReceipt({target:"quote",total:""});u.note(data.estimateNotice||"");u.go(1)
       })}>견적 열기<ChevronRight/></button>:<span/>}
     <div className="row wrap">
     {u.s.hasKey&&<small>사양 검색과 분석에 API 요금이 발생할 수 있습니다.</small>}
     {!u.s.hasKey?<button className="solid" onClick={()=>{u.configPage(0);u.go(4)}}>API 키 등록</button>:!u.canUseAI?<button onClick={()=>{u.configPage(0);u.go(4)}}>{u.quotaText}</button>:<button className="solid" onClick={()=>u.run({...o,changes,skip:kind==="upgrade"&&!o.game&&o.purposes.length>0})}>{compat?"호환성 검사":kind==="game"?"게임 성능 확인":"업그레이드 분석"}<ArrowRight/></button>}</div>
    </div>
   </section>
  </>}
  {u.report?.kind===kind&&u.report.options.target===o.target&&<button className="saved full" onClick={()=>u.show(true)}>최근 결과　{u.report.summary}<ArrowUpRight/></button>}
  {group&&<Overlay title={u.s.kinds[group]+" · 검사할 사양"} close={()=>edit("")} wide>
   <SpecEditor key={group} group={u.s.schema.find(g=>g.kind===group)!}
    columns={[{title:"제품명",values:temp,set:draft}]} save={()=>applySpec()} saveLabel={quote?"이번 견적에 적용":"검사에 적용"}
    notice={quote&&["quote","invoice"].includes(o.target)&&temp.label&&temp.label!==values[group]?.label&&
     (o.target==="invoice"?u.s.invoice.slots:u.s.slots).some(sl=>sl.kind===group&&sl.prices[sl.active])&&<p className="accent">다른 모델로 평가하면 기존 가격은 합계에서 빠집니다.</p>}
    actions={<>{!quote&&o.target==="quote"&&<button type="button" onClick={()=>{edit("");pick(group)}}>견적 부품 찾기</button>}
     <button type="button" onClick={()=>applySpec(true)}>기본값 복원</button></>}/>
  </Overlay>}
 </>
}

export function Attachment({u,proceed}:Props&{proceed:(r:Item[],total:string)=>Promise<void>}){
 const [text,set]=useState("")
 const [preview,show]=useState("")
 const [rows,setRows]=useState<Item[]>([])
 const [total,setTotal]=useState("")
 const close=()=>{u.setAttach(false);call("discard").catch(u.fail)}
 const file=async(f?:File)=>{
  if(!f)return
  await u.task("첨부 내용을 읽고 있습니다",async()=>{
   if(f.size>10485760)throw Error("10MB 이하 파일을 선택하세요.")
   const data=await new Promise<string>((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(String(reader.result).split(",")[1]);reader.onerror=()=>reject(Error("파일 읽기 실패"));reader.readAsDataURL(f)})
   const res=await call("prepare",{data})
   show(res.preview||"");set(res.text||"");setRows([]);setTotal("")
  })
 }
 const patch=(i:number,x:Dict)=>setRows(rows.map((r,j)=>i===j?{...r,...x}:r))
 const parse=()=>u.task("품목을 확인하고 있습니다",async()=>{const r=await call("extract",{text});setRows(r.rows.map((row:Item)=>row.text==="미정"?{...row,text:""}:row));setTotal(r.total)})
 const selected=rows.filter(x=>x.kind)
 const duplicate=selected.find((x,i)=>selected.slice(0,i).some(y=>x.kind===y.kind))
 const apply=()=>u.task("보유 자료에서 부품 확인 중",async()=>{
   await proceed(selected.map(x=>({...x,qty:x.qty||1})),total);close()
 })
 return <Overlay title={rows.length?"품목 확인":"견적서 첨부"} close={close} wide>
  {!rows.length?<>
   <div className="drop" onDragOver={e=>e.preventDefault()} onDrop={e=>{e.preventDefault();file(e.dataTransfer.files[0])}}>
    <input type="file" aria-label="견적서 파일" accept=".csv,.txt,.pdf,.png,.jpg,.jpeg,.webp" onChange={e=>file(e.target.files?.[0])}/><small>이미지 · 텍스트 PDF · CSV · TXT　최대 10MB</small>
   </div>
   {preview?<><img className="receipt-img" src={preview} alt="전송 전 견적서 확인"/>
     <p>개인 정보가 보이면 취소하세요. 이미지를 OpenAI에 보내며 비용이 발생할 수 있습니다.</p>
     <p className="chat-quota">{u.quotaText}</p>
     {!u.s.hasKey?<button onClick={()=>{close();u.configPage(0);u.go(4)}}>API 키 등록</button>:<button className="solid" disabled={!u.canUseAI} onClick={()=>u.task("이미지 품목 인식 중",async()=>{show("");set(await u.metered(call<string>("vision",{consent:true})))})}>이미지 전송에 동의하고 인식</button>}
     <button onClick={()=>{show("");call("discard").catch(u.fail)}}>직접 입력</button></>:
    <><label htmlFor="quote-text">텍스트 붙여넣기　<small>한 줄에 한 품목 · 가격은 선택</small></label><textarea id="quote-text" className="paste" aria-label="견적서 내용" maxLength={60000} rows={7} value={text} onChange={e=>set(e.target.value)} placeholder={"CPU 라이젠 5 5600\n메모리, DDR4 16GB, 2, 5만원\nSSD 1TB"}/>
    <footer><button onClick={()=>setRows([{kind:"cpu",model:"",qty:1,text:""}])}>빈 표에서 시작</button><button className="solid" disabled={!text.trim()} onClick={parse}>품목 인식<ArrowRight/></button></footer></>}
  </>:<>
   <p>모델명과 단가는 비워도 됩니다.</p>
   {selected.length<rows.length&&<p className="accent">종류를 지정하지 않은 {rows.length-selected.length}개 행은 제외됩니다.</p>}
   {duplicate&&<p className="accent">{u.s.kinds[duplicate.kind]} 모델은 하나만 남기고 나머지는 ‘제외’를 선택하세요.</p>}
   <div className="invoice-grid"><span>종류</span><span>모델명</span><span>수량</span><span>단가</span></div>
   {rows.map((r,i)=><div className="invoice-grid" key={i}><select aria-label={"부품 종류 "+i} value={r.kind} onChange={e=>patch(i,{kind:e.target.value})}><option value="">제외</option>{Object.entries(u.s.kinds).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select>
     <input aria-label={"품목명 "+i} maxLength={150} value={r.model} placeholder="선택 사항" onChange={e=>patch(i,{model:e.target.value})}/>
     <input aria-label={"개수 "+i} type="number" min="1" max="999" placeholder="1" value={r.qty||""} onChange={e=>patch(i,{qty:+e.target.value})}/>
     <input aria-label={"단가 "+i} placeholder="미정" value={r.text} onChange={e=>patch(i,{text:e.target.value})}/><button className="icon-btn" onClick={()=>setRows(rows.filter((_,j)=>j!==i))}><Trash2/></button></div>)}
    <div className="between section"><button disabled={rows.length>=16} onClick={()=>setRows([...rows,{kind:"",model:"",qty:1,text:""}])}><Plus/>품목 추가</button><input placeholder="표기 합계 · 선택 사항" value={total} onChange={e=>setTotal(e.target.value)}/></div>
    <footer><button onClick={()=>setRows([])}>원문으로</button><button className="solid" disabled={!selected.length||!!duplicate} onClick={apply}>{selected.length}개 품목 확인<ArrowRight/></button></footer>
  </>}
 </Overlay>
}
export function Timeline({u,r}:Props&{r?:Report}){
 return <div className="timeline">
  {r?<>{r.events.map((x,i)=><div key={i}><i className={x.state==="완료"?"ok":"warn"}/><div className="grow"><b>{x.title}</b>　<small>{x.state}</small><div>{x.tool}</div></div><small>{x.ms} ms</small></div>)}
   <div className="muted">근거 {r.refs.length}건 · AI 호출 {r.calls}회 · {r.tokens.toLocaleString()}토큰</div></>:<p>아직 분석 기록이 없습니다.</p>}
 </div>
}
function Result({u,r}:Props&{r:Report}){
 const [filter,choose]=useState("전체")
 const [timeline,expand]=useState(false)
 const [all,see]=useState(r.kind==="compat")
 const c=r.compat,g=r.game
 const aiReady=u.s.hasKey
 const status=(row:Dict)=>row.provisional&&(row.provisional==="호환 불가"||row.sources?.length)?"잠정 "+row.provisional:row.status
 const labels=["호환 불가","잠정 호환 불가","추가 확인 필요","데이터 부족","조건부 호환","잠정 조건부 호환","성능 제한 가능성","잠정 성능 제한 가능성","호환 가능","잠정 호환 가능"]
 const checks:Dict[]=c?[...c.rows].sort((a,b)=>labels.indexOf(status(a))-labels.indexOf(status(b))):[]
 const quote=r.kind==="quote"
 const visibleChecks=quote&&!all&&c?.reviewed?checks.filter(x=>c.reviewed.includes(x.code)):checks
 const p=r.prices
 const [expanded,setExpanded]=useState(true)
 const summaryRef=useRef<HTMLElement>(null)
 const requested=useRef<Report|null>(null)
 const answerId=useId()
 const title=quote?"AI 견적 평가":"AI 설명"
 const reveal=()=>{
  setExpanded(true)
  const start=summaryRef.current
  if(!start)return
  start.focus({preventScroll:true})
  const modal=start.closest(".modal")
  const verdict=start.querySelector(".verdict")?.getBoundingClientRect()
  const footer=modal?.querySelector(".report-footer")?.getBoundingClientRect()
  if(modal&&verdict&&footer&&verdict.top>=modal.getBoundingClientRect().top&&verdict.bottom+130<=footer.top)return
  start.scrollIntoView({block:"start"})
 }
 // A repeated request may return exactly the same text. Only move focus when
 // the new report arrives, never after an export, a failed call or a quota refresh.
 useLayoutEffect(()=>{
  if(!requested.current||u.running)return
  if(r!==requested.current&&r.explanation)reveal()
  requested.current=null
 },[r,u.running])
 const request=()=>{
  if(requested.current||u.running||!u.canUseAI)return
  requested.current=r
  void u.explain()
 }
 const askLabel=quote?r.explanation?"AI 다시 평가":"AI 견적 평가":r.explanation?"다시 요청":"AI 설명 요청"
 const ask=aiReady?<button className={r.explanation?"bare":"request-answer"} aria-describedby="explain-notice" disabled={!u.canUseAI||!!u.running} onClick={request}>
  {r.explanation?<RefreshCw/>:<MessageSquareText/>}{askLabel}
 </button>:<button className="bare" onClick={()=>{u.show(false);u.configPage(0);u.go(4)}}>API 키 등록<ChevronRight/></button>
 const notice=aiReady&&<small id="explain-notice">{u.canUseAI?"아래 정보만 OpenAI에 전송합니다. 비용이 발생할 수 있습니다.":u.quotaText}</small>
 return <Overlay title={r.title} close={()=>u.show(false)} wide>
  <div className="between"><small>{[time(r.at),r.options.targetLabel,...r.options.purposes].filter(Boolean).join(" · ")}</small><button className="bare" onClick={()=>expand(!timeline)}><PanelRight/>작업 타임라인</button></div>
  {r.options.question&&<div className="hint">{r.options.question}</div>}
  {timeline&&<Timeline u={u} r={r}/>}
  <section className="report-overview" aria-label="판정과 AI 설명" tabIndex={-1} ref={summaryRef}>
   <div className="verdict">
    <b>{r.summary}</b>
    {r.explanation?<button className="bare" aria-expanded={expanded} aria-controls={answerId} onClick={()=>setExpanded(!expanded)}>
     {expanded?<ChevronUp/>:<ChevronDown/>}{title} {expanded?"접기":"보기"}
    </button>:ask}
   </div>
   {!r.explanation&&notice}
   {r.explanation&&<div className="report-answer" id={answerId} hidden={!expanded}>
    <h3><MessageSquareText/>{title}</h3>
    <Explanation text={r.explanation} summary={r.summary}/>
    {aiReady&&<div className="answer-actions">{notice}{ask}</div>}
   </div>}
  </section>
  {Object.keys(r.values).length===0&&r.kind!=="guide"&&<div className="row wrap section"><button onClick={()=>{u.show(false);u.pc(0)}}>내 PC 입력</button><button onClick={()=>{u.show(false);u.go(0)}}>모델 없이 사양 입력</button><button onClick={()=>{u.show(false);u.go(1)}}>내 견적 열기</button></div>}
  {r.notes.filter(x=>x!==r.summary).map((x,i)=><p className="finding" key={i}>{x}</p>)}
  {g&&<section className="part-result"><div className="between"><h3>{g.name}{g.edition&&" · "+g.edition}　{r.options.resolution}{r.options.fps>0&&` · ${r.options.fps} FPS`}</h3>{g.date&&<button className="bare link" onClick={()=>call("source",{name:g.name,edition:g.edition}).catch(u.fail)}>자료 · {g.date}<ArrowUpRight/></button>}</div>
   {g.summary&&r.summary!==g.summary&&<b>{g.summary}</b>}
   {g.rows.length>0&&<div className="game-table"><table><thead><tr><th>항목</th><th>현재</th><th>최소</th><th>권장</th><th>판정</th>{g.targetLabel&&<th>목표 기준<small>{g.targetLabel}</small></th>}</tr></thead>
    <tbody>{g.rows.map((x:Dict)=>{
     const warn=x.status.includes("미달")||x.status.includes("근접")
     const reason=x.why?.split(" · ").find((s:string)=>s.includes("부족"))
     return <tr key={x.label}><td>{x.label}</td><td>{x.current}</td><td>{x.minimum}</td><td>{x.recommended}</td>
      <td title={x.why}><b className={warn?"accent":x.status.endsWith("충족")?"positive":""}>{x.status}</b>{reason&&<small>{reason}</small>}</td>
      {g.targetLabel&&<td>{x.targetSpec||"—"}{x.target&&<small className={x.target==="충족"?"positive":x.target==="미달"||x.target==="근접"?"accent":""}>{x.target}</small>}</td>}</tr>
    })}</tbody></table></div>}
    {g.rows.some((x:Dict)=>x.why)&&<details className="fold game-reasons"><summary>판정 근거</summary>
     {g.rows.filter((x:Dict)=>x.why).map((x:Dict)=><div key={x.label}><b>{x.label}</b><span>{x.why}</span></div>)}
    </details>}
    {g.details&&<details className="fold game-reasons"><summary>게임 정보와 출처</summary>
     {Object.entries(g.details as Record<string,string>).map(([key,value])=><div key={key}><b>{key}</b><span>{value}</span></div>)}
     <div><b>원문</b><span>{g.sources.map((url:string,i:number)=><button className="bare link" key={url} onClick={()=>call("source",{name:g.name,edition:g.edition,index:i}).catch(u.fail)}>{new URL(url).hostname}<ArrowUpRight/></button>)}</span></div>
    </details>}
    <p className="game-note">{g.note}</p>
   </section>}
  {r.usage&&<section className="part-result"><h3>사용량 근거　{r.usage.label} · {r.usage.seconds}초</h3>{Object.entries(r.usage.stats).map(([k,m]:[string,any])=><div key={k} className="drive"><span>{metrics[k]}</span><div className="bar"><i style={{width:m.p95+"%"}}/></div><b>p95 {m.p95}%</b></div>)}</section>}
  {(r.kind==="upgrade"||quote&&r.allocation.length>0)&&<section className="part-result"><h3>{quote?"품목별 금액":p.priced?"입력한 가격　"+span(p.low,p.high):"가격 미입력"} {r.options.budget?" / 예산 "+won(r.options.budget):""}</h3>
   {r.allocation.map(x=><div className="allocation" key={x.kind}><div>{x.name} × {x.qty}<div className="hint">{x.quote?store[x.shop as Shop]+" · "+x.quote.date.slice(0,10):""}</div></div>
    <div className="bar"><i style={{width:x.quote&&p.high?x.quote.high*x.qty/p.high*100+"%":"0"}}/></div><span>{x.quote?span(x.quote.low*x.qty,x.quote.high*x.qty):"미입력"}</span></div>)}
   {r.options.target!=="invoice"&&<button className="bare link" onClick={()=>{u.show(false);u.go(1)}}>판매처와 가격 확인<ChevronRight/></button>}
  </section>}
  {r.strategies&&<section className="part-result"><h3>예산별 전략</h3><table><thead><tr><th>범위</th><th>검토할 내용</th><th>입력 금액 기준</th></tr></thead>
   <tbody>{r.strategies.map(x=><tr key={x.title}><td><b>{x.title}</b></td><td>{x.body}</td><td>{x.cost}</td></tr>)}</tbody></table></section>}
  {!!r.requirements?.length&&<section className="part-result">
   <div className="between"><h3>파워·케이스 필요 규격</h3>
    <button className="bare link" onClick={()=>{u.show(false);u.go(2)}}>상담에서 제품 물어보기<ChevronRight/></button></div>
   {r.requirements.map(a=><div key={a.kind} className="replacement">
    <b>{a.title}</b><div><b>{a.criteria.join(" · ")||"사양 입력 필요"}</b><div className="hint">{a.note}</div></div>
   </div>)}
  </section>}
  {!!r.alternatives?.length&&<section className="part-result">
   <div className="between"><h3>대체 사양</h3>
    {r.alternatives.some(a=>a.criteria.length>0)&&<button className="bare link" onClick={()=>{u.show(false);u.go(2)}}>상담에서 제품 물어보기<ChevronRight/></button>}</div>
   {r.alternatives.map(a=><div key={a.kind} className="replacement">
    <b>{a.title}</b><div><b>{a.criteria.join(" · ")||"조건 확인 필요"}</b><div className="hint">{a.reason}　{a.note}</div></div>
   </div>)}
  </section>}
  {c&&<section className="part-result"><div className="between"><h3>{quote&&!all?"확인한 호환성 "+visibleChecks.length+"건":"호환성 검사　"+(c.verdict||c.overall)}</h3><button className="bare" onClick={()=>{choose("전체");see(!all)}}>{all?"주요 항목":"전체 28개 보기"}</button></div>
    {quote&&!all&&!visibleChecks.length&&<small>입력한 사양만으로 확인할 수 있는 조합이 없습니다.</small>}
    <div className="row wrap counts">{labels.map(t=>{
     const count=visibleChecks.filter(x=>status(x)===t).length
     return count>0&&<button key={t} className={filter===t?"chosen":""} onClick={()=>choose(filter===t?"전체":t)}>{t} {count}</button>
    })}</div>
    {!quote&&c.rows.some((x:Dict)=>x.code==="PSU-01"&&x.status==="데이터 부족")&&<div className="between section"><span>전력 정보 부족</span><button onClick={()=>{u.show(false);u.pc(2,"psu")}}>파워 입력</button></div>}
    {(!quote||all||c.power.load)&&<div className="softbox">추정 최대 부하　{c.power.load?c.power.load+"W":"자료 부족"}　 /　 권장 출력　{c.power.recommended?c.power.recommended+"W":"자료 부족"}<div className="hint">{c.power.note}</div></div>}
    {visibleChecks.filter(x=>filter==="전체"||status(x)===filter).slice(0,all||filter!=="전체"?28:4).map((x:Dict)=>
      <div className="rule" key={x.code}><small>{x.code}</small><div><b>{x.title}</b>　<small>{x.grade}</small><div>{x.sources?.length&&x.provisional?x.why.replace("잠정 "+x.provisional+" · ","").replace(" · C등급 자료는 원본 사양을 확인하세요.",""):x.why}</div>
       {x.sources?.map((url:string,i:number)=><a className="hint" key={url} href={url} target="_blank" rel="noopener noreferrer">출처{x.sources.length>1?" "+(i+1):""} · {new URL(url).hostname.replace(/^www\./,"")} ↗ </a>)}</div><span className={status(x).includes("호환 불가")?"accent":x.status==="호환 가능"?"positive":""}>{status(x)}</span></div>)}
    </section>}
  <details className="fold"><summary>근거와 출처　{r.refs.length}건</summary>{r.refs.map(x=><div key={x.title}><b>{x.title}</b>　<small>{x.source}</small><p>{x.body}</p></div>)}{!r.refs.length&&<p>일치하는 지식 자료가 없습니다.</p>}</details>
  <details className="fold"><summary>사용한 구성</summary>{Object.entries(r.values).map(([k,d])=><p key={k}><b>{u.s.schema.find(x=>x.kind===k)?.name}</b>　{d.label}　{summary(k,d)}　{d._grade}</p>)}</details>
  <footer className="sticky-footer report-footer">
   {r.explanation&&<button className="bare link answer-jump" onClick={reveal}><ArrowUp/>{quote?"AI 견적 평가로 이동":"AI 설명으로 이동"}</button>}
   {["csv","json","pdf"].map(f=><button className={f==="pdf"?"solid":""} key={f} aria-label={f.toUpperCase()+" 저장"} onClick={()=>u.file(f)}><Download/>{f.toUpperCase()}<span>저장</span></button>)}</footer>
 </Overlay>
}

export function Dialogs({u,proceed}:Props&{proceed:(r:Item[],total:string)=>Promise<void>}){
 const [options,set]=useState<Dict>()
 useEffect(()=>{set(u.wait?.options)},[u.wait])
 return <>
  {u.attach&&<Attachment u={u} proceed={proceed}/>}
  {u.wait&&options&&<Overlay title="추가 정보 확인" wide close={()=>u.setWait(undefined)}><Form u={u} options={options} set={set} missing={u.wait.need}/>
   <footer>{options.kind!=="game"&&<button onClick={()=>u.run({...options,id:u.wait?.id,skip:true})}>모르는 값 건너뛰기</button>}<button className="solid" onClick={()=>u.run({...options,id:u.wait?.id})}>이어서 분석</button></footer></Overlay>}
  {u.report&&u.detail&&<Result u={u} r={u.report} key={u.report.id}/>}
  {u.confirm&&<Overlay title="확인" close={()=>u.ask(undefined)}><p>{u.confirm.text}</p><footer><button onClick={()=>u.ask(undefined)}>취소</button><button className="solid" onClick={()=>{u.confirm?.run();u.ask(undefined)}}>확인</button></footer></Overlay>}
  {u.toast&&<button className="toast" onClick={()=>u.note("")}>{u.toast}</button>}
  {u.running&&<div role="status" className="busy">{u.running}</div>}
 </>
}

export function Reports({u}:Props){
 const [query,set]=useState("")
 const [type,sort]=useState("")
 const [days,period]=useState(0)
 const [ids,select]=useState<string[]>([])
 const [pair,view]=useState<Report[]>([])
 const list=u.lab.history.filter(x=>(!type||type===x.kind)&&(!days||Date.now()-Date.parse(x.at)<days*86400000)&&(x.summary+x.title+x.at).toLowerCase().includes(query.toLowerCase()))
 return <>
 <div className="between page-title"><h1>분석 기록</h1><div className="row"><button className="solid" disabled={ids.length!==2} onClick={()=>Promise.all(ids.map(id=>call<Report>("get",{id}))).then(view).catch(u.fail)}>선택한 분석 비교 ({ids.length}/2)</button></div></div>
 {u.lab.waiting.map(x=><div key={x.id} className="saved"><span className="grow">확인 대기　{headings[x.options.kind]} · {x.need.join(", ")}</span><button onClick={()=>u.setWait(x)}>이어서 분석</button><button onClick={()=>u.del("waiting",x.id,"대기 중인 분석을 지울까요?")}>삭제</button></div>)}
 <div className="row section"><input className="grow" value={query} onChange={e=>set(e.target.value)} placeholder="제목 또는 결론 검색"/>
  <select aria-label="분석 종류" value={type} onChange={e=>sort(e.target.value)}><option value="">모든 분석</option>{Object.entries(headings).map(([k,v])=><option value={k} key={k}>{v}</option>)}</select>
  <select aria-label="기간" value={days} onChange={e=>period(+e.target.value)}><option value="0">전체 기간</option>{[7,30,90].map(n=><option key={n} value={n}>{n}일</option>)}</select></div>
 {!list.length?<div className="empty"><ClipboardCheck/><h2>표시할 분석 기록이 없습니다</h2></div>:
 <table className="history"><thead><tr><th>비교</th><th>분석일</th><th>분석 · 결론</th><th>작업</th></tr></thead><tbody>{list.map(x=><tr key={x.id}>
  <td><input aria-label={"비교 "+x.title} type="checkbox" checked={ids.includes(x.id)} disabled={!ids.includes(x.id)&&ids.length===2} onChange={()=>select(ids.includes(x.id)?ids.filter(id=>id!==x.id):[...ids,x.id])}/></td>
  <td>{time(x.at)}</td><td><b>{x.title}</b><div className="hint">{x.summary}</div></td>
  <td><div className="row"><button onClick={()=>u.open(x.id)}>보고서 열기</button><button className="icon-btn" title="기록 삭제" onClick={()=>{select(ids.filter(i=>i!==x.id));u.del("run",x.id,x.title+" 분석 기록을 지울까요?")}}><Trash2/></button></div></td>
 </tr>)}</tbody></table>}
 {pair.length===2&&<Overlay title="분석 비교" close={()=>view([])} wide><table><thead><tr><th>구분</th>{pair.map(x=><th key={x.id}>{x.title}</th>)}</tr></thead>
 <tbody>{["분석일","결론","입력 합계","호환성","호환 불가 · 잠정 포함","목표",...Object.keys(u.s.kinds)].map((k,i)=><tr key={k}><td>{u.s.kinds[k]||k}</td>{pair.map(x=><td key={x.id}>{[time(x.at),x.summary,x.prices.priced?span(x.prices.low,x.prices.high):"—",x.compat?.verdict,x.compat?x.compat.counts["호환 불가"]+(x.compat.provisionalBad||0):undefined,x.options.game][i]??(x.values[k]?.label||summary(k,x.values[k])||"—")}</td>)}</tr>)}</tbody></table></Overlay>}
 </>
}
