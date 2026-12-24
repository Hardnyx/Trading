/** First-capture monthly full-engine evidence. No broker orders or validation claims.
 *
 * Called with the exact proposal already computed by the daily reference sealer.
 * Public market/volatility bytes are archived, not fetched again or reconstructed.
 */
import {readFileSync,writeFileSync,existsSync,mkdirSync,readdirSync} from 'node:fs';
import {resolve,dirname,relative,join,posix} from 'node:path';
import {gzipSync,gunzipSync} from 'node:zlib';
import {createHash} from 'node:crypto';
import {fileURLToPath} from 'node:url';
import {MODEL_VERSION} from '../dist/assets/js/policy.mjs?v=0.35.0';
import {PRICE_KERNEL_VERSION} from '../dist/assets/js/path-model.mjs?v=0.35.0';
import {REFERENCE_ID} from '../dist/assets/js/reference-preset.mjs?v=0.35.0';
import {prepareComposition} from '../dist/assets/js/composer.mjs?v=0.35.0';
import {buildReturnAnchors} from '../dist/assets/js/return-model.mjs?v=0.35.0';
import {assetAt} from '../dist/assets/js/research-model.mjs?v=0.35.0';

const ROOT=resolve(dirname(fileURLToPath(import.meta.url)),'..');
const BASE='data/confirmatory/full-engine-v2';
const sha=bytes=>createHash('sha256').update(bytes).digest('hex');
const check=(ok,why)=>{if(!ok)throw Error(why);};
const json=x=>JSON.stringify(x);
const nyParts=instant=>Object.fromEntries(new Intl.DateTimeFormat('en-US',{
  timeZone:'America/New_York',year:'numeric',month:'2-digit',day:'2-digit',
  hour:'2-digit',minute:'2-digit',hourCycle:'h23',
}).formatToParts(new Date(instant)).filter(x=>x.type!=='literal').map(x=>[x.type,x.value]));
function parseTime(value,label){
  const t=Date.parse(value);
  check(typeof value==='string'&&/([zZ]|[+-]\d\d:\d\d)$/.test(value)&&Number.isFinite(t),
    'Missing timezone-aware '+label);
  return t;
}
function nextWeekday(cut) {
  const next=new Date(cut+'T12:00:00Z');
  do next.setUTCDate(next.getUTCDate()+1);
  while([0,6].includes(next.getUTCDay()));
  return next.toISOString().slice(0,10);
}
const DAY_MS=86400000;
const isoDay=ms=>new Date(ms).toISOString().slice(0,10);
const mod=(a,n)=>((a%n)+n)%n;
function nthWeekday(year,month,weekday,n){
  // n-th weekday (0 = Sunday) of a 1-based month; n = -1 is the last one.
  if(n>0){
    const first=Date.UTC(year,month-1,1);
    return first+(mod(weekday-new Date(first).getUTCDay(),7)+7*(n-1))*DAY_MS;
  }
  const last=Date.UTC(year,month,0);
  return last-mod(new Date(last).getUTCDay()-weekday,7)*DAY_MS;
}
function goodFriday(year){
  // Anonymous Gregorian algorithm for Western Easter Sunday, minus two days.
  const a=year%19,b=Math.floor(year/100),c=year%100,d=Math.floor(b/4),e=b%4,
    f=Math.floor((b+8)/25),g=Math.floor((b-f+1)/3),h=mod(19*a+b-d-g+15,30),
    i=Math.floor(c/4),k=c%4,m=mod(32+2*e+2*i-h-k,7),n=Math.floor((a+11*h+22*m)/451),
    t=h+m-7*n+114;
  return Date.UTC(year,Math.floor(t/31)-1,t%31+1)-2*DAY_MS;
}
/** Weekdays NYSE Rule 7.2 (86 FR 55068) closes in a year, as rule_closed_days
 * in scripts/exchange_calendar.py: a Saturday holiday closes the Friday before
 * unless that Friday ends a month, a Sunday holiday the Monday after.
 * Unscheduled closures are not known in advance and are not listed here. */
