import PowerLabel from "./powerLabel"
import {SpecInputs} from "./SpecEditor"
import {useEffect,useLayoutEffect,useRef,useState} from "react"
import {Activity,ArrowUp,ArrowUpRight,ChevronRight,Check,ClipboardList,FolderOpen,RefreshCw,Save,Square,Trash2,Monitor,HardDrive,Settings2,FileText,Cpu} from "lucide-react"
import {Studio,Props,Dict,Values,metrics,call} from "./useStudio"
import {Kind,EstimateOptions} from "./specs"
import {space} from "./storage"
import {time} from "./types"
import tower from "./tower.svg?raw"

export function Overlay({title,children,close,wide=false}:{title:string,children:React.ReactNode,close:()=>void,wide?:boolean}){
 return <div className="veil studio-dialog" onMouseDown={e=>{if(e.target===e.currentTarget)close()}} onKeyDown={e=>{if(e.key==="Escape")close()}}><section className={"modal "+(wide?"wide":"")} role="dialog" aria-label={title} aria-modal="true"><div className="between modal-title"><h2>{title}</h2><button className="bare" onClick={close}>닫기</button></div>{children}</section></div>
}
export function Tabs({items,i,on}:{items:string[],i:number,on:(i:number)=>void}){
 return <div className="tabs">{items.map((s,j)=><button key={s} aria-pressed={i===j} onClick={()=>on(j)}>{s}</button>)}</div>
}
export function SelectTarget({u,value,on,invoice=false}:{u:Studio,value:string,on:(n:string)=>void,invoice?:boolean}){
 const s=u.s
 const current=s.estimates.find(x=>x.id===s.estimateId)
 const working=current?current.name+(s.estimateDirty?" (수정 중)":""):s.quoteSource?.title||"작성 중인 견적"
 const selected=invoice&&value!=="invoice"?s.estimateId||s.quoteSource?.key||"draft":value
 const custom=s.profiles.map((p,i)=>({...p,id:i?"b":"a"})).filter((p,i)=>Object.keys(p.values).length&&!s.compareRefs[i])
 const available=(d:Record<string,unknown>)=>!invoice||Object.keys(d).some(k=>k in s.kinds)
 const saved=u.lab.saved.filter(x=>available(x.values))
 const pc=available(u.lab.values)
 const missing=s.quoteSource&&invoice&&selected!=="invoice"&&!custom.some(p=>p.id===selected&&available(p.values))&&!saved.some(p=>p.id===selected)&&!(selected==="pc"&&pc)
 return <select aria-label={invoice?"내 견적 선택":"분석 대상"} value={selected} onChange={e=>on(e.target.value)}>
  {(invoice||s.hasDraft)&&<option value="draft">작성 중인 견적</option>}
  {!invoice&&(value==="quote"||s.estimateDirty||!current)&&<option value="quote">{working}</option>}
  {invoice&&s.invoice.slots.length>0&&<option value="invoice">첨부한 견적서 · {s.invoice.slots.length}개 품목</option>}
  {invoice?s.estimates.length>0&&<optgroup label="저장한 견적">{s.estimates.map(x=>
   <option key={x.id} value={x.id}>{x.id===s.estimateId?working:x.name}</option>)}</optgroup>:<EstimateOptions s={s}/>}
  {custom.some(p=>available(p.values))&&<optgroup label="사양 비교">{custom.filter(p=>available(p.values)).map(p=>
   <option value={p.id} key={p.id}>{p.title}</option>)}</optgroup>}
  {pc&&<option value="pc">현재 PC{Object.keys(u.lab.values).length?"":" · 사양 미입력"}</option>}
  {saved.length>0&&<optgroup label="저장한 구성">{saved.map(x=><option key={x.id} value={x.id}>{x.name}</option>)}</optgroup>}
  {missing&&<option value={selected}>{working} · 편집본</option>}
 </select>
}
export function TopActions({u,page}:Props&{page:number}){
 const {cfg,lab}=u
 if(page===2)return <button className="bare mode" onClick={()=>{u.configPage(0);u.go(4)}}>
  <i className={u.s.hasKey?"on":""}/>{u.s.hasKey?"AI 설정":"API 키 등록"}<Settings2/>
 </button>
 return <div className="row pc-actions">
  {lab.scan.at&&<small className="last">{time(lab.scan.at).slice(11)} 스캔</small>}
  {u.s.web.localHardware&&!(page===6&&u.tab===3)&&<button className="bare" data-pc="scan" onClick={()=>u.pc(3)}>스캔 결과</button>}
  {!(page===6&&u.tab===4)&&<button className="bare" onClick={()=>u.pc(4)}><FolderOpen/>저장한 구성</button>}
  {!u.s.web.localHardware?<button onClick={()=>u.pc(2,"cpu")}>사양 입력</button>:cfg.permission?<button onClick={u.scan}><RefreshCw/>다시 스캔</button>:cfg.permission===false&&page===5&&<button onClick={u.scan}><RefreshCw/>허용하고 스캔</button>}
 </div>
}

