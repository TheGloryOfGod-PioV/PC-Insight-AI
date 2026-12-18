/// <reference types="vite/client" />
export type Shop="danawa"|"ali"
export const store={danawa:"다나와",ali:"알리익스프레스"}
export const shops:Shop[]=["danawa","ali"]
export const units=["USD","JPY","CNY","EUR"]
export const num=(n:number)=>n.toLocaleString("ko-KR")
export const won=(n:number)=>num(n)+"원"
export const span=(a:number,b:number)=>a===b?won(a):num(a)+" ~ "+won(b)
export const time=(s:string)=>s.substring(0,16).replace("T"," ")
export type Part={id:string,name:string,kind:string,origin:string,info:string,specs:Record<string,string>,preferred:Shop,source:string,sources?:string[],links:Record<Shop,string>,details:[string,string][],score?:number}
export type Match={query:string,kind:string,items:Part[],token?:string,status:"none"|"select"|"exact"}
export type Quote={shop:Shop,low:number,high:number,lo:string,hi:string,currency:string,date:string,qty:number,rate:string,rateSource:string,rateDate:string}
export type RecordRow={entry:number,id:string,kind:string,name:string,quote:Quote}
export type Slot={kind:string,part:Part,active:Shop,prices:Partial<Record<Shop,Quote>>,qty:number,last?:RecordRow}
export type Row={kind:string,invoice?:boolean,unlisted?:string,model?:string,id?:string,match?:Match,currency?:string,shop?:Shop|"",text:string}
export type Preview={kind:string,part:string,id:string,shop:Shop,qty:number,missing:boolean,quote?:Quote,needRate?:string,error?:string}
export type Field={key:string,label:string,unit:string,options:string[],maxLength:number}
export type Group={kind:string,name:string,fields:Field[]}
export type Profile={title:string,values:Record<string,Record<string,string>>}
export type Comparison={
 kind:string,group:string,field:string,label:string,left:string,right:string,delta:string
 side:"left"|"right"|"",verdict:string
}
export type Check={title:string,level:string,description:string}
export type Estimate={id:string,name:string,at:string,count:number,budget:number|null,low:number,high:number,priced:number,partial:boolean}
export type State={
 web:{localHardware:boolean,persistentKey:boolean}
 quoteSource:{key:string,title:string}|null,hasDraft:boolean,draftBudget:number|null,
 estimates:Estimate[],estimateId:string,estimateDirty:boolean,estimateNotice?:string,quoteSpecs:Profile["values"]
 compareRefs:string[],comparePrices:Comparison[]
 invoice:{slots:Slot[],totals:{low:number,high:number,unknown:string[],priced:number}},
 dark:boolean,kinds:Record<string,string>,counts:Record<string,number>,slots:Slot[],budget:number|null,focus:string,
 directory:string,references:Record<string,number>,warnings:string[],checks:Check[],history:RecordRow[],hasKey:boolean,
 rates:Record<string,{rate:string,source:string,date:string}>,
 totals:{low:number,high:number,unknown:string[],tips:string[],priced:number,comparison:Record<Shop,[number,number]>&{count:number}},
 profiles:Profile[],schema:Group[],comparison:Comparison[],year:number
}
export type Payload=Record<string,unknown>
export type Change=(action:string,p?:Payload)=>Promise<State>
async function request<T>(body:BodyInit,upload=false,signal?:AbortSignal):Promise<T>{
 const response=await fetch(upload?"/api/backup":"/api/rpc",{
  method:"POST",credentials:"same-origin",cache:"no-store",signal,
  headers:{"Content-Type":upload?"application/octet-stream":"application/json","X-PC-Insight":"web"},body,
 }).catch(()=>{throw Error("웹 서버에 연결할 수 없습니다. 서버가 실행 중인지 확인하세요.")})
 const filename=response.headers.get("Content-Disposition")?.match(/filename="([a-zA-Z0-9_.-]+)"/)?.[1]
 if(response.ok&&filename){
  const anchor=document.createElement("a")
  const url=URL.createObjectURL(await response.blob())
  anchor.href=url
  anchor.download=filename
  document.body.appendChild(anchor)
  anchor.click()
  anchor.remove()
  window.setTimeout(()=>URL.revokeObjectURL(url),60000)
  return {saved:true} as T
 }
 if(!response.headers.get("Content-Type")?.includes("application/json"))throw Error("웹 서버 응답을 확인하세요.")
 const result=await response.json()
 if(!response.ok||!result.ok)throw Error(result.error||"작업을 완료하지 못했습니다.")
 return result.data
}
export function uploadBackup(file:File){
 if(!/\.json$/i.test(file.name)||file.size>32*1024*1024)throw Error("32MB 이하의 JSON 백업 파일을 선택하세요.")
 return request<{key:string,estimates:number,saved:number,threads:number}>(file,true)
}
export async function rpc<T>(action:string,payload:Payload={},signal?:AbortSignal):Promise<T>{
 const opens=["open","lab.productLink","lab.source"].includes(action)
 if(!opens)return request<T>(JSON.stringify({action,payload}),false,signal)
 const tab=window.open("about:blank","_blank")
 if(!tab)throw Error("이 사이트의 새 탭 열기를 허용하세요.")
 tab.opener=null
 try{
  const data=await request<{openUrl:string}>(JSON.stringify({action,payload}))
  const url=new URL(data.openUrl)
  if(url.protocol!=="https:"||url.username||url.password)throw Error("출처 주소를 확인하세요.")
  tab.location.replace(url.href)
  return true as T
 }catch(err){tab.close();throw err}
}
export function foreign(q:Quote){
 if(q.currency==="KRW")return ""
 return q.currency+" "+(q.lo===q.hi?q.lo:q.lo+" ~ "+q.hi)+" · "+q.rateDate+" "+q.rateSource+" · 1"+q.currency+" = "+Number(q.rate).toLocaleString("ko-KR",{maximumFractionDigits:8})+"원"
}