function ruleClosedDays(year){
  check(Number.isInteger(year)&&year>=2022,'The registered exchange rule starts in 2022');
  const closed=new Set();
  for(let day of [Date.UTC(year,0,1),nthWeekday(year,1,1,3),nthWeekday(year,2,1,3),
    goodFriday(year),nthWeekday(year,5,1,-1),Date.UTC(year,5,19),Date.UTC(year,6,4),
    nthWeekday(year,9,1,1),nthWeekday(year,11,4,4),Date.UTC(year,11,25)]){
    const weekday=new Date(day).getUTCDay();
    if(weekday===6){
      if(isoDay(day-DAY_MS).slice(0,7)!==isoDay(day).slice(0,7))continue;
      day-=DAY_MS;
    }else if(weekday===0)day+=DAY_MS;
    if(new Date(day).getUTCFullYear()===year)closed.add(isoDay(day));
  }
  return closed;
}
/** Monthly cut of the registered rule, the last exchange session of the New
 * York calendar month: a weekday the rule keeps open, after which every
 * weekday of the month is a rule closure (31-may-2027, Memorial Day, makes
 * 28-may-2027 the May cut). A month whose last weekday becomes an unscheduled
 * closure is not captured. */
export function monthEndSession(cut) {
  check(/^\d{4}-\d\d-\d\d$/.test(cut),'Invalid origin cut');
  const day=Date.parse(cut+'T00:00:00Z');
  check(Number.isFinite(day)&&isoDay(day)===cut,'Invalid calendar date');
  const closed=ruleClosedDays(Number(cut.slice(0,4))),
    open=ms=>![0,6].includes(new Date(ms).getUTCDay())&&!closed.has(isoDay(ms));
  if(!open(day))return false;
  for(let later=day+DAY_MS;isoDay(later).slice(0,7)===cut.slice(0,7);later+=DAY_MS)
    if(open(later))return false;
  return true;
}
/** Prospective window of a monthly issue or blocked attempt: at or after the
 * cut's 16:00 New York close and before the conservative next-session open,
 * the next weekday at 09:30 New York (v2 registration: published before the
 * performance period; v3: sealed before the next open). It is the window of
 * the daily seal. A holiday on the next weekday only makes it shorter than
 * the real one; no exchange calendar is certified.
 */
export function withinPostCloseWindow(cut,instant) {
  check(/^\d{4}-\d\d-\d\d$/.test(cut),'Invalid origin cut');
  const t=parseTime(instant,'window instant'),ny=nyParts(instant),
    date=ny.year+'-'+ny.month+'-'+ny.day,minutes=Number(ny.hour)*60+Number(ny.minute),
    next=nextWeekday(cut);
  return Number.isFinite(t)&&(
    (date===cut&&minutes>=16*60)||(date>cut&&date<next)||
    (date===next&&minutes<9*60+30));
}
/** Market capture of a monthly origin: after the 16:00 close on the cut's own
 * New York date. The reference request takes its information date from the
 * New York date of collection (policy.mjs informationDate), and the cohort
 * requires it to equal the cut, so a snapshot collected the next morning is
 * a different information set even before the open. It may only leave a
 * blocked-attempt receipt.
 */
export function onCutEvening(cut,instant) {
  check(/^\d{4}-\d\d-\d\d$/.test(cut),'Invalid origin cut');
  parseTime(instant,'collection instant');
  const ny=nyParts(instant);
  return ny.year+'-'+ny.month+'-'+ny.day===cut&&Number(ny.hour)>=16;
}
/** Entry scripts of the monthly capture. */
export const CAPTURE_ENTRIES=['scripts/capture_full_engine_origin.mjs','scripts/seal_forecast.mjs'];
// The same code and inputs give the same proposal bytes only on the same
// runtime: another V8 can change the last digits of floating-point results.
export const captureRuntime=()=>({node:process.version,v8:process.versions.v8,
  platform:process.platform,arch:process.arch});
