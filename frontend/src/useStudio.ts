import {useEffect,useState,useRef,useCallback} from "react"
import {State,Payload,Row,Match,rpc} from "./types"

export type Quota={remaining:number,limit:number,resetIn:number,used:number,day:string,error?:string}
export type Dict=Record<string,any>
export type Values=Record<string,Record<string,string>>
export type Snapshot={id:string,at:string,name:string,values:Values}
export type HistoryItem={id:string,title:string,at:string,summary:string,kind:string,tokens:number,recorded?:boolean}
export type Alternative={kind:string,title:string,reason:string,criteria:string[],note:string}
export interface Report extends HistoryItem{
 values:Values;options:Dict;notes:string[];refs:Dict[];events:Dict[];compat?:Dict;game?:Dict;usage?:Dict
 strategies?:Dict[];prices:Dict;allocation:Dict[];explanation?:string;calls:number;alternatives?:Alternative[];requirements?:Alternative[]
}
export type Info={config:Dict,models:string[],games:string[],gameMenu:Record<string,{aliases:string[],editions:string[],label:string,hasPC:boolean}>,saved:Snapshot[],history:HistoryItem[],waiting:Dict[],sessions:Dict[],scan:Dict,values:Values,manual:Values,inventory:Record<string,Record<string,number>>,knowledge:number}
export type Item=Row&{qty:number,model:string}
export const call=<T=any>(action:string,p:Payload={})=>rpc<T>("lab."+action,p)
export const tools:Record<number,string>={7:"upgrade",1:"quote",9:"game",10:"compat"}
export const headings:Record<string,string>={upgrade:"업그레이드 분석",quote:"견적서 분석",game:"게임 성능",compat:"호환성 검사",guide:"지식 검색"}
export const metrics:Record<string,string>={cpu:"CPU",gpu:"GPU",ram:"메모리",disk:"디스크",peak:"최대 코어"}
export function useStudio(s:State|undefined,go:(n:number)=>void,fail:(e:any)=>void,change:(a:string,p?:Payload)=>Promise<State>){
 const [lab,setLab]=useState<Info>()
 const [quota,setQuota]=useState<Quota>()
 const refreshQuota=useCallback(async()=>{
  try{setQuota(await rpc<Quota>("chatStatus"))}
  catch{setQuota({remaining:0,limit:0,day:"",used:0,resetIn:10,error:"토큰 잔량을 확인하지 못했습니다. 잠시 후 다시 확인합니다."})}
 },[])
 const ready=!!s
 useEffect(()=>{
  if(!ready)return
  window.addEventListener("focus",refreshQuota)
  return ()=>window.removeEventListener("focus",refreshQuota)
 },[ready,refreshQuota])
 useEffect(()=>{
  if(!quota)return
  const timer=window.setTimeout(refreshQuota,Math.min(60000,quota.resetIn*1000))
  return ()=>window.clearTimeout(timer)
 },[quota,refreshQuota])
 const unlimited=lab?.config.unlimitedTokens===true
 const canUseAI=!!quota&&!quota.error&&(unlimited||quota.remaining>0)
 const [dismissedDay,dismissQuota]=useState("")
 const showQuotaNotice=!!lab&&!!quota&&!quota.error&&!unlimited&&quota.remaining===0&&dismissedDay!==quota.day
 const closeQuotaNotice=()=>dismissQuota(quota?.day||"")
 const quotaText=!quota?"토큰 확인 중":quota.error||
  (unlimited?`토큰 사용량 무제한 · 오늘 ${quota.used.toLocaleString("ko-KR")}토큰 사용`:
   `전체 AI · 오늘 ${quota.remaining.toLocaleString("ko-KR")} / ${quota.limit.toLocaleString("ko-KR")}토큰 남음 · 자정 초기화`)
 const [live,setLive]=useState<Dict>({window:[]})
 const [tab,setTab]=useState(0)
 const [edit,setEdit]=useState("")
 const [running,setRunning]=useState("")
 const [analysisTarget,setAnalysisTarget]=useState("pc")
 const [report,setReport]=useState<Report>()
 const [wait,setWait]=useState<Dict>()
 const [toast,note]=useState("")
 const [attach,setAttach]=useState(false)
 const [receipt,setReceipt]=useState({target:"quote",total:""})
 const [configTab,configPage]=useState(0)
 const [dark,setDark]=useState(matchMedia("(prefers-color-scheme: dark)").matches)
 const [confirm,ask]=useState<{text:string,run:()=>void}>()
 const [detail,show]=useState(false)
 const startupScan=useRef<Promise<void>>(Promise.resolve())
 const readyForChat=()=>startupScan.current
 const refresh=async(a="status",p:Payload={})=>{const x=await call<Info>(a,p);setLab(x);return x}
 const task=async(msg:string,fn:()=>Promise<void>)=>{if(running)return;setRunning(msg);note("");try{await fn()}catch(e){fail(e)}finally{setRunning("")}}
 const cfg=lab?.config||{}
 const configure=(v:Payload)=>refresh("configure",v).catch(fail)
 const scan=()=>task("내 PC 사양을 확인하고 있습니다",async()=>{
   if(!cfg.permission)await refresh("configure",{permission:true,live:true})
   const updated=await refresh("scan")
   note(updated.scan.warnings?.length?"수집 완료 · 미확인 항목은 내 PC에서 확인하세요.":"사양을 갱신했습니다.")
 })
 const initialize=(info:Info,initialQuota:Quota|null)=>{
  setLab(info)
  if(initialQuota)setQuota(initialQuota)
  else void refreshQuota()
  if(info.config.permission)startupScan.current=refresh("scan").then(()=>{}).catch(fail)
 }
 useEffect(()=>{const q=matchMedia("(prefers-color-scheme: dark)");const f=()=>setDark(q.matches);q.addEventListener("change",f);return()=>q.removeEventListener("change",f)},[])
 useEffect(()=>{if(!cfg.live){setLive({window:[]});return}
  let keep=true,locked=false,last=false
  const tick=async()=>{if(locked)return;locked=true
   try{const x=await call("metrics");if(keep){setLive(x);if(last&&!x.limit)await refresh();last=!!x.limit}}
   catch(e){if(keep)fail(e)}finally{locked=false}}
  tick()
  const timer=setInterval(tick,1000)
  return ()=>{keep=false;clearInterval(timer)}
 },[cfg.live])
 useEffect(()=>{if(!toast)return;const t=setTimeout(()=>note(""),3300);return()=>clearTimeout(t)},[toast])
 const pc=(i:number,k="")=>{go(6);setTab(i);setEdit(k)}
 const budgetFor=(id:string)=>id==="draft"?s?.draftBudget??"":id.startsWith("q_")?s?.estimates.find(item=>item.id===id)?.budget??"":id==="invoice"?"":s?.budget??""
 const defaults=(k:string):Dict=>({kind:k,target:k==="quote"?receipt.target:"pc",purposes:k==="compat"||k==="quote"?[]:["게임"],budget:k==="quote"&&receipt.target==="invoice"?"":s?.budget||"",declared:k==="quote"?receipt.total:"",game:k==="game"?lab?.games[0]||"":"",resolution:k==="quote"?"":"QHD",fps:k==="quote"?0:144,strategy:"전체",noBios:false,session:""})
 const analyze=async(options:Dict,openDialog=true)=>{
   const r=await metered(call("run",{options,consent:true}))
   if(openDialog){setWait(r.waiting);show(!!r.report)}
   if(r.report)setReport(r.report)
   return r
 }
 const run=(o:Dict)=>task("AI가 사양을 확인하고 분석하고 있습니다",async()=>{await analyze(o)})
 const open=(id:string)=>task("분석 결과 열기",async()=>{setReport(await call("get",{id}));show(true)})
 const del=(kind:string,id:string,text:string)=>ask({text,run:()=>task("선택한 기록 삭제 중",async()=>{
  await refresh("delete",{kind,id,confirmed:true})
  if(report?.id===id){setReport(undefined);show(false)}
  if(wait?.id===id)setWait(undefined)
  note("기록을 삭제했습니다.")
 })})
 const file=(format:string)=>task("보고서 저장 준비 중",async()=>{if(await call("saveFile",{format,id:report?.id}))note("보고서 다운로드를 시작했습니다.")})
 // A response may have usage even when its content cannot be used.
 const metered=async<T,>(request:Promise<T>)=>{try{return await request}finally{await Promise.all([refresh(),refreshQuota()])}}
 const requestExplanation=async(id:string)=>setReport(await metered(call<Report>("explain",{id,consent:true})))
 // Only submit changed models on save. Keystrokes and ordinary edits stay free.
 const enrich=async(values:Values,previous:Values={})=>{
  if(!s?.hasKey)return values
  const changed=Object.fromEntries(Object.entries(values).filter(([k,d])=>k!=="system"&&d.label&&(d.label!==previous[k]?.label||d._declined)))
  if(!Object.keys(changed).length)return values
  const response=await metered(call<{values:Values}>("enrich",{values:changed,consent:true}))
  return {...values,...response.values}
 }
 const explain=()=>task(report?.kind==="quote"?"AI가 견적을 평가하고 있습니다":"AI가 분석 결과를 설명하고 있습니다…",async()=>{if(report)await requestExplanation(report.id)})
 const isDark=cfg.theme==="dark"||(cfg.theme==="system"&&dark)
 return {lab:lab!,initialize,readyForChat,canUseAI,quotaText,showQuotaNotice,closeQuotaNotice,live,refresh,metered,task,fail,tab,setTab,edit,setEdit,running,analysisTarget,setAnalysisTarget,report,setReport,wait,setWait,toast,note,attach,setAttach,receipt,setReceipt,enrich,configTab,configPage,
  confirm,ask,detail,show,cfg,configure,scan,pc,budgetFor,defaults,analyze,run,open,del,file,explain,isDark,go,s:s!,change}
}
export type Studio=ReturnType<typeof useStudio>
export type Props={u:Studio}