// The list and diagram open the same hardware section for each number.
const components=[
 {kind:"cpu",x:43,y:57,path:"M56 57h30l50 44h36",tip:[172,101]},
 {kind:"gpu",x:43,y:98,path:"M30 98H13v55l37 28",tip:[50,181]},
 {kind:"ssd",x:43,y:139,path:"M56 139h90",tip:[146,139]},
 {kind:"ram",x:293,y:21,path:"M280 21h-24l-50 54v35",tip:[206,110]},
 {kind:"board",x:385,y:121,path:"M372 121h-30l-52 33h-70",tip:[220,154]},
 {kind:"psu",x:376,y:230,path:"M363 230h-31l-50-16h-52",tip:[230,214]},
] as const
const val=(x:string,unit:string)=>!x?"":x.match(/[^\d.,]/)?x:x+unit
const vram=(raw:string)=>Number(raw)>0&&Number(raw)<1?Math.round(Number(raw)*1024)+"MB":val(raw,"GB")
function graphicsHeading(d:Record<string,string>){
 const model=d.label||""
 const size=vram(d.vram_gb)
 if(!size)return model
 const compact=(s:string)=>s.replace(/\s/g,"").toUpperCase()
 const sizes=model.match(/\d+(?:\.\d+)?\s*(?:GB|MB)/gi)||[]
 if(sizes.some(s=>compact(s)===compact(size)))return model
 return [model,"VRAM "+size].filter(Boolean).join(" · ")
}
function GraphicsTable({rows,selected}:{rows:Dict[],selected:Dict}){
 const active=rows.findIndex(x=>x.label===selected.label&&x.vram_gb===selected.vram_gb)
 return <table className="memory-modules gpu-adapters" aria-label="감지한 그래픽카드">
  <thead><tr><th>그래픽카드</th><th>구분</th><th>전용 VRAM</th><th>수집 경로</th></tr></thead>
  <tbody>{rows.map((gpu,i)=><tr key={i}>
   <td>{gpu.label}{i===active&&<small className="positive">분석 기준</small>}</td><td>{gpu.type||"—"}</td>
   <td><b>{vram(gpu.vram_gb)||"미확인"}</b></td><td>{gpu.source||"—"}</td>
  </tr>)}</tbody>
 </table>
}
export function summary(k:string,d:Record<string,string>={}){
 const brief:Record<string,string[]>={
  cpu:[val(d.cores,"코어"),val(d.threads,"스레드")],gpu:[d.vram_gb?"VRAM "+vram(d.vram_gb):d.type],
  ram:[d.manufacturer,d.type,val(d.total_gb,"GB"),val(d.modules,"개")],psu:[val(d.wattage_w,"W"),d.power_pin],
  board:[d.chipset,d.form_factor,d.bios?"BIOS "+d.bios:""],ssd:[d.type,space(d.capacity_gb),d.second,space(d.second_gb)],
  display:[d.count?"모니터 "+val(d.count,"대"):"",Number(d.count)>1&&d.resolution?"주 화면 "+d.resolution:d.resolution,val(d.hz,"Hz")],system:[d.os,d.arch],cooler:[d.type,val(d.height_mm,"mm")],
  case:[d.type,d.max_gpu_length_mm?"GPU "+val(d.max_gpu_length_mm,"mm"):""]
 }
 return (brief[k]||[]).filter(Boolean).join(" · ")||Object.entries(d).filter(([key])=>key!=="label"&&!key.startsWith("_")&&key!=="source").slice(0,2).map(x=>x[1]).join(" · ")
}
type MemoryModule={slot:string,manufacturer:string,source:string,label:string,type:string,gb:string,speed:string}
function MemoryTable({rows}:{rows:MemoryModule[]}){
 if(!rows?.length)return null
 return <table className="memory-modules" aria-label="슬롯별 메모리">
  <thead><tr><th>슬롯</th><th>제조사</th><th>품번</th><th>규격</th><th>용량</th><th>설정 속도</th></tr></thead>
  <tbody>{rows.map((m,i)=><tr key={i}>
   <td>{m.slot||"모듈 "+(i+1)}</td>
   <td><b>{m.manufacturer||"미확인"}</b>{m.source&&<small>{m.source==="SMBIOS"?"펌웨어 코드":"Windows"}</small>}</td>
   <td>{m.label||"미확인"}</td><td>{m.type||"—"}</td>
   <td>{val(m.gb,"GB")||"—"}</td><td>{val(m.speed," MT/s")||"—"}</td>
  </tr>)}</tbody>
 </table>
}