const STATIC_IMPORT=/(?:^|[;\s])(?:import|export)\s[^'"]*?[\s}*]from\s*['"]([^'"]+)['"]|(?:^|[;\s])import\s*['"]([^'"]+)['"]/g;
const RUNTIME_LOAD=/\bimport\s*\(|\bnew\s+Worker\s*\(|\bimportScripts\s*\(|\bcreateRequire\b|\beval\s*\(|\bnew\s+Function\s*\(|\bWebAssembly\b|node:(?:worker_threads|child_process|vm|module|wasi|inspector)\b/;
/** Whether a code cohort may list this path: a capture script or an engine module. */
export function cohortPath(path) {
  return /^(?:scripts\/[\w.-]+\.mjs|dist\/assets\/js\/[\w/.-]+\.mjs)$/.test(path)&&
    !path.split('/').includes('..');
}
/** The code cohort: every module the capture loads, found by following the
 * static imports of its entry scripts; read(path) returns a module's text.
 * Code the capture does not load (the interface, the web workers, other pages)
 * cannot change a captured forecast, so changing it does not start another
 * cohort. Decision delegated by the repository owner on 24-dic-2026, before
 * the first capture; capture_cohort.py applies the same rule. The walk fails
 * closed when a module loads code at run time, imports a package or leaves
 * the cohort paths, because the cohort could then miss code that runs.
 */
export function captureModules(read) {
  const seen=new Set(),pending=[...CAPTURE_ENTRIES];
  while(pending.length){
    const path=pending.pop();
    if(seen.has(path))continue;
    seen.add(path);
    let text;
    try{text=read(path);}
    catch(error){throw Error(path+' is imported by the capture but cannot be read',{cause:error});}
    check(!RUNTIME_LOAD.test(text),path+' loads code at run time');
    for(const match of text.matchAll(STATIC_IMPORT)){
      const spec=(match[1]||match[2]).replace(/[?#].*$/,'');
      if(spec.startsWith('node:'))continue;
      check(spec.startsWith('./')||spec.startsWith('../'),path+' imports a package: '+spec);
      const child=posix.normalize(posix.join(posix.dirname(path),spec));
      check(cohortPath(child),path+' imports a module outside the code cohort paths: '+child);
      pending.push(child);
    }
  }
  return [...seen].sort();
}
export function sourceHashMap(root=ROOT) {
  return Object.fromEntries(captureModules(path=>readFileSync(resolve(root,path),'utf8'))
    .map(path=>[path,sha(readFileSync(resolve(root,path)))]));
}
export const SIGNALS_SCHEMA='full-engine-stock-signals-v1';
const finite=Number.isFinite;
/** Both scores of ranking_ic:21 for every stock of the snapshot, sealed with
 * the proposal (v3 amendment of 24-dic-2026). The engine score is the expected
 * annual return the engine assigns to the stock; the benchmark is the filed EPS
 * it uses as base over the cut price. Both come from the composition the engine
 * prepares, so a simulated stock keeps the anchor it was simulated with. */
export function engineStockSignals(market,request,proposal){
  const x=prepareComposition(market,request.settings,request.overrides,request.rules);
  // Anchors are built with the path settings; the market loadings are added later.
  const {marketLoadings,...settings}=x.options,info=settings.informationAsOf||settings.asOf;
  const excluded=new Map(x.excluded.map(r=>[r.symbol,r.reason]));
  const stocks=x.anchorUniverse.filter(a=>a.type==='stock').map(a=>assetAt(a,settings.asOf,info))
    .sort((a,b)=>a.symbol<b.symbol?-1:a.symbol>b.symbol?1:0);
  const anchors=buildReturnAnchors(stocks,settings,x.valuationOverrides,x.anchorUniverse);
  const rows=stocks.map((asset,i)=>{
    const a=anchors[i],eps=a.forecast?.valid?a.forecast.effectiveBaseEPS:null,
      price=asset.price,eligible=!excluded.has(asset.symbol);
    const earningsYield=finite(eps)&&finite(price)&&price>0?eps/price:null;
    return {symbol:asset.symbol,sector:asset.sector??null,eligible,
      exclusion:excluded.get(asset.symbol)??null,fundamental:a.fundamental,
      expected_return:a.fundamental?a.annual:null,filed_eps:finite(eps)?eps:null,
      price:finite(price)?price:null,price_date:asset.price_date??null,
      earnings_yield:earningsYield,
      scored:eligible&&a.fundamental&&finite(a.annual)&&finite(earningsYield)};
  });
  const bySymbol=new Map(rows.map((r,i)=>[r.symbol,[r,anchors[i]]]));
  const simulated=(proposal?.model_inputs?.anchors||[]).filter(a=>a.kind==='stock');
  check(simulated.length>0,'The proposal records no simulated stock anchor');
  for(const sealed of simulated){
    const [row,anchor]=bySymbol.get(sealed.symbol)||[];
    check(row&&row.eligible,'Simulated stock '+sealed.symbol+' is not an eligible stock of the snapshot');
    check(json(anchor)===json(sealed),'Anchor of '+sealed.symbol+' differs from the one the proposal simulated');
  }
  const proposalExcluded=new Set((proposal?.excluded||[]).map(r=>r.symbol).filter(s=>bySymbol.has(s)));
  check(rows.every(r=>r.eligible!==proposalExcluded.has(r.symbol)),
    'Eligible stocks differ from the exclusions recorded in the proposal');
  return {schema:SIGNALS_SCHEMA,status:'sealed',cut:settings.asOf,information_as_of:info,
    engine_score:'expected_return: annual expected arithmetic return of the engine anchor (fundamental forecast plus cross-sectional refinement)',
    benchmark_score:'earnings_yield: filed EPS the engine uses as base (effectiveBaseEPS) over the cut price',
    stocks:rows.length,eligible:rows.filter(r=>r.eligible).length,scored:rows.filter(r=>r.scored).length,
    simulated:simulated.length,rows};
}
function sealStockSignals(market,request,proposal){
  // A failure here must not lose the proposal: the origin keeps it and its
  // ranking_ic:21 month is reported as blocked with this reason.
  try{return engineStockSignals(market,request,proposal);}
  catch(error){return {schema:SIGNALS_SCHEMA,status:'unavailable',cut:market.price_as_of,
    reason:String(error?.message||error).slice(0,500),rows:[]};}
}
function requireNoFuture(source,issued,depth=0){
  check(depth<=30,'Nested source metadata exceeded audit limit');
  if(!source||typeof source!=='object')return;
  for(const [key,value] of Object.entries(source)){
    if(['observed_at','price_observed_at','first_seen_at'].includes(key)&&value!==null){
      check(parseTime(value,key)<=issued,'Source was observed after original issue');
    }else if(value&&typeof value==='object')requireNoFuture(value,issued,depth+1);
  }
}
export function buildFullEngineCapture({market,volatility,marketBytes,volatilityBytes,
  proposal,request,issuedAt,sourceHashes,registration}) {
  const cut=market.price_as_of,month=cut?.slice(0,7);
  check(monthEndSession(cut),'Not the last exchange session of its month');
  const t=parseTime(issuedAt,'issuance'),capture=parseTime(market.generated_at,'market capture');
  check(onCutEvening(cut,market.generated_at),
    'Monthly market capture was not collected after the close on the cut evening');
  check(withinPostCloseWindow(cut,issuedAt)&&capture<=t,
    'Monthly issue is outside the original post-close window before the next session');
  requireNoFuture(market,t);
  check(registration.schema==='full-engine-prospective-registration-v2'&&
    registration.status==='registered-methodology-inactive-confirmatory-inference'&&
    cut>=registration.sampling.first_possible_cut&&
    registration.sampling.first_month<=month&&
    registration.sampling.horizons_sessions.join(',')==='21,63,252',
    'Origin is outside the registered future monthly study');
  check(registration.fixed_cohort.engine_version===MODEL_VERSION&&
    registration.fixed_cohort.price_kernel_version===PRICE_KERNEL_VERSION&&
    registration.fixed_cohort.reference_id===REFERENCE_ID,
    'Current engine/kernel/reference does not match registered cohort');
  check(volatility.as_of===cut&&
    volatility.source_market_generated_at===market.generated_at,
    'Original volatility and market clocks disagree');
  check(market.assets?.some(a=>a.symbol==='SPY'&&a.price_date===cut&&
    a.history?.at(-1)?.date===cut),
    'SPY has no original exact-cut session');
  check(market.assets.every(a=>(a.history||[]).every(r=>r.date<=cut)),
    'A future price entered the original snapshot');
  check(request?.settings?.asOf===cut&&
    request.settings.informationAsOf===cut&&
    request.settings.seed===20261024&&
    request.settings.account?.enabled===false,
    'Reference request uses future information or an unregistered account');
  check(proposal?.as_of===cut&&proposal.information_as_of===cut&&
    proposal.calibration_end===cut&&
    proposal.model_version===MODEL_VERSION&&
    Array.isArray(proposal.positions)&&proposal.trade_plan&&
    typeof proposal.trade_plan==='object'&&
    typeof proposal.status==='string'&&proposal.status!=='no_feasible'&&
    proposal.settings?.informationAsOf===cut,
    'Unsealed or incompletely calibrated full-engine decision');
  check(Buffer.isBuffer(marketBytes)&&Buffer.isBuffer(volatilityBytes)&&
    json(JSON.parse(marketBytes.toString('utf8')) )===json(market) &&
    json(JSON.parse(volatilityBytes.toString('utf8')))===json(volatility),
    'The supplied original bytes do not reproduce the decision inputs');
  check(sourceHashes&&typeof sourceHashes==='object'&&
    CAPTURE_ENTRIES.every(path=>Object.hasOwn(sourceHashes,path))&&
    Object.entries(sourceHashes).every(([path,digest])=>
      cohortPath(path)&&/^[a-f0-9]{64}$/.test(digest)),
    'Missing original source-file hashes of the capture code');
  const rawMarketSha=sha(marketBytes),rawVolatilitySha=sha(volatilityBytes),
    marketArchive='inputs/'+cut+'.market.json.gz',
    volatilityArchive='inputs/'+cut+'.volatility.json.gz',
    inputsManifest=json({cut,market_archive:marketArchive,
      volatility_archive:volatilityArchive,market_sha256:rawMarketSha,
      volatility_sha256:rawVolatilitySha,
      market_collected_at:market.generated_at,original_capture_only:true}),
    policyJson=json(request),proposalJson=json(proposal),
    sourceHashesJson=json(sourceHashes),
    signalsJson=json(sealStockSignals(market,request,proposal));
  const candidate={
    schema:'full-engine-first-capture-v2',
    study:registration.schema,
    role:'new-full-engine-only',
    cut,month,
    issued_at:issuedAt,market_collected_at:market.generated_at,
    engine_version:proposal.model_version,
    price_kernel_version:PRICE_KERNEL_VERSION,
    reference_id:REFERENCE_ID,
    runtime:captureRuntime(),
    horizons_sessions:[21,63,252],
    calibration_end:proposal.calibration_end,
    optimizer_executed:true,
    orders_recorded:true,
    forecast_scope:'full-engine optimization result, captured proposal and the expected return and filed EPS/price of every stock of the snapshot; full-instrument distribution and account outcomes not certified',
    initial_account_scope:'canonical hypothetical account without broker connectivity',
    status:proposal.status,
    input_market_archive:marketArchive,
    input_volatility_archive:volatilityArchive,
    input_manifest_json:inputsManifest,
    policy_json:policyJson,
    proposal_json:proposalJson,
    source_hashes_json:sourceHashesJson,
    stock_signals_json:signalsJson,
    evidence:{
      market_sha256:rawMarketSha,
      inputs_sha256:sha(Buffer.from(inputsManifest)),
      model_sha256:sha(Buffer.from(sourceHashesJson)),
      policy_sha256:sha(Buffer.from(policyJson)),
      risk_calibration_sha256:rawVolatilitySha,
      forecast_sha256:sha(Buffer.from(proposalJson)),
      signals_sha256:sha(Buffer.from(signalsJson)),
    },
    original_price_vintages_certified:false,
    source_publication_certified:false,
    account_cashflows_certified:false,
    full_engine_confirmatory_eligible:false,
    predictive_validation:'not-established',
    production_eligible:false,
    realized_returns:null,scoring:null,future_outcomes:null,
  };
  return {candidate,marketArchiveBytes:gzipSync(marketBytes),
    volatilityArchiveBytes:gzipSync(volatilityBytes)};
}
function writeOnce(path,bytes){
  mkdirSync(dirname(path),{recursive:true});
  try {writeFileSync(path,bytes,{flag:'wx'});return true;}
  catch(error){
    if(error.code!=='EEXIST')throw error;
    check(sha(readFileSync(path))===sha(bytes),'Immutable full-engine archive differs: '+path);
    return false;
  }
}
export function preserveFullEngineCapture(root,bundle) {
  const cut=bundle.candidate.cut,base=resolve(root,BASE),
    record=resolve(base,'origins',cut+'.json.gz'),
    market=resolve(base,bundle.candidate.input_market_archive),
    volatility=resolve(base,bundle.candidate.input_volatility_archive);
  const listed=existsSync(resolve(base,'origins'))?
    readdirSync(resolve(base,'origins')).filter(x=>x.endsWith('.json.gz')):[];
  check(!listed.some(name=>name.slice(0,7)===cut.slice(0,7)&&name!==cut+'.json.gz'),
    'A first capture for this monthly cohort already exists');
  // Preserve raw bytes before publishing the receipt. If the job fails, the
  // already-written inputs can be retried only when byte-identical.
  writeOnce(market,bundle.marketArchiveBytes);
  writeOnce(volatility,bundle.volatilityArchiveBytes);
  const original=JSON.parse(gunzipSync(bundle.marketArchiveBytes));
  check(original.price_as_of===cut,'Original market archive cut differs');
  return {created:writeOnce(record,gzipSync(json(bundle.candidate))),
    origin:relative(root,record).replaceAll('\\','/'),
    cut,month:bundle.candidate.month};
}

/** Preserve a failed original month-end attempt without claiming a forecast.
 * A later run may create a genuine origin, but must not replace this first
 * failure record. All timestamps and input hashes refer to original bytes.
 */
export function recordBlockedMonthlyCapture({root=ROOT,market,volatility,
  marketBytes,volatilityBytes,issuedAt,stage,reason}) {
  const cut=market?.price_as_of;
  if(typeof cut!=='string'||cut<'2026-11-09'||!monthEndSession(cut))
    return {status:'not-month-end'};
  check(['daily-origin-seal','monthly-full-engine-capture'].includes(stage),
    'Unknown prospective failure stage');
  check(typeof reason==='string'&&reason.length>0&&reason.length<=500&&
    !/[\r\n]/.test(reason),'Failure reason must be bounded and single-line');
  const issued=parseTime(issuedAt,'attempt issuance'),
    observed=parseTime(market.generated_at,'original market capture');
  check(withinPostCloseWindow(cut,market.generated_at)&&
    withinPostCloseWindow(cut,issuedAt)&&observed<=issued,
    'Failed attempt is not an original post-close capture before the next session');
  check(Buffer.isBuffer(marketBytes)&&Buffer.isBuffer(volatilityBytes)&&
    json(JSON.parse(marketBytes.toString('utf8')))===json(market)&&
    json(JSON.parse(volatilityBytes.toString('utf8')))===json(volatility),
    'Failed attempt bytes do not match original inputs');
  const base=resolve(root,BASE);
  check(!existsSync(resolve(base,'origins',cut+'.json.gz')),
    'A full-engine origin already exists for this cut');
  const attempt={
    schema:'full-engine-first-capture-blocked-attempt-v1',
    cut,month:cut.slice(0,7),issued_at:issuedAt,
    market_collected_at:market.generated_at,
    stage,reason,
    market_sha256:sha(marketBytes),volatility_sha256:sha(volatilityBytes),
    market_archive:'attempts/inputs/'+cut+'.market.json.gz',
    volatility_archive:'attempts/inputs/'+cut+'.volatility.json.gz',
    original_full_engine_forecast_created:false,
    full_engine_confirmatory_eligible:false,
    eligible_full_engine_cuts_added:0,
    future_outcomes:null,predictive_validation:'not-established',
  };
  const file=resolve(base,'attempts',cut+'.json'),
    marketArchive=resolve(base,attempt.market_archive),
    volatilityArchive=resolve(base,attempt.volatility_archive);
  mkdirSync(dirname(file),{recursive:true});
  if(existsSync(file)){
    const first=JSON.parse(readFileSync(file,'utf8'));
    check(first.schema===attempt.schema&&first.cut===cut&&
      first.market_archive===attempt.market_archive&&
      first.volatility_archive===attempt.volatility_archive&&
      first.full_engine_confirmatory_eligible===false&&
      first.eligible_full_engine_cuts_added===0&&
      first.original_full_engine_forecast_created===false&&
      sha(gunzipSync(readFileSync(marketArchive)))===first.market_sha256&&
      sha(gunzipSync(readFileSync(volatilityArchive)))===first.volatility_sha256,
      'Previously recorded blocked attempt or input archive was altered');
    return {status:'already-recorded',cut,path:relative(root,file).replaceAll('\\','/')};
  }
  // Original bytes are required to audit the hashes after the daily snapshot
  // changes. Archive them before writing the receipt; never replace either.
  writeOnce(marketArchive,gzipSync(marketBytes));
  writeOnce(volatilityArchive,gzipSync(volatilityBytes));
  writeFileSync(file,JSON.stringify(attempt,null,2)+'\n',{flag:'wx'});
  return {status:'blocked-attempt-recorded',cut,path:relative(root,file).replaceAll('\\','/')};
}

export function captureMonthlyProposal({market,volatility,marketBytes,volatilityBytes,
  proposal,request,issuedAt,root=ROOT}) {
  const cut=market.price_as_of;
  if(!monthEndSession(cut))return {status:'not-month-end',cut};
  const registration=JSON.parse(readFileSync(resolve(root,
    'docs/protocolo-confirmacion-integral-v2.json')));
  const data=buildFullEngineCapture({market,volatility,marketBytes,volatilityBytes,
    proposal,request,issuedAt,sourceHashes:sourceHashMap(root),registration});
  const stored=preserveFullEngineCapture(root,data);
  return {status:stored.created?'first-capture':'already-captured',...stored,
    confirmatory_eligible:false};
}
