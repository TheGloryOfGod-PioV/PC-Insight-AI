import {ReactNode,useMemo,useState} from "react"
import {Database,ShieldCheck,Sun,Plug,RefreshCw,Trash2} from "lucide-react"
import {Props,call} from "./useStudio"
import {Backup} from "./ChatHistory"
import {Tabs,Overlay} from "./dashboard"
import {rpc,num} from "./types"
import {Rate} from "./prices"
type ReferenceRow={name:string,details:[string,string][]}

const pageSize=50
const searchKey=(value:string)=>value.normalize("NFKC").toLowerCase().replace(/[\s-]+/g,"")

function ReferenceSheet({title,rows,close}:{title:string,rows:ReferenceRow[],close:()=>void}){
 const [search,setSearch]=useState("")
 const [shown,setShown]=useState(pageSize)
 const q=searchKey(search)
 const matches=useMemo(()=>q?rows.filter(r=>searchKey(r.name).includes(q)||
  r.details.some(([,value])=>searchKey(value).includes(q))):rows,[q,rows])
 return <Overlay title={title} close={close} wide>
  <div className="row"><input type="search" autoFocus aria-label="참조표 검색" placeholder="이름이나 사양으로 검색" value={search} onChange={e=>{setSearch(e.target.value);setShown(pageSize)}}/><small>{q?num(matches.length)+" / ":"전체 "}{num(rows.length)}건</small></div>
  {matches.length===0&&<p>일치하는 사양이 없습니다.</p>}
  {matches.slice(0,shown).map(r=><details className="fold" key={r.name}><summary>{r.name}</summary>
   <dl>{r.details.map(([k,v])=><div key={k}><dt>{k}</dt><dd style={{overflowWrap:"anywhere"}}>{v}</dd></div>)}</dl>
  </details>)}
  {matches.length>shown&&<button className="full" onClick={()=>setShown(n=>n+pageSize)}>더 보기　{num(shown)} / {num(matches.length)}</button>}
 </Overlay>
}

function TokenSetting({u}:Props){
 const [warning,setWarning]=useState(false)
 const close=()=>setWarning(false)
 const change=(enabled:boolean)=>u.task("사용량 설정 저장 중",async()=>{
  await u.refresh("configure",{unlimitedTokens:enabled,confirmUnlimited:enabled})
  close()
  if(enabled)u.closeQuotaNotice()
  u.note(enabled?"일일 토큰 제한을 해제했습니다.":"오늘 사용량을 기준으로 일일 제한을 다시 적용했습니다.")
 })
 return <>
  <label className="line-check"><input type="checkbox" checked={u.cfg.unlimitedTokens===true}
   onChange={e=>e.target.checked?setWarning(true):change(false)}/>토큰 사용량 무제한</label>
  {warning&&<Overlay title="토큰 사용량 제한을 해제할까요?" close={close}>
   <p>하루 65,000토큰 제한을 해제하면 API 토큰이 과도하게 사용되어 예상보다 많은 요금이 청구될 수 있습니다.</p>
   <p>직접 해제할 때까지 무제한 설정이 유지됩니다.</p>
   <footer><button autoFocus onClick={close}>취소</button><button className="solid" disabled={!!u.running} onClick={()=>change(true)}>무제한 사용</button></footer>
  </Overlay>}
 </>
}

export function QuotaNotice({u}:Props){
 const [settings,open]=useState(false)
 const close=u.closeQuotaNotice
 return <Overlay title={settings?"설정 · API 사용량":"오늘의 AI 토큰을 모두 사용했습니다"} close={close}>
  {settings?<><p>{u.quotaText}</p><TokenSetting u={u}/>
   <p>무제한 사용 중에도 API 요금은 발생합니다.</p>
   <footer><button onClick={close}>확인</button></footer></>:<>
   <p>하루 한도 65,000토큰은 한국 시간 자정에 초기화됩니다.</p>
   <p>설정에서 ‘토큰 사용량 무제한’을 켜면 바로 이용할 수 있습니다. 추가 요금이 발생할 수 있습니다.</p>
   <footer><button autoFocus onClick={close}>확인</button><button className="solid" onClick={()=>open(true)}>사용량 설정</button></footer>
  </>}
 </Overlay>
}

