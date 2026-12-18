import {useEffect,useState} from "react"
import {Explanation} from "./ExplanationBody"
import {Cpu,CircuitBoard,MemoryStick,Gpu,HardDrive,Zap,Box,Fan,Monitor,PanelsTopLeft,ChevronRight,ArrowLeftRight,Copy,Plus,ArrowDownToLine,ChevronDown} from "lucide-react"
import {Comparison,Profile,Group,Field,State,span} from "./types"
import {space} from "./storage"
import {SpecEditor} from "./SpecEditor"
import {call,Studio,Values} from "./useStudio"
import tower from "./tower.svg?raw"

const icons:Record<string,typeof Cpu>={cpu:Cpu,board:CircuitBoard,ram:MemoryStick,gpu:Gpu,ssd:HardDrive,psu:Zap,case:Box,cooler:Fan,display:Monitor,system:PanelsTopLeft}
export const Kind=({kind}:{kind:string})=>{const Icon=icons[kind]||Cpu;return <Icon size={18}/>}
export function Diagram(){return <div className="tower" dangerouslySetInnerHTML={{__html:tower}}/>}
const display=(val:string,f:Field)=>val+(val && f.unit && /^[\d.,]+$/.test(val)?" "+f.unit:"")
const content=(p:Profile,g:Group)=>p.values[g.kind]?.label||g.fields.map(f=>{
 const raw=p.values[g.kind]?.[f.key]||""
 return g.kind==="ssd"&&f.unit==="GB"?space(raw):display(raw,f)
}).filter(Boolean).join(" · ")
const estimateLabel=(x:State["estimates"][number])=>
 x.name+" · "+(x.priced?span(x.low,x.high)+(x.partial?" (일부)":""):x.count+"개 품목")
export function EstimateOptions({s,skip=""}:{s:State,skip?:string}){
 const items=s.estimates.filter(x=>x.id!==skip)
 return items.length?<optgroup label="저장한 견적">{items.map(x=>
  <option key={x.id} value={x.id}>{estimateLabel(x)}</option>
 )}</optgroup>:null
}
const factual=new Set(["year","qty","modules","m2_count","fan_mm","fans","fan_rpm_max","radiator","slots","size","count"])
function ComparisonHighlights({rows,names}:{rows:Comparison[],names:string[]}){
 const highlights=(["left","right"] as const).map((side,i)=>{
  const lead=rows.filter(r=>r.side===side)
  const gaming=lead.filter(r=>r.field==="label"&&(r.kind==="cpu"||r.kind==="gpu")).map(r=>r.group)
  const notes:string[]=[]
  if(gaming.length)notes.push(gaming.join("·")+" 게임 성능 등급 우세")
  for(const r of lead){
   if(["total","total_gb","capacity_gb"].includes(r.field))notes.push(r.verdict)
   if(r.kind==="gpu"&&r.field==="power")notes.push("그래픽카드 "+r.verdict)
   if(r.kind==="ssd"&&r.field==="interface")notes.push("SSD "+r.verdict)
  }
  if(!notes.length)return null
  return <div key={side}><dt>{names[i]}</dt><dd>{notes.map(n=><span key={n}>{n}</span>)}</dd></div>
 })
 return highlights.some(Boolean)?<dl className="comparison-highlights" aria-label="구성별 주요 차이">{highlights}</dl>:null
}

