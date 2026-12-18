import {useState} from "react"
import {ArrowUpRight} from "lucide-react"
import {Alternative,Props,call} from "./useStudio"

export type Product={name:string,reason:string,url:string}
export type Offer={ticket:string,choices:Alternative[]}
export type Recommendations={spec:Alternative,products:Product[]}

export function SearchDialog({u,offer,search,close}:Props&{offer:Offer,search:(kind:string)=>void,close:()=>void}){
 const [selected,select]=useState(offer.choices[0])
 const ready=u.s.hasKey
 return <>
  <h2>다나와에서 제품 찾기</h2>
  <div className="search-criteria">{offer.choices.map(x=>
   <button key={x.kind} aria-pressed={x===selected} className={x===selected?"chosen":""} onClick={()=>select(x)}>
    <b>{x.title}</b><span>{x.criteria.join(" · ")}</span>
   </button>)}</div>
  <p>부품 종류와 사양만 OpenAI에 전송합니다. 검색 비용이 발생할 수 있습니다.</p>
  <p className="chat-quota">{u.quotaText}</p>
  <footer><button onClick={close}>취소</button>{ready?
   <button className="solid" disabled={!u.canUseAI} onClick={()=>search(selected.kind)}>동의하고 다나와 검색</button>:
   <button className="solid" onClick={()=>{u.configPage(0);u.go(4)}}>API 키 등록</button>}</footer>
 </>
}

export function ProductList({u,items}:Props&{items:Product[]}){
 return <div className="product-list">
  {items.map((p,i)=><div key={p.url}>
   <button className="bare link" onClick={()=>call("productLink",{url:p.url}).catch(u.fail)}>{i+1}. {p.name}<ArrowUpRight/></button>
   <div>{p.reason}</div>
  </div>)}
  {items.length>0&&<small>(출처:다나와)</small>}
 </div>
}