function memoryHeading(d:Record<string,string>,rows:MemoryModule[]=[]){
 const missing=rows.filter(m=>!m.manufacturer).length
 const manufacturer=d.manufacturer||(missing?"제조사 미확인":"")
 const type=d.type?.trim()||""
 const speed=d.memory_speed?.trim().replace(/\s*MT\/s$/i,"").replace(/,/g,"")||""
 const rate=/^[1-9]\d*$/.test(speed)?speed:""
 const spec=rate&&type&&!/-\s*\d+$/.test(type)?type+"-"+rate:type||val(rate," MT/s")
 return [manufacturer,spec,val(d.total_gb,"GB")].filter(Boolean).join(" ")||d.label
}

type MonitorInfo={name:string,primary:boolean,active:boolean,clone:boolean,resolution:string,hz:string,port:string}
function MonitorTable({rows}:{rows:MonitorInfo[]}){
 return <table className="monitors" aria-label="Windows에서 감지한 모니터">
  <thead><tr><th>구분</th><th>모델명</th><th>해상도</th><th>주사율</th><th>연결 단자</th></tr></thead>
  <tbody>{rows.map((m,i)=><tr key={i} className="monitor-row">
   <td><span className="monitor-number">{i+1}</span>
    <span className={m.primary?"monitor-main":""}>{!m.active?"비활성":m.primary?"주 모니터":m.clone?"복제":"보조"}</span>
    {m.primary&&m.clone&&<small> · 복제</small>}</td>
   <td><b>{m.name}</b></td><td>{m.resolution||(m.active?"미확인":"—")}</td>
   <td>{val(m.hz,"Hz")||(m.active?"미확인":"—")}</td><td>{m.port||"미확인"}</td>
  </tr>)}</tbody>
 </table>
}

export function Consent({u}:Props){
 const cfg=u.cfg
 if(cfg.permission||!u.s.web.localHardware)return null
 return <div className="consent"><Monitor/><div className="grow"><b>내 PC 사양을 자동으로 불러올까요?</b><p>이 PC에서 부품 사양과 사용량을 확인합니다.</p></div>
  {cfg.permission===null&&<button className="bare" onClick={()=>u.configure({permission:false})}>나중에</button>}
  <button className="solid" onClick={u.scan}>허용하고 스캔</button></div>
}
function Wave({data,color}:{data:(number|null)[],color:string}){
 const chunks:string[][]=[]
 let line:string[]=[]
 data.forEach((d,i)=>{if(d==null){line=[];return}
  if(!line.length)chunks.push(line)
  line.push(`${(60-data.length+i)*5},${100-d}`)})
 return <svg viewBox="0 0 295 100" preserveAspectRatio="none" className="wave" style={{color}}>
  <path d="M0 1h295 M0 50h295 M0 99h295" stroke="var(--line)" vectorEffect="non-scaling-stroke" strokeDasharray="3 3"/>
  {chunks.map((a,j)=><polyline key={j} points={a.join(" ")} fill="none" strokeWidth="1.65" stroke="currentColor" vectorEffect="non-scaling-stroke"/>)}
 {data.length>0&&data.at(-1)!=null&&<circle cx="292" cy={100-data.at(-1)!} r="3.5" fill="var(--hot)"/>}
 </svg>
}
export function Meters({u,full=false}:Props&{full?:boolean}){
 const data:Dict[]=u.live.window
 const current=data.at(-1)
 const recording=!!u.live.limit
 const [mins,setMins]=useState(10)
 const [title,setTitle]=useState("")
 const recorded=()=>u.task("기록을 갱신하고 있습니다",async()=>{
  await u.refresh(recording?"stop":"start",{minutes:mins,label:title});u.note(recording?"기록을 저장했습니다.":"사용량 기록을 시작했습니다.")
 })
 return <>
 <section className="pulse">
 <div className="between"><div className="row"><h2>실시간 사용량</h2><small>{u.cfg.live?"최근 60초":"측정 꺼짐"}</small></div>
  {recording?<button className="bare" onClick={recorded}><Square/>{u.live.elapsed} / {u.live.limit}초　기록 중지</button>:!full&&<button className="bare" onClick={()=>u.pc(1)}><i className="rec-dot"/>사용량 기록</button>}</div>
 <div className="gauges">
  {["cpu","gpu","ram"].map((x,i)=><button key={x} className="gauge" onClick={()=>u.pc(1)}><div className="between"><span>{metrics[x]}</span><strong>{current?.[x]!=null?Math.round(current[x])+"%":"—"}</strong></div>
    <Wave data={data.map(r=>r[x])} color={["var(--blue)","var(--hot)","var(--teal)"][i]}/>
    {current?.[x]==null&&<small>{u.cfg.live?current?"측정 불가":"수집 중":"측정 대기"}</small>}</button>)}
  <button className="gauge disks" onClick={()=>u.pc(0,"ssd")}><div className="between">저장공간<small>사용률</small></div>
   {u.lab.scan.drives?.length?u.lab.scan.drives.slice(0,3).map((d:Dict)=><div className="drive" key={d.letter} title={"전체 "+space(d.gb)+" · 여유 "+space(d.free)}>{d.letter}<div className="bar"><i style={{width:d.used+"%"}}/></div><span>{d.used}%</span></div>):<p className="hint">스캔 전</p>}</button>
 </div>
 </section>
 {full&&<>
 {!u.cfg.permission?<Consent u={u}/>:!u.cfg.live&&<button onClick={()=>u.configure({live:true})}>실시간 측정 켜기</button>}
 <section className="sheet">
  <h2>사용량 기록</h2>
  <div className="row wrap"><input disabled={recording} className="grow" placeholder="기록 이름 또는 작업 내용" maxLength={80} value={recording?u.live.label:title} onChange={e=>setTitle(e.target.value)}/>
   <select aria-label="기록 시간" disabled={recording} value={mins} onChange={e=>setMins(+e.target.value)}>{Array.from({length:30},(_,j)=><option key={j} value={j+1}>{j+1}분</option>)}</select>
   <button className="solid" disabled={!u.cfg.live} onClick={recorded}>{recording?"기록 중지":"기록 시작"}</button>
  </div>
  <div className="between"><b>코어별 사용률</b><span>디스크 활성도　{current?.disk!=null?current.disk+"%":"측정 불가"}</span></div>
  <div className="cores">{current?.cores?.map((x:number,i:number)=><div key={i} className="drive"><small>{i+1}</small><div className="bar"><i style={{width:x+"%"}}/></div><b>{Math.round(x)}%</b></div>)}</div>
  {u.live.problem&&<small>{u.live.problem}</small>}
 </section>
 {u.lab.sessions.length>0&&<h2>지난 기록</h2>}
 {u.lab.sessions.map(x=><details key={x.id} className="fold"><summary>{x.label}　<small>{time(x.at)} · {x.seconds}초 · {x.count}개 표본 {x.partial?"· 중간 저장":""}</small></summary>
  <table><thead><tr><th>항목</th><th>평균</th><th>p95</th><th>최대</th><th>90% 이상 비율</th></tr></thead><tbody>{Object.keys(x.stats).map(k=><tr key={k}><td>{metrics[k]||k}</td><td>{x.stats[k].mean}%</td><td>{x.stats[k].p95}%</td><td>{x.stats[k].max}%</td><td>{Math.round(x.stats[k].above90*100)}%</td></tr>)}</tbody></table>
  <div className="row"><button onClick={()=>u.go(7)}>업그레이드 분석</button><button className="bare" onClick={()=>u.del("session",x.id,"이 사용량 기록을 삭제할까요?")}><Trash2/>기록 삭제</button></div>
 </details>)}
 </>}
 </>
}
function storageHeading(d:Record<string,string>,letter:string){
 const model=d.label||d.type||""
 const capacity=space(d.capacity_gb)
 const hasSize=capacity&&model.toUpperCase().replace(/\s/g,"").includes(capacity.replace(/\s/g,""))
 const main=[letter,model,!hasSize&&capacity].filter(Boolean).join(" ")
 const other=[d.second,space(d.second_gb)].filter(Boolean).join(" ")
 return [main,other&&"추가 "+other].filter(Boolean).join("　·　")||summary("ssd",d)
}