type Props={u:Studio}
export default function Specs({u,initialReport=false}:Props&{initialReport?:boolean}){
 const {s,change,fail:onError}=u
 const hasPC=Object.keys(u.lab.values).length>0
 const hasQuoteSpecs=Object.keys(s.quoteSpecs).length>0
 // Prices alone can be compared, but cannot fill missing hardware specs.
 const hasQuote=hasQuoteSpecs||s.slots.length>0
 const estimates=s.estimates.filter(x=>x.count>0)
 const saved=u.lab.saved.filter(x=>Object.keys(x.values).length>0)
 const working=s.quoteSource?.title||s.estimates.find(x=>x.id===s.estimateId)?.name||"작성 중인 견적"
 const sources=[{id:"pc",name:"현재 PC",ready:hasPC},
  {id:"draft",name:"작성 중인 견적",ready:s.hasDraft},
  {id:"quote",name:working,ready:hasQuoteSpecs||s.slots.some(sl=>sl.part.origin!=="모델 미지정")},
  {id:"invoice",name:"첨부한 견적서",ready:s.invoice.slots.some(sl=>sl.part.origin!=="모델 미지정")},
  ...estimates.map(x=>({id:x.id,name:"견적 · "+x.name,ready:true})),
  ...saved.map(x=>({id:x.id,name:"저장한 구성 · "+x.name,ready:true}))].filter(x=>x.ready)
 const [source,setSource]=useState("")
 const [group,setGroup]=useState<Group>()
 const [draft,setDraft]=useState<Profile[]>(s.profiles)
 const [only,setOnly]=useState(false)
 const [report,setReport]=useState(false)
 const [result,setResult]=useState<{rows:Comparison[],answer:string,sources:string[]}>()
 const compare=()=>u.task("AI가 두 구성을 비교하고 있습니다",async()=>{
  if(!s.hasKey){u.configPage(0);u.go(4);return}
  const next=await u.metered(call("compare",{consent:true}))
  setResult(next);setReport(true)
 })
 useEffect(()=>{if(initialReport)void compare()},[])
 const [copy,setCopy]=useState(false)
 const [importing,setImport]=useState(false)
 const [rename,setRename]=useState(false)
 const profiles=s.profiles
 const names=profiles.map((p,i)=>profiles[0].title===profiles[1].title?p.title+(i?" (오른쪽)":" (왼쪽)"):p.title)
 const n=profiles.map(p=>Object.keys(p.values).length)
 const priceOnly=(kind:string,value:string)=>value===s.kinds[kind]&&s.comparePrices.some(x=>x.kind===kind)
 const details=(report&&result?result.rows:s.comparison).flatMap<Comparison>(r=>{
  if(r.label!=="제품명 · 메모")return [r]
  const left=priceOnly(r.kind,r.left)?"":r.left,right=priceOnly(r.kind,r.right)?"":r.right
  if(!left&&!right)return []
  return left&&right?[r]:[{...r,left,right,side:"",delta:"한쪽 미입력",verdict:"한쪽 미입력"}]
 })
 const rows=[...s.comparePrices,...details]
 const pairs=rows.filter(r=>r.left&&r.right).length
 const select=(i:number,target:string)=>{
  if(target==="manual")return
  const run=()=>u.task("구성을 불러오는 중",async()=>{
   const data=await change("compareSource",{index:i,target})
   setReport(false)
   u.note(target?"‘"+data.profiles[i].title+"’ 구성을 불러왔습니다.":"입력할 준비가 됐습니다.")
  })
  if(n[i]&&!s.compareRefs[i])u.ask({text:"직접 입력한 ‘"+profiles[i].title+"’ 구성을 교체할까요?",run})
  else run()
 }
 const close=()=>{setGroup(undefined);setRename(false);setImport(false);setCopy(false)}
 const edit=(g:Group)=>{setDraft(structuredClone(profiles));setGroup(g)}
 const save=(p:Profile[])=>u.task("사양 확인 중",async()=>{
  const next=structuredClone(p)
  if(group)for(const [i,profile] of next.entries()){
   profile.values=await u.enrich(profile.values,profiles[i].values)
  }
  await change("profiles",{profiles:next})
  setReport(false);close()
 })
 const setPart=(i:number,kind:string,values:Record<string,string>)=>setDraft(current=>
  current.map((p,j)=>i===j?{...p,values:{...p.values,[kind]:values}}:p))
 const fill=async(i:number)=>{
  const p=structuredClone(profiles)
  if(copy)p[1].values=structuredClone(p[0].values)
  else{
   let values:Values
   try{values=await call<Values>("values",{target:source})}catch(e){onError(e);return}
   for(const g of s.schema){
    const data=values[g.kind]
    if(!data||data._source==="가격만 입력")continue
    const entry=p[i].values[g.kind]??={}
    if(entry.label&&data.label&&entry.label!==data.label)continue
    for(const f of g.fields){
     if(!entry[f.key]&&data[f.key]!=null)entry[f.key]=String(data[f.key]).slice(0,f.maxLength)
    }
   }
  }
  await save(p)
 }
 return <>
  <div className="headline wrap"><h2>{report?"비교 결과":"비교할 구성"}</h2>
   <div className="row">
    <button onClick={()=>{setSource(sources[0].id);setImport(true)}} disabled={!sources.length}><ArrowDownToLine/>빈칸 채우기</button>
    <button className="solid" onClick={()=>report?setReport(false):compare()} disabled={!rows.length&&!report}><ArrowLeftRight/>{report?"사양 편집":s.hasKey?"비교 결과":"API 키 등록"}</button>
   </div>
  </div>
  <div className="comparison-pickers">
   {profiles.map((p,i)=>{
    const ref=s.compareRefs[i]
    return <label key={i}><span>{i?"비교 구성":"기준 구성"}</span>
     <select aria-label={i?"비교 구성":"기준 구성"} value={ref||"manual"} onChange={e=>select(i,e.target.value)}>
      {!ref&&<option value="manual">{n[i]?p.title+" · 직접 입력":"구성 선택 또는 직접 입력"}</option>}
      {estimates.map(x=><option key={x.id} value={x.id}>견적 · {estimateLabel(x)}</option>)}
      {hasPC&&<option value="pc">현재 PC</option>}
      {hasQuote&&(s.estimateDirty||!s.estimateId||ref==="quote")&&<option value="quote">{working}{s.estimateId&&s.estimateDirty?" (수정 중)":""}</option>}
      {s.hasDraft&&<option value="draft">작성 중인 견적</option>}
      {s.invoice.slots.length>0&&<option value="invoice">첨부한 견적서</option>}
      {saved.map(x=><option key={x.id} value={x.id}>저장한 구성 · {x.name}</option>)}
      {n[i]>0&&<option value="">비우고 직접 입력</option>}
     </select>
    </label>
   })}
  </div>
  {!report?<div className="spec-layout">
   <div>
    <div className="spec-head">
     <b>하드웨어</b>
     {profiles.map((p,i)=><button className="bare prof" title="구성 이름 변경" key={i} onClick={()=>{setDraft(structuredClone(profiles));setRename(true)}}><strong className="ellipsis">{p.title}</strong><ChevronDown/></button>)}
    </div>
    {s.schema.map((g,j)=><button key={g.kind} className={"spec-line "+(j===8?"divider":"")} onClick={()=>edit(g)}>
     <span><Kind kind={g.kind}/><b>{g.name}</b></span>
     {profiles.map((p,i)=>{const raw=content(p,g)
      const cost=s.comparePrices.find(x=>x.kind===g.kind&&x.label==="금액")
      const str=priceOnly(g.kind,raw)?(i?cost?.right:cost?.left)||"가격 미정":raw
      return <span title={str} key={i} className={str?"filled":"blank"}>{str||<><Plus/>입력</>}</span>})}
     <ChevronRight/>
    </button>)}
   </div>
   <aside className="guide">
    <Diagram/>
    <h2>{pairs?`비교 가능 항목 ${pairs}개`:"입력한 사양"}</h2>
    {s.comparePrices.length>0&&<div className="comparison-cost"><b>{s.comparePrices[0].label}</b>{profiles.map((p,i)=><div key={i} className="between"><span className="ellipsis">{p.title}</span><b>{(i?s.comparePrices[0].right:s.comparePrices[0].left)||"—"}</b></div>)}</div>}
    <div className="ruled">{profiles.map((p,i)=><div key={i} className="between"><span className="ellipsis">{p.title}</span><b>{n[i]} / {s.schema.length}</b></div>)}</div>
    <button disabled={!n[0]} onClick={()=>setCopy(true)}><Copy/>기준 구성 복사</button>
    <button className="bare link" onClick={()=>u.go(1)}>내 견적 열기<ChevronRight/></button>
   </aside>
  </div>:
  <div>
    {result&&<section className="report-overview">
     <div className="report-answer"><h3>AI 비교</h3><Explanation text={result.answer} summary=""/>
      {result.sources.length>0&&<details><summary>사양 출처</summary>{result.sources.map(url=><div key={url}>{url}</div>)}</details>}
     </div>
    </section>}
    <ComparisonHighlights rows={rows} names={names}/>
    <div className="between section"><h2>상세 비교</h2><label className="line-check"><input type="checkbox" checked={only} onChange={e=>setOnly(e.target.checked)}/>서로 다른 값만</label></div>
    <table className="comparison-results"><thead><tr><th>구분</th><th>항목</th><th>{names[0]}</th><th>{names[1]}</th><th>차이와 장점</th></tr></thead>
    <tbody>{rows.filter(r=>!only||!["동일","한쪽 미입력","—"].includes(r.delta)).map(r=><tr key={r.kind+"-"+r.field}>
     <td>{s.comparePrices.includes(r)?<b>{r.group}</b>:<button className="bare link" onClick={()=>edit(s.schema.find(g=>g.kind===r.kind)!)}>{r.group}</button>}</td>
     <td>{r.label}</td>
     <td>{r.left||"—"}</td><td>{r.right||"—"}</td>
     <td className={r.side?(factual.has(r.field)?"comparison-note factual":"comparison-note"):"muted"}>
      {r.side&&<strong>{names[r.side==="left"?0:1]}</strong>}
      <span>{r.verdict}</span>
     </td>
    </tr>)}</tbody></table>
  </div>}
  {(group||rename||copy||importing)&&<div className="veil" onMouseDown={e=>{if(e.target===e.currentTarget)close()}} onKeyDown={e=>{if(e.key==="Escape")close()}}>
    <section className={"modal "+(group?"wide":"")} role="dialog" aria-modal="true">
    <div className="between"><h2>{group?group.name+" 제품명":copy?"기준 구성 복사":importing?"사양 가져오기":"구성 이름 변경"}</h2><button className="bare" onClick={close}>닫기</button></div>
    {group?<SpecEditor key={group.kind} group={group} columns={draft.map((p,i)=>({
     title:names[i],values:p.values[group.kind]||{},set:values=>setPart(i,group.kind,values)
    }))} save={()=>save(draft)} saveLabel="사양 저장" actions={<button type="button" onClick={close}>취소</button>}/>:copy?<><p>비교 구성을 ‘{profiles[0].title}’ 사양으로 바꿀까요?</p><footer><button onClick={close}>취소</button><button className="solid" onClick={()=>fill(1)}>복사하기</button></footer></>:importing?<><label className="field">가져올 구성<select value={source} onChange={e=>setSource(e.target.value)}>{sources.map(x=><option key={x.id} value={x.id}>{x.name}</option>)}</select></label>
     <p>선택한 쪽의 빈칸을 채웁니다. 모델명이 다른 부품은 그대로 둡니다.</p><footer>{profiles.map((p,i)=><button key={i} onClick={()=>fill(i)}>{p.title}</button>)}</footer></>:
     <form onSubmit={e=>{e.preventDefault();save(draft)}}>{draft.map((p,i)=><label className="field" key={i}>{i?"비교 구성":"기준 구성"}<input maxLength={30} value={p.title} onChange={e=>{const d=structuredClone(draft);d[i].title=e.target.value;setDraft(d)}}/></label>)}<footer><button className="solid">저장</button></footer></form>}
    </section>
  </div>}
 </>
}