export default function Preferences({u,auth,pick,onRestore}:Props&{auth:ReactNode,pick:()=>void,onRestore:()=>Promise<void>}){
 const {s,lab,cfg,configTab:i,configure}=u
 const usage=Object.entries(cfg.usage||{}) as [string,{requests:number,tokens:number}][]
 const [sheet,setSheet]=useState<{title:string,rows:ReferenceRow[]}>()
 const openSheet=(title:string)=>u.task("참조표 읽는 중",async()=>{
  setSheet({title,rows:await rpc<ReferenceRow[]>("reference",{table:title})})
 })
 return <><div className="between page-title"><h1>설정</h1><small>PC Insight AI Web　0.2.5</small></div>
 <Tabs items={["AI 설정","일반","부품 목록"]} i={i} on={u.configPage}/>
 {i===0&&<>
  <div className="setting"><h3><ShieldCheck/>OpenAI API 키</h3><div className="key-entry"><b>{s.hasKey?"등록됨":"미등록"}</b>{auth}<small>{s.web.persistentKey?"이 브라우저 전용으로 Windows 자격 증명 관리자에 저장합니다.":"서버 메모리에만 보관합니다. 작업 공간이 종료되면 다시 입력하세요."}</small></div></div>
  <div className="setting"><h3>AI 모델</h3><div className="row"><select aria-label="모델" value={cfg.model} onChange={e=>configure({model:e.target.value})}>{lab.models.map(x=><option key={x}>{x}</option>)}</select>
   <button disabled={!s.hasKey} onClick={()=>u.task("모델 접근 권한 확인 중",async()=>{await call("aiTest",{consent:true});u.note("선택한 모델에 연결했습니다.")})}><Plug/>연결 테스트</button></div></div>
  <div className="setting"><h3>모든 AI 기능의 사용량</h3><div><TokenSetting u={u}/><div className="chat-quota">{u.quotaText}</div><b>누적 요청 {cfg.requests}회　·　{cfg.tokens.toLocaleString()}토큰</b>
   {usage.map(([kind,row])=><div className="between" key={kind}><span>{kind}</span><span>{row.requests}회　·　{row.tokens.toLocaleString()}토큰</span></div>)}
   </div></div>
 </>}
 {i===1&&<>
  {s.web.localHardware&&<div className="setting"><h3>이 PC에서 수집</h3><div><label className="line-check"><input type="checkbox" checked={!!cfg.permission} onChange={e=>e.target.checked?u.scan():configure({permission:false,live:false})}/>시작할 때 부품과 운영체제 사양 확인</label>
   <label className="line-check"><input type="checkbox" checked={cfg.live} disabled={!cfg.permission} onChange={e=>configure({live:e.target.checked})}/>실시간 사용량 측정</label></div></div>}
  <div className="setting"><h3>분석 이력 보관</h3><div><select aria-label="보관 기간" value={cfg.retention} onChange={e=>{const retention=+e.target.value;if(retention<cfg.retention)u.ask({text:"기간이 지난 분석 이력이 즉시 삭제됩니다. 변경할까요?",run:()=>configure({retention})});else configure({retention})}}>{[30,90,180,365].map(n=><option value={n} key={n}>{n}일</option>)}</select>
   </div></div>
  <Backup u={u} onRestore={onRestore}/>
  <div className="setting"><h3>브라우저 작업 공간</h3><div><small>쿠키를 지우거나 다른 브라우저를 사용하면 새 작업 공간이 열립니다. 먼저 백업을 저장하세요.</small><div className="row wrap">{s.web.localHardware&&<button disabled={!lab.scan.at} onClick={()=>u.del("scan","main","마지막 스캔을 삭제할까요? 저장한 구성과 직접 입력값은 남습니다.")}>스캔 삭제</button>}<button onClick={()=>u.go(11)}>분석 기록</button>{s.web.localHardware&&<button onClick={()=>u.pc(1)}>사용량 기록 관리</button>}</div></div></div>
 </>}
 {i===2&&<>
  <div className="between section"><h2>등록 부품　{num(Object.values(s.counts).reduce((a,b)=>a+b,0))}건</h2><button onClick={pick}>부품 찾기</button></div>
  <table><thead><tr><th>종류</th><th>전체</th><th>A · 검증</th><th>B · 출처 확인</th><th>C · 추가 확인</th></tr></thead>
  <tbody>{Object.entries(lab.inventory).map(([k,d])=><tr key={k}><td>{s.kinds[k]}</td><td>{s.counts[k]}</td><td>{d.A}</td><td>{d.B}</td><td>{d.C}</td></tr>)}</tbody></table>
  {Object.keys(s.references).length>0&&<div className="setting"><h3><Database/>사양 참조표</h3><div className="row wrap">
   {Object.keys(s.references).map(title=><button key={title} onClick={()=>openSheet(title)}>{title}</button>)}
  </div></div>}
  {sheet&&<ReferenceSheet {...sheet} close={()=>setSheet(undefined)}/>}
  <p>게임 {lab.games.length}종 · PC 사양 {Object.values(lab.gameMenu).filter(g=>g.hasPC).length}종 · 지식 문서 {lab.knowledge}개</p>
  <details className="fold"><summary>부품 자료 위치</summary><small>{s.directory}</small></details>
  {s.warnings.map((w,i)=><p key={i}>{w}</p>)}
 </>}
 {i===1&&<div className="setting"><h3><Sun/>화면 테마</h3><div className="row">{["system","light","dark"].map((theme,j)=><button className={cfg.theme===theme?"chosen":""} key={theme} onClick={()=>configure({theme})}>{["시스템 설정","라이트","다크"][j]}</button>)}</div></div>}
 {i===1&&<div className="setting"><h3>기준 환율</h3><div><Rate s={s} change={u.change} onError={u.fail}/></div></div>}
 </>
}