function mainStorage(lab:Studio["lab"]){
 // Older snapshots had no link between physical disks and C:.
 const c=lab.scan.drives?.find((v:Dict)=>v.letter.toUpperCase()==="C:")
 const disk=lab.scan.mainDrive==="C:"?lab.scan.values.ssd:undefined
 const hasDrive=!!(disk||c)
 const d=disk||(!hasDrive&&lab.manual.ssd)||{}
 const model=d.label||d.type||d.interface||""
 const capacity=space(d.capacity_gb??c?.gb)
 const free=space(c?.free??d.free)
 const label=hasDrive?["C:",model].filter(Boolean).join("  "):model||capacity
 const detail=hasDrive?[capacity,free&&free+" 여유"].filter(Boolean).join(" · "):model&&capacity?capacity:""
 const title=[label,d.type&&!model.toUpperCase().includes(d.type.toUpperCase())&&d.type,capacity,
   c?.gb!=null&&"C: 전체 "+space(c.gb,4),free&&free+" 여유"].filter(Boolean).join(" · ")
 return {label,detail,title,hasDrive}
}

export function Dashboard({u,send}:Props&{send:(t:string)=>void}){
 const [hot,hover]=useState("ssd")
 const [q,setQ]=useState("")
 const lab=u.lab
 const name=(k:string)=>k==="ssd"?"메인 저장장치":u.s.kinds[k]
 const choose=(k:string)=>u.pc(0,k)
 const n=(i:number)=>("0"+(i+1)).slice(-2)
 const ask=()=>{if(q.trim())send(q);else u.go(2)}
 return <div className="home">
 {lab.config.permission===null&&<Consent u={u}/>}
 <section className="device">
  <div className="device-info">
   <div className="between"><h1>{lab.values.system?.device==="노트북"?"내 노트북":"내 데스크톱"}</h1><button className="bare muted" data-pc="hardware" onClick={()=>u.pc(0)}>전체 사양<ChevronRight/></button></div>
   <div className="machine-meta">
    {lab.values.system?.os&&<span>{lab.values.system.os}</span>}
    {lab.scan.monitors?.length>0?<button className="bare" onClick={()=>u.pc(0,"display")}>{summary("display",lab.scan.values.display)}<ChevronRight/></button>
      :lab.values.display&&<span>{summary("display",lab.values.display)}</span>}
    <button className="bare" onClick={()=>u.pc(2)}>사양 직접 입력<ChevronRight/></button>
   </div>
   {components.map(({kind:k},i)=>{
    const disk=k==="ssd"?mainStorage(lab):undefined
    const d=lab.values[k]||{}
    const label=disk?disk.label:k==="ram"?memoryHeading(d,lab.scan.memoryModules):k==="gpu"?graphicsHeading(d):d.label
    const brief=disk?"":k==="gpu"&&d.vram_gb?d.type:summary(k,d)
    const info=disk?disk.detail:k==="ram"?(d.per_module&&d.modules?val(d.per_module,"GB")+" × "+d.modules:val(d.modules,"개")):label&&brief
    const hint=disk?.title||(k==="gpu"?[label,info].filter(Boolean).join(" · "):k==="ram"?[label,info,d.label!==label&&d.label].filter(Boolean).join(" · "):label)
    const source=disk?.hasDrive?"자동 수집":lab.manual[k]?"직접 입력":!disk&&d.label?"자동 수집":k==="psu"?"직접 확인":"미확인"
    return <button className={"device-row "+(hot===k?"lit":"")} data-kind={k} key={k} title={hint||undefined}
     onMouseEnter={()=>hover(k)} onMouseLeave={()=>hover("")} onFocus={()=>hover(k)} onBlur={()=>hover("")} onClick={()=>choose(k)}>
     <span>{n(i)}</span><b>{name(k)}</b><strong className="ellipsis" title={hint||undefined}>{label||brief||<span className="muted">미입력</span>}</strong>
     <small className="ellipsis">{info||source}</small><ChevronRight/></button>})}
  </div>
  <div className={"assembly focus-"+hot}>
   <div dangerouslySetInnerHTML={{__html:tower}}/>
   <svg viewBox="0 0 412 274" aria-hidden="true">{components.map(({kind,path,tip})=><g key={kind} stroke={hot===kind?"var(--hot)":"var(--dim)"} fill="none">
    <path d={path} stroke="var(--paper)" strokeWidth="3.5"/><path d={path} strokeWidth="1.1"/>
    <circle cx={tip[0]} cy={tip[1]} r="3.4" fill={hot===kind?"var(--hot)":"var(--dim)"} stroke="var(--paper)" strokeWidth="1.2"/></g>)}</svg>
   {components.map(({kind,x,y},i)=><button key={kind} data-kind={kind} className={hot===kind?"active":""} style={{left:x/412*100+"%",top:y/274*100+"%"}}
    aria-label={name(kind)+" 상세"} title={n(i)+" "+name(kind)} onMouseEnter={()=>hover(kind)} onMouseLeave={()=>hover("")}
    onFocus={()=>hover(kind)} onBlur={()=>hover("")} onClick={()=>choose(kind)}>{n(i)}</button>)}
  </div>
 </section>
 {!u.s.web.localHardware?<hr className="web-rule"/>:u.cfg.live||u.lab.scan.drives?.length?<Meters u={u}/>:<button className="idle-monitor" onClick={()=>u.pc(1)}>
  <Activity/>실시간 사용량<span className="muted">측정 꺼짐</span><span className="grow"/><span>사용량 확인</span><ChevronRight/>
 </button>}
 <div className="home-bottom">
  <section><div className="between"><h2>최근 분석</h2><button className="bare muted" onClick={()=>u.go(11)}>전체 기록<ChevronRight/></button></div>
   {lab.history.length?lab.history.slice(0,3).map(x=><button className="entry" key={x.id} onClick={()=>u.open(x.id)}><b className="grow ellipsis">{x.title}</b><small>{x.at.slice(5,10)}</small><ArrowUpRight/></button>):<div className="history-empty"><ClipboardList/><p>아직 분석 기록이 없습니다.</p></div>}
  </section>
  <section><div className="between"><h2>AI 상담</h2><button className="bare muted" onClick={()=>u.go(2)}>대화 열기<ChevronRight/></button></div>
   <div role="status" className="chat-quota">{u.quotaText}</div>
   <div className="question">
   <input aria-label="대시보드 상담 입력" value={q} maxLength={2500} onChange={e=>setQ(e.target.value)} placeholder="PC에 대해 물어보세요" onKeyDown={e=>{if(e.key==="Enter"&&!e.nativeEvent.isComposing)ask()}}/>
   <button className="solid" aria-label="상담 보내기" onClick={ask}><ArrowUp/></button></div>
   <div className="shortcuts">{[[7,"업그레이드"],[9,"게임 성능"],[10,"호환성"]].map(([id,t])=><button key={id} className="bare" onClick={()=>u.go(Number(id))}>{t}<ArrowUpRight/></button>)}</div>
  </section>
 </div></div>
}

