import {memo,useState,useEffect} from "react"
import {ArrowUpRight,ArrowLeftRight,Check,CheckCircle2,Copy,Gamepad2,ShieldCheck} from "lucide-react"
import type {State} from "./types"
import {Explanation} from "./ExplanationBody"
import {chatComparison} from "./chatComparison"

function Mark(){
 return <svg className="insight-mark" aria-hidden="true" width="32" height="32" viewBox="0 0 32 32" fill="currentColor">
  <path d="M6 23v-9l5-2.8v9zm7.5 0V10l5-2.8v13zm7.5 0v-8.5l5-2.8v8.5z"/>
  <circle cx="23.5" cy="7.7" r="2.4" fill="#ff9767"/>
 </svg>
}

export function ChatWelcome({send}:{send:(text:string)=>void}){
 const starters=[
  {Icon:ArrowLeftRight,title:"예시 PC 두 대 비교",text:"사양 비교에 예시 두 대를 넣고 비교해 줘"},
  {Icon:Gamepad2,title:"게임 성능 확인",text:"배틀그라운드 QHD 144Hz 목표 성능"},
  {Icon:ShieldCheck,title:"호환성 검사",text:"내 PC 호환성 검사"}
 ]
 return <div className="welcome">
  <Mark/><h2>어떤 PC가 궁금하세요?</h2>
  <div className="starters">{starters.map(({Icon,title,text})=>
   <button key={title} onClick={()=>send(text)}><Icon/>{title}<ArrowUpRight/></button>
  )}</div>
 </div>
}

export function Thinking(){
 return <div className="thinking" role="status"><Mark/>답변을 준비하고 있어요<span aria-hidden="true"><i/><i/><i/></span></div>
}

type Actions={profiles:State["profiles"],openQuote?:(index:number)=>void}
function CompareReply({data,repeat,profiles,openQuote}:Actions&{data:NonNullable<ReturnType<typeof chatComparison>>,repeat:boolean}){
 const {names,rows,applied,description}=data
 const table=<table className="reply-table" aria-label="부품 비교">
  <thead><tr><th scope="col">부품</th>{names.map((name,i)=><th scope="col" key={i}>{name}</th>)}</tr></thead>
  <tbody>{rows.map(({label,left,right,note,side,common},i)=>
   <tr key={i}><th scope="row">{label}</th>
    {common?<td colSpan={2}>{left}<small>공통</small></td>:
     [left,right].map((value,j)=><td key={j}>{value}
      {side===j&&<strong><Check/>{note}</strong>}
      {side===undefined&&j===0&&note&&<small>{note}</small>}
     </td>)}
   </tr>)}
  </tbody>
  {openQuote&&names.every((n,i)=>profiles[i]?.title===n)&&<tfoot>
   <tr><th scope="row">내 견적</th>{names.map((n,i)=><td key={i}>
    <button aria-label={n+" 견적으로 열기"} onClick={()=>openQuote(i)}>견적으로 열기<ArrowUpRight/></button>
   </td>)}</tr>
  </tfoot>}
 </table>
 return <div className="reply-comparison">
  <div className="reply-intro">{applied&&<CheckCircle2/>}
   {applied?"두 구성을 비교표에 반영했어요.":description.includes("계속할까요?")?"이 두 구성으로 비교할까요?":"두 구성의 부품을 비교했어요."}
  </div>
  {repeat?<details><summary>적용한 부품 보기</summary>{table}</details>:table}
  {description&&<div className="reply-note">{description.replace(/\n계속할까요\?$/,"")}</div>}
 </div>
}

export const ChatReply=memo(function ChatReply({text,previous,...actions}:Actions&{text:string,previous?:string}){
 const [copy,setCopy]=useState("")
 useEffect(()=>{
  if(!copy)return
  const id=setTimeout(()=>setCopy(""),2000)
  return ()=>clearTimeout(id)
 },[copy])
 const copyText=async()=>{
  try{await navigator.clipboard.writeText(text);setCopy("복사했어요")}
  catch{setCopy("텍스트를 선택해 복사하세요")}
 }
 const data=chatComparison(text)
 const repeat=!!(data?.applied&&previous&&chatComparison(previous)?.key===data.key)
 return <>
  <div className="reply-by"><Mark/>PC Insight AI
   <button type="button" className="icon-btn" title="답변 복사" aria-label="답변 복사" onClick={copyText}>
    {copy==="복사했어요"?<Check/>:<Copy/>}
   </button>{copy&&<small role="status">{copy}</small>}
  </div>
  <div className="bubble">
   {data?<CompareReply data={data} repeat={repeat} {...actions}/>:<Explanation text={text} summary=""/>}
  </div>
 </>
})
