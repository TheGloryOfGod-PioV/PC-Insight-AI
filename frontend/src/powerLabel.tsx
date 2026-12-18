import {useEffect,useRef,useState} from "react"
import {Camera} from "lucide-react"
import {Props,call} from "./useStudio"

type Rating=Record<string,string>
const fields={wattage_w:"정격 출력",power_pin:"그래픽 보조 전원",eps:"CPU 보조 전원 수"}
export default function PowerLabel({u,apply}:Props&{apply:(rating:Rating)=>void}){
 const file=useRef<HTMLInputElement>(null)
 const [image,preview]=useState("")
 const [rating,suggest]=useState<Rating>()
 const discard=()=>call("discard",{purpose:"power"}).catch(u.fail)
 useEffect(()=>()=>{void discard()},[])
 const cancel=()=>{preview("");suggest(undefined);void discard()}
 const choose=(photo:File)=>u.task("사진을 준비하고 있습니다",async()=>{
  if(photo.size>10*1024*1024)throw Error("10MB 이하 사진을 선택하세요.")
  const data=await new Promise<string>((ok,fail)=>{
   const reader=new FileReader()
   reader.onload=()=>ok(String(reader.result).split(",")[1])
   reader.onerror=()=>fail(Error("사진을 읽지 못했습니다."))
   reader.readAsDataURL(photo)
  })
  suggest(undefined)
  preview("")
  const result=await call("prepare",{purpose:"power",data})
  preview(result.preview)
 })
 const read=()=>u.task("파워 라벨을 읽고 있습니다",async()=>{
  try{suggest(await u.metered(call<Rating>("powerLabel",{consent:true})))}
  catch(e){cancel();throw e}
 })
 return <section className="power-label">
  <div className="between">
   <b>파워 라벨 사진 인식</b>
   <input type="file" hidden ref={file} aria-label="파워 라벨 사진" accept="image/png,image/jpeg,image/webp" onChange={e=>{
    const f=e.target.files?.[0];e.target.value="";if(f)choose(f)
   }}/>
   <button onClick={()=>file.current?.click()}><Camera/>{image?"다른 사진":"사진 선택"}</button>
  </div>
  {!image?<small>JPG · PNG · WebP　최대 10MB</small>:<>
   <img className="receipt-img" src={image} alt="선택한 파워 라벨"/>
   {rating?<><p>인식한 값을 사진과 비교해 주세요.</p>
    <dl>{Object.entries(fields).map(([key,title])=><div key={key}><dt>{title}</dt><dd>{rating[key]?rating[key]+(key==="wattage_w"?"W":key==="eps"?"개":""):"미확인"}</dd></div>)}</dl>
   </>:<p>일련번호나 개인 정보가 보이면 취소하세요. 사진을 OpenAI에 보내며 비용이 발생할 수 있습니다.</p>}
   <div className="end-row"><button onClick={cancel}>취소</button>
    {rating?<button className="solid" onClick={()=>{apply(rating);cancel();u.note("입력란에 반영했습니다. 확인한 뒤 저장하세요.")}}>확인 후 입력란에 반영</button>:
     u.s.hasKey?<><span className="chat-quota">{u.quotaText}</span><button className="solid" disabled={!u.canUseAI} onClick={read}>전송에 동의하고 라벨 인식</button></>:
     <button onClick={()=>{u.configPage(0);u.go(4)}}>API 키 등록</button>}
   </div>
  </>}
 </section>
}
