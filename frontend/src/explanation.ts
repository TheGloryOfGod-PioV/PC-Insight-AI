// These are presentation hints in old and new answers, never HTML to inject.
export type Block =
 | {kind:"paragraph"|"heading",text:string}
 | {kind:"parts",rows:{name:string,text:string}[]}
 | {kind:"bullets"|"steps",items:string[],start:number}

export function spans(text:string){
 // Keep single underscores and literal * in model numbers, units and calculations.
 return text.split(/(\*\*[^\n*]+\*\*|__[^\n_]+__|`[^`\n]+`)/g).filter(Boolean).map(value=>{
  if(value.startsWith("`")&&value.endsWith("`")&&value.length>1)
   return {text:value.slice(1,-1),bold:false}
  const bold=/^(\*\*|__)(.+)\1$/.exec(value)
  return {text:bold?bold[2]:value,bold:!!bold}
 })
}

function plain(text:string){
 return spans(text).map(s=>s.text).join("")
}

// Suppress only a repeated verdict. Keep different conclusions, conditions and figures.
function opening(line:string,summary:string){
 const title=summary.trim().replace(/[.。]$/,"")
 const rest=line.replace(/^(?:\*\*|__)?(?:결론|요약)\s*[:：]\s*(?:\*\*|__)?\s*/,"")
 if(!title)return line
 const start=rest.replace(/^(?:\*\*|__)/,"")
 if(!start.startsWith(title))return line
 const tail=start.slice(title.length)
 // A period within a version, or a qualifier after the verdict, belongs to the answer.
 const end=/^(?:[.。]?(?:\*\*|__)[.。]?|[.。]|$)(?:\s+|$)/.exec(tail)
 if(!end)return line
 const result=tail.slice(end[0].length)
 if(/^(?:\*\*|__)/.test(line)&&!/(?:\*\*|__)/.test(line.slice(2,line.length-result.length)))return line
 return result
}

export function explanationBlocks(answer:string,summary:string):Block[]{
 const blocks:Block[]=[]
 let first=true
 for(const raw of answer.split(/\r?\n/)){
  let text=raw.trim().replace(/^>\s+/,"")
  if(!text||/^(?:---+|\*\*\*+|___+|```\w*)$/.test(text))continue
  const heading=/^#{1,6}\s+/.test(text)
  if(heading)text=text.replace(/^#{1,6}\s+/,"").replace(/\s+#+$/,"")
  const marker=/^(?:[-+*•▪]|\d{1,3}[.)])\s+/.exec(text)?.[0]
  if(marker)text=text.slice(marker.length)
  if(first){
   first=false
   text=opening(text,summary)
   if(!text)continue
  }
  const last=blocks.at(-1)
  // Both **CPU:** description and **CPU**: description occur in saved reports.
  const part=/^(?:\*\*|__)([^:*：`\n]{1,22}?)(?:(?:\*\*|__)\s*[:：]|[:：](?:\*\*|__))\s*(.+)$/.exec(text)
   ?? /^(?!__)([^:*：`\n]{1,22}?)\s*[:：]\s+(.+)$/.exec(text)
  if(part&&!heading&&!/^\d/.test(marker||"")&&!/^(결론|요약|한줄 요약)$/.test(part[1])){
   const row={name:part[1].trim(),text:part[2]}
   if(last?.kind==="parts")last.rows.push(row)
   else blocks.push({kind:"parts",rows:[row]})
  }else if(marker){
   const kind=/^\d/.test(marker)?"steps":"bullets"
   const start=kind==="steps"?parseInt(marker,10):1
   if(last?.kind===kind&&(kind==="bullets"||start===last.start+last.items.length))last.items.push(text)
   else blocks.push({kind,items:[text],start})
  }else if(heading||/^(?:\*\*|__)[^*]{1,32}(?:\*\*|__)$/.test(text)){
   blocks.push({kind:"heading",text:plain(text)})
  }else if(last?.kind==="parts"&&/^\s{2,}/.test(raw)){
   last.rows[last.rows.length-1].text+=" "+text
  }else blocks.push({kind:"paragraph",text})
 }
 return blocks.length?blocks:[{kind:"paragraph",text:plain(answer.trim())}]
}
