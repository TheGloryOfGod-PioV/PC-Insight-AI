import {useRef,useState} from "react"
import {ArrowUpRight,History,Plus,Trash2,Undo2,Download,Upload} from "lucide-react"
import {Overlay} from "./dashboard"
import {Studio,call} from "./useStudio"
import {time,uploadBackup} from "./types"

type Thread={id:string,title:string,at:string,count:number}
export type ActionMessage={body:string,me?:boolean,view?:string,actionKey?:string,undoId?:string,reportId?:string}
export type Dialogue={active:string,threads:Thread[],messages:ActionMessage[]}
const views:Record<string,string>={compare:"비교 결과 보기",quote:"내 견적 보기",pc:"내 PC 보기",settings:"설정 보기",history:"분석 기록 보기",saved:"저장한 구성 보기",monitor:"사용량 보기",backup:"백업 열기",manual:"사용설명서 보기",analysis:"분석·비교 보기"}

export function ChatHistory({u,load,disabled}:{u:Studio,load:(d:Dialogue)=>void,disabled:boolean}){
 const [list,set]=useState<Dialogue>()
 const [deleting,remove]=useState("")
 const run=(action:string,id?:string)=>u.task("대화 불러오는 중",async()=>{
  const result=await call<Dialogue>("dialogue",{action,id,confirmed:action==="delete"})
  if(action==="list"||action==="delete")set(result)
  else set(undefined)
  if(action!=="list"&&(action!=="delete"||list?.active===id))load(result)
  remove("")
 })
 return <>
  <button className="bare" disabled={disabled} onClick={()=>run("list")}><History/>대화 기록</button>
  <button disabled={disabled} onClick={()=>run("new")}><Plus/>새 대화</button>
  {list&&<Overlay title="대화 기록" close={()=>set(undefined)}>
   {!list.threads.length&&<p>아직 저장한 대화가 없습니다.</p>}
   <div className="thread-list">{list.threads.map(t=><div className="row" key={t.id}>
    {deleting===t.id?<><div className="grow">이 대화를 삭제할까요?</div><button onClick={()=>remove("")}>취소</button><button className="solid" onClick={()=>run("delete",t.id)}>삭제</button></>:<>
     <button className="bare thread-choice" aria-current={list.active===t.id} onClick={()=>run("open",t.id)}><b className="ellipsis">{t.title}</b><small>{time(t.at)} · 메시지 {t.count}개</small></button>
     <button className="bare" aria-label={t.title+" 대화 삭제"} onClick={()=>remove(t.id)}><Trash2/></button>
    </>}
   </div>)}</div>
  </Overlay>}
 </>
}

export function MessageLinks({m,open,undo,last}:{m:ActionMessage,open:(name:string)=>void,undo:()=>void,last:boolean}){
 if(!m.view&&!(m.undoId&&last))return null
 return <div className="row wrap message-links">
  {m.view&&views[m.view]&&<button className="bare link" onClick={()=>open(m.view!)}>{views[m.view]}<ArrowUpRight/></button>}
  {m.undoId&&last&&<button className="bare muted" onClick={undo}><Undo2/>실행 취소</button>}
 </div>
}

export function Backup({u,onRestore}:{u:Studio,onRestore:()=>Promise<void>}){
 const picker=useRef<HTMLInputElement>(null)
 const [safety,keep]=useState("")
 const backup=()=>u.task("백업 저장 중",async()=>{
  const result=await call("backup",{action:"save"})
  if(result.saved)u.note("백업 다운로드를 시작했습니다.")
 })
 const preview=(file:File)=>u.task("백업 확인 중",async()=>{
  const info=await uploadBackup(file)
  if(!info.key)return
  u.ask({text:"견적 "+info.estimates+"개, 구성 "+info.saved+"개, 대화 "+info.threads+"개를 가져옵니다. 작성 중인 견적과 환율, 비교표, 테마는 백업 내용으로 교체됩니다. 현재 자료를 자동 백업한 뒤 복원할까요?",run:()=>u.task("자료 복원 중",async()=>{
   const result=await call("backup",{action:"restore",key:info.key,confirmed:true})
   keep(result.safety)
   await onRestore()
   u.note("견적과 대화, 구성을 복원했습니다.")
  })})
 })
 return <div className="setting"><h3>백업·복원</h3><div>
  <div className="row wrap"><button onClick={backup}><Download/>백업 저장</button><input type="file" hidden aria-label="백업 파일" ref={picker} accept=".json,application/json" onChange={e=>{const file=e.target.files?.[0];e.target.value="";if(file)preview(file)}}/><button onClick={()=>picker.current?.click()}><Upload/>백업 불러오기</button></div>
  <small>대화와 견적, 비교표가 담긴 파일입니다. 다른 사람이 볼 수 없는 곳에 보관하세요.</small>
  {safety&&<button className="bare link" onClick={()=>call("backup",{action:"previous",name:safety}).catch(u.fail)}>복원 전 백업 다운로드</button>}
 </div></div>
}
