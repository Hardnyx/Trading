/** Connect immutable monthly decisions to first-published closes and cash accounting.
 * The result remains a shadow research account, never a broker or skill record.
 * Since the account amendment of 24-dic-2026
 * (docs/protocolo-confirmacion-integral-v3-enmienda-cuenta.json) every origin has
 * its own account over its sessions s0..s21, beside a beta-matched SPY plus cash
 * reference; accounts of different months are never spliced together.
 */
import {readFileSync,readdirSync,existsSync} from 'node:fs';
import {resolve,join,relative,dirname} from 'node:path';
import {createHash} from 'node:crypto';
import {gunzipSync} from 'node:zlib';
import {execFileSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {replayCashAccount} from './full_engine_cash_ledger.mjs';

const ROOT=resolve(dirname(fileURLToPath(import.meta.url)),'..');
const BASE='data/confirmatory/full-engine-v2';
const HORIZON=21,TRAILING=252,MIN_ALIGNED=126;
const sha=bytes=>createHash('sha256').update(bytes).digest('hex');
const requireEvidence=(ok,why)=>{if(!ok)throw Error(why);};
const date=d=>typeof d==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(d)&&
  Number.isFinite(Date.parse(d+'T12:00:00Z'))&&
  new Date(d+'T12:00:00Z').toISOString().slice(0,10)===d;
const instant=d=>typeof d==='string'&&/(?:Z|[+-]\d\d:\d\d)$/.test(d)&&
  Number.isFinite(Date.parse(d));
const hex=s=>typeof s==='string'&&/^[a-f0-9]{64}$/.test(s);
const ny=stamp=>Object.fromEntries(new Intl.DateTimeFormat('en-US',{
  timeZone:'America/New_York',year:'numeric',month:'2-digit',day:'2-digit',
  hour:'2-digit',minute:'2-digit',hourCycle:'h23'
}).formatToParts(new Date(stamp)).map(p=>[p.type,p.value]));
function weekdayAfter(day){
  requireEvidence(date(day),'Invalid exchange session date');
  const next=new Date(day+'T12:00:00Z');
  do next.setUTCDate(next.getUTCDate()+1);
  while([0,6].includes(next.getUTCDay()));
  return next.toISOString().slice(0,10);
}
function nyOpen(day){
  let t=Date.parse(day+'T14:30:00Z');
  for(let k=0;k<3;k++){
    const p=ny(t);
    t+=((9*60+30)-(Number(p.hour)*60+Number(p.minute)))*60000;
  }
  return t;
}
function postClose(stamp,day){
  if(!instant(stamp))return false;
  const p=ny(stamp);
  return p.year+'-'+p.month+'-'+p.day===day&&Number(p.hour)>=16;
}
function publication(pub,issue,cut){
  requireEvidence(pub?.verified===true&&
    /^[a-f0-9]{40}$/.test(pub.first_commit||'')&&
    instant(pub.committed_at)&&instant(issue)&&
    Date.parse(pub.committed_at)>=Date.parse(issue)&&
    Date.parse(pub.committed_at)<nyOpen(weekdayAfter(cut)),
    'Original publication is not verified before the conservative next opening');
}
const sameJson=(a,b)=>JSON.stringify(a)===JSON.stringify(b);

/** Archive and first-publication hashes are checked before any price is used. */
export function decodeOriginalDecision({origin,firstPublication,marketBytes}){
 const cut=origin?.cut,root=origin?.evidence;
 requireEvidence(origin?.schema==='full-engine-first-capture-v2'&&
   origin.study==='full-engine-prospective-registration-v2'&&
   origin.role==='new-full-engine-only'&&date(cut)&&cut>='2026-11-09'&&
   origin.month===cut.slice(0,7)&&origin.predictive_validation==='not-established'&&
   origin.full_engine_confirmatory_eligible===false,
   'Unregistered or falsely promoted monthly decision');
 requireEvidence(postClose(origin.issued_at,cut),'Monthly decision was not issued after NY close');
 publication(firstPublication,origin.issued_at,cut);
 for(const [key,field] of [
  ['proposal_json','forecast_sha256'],['policy_json','policy_sha256'],
  ['source_hashes_json','model_sha256'],['input_manifest_json','inputs_sha256']
 ])requireEvidence(typeof origin[key]==='string'&&sha(Buffer.from(origin[key]))===root?.[field],
   'Modified original '+key);
 requireEvidence(Buffer.isBuffer(marketBytes)&&sha(marketBytes)===root?.market_sha256,
   'Original market archive does not match first-capture hash');
 const originalMarket=JSON.parse(marketBytes.toString('utf8'));
 const proposal=JSON.parse(origin.proposal_json),policy=JSON.parse(origin.policy_json);
 requireEvidence(originalMarket.price_as_of===cut&&
  originalMarket.generated_at===origin.market_collected_at&&
  postClose(originalMarket.generated_at,cut)&&
  originalMarket.assets?.some(a=>a.symbol==='SPY'&&a.price_date===cut),
  'Original market was not collected at the decision cut');
 requireEvidence(proposal.as_of===cut&&proposal.information_as_of===cut&&
  proposal.calibration_end===cut&&proposal.model_version===origin.engine_version&&
  proposal.status===origin.status&&['hold','proposed'].includes(proposal.status)&&
  Array.isArray(proposal.positions)&&proposal.trade_plan&&
  policy.settings?.asOf===cut&&policy.settings?.informationAsOf===cut&&
  policy.settings.account?.enabled===false,
  'Original proposal is not the registered reference decision');
 requireEvidence(policy.settings.mandate?.dividendPolicy==='cash'&&
  policy.settings.mandate?.cashYield===0&&
  policy.settings.mandate?.referenceCurrency==='USD'&&
  Number.isFinite(policy.settings.capital)&&policy.settings.capital>0,
  'Reference account needs noncash interest, reinvestment, FX or unknown capital');
 return {decision:{cut,issued_at:origin.issued_at,publication:firstPublication,
  forecast_sha256:root.forecast_sha256,model_status:proposal.status,
  positions:proposal.positions},
  originalMarket,execution:policy.settings.execution,
  mandate:policy.settings.mandate,capital:policy.settings.capital,
  initialAccount:proposal.current_account||null};
}

/** Eligibility is based on original market date, not the capture's label. */
export function classifyDailySnapshot(snapshot){
 const s=snapshot;
 if(s?.schema_version!==1||!date(s.price_as_of)||!date(s.requested_as_of)||
    !instant(s.collected_at))
  return {eligible:false,reason:'invalid-capture-metadata'};
 const local=ny(s.collected_at);
 const observedDay=local.year+'-'+local.month+'-'+local.day;
 if(s.requested_as_of!==observedDay)
  return {eligible:false,reason:'historical-request'};
 if(s.price_as_of!==s.requested_as_of)
  return {eligible:false,reason:'stale-market-close'};
 if(!postClose(s.collected_at,s.price_as_of))
  return {eligible:false,reason:'pre-close-or-different-session'};
 if(s.collection_mode!=='current')
  return {eligible:false,reason:'not-original-current-capture'};
 const spy=s.assets?.find(a=>a.symbol==='SPY');
 if(spy?.price_date!==s.price_as_of||spy.quote?.date!==s.price_as_of||
    !(spy.quote?.close>0))
  return {eligible:false,reason:'benchmark-original-close-missing'};
 return {eligible:true,reason:'post-close-original-candidate'};
}
export function partitionDailyArchives(rows){
 const accepted=[],excluded=[],reasons={};
 for(const row of rows){
  const result=classifyDailySnapshot(row.snapshot);
  if(result.eligible)accepted.push(row);
  else{
   excluded.push({path:row.path||null,
    price_as_of:row.snapshot?.price_as_of||null,
    requested_as_of:row.snapshot?.requested_as_of||null,
    reason:result.reason});
   reasons[result.reason]=(reasons[result.reason]||0)+1;
  }
 }
 return {accepted,excluded,reasons};
}

/** Select the earliest original publication per date; later revisions cannot replace it. */
export function selectFirstPublishedCloses(rows){
 requireEvidence(Array.isArray(rows),'Daily publication evidence is missing');
 const eligible=new Map(),revisions=[];
 for(const row of rows){
  const s=row?.snapshot;
  requireEvidence(s?.schema_version===1&&date(s.price_as_of)&&
    classifyDailySnapshot(s).eligible&&
    Buffer.isBuffer(row.bytes)&&sha(row.bytes)===row.source_sha256&&
    sameJson(JSON.parse(row.bytes.toString('utf8')),s),
    'A daily observation is not its original current-market archive');
  publication(row.publication,s.collected_at,s.price_as_of);
  const key=s.price_as_of;
  const sortKey=[row.publication.committed_at,s.collected_at,row.path||''].join('|');
  const current={...row,sortKey};
  const previous=eligible.get(key);
  if(!previous||sortKey<previous.sortKey){
   if(previous)revisions.push({date:key,path:previous.path||null});
   eligible.set(key,current);
  }else revisions.push({date:key,path:row.path||null});
 }
 return {first:eligible,revisions};
}

/** Second-source closes of an account (docs/protocolo-confirmacion-integral-v3-enmienda-cierre-cuenta.json).
 * v3_cashflow_evidence.py writes them only from month-end captures admitted at stage 1; each
 * is recomputed here from the market that capture archived: the close dated that session,
 * times the ratios of the splits listed after it and up to the New York day of collection.
 * Keyed by date|symbol. A record that does not reproduce throws a plain Error.
 */
export function verifySecondSourceCloses(root,record,cut){
 requireEvidence(record?.schema==='account-second-source-closes-v1'&&record.cut===cut&&
  Array.isArray(record.closes)&&Array.isArray(record.missing),
  'Invalid second-source close record for '+cut);
 const markets=new Map(),closes=new Map();
 for(const row of record.closes){
  const key=row?.date+'|'+row?.symbol;
  requireEvidence(date(row?.date)&&date(row.capture_cut)&&typeof row.symbol==='string'&&
   row.capture_cut.slice(0,7)===row.date.slice(0,7)&&row.capture_cut>=row.date&&
   Number.isFinite(row.close)&&row.close>0&&!closes.has(key),
   'Invalid second-source close for '+row?.symbol+' on '+row?.date);
  if(!markets.has(row.capture_cut)){
   const path=resolve(root,BASE,'origins',row.capture_cut+'.json.gz');
   requireEvidence(existsSync(path),'No capture at '+row.capture_cut+' for a second-source close');
   const capture=JSON.parse(gunzipSync(readFileSync(path)));
   requireEvidence(capture?.cut===row.capture_cut,'The capture at '+row.capture_cut+' names another cut');
   const input=resolve(root,BASE,String(capture.input_market_archive));
   requireEvidence(input.startsWith(resolve(root,BASE)+'/')&&existsSync(input),
    'The capture at '+row.capture_cut+' has no archived market');
   const raw=gunzipSync(readFileSync(input)),market=JSON.parse(raw);
   requireEvidence(sha(raw)===capture.evidence?.market_sha256&&instant(market.generated_at),
    'The market archived at '+row.capture_cut+' does not reproduce its capture');
   const local=ny(market.generated_at);
   markets.set(row.capture_cut,{sha256:sha(raw),observed:local.year+'-'+local.month+'-'+local.day,
    assets:new Map((market.assets||[]).map(a=>[a?.symbol,a]))});
  }
  const m=markets.get(row.capture_cut),asset=m.assets.get(row.symbol);
  const bar=asset?.currency==='USD'?(asset.history||[]).find(r=>r?.date===row.date):null;
  const ratios=(asset?.splits||[]).filter(x=>row.date<x?.date&&x.date<=m.observed).map(x=>x.ratio);
  requireEvidence(row.market_sha256===m.sha256&&Number.isFinite(bar?.close)&&bar.close>0&&
   ratios.every(r=>Number.isFinite(r)&&r>0)&&bar.close*ratios.reduce((a,b)=>a*b,1)===row.close,
   'Second-source close of '+row.symbol+' on '+row.date+' is not in the history archived at '+row.capture_cut);
  closes.set(key,{close:row.close,capture_cut:row.capture_cut,market_sha256:m.sha256});
 }
 return closes;
}

/** Prepared calendar must be externally verified; observed SPY records alone do not certify holidays. */
export function buildForwardAccount({capture,daily,sessionEvidence,issuerEvidence,secondSource=new Map()}){
 const {decision,originalMarket,execution,mandate,capital,initialAccount}=
  decodeOriginalDecision(capture);
 requireEvidence(sessionEvidence?.schema==='verified-us-exchange-sessions-v1'&&
  sessionEvidence.original_source_verified===true&&hex(sessionEvidence.source_sha256)&&
  Array.isArray(sessionEvidence.sessions)&&sessionEvidence.sessions.length>=2,
  'Missing separately verified exchange-session calendar');
 const calendar=sessionEvidence.sessions;
 requireEvidence(calendar[0]===decision.cut&&
  calendar.every((day,i)=>date(day)&&(!i||calendar[i-1]<day)),
  'Exchange sessions are duplicated, unsorted or omit first decision cut');
 const selected=selectFirstPublishedCloses(daily);
 const symbols=new Set(['SPY']);
 if(decision.model_status!=='hold')for(const pos of decision.positions)
  if(pos.weight>0&&pos.symbol!=='CASH')symbols.add(pos.symbol);
 // Every session needs a close of every instrument: its first-published snapshot, or the
 // second source of the close amendment; no skipping holidays by inferring a weekday-only
 // calendar from Yahoo prices.
 requireEvidence(calendar.slice(1).every(d=>selected.first.has(d)||
   [...symbols].every(symbol=>secondSource.has(d+'|'+symbol)))&&
  [...selected.first.keys()].every(d=>d<=decision.cut||calendar.includes(d)),
  'At least one registered trading session lacks its original first-published close');
 const assets=[];
 for(const symbol of [...symbols].sort()){
  const c=issuerEvidence?.[symbol];
  requireEvidence(c?.schema==='issuer-cash-settlement-v1'&&
    c.symbol===symbol&&c.currency==='USD'&&c.complete===true&&
    c.original_source_verified===true&&hex(c.source_sha256)&&
    date(c.coverage_start)&&date(c.coverage_end)&&
    c.coverage_start<=decision.cut&&c.coverage_end>=calendar.at(-1)&&
    Array.isArray(c.events)&&Array.isArray(c.splits),
    'Missing verified issuer dividend/split settlement coverage for '+symbol);
  const base=originalMarket.assets.find(a=>a.symbol===symbol);
  const originRow=base?.history?.find(x=>x.date===decision.cut);
  requireEvidence(base?.price_date===decision.cut&&
    Number.isFinite(originRow?.close)&&originRow.close>0,
    'Original decision has no unadjusted cut close for '+symbol);
  const history=[{date:decision.cut,close:originRow.close}];
  for(const day of calendar.slice(1)){
   const s=selected.first.get(day)?.snapshot;
   const a=s?.assets?.find(a=>a.symbol===symbol),q=a?.quote;
   const first=a?.currency==='USD'&&a.price_date===day&&
    q?.date===day&&Number.isFinite(q?.close)&&q.close>0;
   const second=secondSource.get(day+'|'+symbol);
   // A first-published close is never replaced by the second source.
   requireEvidence(!(first&&second),
    'A second-source close was recorded where a first-published close exists for '+symbol+' on '+day);
   requireEvidence(first||second,'Original first-published close is missing for '+symbol+' on '+day);
   history.push({date:day,close:first?q.close:second.close});
  }
  assets.push({symbol,currency:'USD',history,
    distributions:{complete:true,currency:'USD',coverage_start:c.coverage_start,
      coverage_end:c.coverage_end,events:c.events},
    splits:c.splits});
 }
 // A second monthly decision from the canonical empty account cannot correctly
 // rebalance an already invested account. Never splice reset accounts together.
 requireEvidence(initialAccount===null||initialAccount.capital===capital,
   'Original optimizer account capital disagrees with sealed reference');
 const prepared={id:'original-full-engine-shadow-cash-account',
  calendar,assets,decisions:[{...decision,execute:calendar[1]}],
  initialCapital:capital,costs:execution,mandate};
 return {prepared,sourceManifest:{origin_cut:decision.cut,
   original_forecast_sha256:decision.forecast_sha256,
   first_publication:decision.publication.first_commit,
   calendar_source_sha256:sessionEvidence.source_sha256,
   daily_first_publications:calendar.slice(1).filter(day=>selected.first.has(day)).map(day=>({
    date:day,commit:selected.first.get(day).publication.first_commit,
    archive_sha256:selected.first.get(day).source_sha256})),
   second_source_closes:[...secondSource].filter(([key])=>calendar.includes(key.split('|')[0])&&
     symbols.has(key.split('|')[1])).map(([key,v])=>({date:key.split('|')[0],symbol:key.split('|')[1],
     capture_cut:v.capture_cut,market_sha256:v.market_sha256})),
   ignored_later_revisions:selected.revisions,
   issuer_source_sha256:Object.fromEntries([...symbols].sort().map(symbol=>
    [symbol,issuerEvidence[symbol].source_sha256]))}};
}
export function runForwardAccount(inputs){
 const result=replayCashAccount(inputs.prepared);
 return {...result,source_manifest:inputs.sourceManifest,
  broker_execution_certified:false,
  original_market_vintages_certified:false,
  exchange_calendar_authenticated_by_code:false,
  formal_validation:false,predictive_validation:'not-established'};
}
/** Ex-ante beta of the sealed target portfolio on SPY, as the account amendment
 * fixes it: ordinary least-squares slope, with intercept, of daily simple
 * returns from adj_close in the origin's archived market, over the last 252 SPY
 * sessions ending at the cut. A day counts only when SPY and every non-cash
 * target have adj_close on it and on the previous SPY session; the portfolio
 * return is the target-weighted sum, cash contributing 0. With fewer than 126
 * such days there is no value. A hold decision stays in cash: beta 0.
 */
export function exAnteBeta(originalMarket,decision){
 if(decision.model_status==='hold')return {beta:0,aligned_returns:null};
 const rows=symbol=>originalMarket.assets?.find(a=>a.symbol===symbol)?.history||[];
 const adjusted=symbol=>new Map(rows(symbol).filter(r=>date(r.date)&&r.date<=decision.cut&&
   Number.isFinite(r.adj_close)&&r.adj_close>0).map(r=>[r.date,r.adj_close]));
 const days=[...new Set(rows('SPY').map(r=>r.date).filter(d=>date(d)&&d<=decision.cut))]
   .sort().slice(-(TRAILING+1));
 const spy=adjusted('SPY');
 const targets=decision.positions.filter(p=>p.symbol!=='CASH'&&p.weight>0)
   .map(p=>({weight:p.weight,prices:adjusted(p.symbol)}));
 const x=[],y=[];
 for(let i=1;i<days.length;i++){
  const [a,b]=[days[i-1],days[i]];
  if(![spy,...targets.map(t=>t.prices)].every(m=>m.has(a)&&m.has(b)))continue;
  x.push(spy.get(b)/spy.get(a)-1);
  y.push(targets.reduce((sum,t)=>sum+t.weight*(t.prices.get(b)/t.prices.get(a)-1),0));
 }
 if(x.length<MIN_ALIGNED)return {beta:null,aligned_returns:x.length};
 const mx=x.reduce((a,b)=>a+b,0)/x.length,my=y.reduce((a,b)=>a+b,0)/y.length;
 let sxy=0,sxx=0;
 for(let i=0;i<x.length;i++){sxy+=(x[i]-mx)*(y[i]-my);sxx+=(x[i]-mx)**2;}
 return {beta:sxx>0?sxy/sxx:null,aligned_returns:x.length};
}
/** One origin's independent account over s0..s21 and its reference account. */
export function buildMonthlyAccount(inputs){
 const sessions=inputs.sessionEvidence?.sessions;
 requireEvidence(Array.isArray(sessions)&&sessions.length===HORIZON+1,
  'A monthly account needs exactly the sessions s0..s21 of its origin');
 const candidate=buildForwardAccount(inputs);
 const {decision,originalMarket}=decodeOriginalDecision(inputs.capture);
 const {beta,aligned_returns}=exAnteBeta(originalMarket,decision);
 const weight=beta===null?null:Math.min(1,Math.max(0,beta));
 const spy=candidate.prepared.assets.find(a=>a.symbol==='SPY');
 const reference=weight===null?null:{sourceManifest:candidate.sourceManifest,
  prepared:{...candidate.prepared,id:'beta-matched-spy-cash-reference',assets:[spy],
   decisions:candidate.prepared.decisions.map(d=>({...d,model_status:'proposed',
    positions:[{symbol:'SPY',weight},{symbol:'CASH',weight:1-weight}]}))}};
 return {cut:decision.cut,beta,aligned_returns,reference_spy_weight:weight,candidate,reference};
}
/** NAV of both accounts at s21 and the monthly value d of the harm monitor. */
export function runMonthlyAccount(built){
 const capital=built.candidate.prepared.initialCapital;
 const candidate=runForwardAccount(built.candidate);
 const reference=built.reference?runForwardAccount(built.reference):null;
 const last=r=>r&&r.status==='complete'&&r.nav.length===HORIZON+1?r.nav.at(-1).nav:null;
 const c=last(candidate),f=last(reference);
 const logReturn=nav=>nav===null?null:Math.log(nav/capital);
 const value=c!==null&&f!==null?logReturn(c)-logReturn(f):null;
 const trades=r=>r?r.journal.filter(x=>x.type==='shadow-trade'):[];
 const cost=r=>trades(r).reduce((total,x)=>total+x.cost,0);
 return {cut:built.cut,rule:'independent-monthly-accounts',capital,
  beta:built.beta,aligned_returns:built.aligned_returns,
  reference_spy_weight:built.reference_spy_weight,
  candidate_nav_s21:c,reference_nav_s21:f,
  candidate_log_return:logReturn(c),reference_log_return:logReturn(f),
  monthly_value:value,
  status:value!==null?'complete':built.beta===null?'absent-short-beta-history':'blocked-account-reconciliation',
  issues:[...candidate.issues,...(reference?.issues||[])],
  candidate_trades:trades(candidate).length,reference_trades:trades(reference).length,
  candidate_trading_cost:cost(candidate),reference_trading_cost:cost(reference),
  formal_validation:false,predictive_validation:'not-established'};
}

function gitFirstAdd(root,path,original){
 const rel=relative(root,path).replaceAll('\\','/');
 // A daily snapshot is about 5.4 MB and execFileSync keeps 1 MiB of output by
 // default: without maxBuffer, `git show` of the first one failed with ENOBUFS
 // (rehearsal of 27-dic-2026, docs/protocolo-confirmacion-integral-v3-enmienda-cuenta.json).
 const command=(args,encoding='utf8')=>execFileSync('git',args,
  {cwd:root,encoding,stdio:['ignore','pipe','ignore'],maxBuffer:1<<30});
 requireEvidence(command(['rev-parse','--is-shallow-repository']).trim()==='false',
  'Full Git history is required for independent first-add verification');
 const shaCommit=command(['log','--reverse','--diff-filter=A','--format=%H','--',rel])
  .trim().split('\n')[0];
 requireEvidence(/^[a-f0-9]{40}$/.test(shaCommit),
  'Missing first Git publication for '+rel);
 requireEvidence(sha(command(['show',shaCommit+':'+rel],null))===sha(original),
  'Archive was overwritten after its first published commit: '+rel);
 return {verified:true,first_commit:shaCommit,
  committed_at:command(['show','-s','--format=%cI',shaCommit]).trim()};
}
function archiveFiles(root,folder,suffix){
 const dir=resolve(root,folder);
 if(!existsSync(dir))return [];
 return readdirSync(dir).filter(x=>x.endsWith(suffix)).sort()
  .map(x=>join(dir,x));
}
/** Whether an origin's account can enter the harm-monitor series. The cohort
 * conditions are checked here; stage-1 admission and stage-2 cash flows are
 * implied by the record set, which v3_cashflow_evidence.py writes only for an
 * admitted origin whose stage 2 is ready. The series itself is computed only
 * at the scheduled looks, never here.
 */
/** Daily snapshots are filed by the UTC month of collection, so the evening close of
 * a month's last day, collected after midnight UTC, sits in the next month's folder. */
export function snapshotMonths(days){
 const months=new Set();
 for(const day of days){
  requireEvidence(date(day),'Invalid exchange session date');
  const next=new Date(day+'T12:00:00Z');
  next.setUTCDate(next.getUTCDate()+1);
  months.add(day.slice(0,7)).add(next.toISOString().slice(0,7));
 }
 return [...months].sort();
}
export function harmMonitorEligibility(activation,origin){
 const blockers=[];
 if(!activation)blockers.push('activation-not-recorded');
 else{
  if(!(date(activation.first_eligible_cut)&&origin.cut>=activation.first_eligible_cut))
   blockers.push('before-first-eligible-cut');
  if(!hex(origin.evidence?.model_sha256)||
     origin.evidence.model_sha256!==activation.code_cohort?.model_sha256)
   blockers.push('different-code-cohort');
 }
 return {harm_monitor_eligible:!blockers.length,eligibility_blockers:blockers};
}
/** One origin's account from its own archived record set and daily archives. */
export function auditMonthlyAccount(root,capture){
 const cut=capture.origin.cut,row={cut,status:null,blockers:[]};
 const sessionFile=resolve(root,BASE,'exchange-sessions',cut+'.json');
 if(!existsSync(sessionFile)){
  row.status='pending-exchange-calendar-source';
  row.blockers.push('No verified NYSE sessions s0..s21 archived for '+cut);
  return row;
 }
 const sessionBytes=readFileSync(sessionFile);
 gitFirstAdd(root,sessionFile,sessionBytes);
 const sessions=JSON.parse(sessionBytes);
 const cashflow={},symbols=new Set(['SPY']);
 const proposal=JSON.parse(capture.origin.proposal_json);
 if(proposal.status!=='hold')for(const p of proposal.positions)
  if(p.weight>0&&p.symbol!=='CASH')symbols.add(p.symbol);
 for(const symbol of [...symbols].sort()){
  const path=resolve(root,BASE,'cashflow-evidence',cut,symbol+'.json');
  if(!existsSync(path)){
   row.status='pending-issuer-cashflow-source';
   row.blockers.push('Missing verified issuer cash-flow record for '+symbol+' at '+cut);
   continue;
  }
  const bytes=readFileSync(path);
  gitFirstAdd(root,path,bytes);
  cashflow[symbol]=JSON.parse(bytes);
 }
 if(row.blockers.length)return row;
 // Second-source closes of the account, written with the origin's set; without the
 // record every close must be first-published.
 const closesPath=resolve(root,BASE,'close-evidence',cut+'.json');
 let closeRecord=null;
 if(existsSync(closesPath)){
  const bytes=readFileSync(closesPath);
  gitFirstAdd(root,closesPath,bytes);
  closeRecord=JSON.parse(bytes);
 }
 const files=[];
 for(const month of snapshotMonths(sessions.sessions))
  files.push(...archiveFiles(root,'data/snapshots/'+month,'.json'));
 const candidateSnapshots=files.flatMap(path=>{
  const bytes=readFileSync(path),snapshot=JSON.parse(bytes);
  if(!(snapshot.price_as_of>cut&&sessions.sessions.includes(snapshot.price_as_of)))return [];
  return [{snapshot,bytes,source_sha256:sha(bytes),
    path:relative(root,path).replaceAll('\\','/')}];
 });
 const selectedArchives=partitionDailyArchives(candidateSnapshots);
 row.excluded_snapshot_count=selectedArchives.excluded.length;
 row.excluded_snapshot_reasons=selectedArchives.reasons;
 // Do not admit stale/repeated quotes even if their collection_mode was
 // mislabeled 'current' by an older collector version.
 const daily=selectedArchives.accepted.map(item=>({
  ...item,publication:gitFirstAdd(root,resolve(root,item.path),item.bytes)}));
 row.observed_sessions=daily.length;
 let result;
 try{
  const secondSource=closeRecord?verifySecondSourceCloses(root,closeRecord,cut):new Map();
  row.second_source_closes=secondSource.size;
  result=runMonthlyAccount(buildMonthlyAccount({capture,daily,
   sessionEvidence:sessions,issuerEvidence:cashflow,secondSource}));
 }catch(error){
  // A gap in this origin's evidence leaves it unscored and reported, as the v1
  // missing-data rule requires; the other origins are still audited. Evidence
  // checks throw a plain Error, so a programming error still stops the audit.
  if(error?.constructor!==Error)throw error;
  row.status='blocked-account-reconciliation';
  row.monthly_value=null;
  row.blockers.push(error.message);
  return row;
 }
 row.blockers.push(...result.issues.map(i=>i.date+': '+i.reason));
 return {...row,...result,blockers:row.blockers};
}
export function auditForwardAccount(root=ROOT){
 const answer={schema:'forward-full-engine-account-audit-v2',
  rule:'independent-monthly-accounts',
  status:'blocked-no-original-full-engine-capture',original_months:0,
  complete_accounts:0,eligible_complete_accounts:0,causally_certified_origins:0,
  original_vintages_verified:false,formal_validation:false,
  predictive_validation:'not-established',accounts:[],blockers:[]};
 const origins=archiveFiles(root,BASE+'/origins','.json.gz');
 answer.original_months=origins.length;
 if(!origins.length){
  answer.blockers.push('No first-published monthly full-engine origin since registration');
  return answer;
 }
 // Archive, source-code and first-publication verification is independently
 // enforced by the preregistration auditor before any further reconciliation.
 execFileSync(process.env.PYTHON||'python',
  ['scripts/prospective_study_registry.py','--verify'],
  {cwd:root,stdio:['ignore','pipe','pipe']});
 const activationPath=resolve(root,'data/confirmatory/v3-activation.json');
 let activation=null;
 if(existsSync(activationPath)){
  const bytes=readFileSync(activationPath);
  gitFirstAdd(root,activationPath,bytes);
  activation=JSON.parse(bytes);
 }
 for(const path of origins){
  const bytes=readFileSync(path),origin=JSON.parse(gunzipSync(bytes));
  const input=resolve(root,BASE,origin.input_market_archive);
  requireEvidence(input.startsWith(resolve(root,BASE)+'/'),
    'Monthly source archive path escapes its study folder');
  answer.accounts.push({...auditMonthlyAccount(root,{origin,
   marketBytes:gunzipSync(readFileSync(input)),firstPublication:gitFirstAdd(root,path,bytes)}),
   ...harmMonitorEligibility(activation,origin)});
 }
 answer.complete_accounts=answer.accounts.filter(a=>a.status==='complete').length;
 answer.eligible_complete_accounts=answer.accounts.filter(a=>
  a.status==='complete'&&a.harm_monitor_eligible).length;
 answer.status=answer.complete_accounts?'research-monthly-accounts-unconfirmed':
  'pending-monthly-account-evidence';
 return answer;
}
if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url))
 console.log(JSON.stringify(auditForwardAccount(),null,2));
