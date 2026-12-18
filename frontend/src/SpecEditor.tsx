import {ReactNode,useEffect,useId,useRef,useState} from "react"
import {Check,ChevronDown,ChevronUp,Search} from "lucide-react"
import {Group,rpc} from "./types"
import {space} from "./storage"

type Specs=Record<string,string>
type Column={title:ReactNode,values:Specs,set:(next:Specs)=>void,placeholder?:string}
type Model={name:string,score?:number,values:Specs}
type Results={status:"exact"|"select"|"partial"|"none",items:Model[],total:number}
type Fields={group:Group,columns:Column[],notice?:ReactNode}
type Props=Fields&{save:()=>void,saveLabel:string,actions:ReactNode}

function preview(kind:string,v:Specs){
 const unit=(key:string,suffix:string)=>v[key]&&(/^\d+(?:\.\d+)?$/.test(v[key])?v[key]+suffix:v[key])
 const details:Record<string,string[]>={
  cpu:[unit("cores","코어"),unit("threads","스레드"),v.socket],
  board:[v.chipset,v.socket,v.memory_types,v.form_factor],
  gpu:[unit("vram_gb","GB"),v.vram_type,unit("bus","bit")],
  ram:[v.type,unit("memory_speed"," MT/s"),unit("total_gb","GB"),unit("modules","개")],
  ssd:[space(v.capacity_gb),v.type,v.interface],
  psu:[unit("wattage_w","W"),v.form_factor,v.efficiency],
  case:[v.type,v.board,v.max_gpu_length_mm&&"GPU "+unit("max_gpu_length_mm","mm")],
  cooler:[v.type,unit("height_mm","mm"),unit("rated_tdp_w","W")],
  display:[v.resolution,unit("hz","Hz"),unit("size","인치")],
  system:[v.os,v.version,v.arch]
 }
 return details[kind].filter(Boolean).join(" · ")
}

function ProductName({kind,column,caption,autofocus,block}:{
 kind:string,column:Column,caption:string,autofocus:boolean,block:(value:boolean)=>void
}){
 const {values,set}=column
 const id=useId()
 const request=useRef<AbortController|null>(null)
 const original=useRef(values)
 const [input,type]=useState<string>()
 const [list,show]=useState<Results>()
 const [busy,wait]=useState(false)
 const [error,fail]=useState("")
 const [matched,mark]=useState(false)
 const [focused,focus]=useState(false)
 const [active,highlight]=useState(-1)
 const supported=kind!=="display"&&kind!=="system"
 const label=values.label||""
 const query=input??label
 const unresolved=busy||!!error||list?.status==="select"
 const value=focused||unresolved?query:label
 useEffect(()=>()=>request.current?.abort(),[])

 // Keep user edits on a re-selection. A replacement model starts with its own specs.
 const applyModel=(item:Model)=>{
  set(item.name===original.current.label?{...item.values,...original.current}:item.values)
  mark(true);show(undefined);highlight(-1);wait(false);block(false)
 }
 const choose=(item:Model)=>{
  request.current?.abort()
  type(item.name);applyModel(item)
 }
 const useName=(text:string,declined=false)=>{
  const name=text.trim()
  const prior=original.current
  const entry=!prior.label?{...prior,label:name}:name===prior.label?prior:name?{label:name}:{}
  set(declined?{...entry,_declined:name}:entry)
  mark(false);show(undefined);highlight(-1);wait(false);block(false)
 }
 const search=(text:string,more=false)=>{
  request.current?.abort()
  const controller=new AbortController()
  request.current=controller
  const {signal}=controller
  const q=text.trim()
  if(!more){
   if(input===undefined||label===original.current.label)original.current=values
   type(text);highlight(-1);show(undefined);fail("");mark(false)
   if(!q||!supported||!/[a-z0-9가-힣]/i.test(q)){useName(text);return}
  }
  wait(true);block(true)
  const timer=window.setTimeout(async()=>{
   try{
    const previous=more&&list?list.items:[]
    const result=await rpc<Results>("specLookup",{kind,query:q,offset:previous.length},signal)
    if(signal.aborted)return
    if(result.status==="exact"){
     applyModel(result.items[0])
     return
    }else{
     if(result.status!=="select"&&!more)useName(text)
     show({...result,items:[...previous,...result.items]})
    }
    wait(false);block(result.status==="select")
   }catch{
    if(signal.aborted)return
    wait(false);fail("목록을 불러오지 못했어요.")
   }
  },more?0:150)
  signal.addEventListener("abort",()=>window.clearTimeout(timer),{once:true})
 }
 const items=list?.items||[]
 const hint=preview(kind,values)
 return <div className="spec-model" onBlur={e=>{
  if(list?.status==="partial"&&!e.currentTarget.contains(e.relatedTarget)){show(undefined);highlight(-1)}
 }}>
  <label htmlFor={id}>{column.title}</label>
  <div className="spec-model-input">
   <Search aria-hidden="true"/>
   <input id={id} aria-label={caption} value={value} autoComplete="off" autoFocus={autofocus}
    placeholder={column.placeholder||(supported?"제조사 또는 제품명":"제품명 입력")} maxLength={supported?150:160}
    role="combobox" aria-expanded={!!items.length} aria-controls={items.length?id+"-options":undefined}
    aria-activedescendant={active>=0?id+"-"+active:undefined} aria-autocomplete="list"
    onChange={e=>search(e.target.value)}
    onBlur={()=>focus(false)} onFocus={e=>{if(!unresolved){original.current=values;type(label)}focus(true);e.target.select()}}
    onKeyDown={e=>{
     if(e.nativeEvent.isComposing)return
     if(e.key==="Enter"&&active>=0&&items[active]){e.preventDefault();choose(items[active]);return}
     if(!items.length||!["ArrowUp","ArrowDown"].includes(e.key))return
     e.preventDefault()
     const next=e.key==="ArrowDown"?Math.min(active+1,items.length-1):Math.max(active-1,0)
     highlight(next);document.getElementById(id+"-"+next)?.scrollIntoView({block:"nearest"})
    }}/>
  </div>
  <div className="spec-model-status" aria-live="polite">
   {error?<>{error}<button type="button" className="bare link" onClick={()=>search(query)}>다시 찾기</button>
    <button type="button" className="bare" onClick={()=>{fail("");useName(query)}}>이름만 사용</button></>:
    busy?"목록 검색 중…":list?.status==="select"?"해당 제품을 선택하세요":
    list?.status==="partial"?"목록에서 선택하거나 입력한 이름을 사용하세요":
    list?.status==="none"?"저장 시 AI로 사양 확인 · API 키 필요":
    <>{matched&&<Check aria-hidden="true"/>}{matched&&query!==label&&focused?[label,hint].filter(Boolean).join(" · "):hint||(
      label&&supported?"제품명 입력됨":Object.values(values).some(Boolean)?"직접 입력한 사양":"")}</>}
  </div>
  {items.length>0&&<div className="spec-suggestions">
   <div id={id+"-options"} role="listbox" aria-label={caption+" 후보"}>
    {items.map((item,i)=><button type="button" role="option" aria-selected={active===i} key={item.name} id={id+"-"+i}
     onClick={()=>choose(item)}>
     <span><b>{item.name}</b><small>{preview(kind,item.values)}</small></span>
     {item.score!=null&&<small>{item.score}%</small>}
    </button>)}
   </div>
   {list&&items.length<list.total&&<button type="button" className="bare link" disabled={busy} onClick={()=>search(query,true)}>더 보기</button>}
   <button type="button" className="bare" onClick={()=>{request.current?.abort();useName(query,list?.status==="select")}}>{list?.status==="select"?"이 중에 없음":"입력한 이름 사용"}</button>
  </div>}
 </div>
}

