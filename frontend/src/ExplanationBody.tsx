import {memo} from "react"
import {explanationBlocks,spans} from "./explanation"

function Inline({text}:{text:string}){
 return <>{spans(text).map((part,i)=>part.bold?<strong key={i}>{part.text}</strong>:part.text)}</>
}

export const Explanation=memo(function Explanation({text,summary}:{text:string,summary:string}){
 const blocks=explanationBlocks(text,summary)
 return <div className="explanation-body">
  {blocks.map((block,i)=>{
   if(block.kind==="parts")return <dl key={i}>
    {block.rows.map(({name,text},j)=><div key={j}>
     <dt>{name}</dt><dd><Inline text={text}/></dd>
    </div>)}
   </dl>
   if("text" in block)return block.kind==="heading"?<h4 key={i}>{block.text}</h4>:<p key={i}><Inline text={block.text}/></p>
   const List=block.kind==="steps"?"ol":"ul"
   return <List key={i} start={List==="ol"?block.start:undefined}>
    {block.items.map((item,j)=><li key={j}><Inline text={item}/></li>)}
   </List>
  })}
 </div>
})
