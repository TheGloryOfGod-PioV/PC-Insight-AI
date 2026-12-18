import {useEffect,useState} from "react"
import {ArrowUpRight,Check,RefreshCw,Trash2} from "lucide-react"
import {State,Row,Preview,Change,Shop,shops,store,units,span,foreign,rpc} from "./types"
type Err={onError:(e:any)=>void}
type Basic=Err&{s:State,change:Change}
export function Rate({s,unit,change,onError}:Basic&{unit?:string}){
 const [u,setU]=useState(unit||"USD")
 const [v,setV]=useState("")
 const [busy,setBusy]=useState(false)
 const currency=unit||u
 const update=async(manual:boolean)=>{
  setBusy(true)
  try{await change(manual?"setRate":"fx",{unit:currency,value:v});setV("")}catch(e){onError(e)}finally{setBusy(false)}
 }
 return <div className="small-form">
  <div className="row wrap">
   {unit?<b>1 {currency}</b>:<select aria-label="환율 통화" value={currency} onChange={e=>{setU(e.target.value);setV("")}}>{units.map(x=><option key={x}>{x}</option>)}</select>}
   <input className="short" placeholder="1단위당 원화" aria-label="환율" value={v} onChange={e=>setV(e.target.value)} inputMode="decimal"/>
   <button disabled={busy||!v} onClick={()=>update(true)}>환율 저장</button>
   <button disabled={busy} onClick={()=>update(false)}><RefreshCw/>{busy?"처리 중":"ECB 환율 가져오기"}</button>
  </div>
  {!unit&&<div className="lines">{units.map(x=>{const r=s.rates[x];return <div key={x} className="between"><span>1 {x}</span><span>{r?`${Number(r.rate).toLocaleString("ko-KR",{maximumFractionDigits:8})}원　·　${r.source}　${r.date}`:"미설정"}</span></div>})}</div>}
 </div>
}

export function PriceForm({s,change,onError,initial,done,open,close}:Basic&{initial:Row[],done:(s:State,invoice:boolean)=>void,open:(r:Row,shop:Shop)=>void,close:()=>void}){
 const [rows,setRows]=useState(initial)
 const [items,setItems]=useState<Preview[]>([])
 const [waiting,setWaiting]=useState(true)
 const [busy,setBusy]=useState(false)
 useEffect(()=>{
  let valid=true
  setWaiting(true)
  const t=setTimeout(()=>rpc<Preview[]>("preview",{rows}).then(v=>{if(valid){setItems(v);setWaiting(false)}}).catch(e=>{if(valid)onError(e)}),120)
  return ()=>{valid=false;clearTimeout(t)}
 },[rows,s.rates])
 const edit=(i:number,p:Partial<Row>)=>{setWaiting(true);setRows(rows.map((r,j)=>i===j?{...r,...p}:r))}
 const save=async(invoice=false)=>{
  try{setBusy(true);const state=await change(invoice?"invoice":"commit",{rows});done(state,invoice)}catch(e){onError(e)}finally{setBusy(false)}
 }
 const errors=items.some(x=>x.error)
 const ready=items.filter(x=>x.quote)
 const need=items.find(x=>x.needRate)?.needRate
 const sums=(key:"low"|"high")=>ready.reduce((n,x)=>n+x.quote![key]*x.qty,0)
 return <>
  <h2>{rows[0]?.invoice?"견적 품목 확인":rows.length>1?"입력한 가격 확인":"가격 입력"}</h2>
  <div className="price-scroll">{rows.map((r,i)=>{
    const item=items[i],slot=s.slots.find(x=>x.kind===r.kind),q=item?.quote
    const shop=r.shop||item?.shop||slot?.active||"danawa"
    return <div key={i} className="price-row">
     <div className="between">
      <b>{item?.part||r.model||slot?.part.name||s.kinds[r.kind]}{r.unlisted&&<small> · 입력한 이름 사용</small>}</b>
      <div className="row">{shops.map(x=><button className="bare link tiny" key={x} onClick={()=>{edit(i,{shop:x});open(r,x)}}>{store[x]} 검색<ArrowUpRight/></button>)}
       {rows.length>1&&<button className="icon-btn" aria-label="항목 제외" onClick={()=>{setRows(rows.filter((_,j)=>i!==j));setWaiting(true)}}><Trash2/></button>}
      </div>
     </div>
     <div className="row inputs">
      <select aria-label={s.kinds[r.kind]+" 판매처"} value={shop} onChange={e=>edit(i,{shop:e.target.value as Shop})}>{shops.map(x=><option key={x} value={x}>{store[x]}</option>)}</select>
      <input aria-label={s.kinds[r.kind]+" 가격"} autoFocus={!i} maxLength={350} placeholder={r.invoice?"단가 미정":"개당 가격 · 예) 24만 5천원"} value={r.text} onChange={e=>edit(i,{text:e.target.value})} onKeyDown={e=>{if(e.key==="Enter"&&!e.nativeEvent.isComposing&&!waiting&&!busy&&!errors)save(!!r.invoice)}}/>
      <select aria-label={s.kinds[r.kind]+" 통화"} value={r.currency||""} onChange={e=>edit(i,{currency:e.target.value})}><option value="">자동 인식</option>{["KRW",...units].map(x=><option key={x}>{x}</option>)}</select>
     </div>
     {item&&!waiting?<div aria-live="polite" className="hint">
      {item.error?<span className={r.text?"accent":""}>{r.text?item.error:"가격 미정 시 ‘미정’ 입력"}</span>:item.missing?<span>{r.invoice?"가격 미정 · "+item.qty+"개":"미입력 · 기존 가격이 있으면 유지합니다."}</span>:
      q?<><div className="between"><span>{store[q.shop]} · {span(q.low,q.high)} × {item.qty}개</span><b>{span(q.low*item.qty,q.high*item.qty)}</b></div>{foreign(q)}</>:null}
     </div>:<div className="hint">입력 확인 중</div>}
    </div>
  })}</div>
  {need&&<Rate s={s} unit={need} change={change} onError={onError}/>}
  {rows.some(r=>r.invoice&&s.slots.some(sl=>sl.kind===r.kind))&&<small>‘내 견적에 반영’을 누르면 같은 종류의 부품과 가격이 바뀝니다.</small>}
  <footer className="price-footer">
   <span className="grow">{!waiting&&ready.length>0&&<>입력분　<b>{span(sums("low"),sums("high"))}</b></>}</span>
   <button onClick={close}>취소</button>
   <button className={rows[0]?.invoice?"":"solid"} disabled={busy||waiting||errors} onClick={()=>save()}><Check/>{rows[0]?.invoice?"내 견적에 반영":"견적에 반영"}</button>
   {rows[0]?.invoice&&<button className="solid" disabled={busy||waiting||errors} onClick={()=>save(true)}>이 견적서만 사용</button>}
  </footer>
 </>
}