function ScanResults({u,edit}:Props&{edit:(kind:string)=>void}){
 const {scan,manual}=u.lab
 const values:Values=scan.values||{}
 const scanned=!!(scan.at||scan.values)
 const basics=[
  ["CPU",values.cpu?.label],["메인보드",values.board?.label],["그래픽카드",values.gpu?.label],
  ["메모리",values.ram?.total_gb||values.ram?.type],["운영체제",values.system?.os]
 ]
 const detected=basics.filter(([,value])=>value).map(([label])=>label)
 // Only the volume describes the space available on C:, even when the disk is larger.
 const drive=scan.drives?.find((row:Dict)=>row.letter.toUpperCase()==="C:")
 const total=space(drive?.gb)
 const free=space(drive?.free??values.ssd?.free)
 const storage=free?(total?total+" 중 ":"")+free+" 남음":total?"전체 "+total:"남은 공간을 확인하지 못했어요"
 const monitors:MonitorInfo[]=scan.monitors||[]
 const used=monitors.filter(m=>m.active!==false).length
 const displays=monitors.length?monitors.length+"대 연결"+(used<monitors.length?" · "+used+"대 사용 중":""):"연결된 모니터 수를 확인하지 못했어요"
 const live=!u.cfg.live?"측정 꺼짐":u.live.limit?"기록 중":u.live.window.length?"측정 중":"측정 준비 중"
 const missing=basics.filter(([,value])=>!value).map(([label])=>label)
 if(values.ram?.total_gb&&!values.ram.type)missing.push("메모리 종류")
 if(scan.memoryModules?.some((m:MemoryModule)=>!m.manufacturer))missing.push("일부 메모리의 제조사")
 if(drive&&!values.ssd?.label&&!values.ssd?.type)missing.push("저장장치 모델명")
 else if(values.ssd?.label&&!values.ssd.type)missing.push("저장장치 종류")
 if(monitors.length&&!values.display?.resolution)missing.push("화면 해상도")
 return <>
  <Consent u={u}/>
  <section className="sheet scan-results">
   <div className="between wrap"><h2>내 PC 상태</h2>{scan.at&&<small>마지막 스캔　{time(scan.at)}</small>}</div>
   <div>
    {scanned?<>
     <button className="scan-row" onClick={()=>u.pc(0)}><Cpu/><b>확인한 사양</b><span>{detected.join(" · ")||"사양을 확인하지 못했어요"}</span><ChevronRight/></button>
     <button className="scan-row" onClick={()=>u.pc(0,"ssd")}><HardDrive/><b>C 드라이브</b><span>{storage}</span><ChevronRight/></button>
     <button className="scan-row" onClick={()=>u.pc(0,"display")}><Monitor/><b>모니터</b><span>{displays}</span><ChevronRight/></button>
    </>:<p>아직 스캔한 기록이 없습니다.</p>}
    <button className="scan-row" onClick={()=>u.pc(1)}><Activity/><b>실시간 사용량</b><span>{live}</span><ChevronRight/></button>
   </div>
   {scanned&&missing.length>0&&<p className="scan-missing"><b>확인하지 못한 정보</b>　{missing.join(" · ")}</p>}
   <div className="scan-manual">
    <h3>필요한 부품만 직접 입력하세요</h3>
    <div>{[["psu","파워","용량 입력"],["case","케이스","크기 입력"],["cooler","CPU 쿨러","종류 입력"]].map(([key,label,action])=>
     <button key={key} onClick={()=>edit(key)}><Kind kind={key}/><b>{label}</b><span>{manual[key]?"입력값 수정":action}</span><ChevronRight/></button>
    )}</div>
   </div>
  </section>
 </>
}