export function SpecInputs({group,columns,notice,blocked,block,manual=false,extra}:Fields&{
 blocked:boolean[],block:(index:number,value:boolean)=>void,manual?:boolean,extra?:ReactNode
}){
 const [expanded,toggle]=useState(false)
 const id=useId()
 const paired=columns.length===2
 const toggleLabel=expanded?"상세 사양 접기":"상세 사양 수정"
 const update=(i:number,key:string,value:string)=>columns[i].set({...columns[i].values,[key]:value})
 return <>
  <div className={"spec-models"+(paired?" paired":"")}>
   {columns.map((column,i)=><ProductName key={i} kind={group.kind} column={column}
    caption={paired?(i?"비교 구성 제품명":"기준 구성 제품명"):group.name+" 제품명"} autofocus={paired&&!i}
    block={value=>block(i,value)}/>)}
  </div>
  {notice}
  <button type="button" className="bare spec-toggle" aria-expanded={expanded} aria-controls={id}
   aria-label={manual?group.name+" "+toggleLabel:undefined} onClick={()=>toggle(!expanded)}>
   {expanded?<ChevronUp/>:<ChevronDown/>}{toggleLabel}
  </button>
  {expanded&&<div id={id} className={"spec-details"+(paired?" paired":"")}>
   {extra}
   {paired&&<div className="edit-grid edit-head"><span>항목</span>{columns.map((c,i)=><b key={i}>{c.title}</b>)}</div>}
   {group.fields.filter(f=>f.key!=="label").map(f=><div className={paired?"edit-grid":"spec-single"} key={f.key}>
    <span>{f.label}{f.unit&&<small> ({f.unit})</small>}</span>
    {columns.map((c,i)=><input key={i} disabled={blocked[i]} aria-label={(paired?(i?"비교 구성 ":"기준 구성 "):manual?group.name+" ":"")+f.label}
     maxLength={f.maxLength} value={c.values[f.key]||""} onChange={e=>update(i,f.key,e.target.value)}
     placeholder={f.options.length?"선택 또는 입력":"선택 사항"} list={f.options.length?id+f.key:undefined}/>)}
    {f.options.length>0&&<datalist id={id+f.key}>{f.options.map(x=><option key={x} value={x}/>)}</datalist>}
   </div>)}
  </div>}
 </>
}

export function SpecEditor({save,saveLabel,actions,...fields}:Props){
 const [blocked,setBlocked]=useState<boolean[]>([])
 const waiting=blocked.some(Boolean)
 return <form className="spec-editor" onSubmit={e=>{e.preventDefault();if(!waiting)save()}}>
  <SpecInputs {...fields} blocked={blocked} block={(i,value)=>setBlocked(old=>{
   const next=[...old];next[i]=value;return next
  })}/>
  <footer>{actions}<button type="submit" className="solid" disabled={waiting}><Check/>{saveLabel}</button></footer>
 </form>
}
