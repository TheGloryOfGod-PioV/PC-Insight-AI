// Stored numeric capacities are decimal GB. Convert only when presenting them.
const scale={TB:1e12,GB:1e9,MB:1e6,KB:1e3,B:1}
export function space(raw:string|number|undefined,digits=2){
 if(raw==null||raw==="")return ""
 let bytes:number
 if(typeof raw==="number")bytes=Math.round(raw*scale.GB)
 else{
  const match=raw.normalize("NFKC").trim().toUpperCase().replace(/[,\s]/g,"").match(/^(\d+(?:\.\d+)?)(TB|GB|MB|KB|B)?$/)
  if(!match)return raw
  bytes=Math.round(Number(match[1])*scale[(match[2]||"GB") as keyof typeof scale])
 }
 if(!Number.isFinite(bytes)||bytes<0)return String(raw)
 for(const [unit,size] of Object.entries(scale)){
  if(size>bytes&&unit!=="B")continue
  const value=bytes/size
  const s=value.toLocaleString("ko-KR",{maximumFractionDigits:digits,useGrouping:false})
  return (s==="1000"&&value<1000?String(value):s)+" "+unit
 }
 return ""
}