function ManualEntry({u,draft,update,save,cancel}:Props&{
 draft:Values,update:(kind:string,values:Values[string])=>void,save:()=>void,cancel:()=>void
}){
 const {lab,s}=u
 const panel=useRef<HTMLElement>(null)
 const [blocked,setBlocked]=useState<Record<string,boolean>>({})
 const pending=s.schema.find(g=>blocked[g.kind])
 const storage=mainStorage(lab)
 const focusPart=(kind:string)=>{
  const input=panel.current?.querySelector<HTMLInputElement>(`[data-kind="${kind}"] input[role=combobox]`)
  input?.focus({preventScroll:true})
  input?.scrollIntoView({block:"center"})
 }
 useLayoutEffect(()=>{if(u.edit)focusPart(u.edit)},[u.edit])
 return <section className="pc-inputs spec-editor" ref={panel} aria-label="내 PC 부품명 입력">
  {s.schema.map(g=>{
   const k=g.kind
   const scan=lab.scan.values?.[k]
   const detected=k==="ssd"?(storage.hasDrive?storage.title:""):
    scan?[scan.label,summary(k,scan)].filter(Boolean).join(" · "):""
   const auto=detected?"자동 수집 · "+detected:""
   return <div className="manual-part" data-kind={k} key={k}>
    <SpecInputs group={g} manual columns={[{
     title:<><Kind kind={k}/>{g.name}</>,values:draft[k]||{},set:v=>update(k,v),
     placeholder:auto||(s.kinds[k]?"부품명 입력":k==="display"?"모니터 이름 입력":"운영체제 이름 입력")
    }]} blocked={[!!blocked[k]]} block={(_,value)=>setBlocked(old=>({...old,[k]:value}))}
    notice={k==="psu"&&<PowerLabel u={u} apply={values=>update(k,{...draft[k],...values})}/>}
    extra={<>
     {auto&&<small className="manual-scan">{auto}</small>}
     {k==="ram"&&lab.scan.memoryModules?.length>0&&<div className="manual-scan"><MemoryTable rows={lab.scan.memoryModules}/></div>}
    </>}/>
   </div>
  })}
  <footer>
   <small>{s.hasKey?"새 모델의 사양 검색에 API 요금이 발생할 수 있습니다.":"API 키를 등록하면 누락된 사양을 검색합니다."}</small>
   {pending&&<button className="bare link" onClick={()=>focusPart(pending.kind)}>{pending.name} 확인<ArrowUp/></button>}
   <button onClick={cancel}>취소</button>
   <button className="solid" disabled={!!pending||!!u.running} onClick={save}><Check/>입력값 저장</button>
  </footer>
 </section>
}

