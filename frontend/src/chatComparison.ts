// Earlier conversations store the same two-column comparison in several text formats.
// Only consume complete pairs. Unknown lines stay visible as ordinary reply text.
type Pair={label:string,left:string,right:string,note:string,side?:number,common?:boolean}
const labels=["CPU","메인보드","그래픽카드","메모리","저장장치","파워","케이스","쿨러","디스플레이","운영체제"]
function readPair(line:string,names:string[]):Pair|undefined{
 const fields=line.split(" · ")
 const label=fields[0]
 if(labels.includes(label)){
  const value=fields.slice(1).join(" · ")
  if(value.endsWith(" (공통)"))return {label,left:value.slice(0,-5),right:"",note:"",common:true}
  if(fields.length===2&&value.split(" → ").length===2){
   const [left,right]=value.split(" → ")
   return {label,left,right,note:""}
  }
 }
 const legacy=/^(메모리|저장장치) (.+) → (.+)$/.exec(line)
 if(legacy)return {label:legacy[1],left:legacy[2],right:legacy[3],note:""}
 const verdict=/^(왼쪽|오른쪽) 구성의 (CPU|그래픽카드) (.+?) \(([^→]+) → (.+)\)$/.exec(line)
 if(verdict)return {label:verdict[2],left:verdict[4],right:verdict[5],side:verdict[1]==="왼쪽"?0:1,note:verdict[3]}
 // Walk back from the arrow to the outer bracket, skipping model suffixes like (OEM).
 const arrow=line.indexOf(" → ")
 if(arrow<0||!line.endsWith(")"))return
 let start=arrow,depth=0
 while(--start>0){
  if(line[start]===")")depth++
  if(line[start]==="("){
   if(!depth)break
   depth--
  }
 }
 if(start<=0||line[start-1]!==" ")return
 const parts=line.slice(0,start-1).split(" · ")
 const kind=labels.includes(parts[0])?parts.shift()!:""
 let side=names.findIndex((n,i)=>parts[0]===n+(i?" (오른쪽)":" (왼쪽)"))
 if(side<0&&names[0]!==names[1])side=names.indexOf(parts[0])
 if(side>=0)parts.shift()
 const note=parts.join(" · ")
 const unit=kind||(note.startsWith("메모리 ")?"메모리":note.startsWith("저장 공간 ")?"저장장치":"")
 if(!unit||!note)return
 return {label:unit,left:line.slice(start+1,arrow),right:line.slice(arrow+3,-1),note,side:side>=0?side:undefined}
}

export function chatComparison(body:string){
 if(!body.includes(" ↔ "))return
 const lines=body.trim().split(/\r?\n/)
 const applied=lines[0]==="반영했습니다."
 const start=applied?1:0
 const names=lines[start].split(" ↔ ")
 if(names.length!==2||!names.every(Boolean))return
 const rows:Pair[]=[]
 let i=start+1
 for(;i<lines.length;i++){
  const pair=readPair(lines[i],names)
  if(!pair)break
  rows.push(pair)
 }
 if(!rows.length)return
 return {names,rows,applied,description:lines.slice(i).join("\n"),key:lines.slice(start,i).join("\n")}
}