export function MyPC({u,pick,detect}:Props&{pick:(k:string)=>void,detect:()=>void}){
 const {lab,s}=u
 const [name,setName]=useState("")
 const [save,setSave]=useState(false)
 const [target,setTarget]=useState("pc")
 const [draft,setDraft]=useState<Values>(lab.manual)
 const storage=mainStorage(lab)
 const lastEdited=useRef("")
 const hardwareSection=useRef<HTMLDetailsElement>(null)
 useLayoutEffect(()=>{
  const section=hardwareSection.current
  if(u.tab!==0||!section)return
  section.open=true
  section.querySelector("summary")?.focus({preventScroll:true})
  section.scrollIntoView({block:"nearest"})
  u.setEdit("")
 },[u.edit,u.tab])
 const edit=(k:string)=>u.pc(2,k)
 const update=(kind:string,values:Values[string])=>{
  lastEdited.current=kind
  setDraft(old=>({...old,[kind]:values}))
 }
 const commit=()=>u.task("부품 사양 확인 중",async()=>{
  const values=await u.enrich(draft,u.lab.manual)
  const next=await u.refresh("manual",{values})
  setDraft(next.manual)
  u.note("직접 입력한 사양을 저장했습니다.")
  u.pc(0,lastEdited.current||u.edit)
  lastEdited.current=""
 })
 return <>
 <div className="between wrap page-title">
  <h1>{["전체 사양","사용량 확인","사양 직접 입력","스캔 결과","저장한 구성"][u.tab]}</h1>
  <div className="row wrap">
   {u.tab!==0&&u.tab!==2&&<button className="bare" onClick={()=>u.pc(0)}>전체 사양<ChevronRight/></button>}
   {u.tab===0&&<button onClick={()=>u.go(0)}>사양 비교</button>}
   {u.tab===0&&u.cfg.permission&&<button onClick={detect}>내 부품 견적에 담기</button>}
   {(u.tab===0||u.tab===4)&&<button onClick={()=>setSave(true)}><Save/>구성 저장</button>}
  </div>
 </div>
 {u.tab===0&&<>
  {!u.cfg.permission&&<Consent u={u}/>}
  {s.schema.map(g=>{
   const d=lab.values[g.kind]||{}
   const monitors:MonitorInfo[]=g.kind==="display"?lab.scan.monitors||[]:[]
   const modules:MemoryModule[]=g.kind==="ram"?lab.scan.memoryModules||[]:[]
   const manual=lab.manual[g.kind]
   const adapters:Dict[]=g.kind==="gpu"?lab.scan.gpuAdapters||[]:[]
   const facts=monitors.length?manual:d
   const heading=monitors.length?summary("display",lab.scan.values.display):
    g.kind==="ssd"?storageHeading(d,manual?"":lab.scan.mainDrive):
    g.kind==="ram"?memoryHeading(d,modules)||summary("ram",d):
    g.kind==="gpu"&&d.vram_gb?graphicsHeading(d):
    d.label||summary(g.kind,d)
   return <details className="hardware fold" data-kind={g.kind} key={g.kind} ref={g.kind===u.edit?hardwareSection:undefined} open={monitors.length>1?true:undefined}>
    <summary><Kind kind={g.kind}/><b>{g.name}</b><span className="ellipsis">{heading||"미입력"}</span>
     <small>{manual?monitors.length||modules.length?"자동 + 직접 입력":"직접 입력":heading?"자동 수집":"확인 필요"}</small><ChevronRight/></summary>
    {monitors.length>0&&<MonitorTable rows={monitors}/>}
    {modules.length>0&&<MemoryTable rows={modules}/>}
    {adapters.length>0&&<GraphicsTable rows={adapters} selected={d}/>}
    {(modules.length>0||monitors.length>0)&&manual&&<small>직접 입력값 우선</small>}
    {facts&&<div className="facts">{g.fields.filter(f=>facts[f.key]&&(!adapters.length||manual||d._vram_catalog||!["label","type","vram_gb"].includes(f.key))&&(!modules.length||manual||!["label","manufacturer","slots","memory_speed","per_module","type"].includes(f.key))).map(f=><div key={f.key}><small>{f.key==="vram_gb"&&d._vram_catalog?"VRAM · 부품 자료":f.label}</small><b>{f.key==="vram_gb"?vram(facts[f.key]):g.kind==="ssd"&&f.unit==="GB"?space(facts[f.key]):val(facts[f.key],f.unit)}</b></div>)}</div>}
    {g.kind==="gpu"&&!adapters.length&&lab.scan.graphics?.length>1&&<p>다른 그래픽 장치　{lab.scan.graphics.slice(1).join(" · ")}</p>}
    {g.kind==="ssd"&&lab.scan.drives?.map((x:Dict)=><p key={x.letter} className="volume-info" title={"전체 "+space(x.gb,4)+" · 여유 "+space(x.free,4)}><b>{x.letter}</b>　전체 {space(x.gb)} · 여유 {space(x.free)}</p>)}
    <div className="row"><button onClick={()=>edit(g.kind)}>사양 직접 입력</button>{s.kinds[g.kind]&&<button onClick={()=>pick(g.kind)}>견적 부품 찾기</button>}</div>
   </details>
  })}
 </>}
 {u.tab===1&&(s.web.localHardware?<Meters u={u} full/>:<p>실시간 사용량은 웹 서버를 실행한 Windows PC에서 확인할 수 있습니다.</p>)}
 {u.tab===2&&<ManualEntry u={u} draft={draft} update={update} save={commit}
  cancel={()=>{lastEdited.current="";setDraft(lab.manual);u.pc(0,u.edit)}}/>}
 {u.tab===3&&<ScanResults u={u} edit={edit}/>}
 {u.tab===4&&<>
 {!lab.saved.length&&<p>저장한 구성이 없습니다.</p>}
 {lab.saved.map(x=><div className="saved" key={x.id}><div className="grow"><b>{x.name}</b><div className="hint">{time(x.at)} · {Object.keys(x.values).length}개 항목</div></div>
  {!s.web.localHardware&&<button onClick={()=>u.ask({text:"직접 입력한 내 PC 사양을 ‘"+x.name+"’ 구성으로 교체할까요?",run:()=>u.task("구성을 적용하고 있습니다",async()=>{
   const info=await u.refresh("manual",{values:x.values})
   setDraft(info.manual);u.go(5)
  })})}>내 PC에 적용</button>}
  {u.s.profiles.map((p,i)=><button key={i} onClick={()=>{
   const run=()=>u.task("불러오는 중",async()=>{await u.change("compareSource",{index:i,target:x.id});u.go(0)})
   if(Object.keys(p.values).length)u.ask({text:"‘"+p.title+"’ 대신 ‘"+x.name+"’ 구성을 비교할까요?",run})
   else run()
  }}>{Object.keys(p.values).length?p.title+" 교체":"구성 "+(i+1)+"에 불러오기"}</button>)}
  <button onClick={()=>u.run({...u.defaults("compat"),target:x.id})}>호환성 검사</button>
  <button className="icon-btn" aria-label="저장 구성 삭제" onClick={()=>u.del("saved",x.id,x.name+" 구성을 삭제할까요?")}><Trash2/></button>
 </div>)}</>}
 {save&&<Overlay title="구성 저장" close={()=>setSave(false)}><div className="row inputs"><SelectTarget u={u} value={target} on={setTarget}/><input autoFocus placeholder="구성 이름" value={name} maxLength={45} onChange={e=>setName(e.target.value)}/></div>
  <footer><button className="solid" disabled={!name.trim()} onClick={()=>u.task("구성 저장 중",async()=>{await u.refresh("save",{name,target});setSave(false);setName("");u.pc(4)})}>저장</button></footer></Overlay>}
 </>
}
