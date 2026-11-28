/** Replay the audited development calendar with the actual carried account. */
import {createHash} from 'node:crypto';
import {mkdirSync,readFileSync,writeFileSync} from 'node:fs';
import {dirname,resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
import {parseArgs} from 'node:util';
import {gunzipSync} from 'node:zlib';
import {composeHistoricalDevelopmentAccount} from './continuous_account_origin.mjs';
import {replayDevelopmentCashAccount} from './full_engine_cash_ledger.mjs';
import {DEFAULT_EXECUTION,DEFAULT_MANDATE,MODEL_VERSION} from '../dist/assets/js/policy.mjs?v=0.35.0';
import {PRICE_KERNEL_VERSION} from '../dist/assets/js/path-model.mjs?v=0.35.0';

const ROOT=resolve(dirname(fileURLToPath(import.meta.url)),'..');
const AUDITS='data/historical/full-engine-input-audit-v1';
const SNAPSHOTS='data/historical/first-cut-snapshot-v1';
const sha=bytes=>createHash('sha256').update(bytes).digest('hex');
const digest=value=>sha(JSON.stringify(value));
const unzip=(root,path)=>gunzipSync(readFileSync(resolve(root,path)));
const requireThat=(condition,message)=>{if(!condition)throw Error(message)};

export function readAuditedCut(row,root=ROOT){
  const {cut}=row;
  const name=cut==='2024-12-31'?'report.json':`report-${cut}.json`;
  const auditBytes=readFileSync(resolve(root,AUDITS,name));
  const audit=JSON.parse(auditBytes);
  const marketBytes=unzip(root,`${SNAPSHOTS}/${cut}.json.gz`);
  const volatilityBytes=unzip(root,`${SNAPSHOTS}/${cut}.volatility.json.gz`);
  const market=JSON.parse(marketBytes),volatility=JSON.parse(volatilityBytes);
  requireThat(audit.schema==='full-engine-first-cut-input-audit-v1'&&audit.cut===cut&&
    audit.input_checks_passed===true&&row.status==='audited-pass'&&
    Array.isArray(row.failed_checks)&&row.failed_checks.length===0&&
    row.snapshot_sha256===audit.snapshot_sha256&&sha(marketBytes)===audit.snapshot_sha256&&
    sha(volatilityBytes)===audit.volatility_sha256&&
    market.requested_as_of===cut&&market.price_as_of===cut&&volatility.as_of===cut,
  `Audit and snapshot disagree for ${cut}`);
  return {
    snapshot:{...market,volatility},
    sources:{audit_sha256:sha(auditBytes),market_sha256:audit.snapshot_sha256,
      volatility_sha256:audit.volatility_sha256},
  };
}

function selectAssets(decisions,settlements,through){
  const required=new Set();
  for(const decision of decisions){
    if(decision.model_status==='hold')continue;
    for(const {symbol} of decision.positions)if(symbol!=='CASH')required.add(symbol);
  }
  const missing=[...required].filter(symbol=>!settlements.has(symbol)).sort();
  requireThat(!missing.length,`Missing settlement evidence for: ${missing.join(', ')}`);
  return [...required].map(symbol=>{
    const asset=settlements.get(symbol);
    return {...asset,history:asset.history.filter(row=>row.date<=through),
      splits:(asset.splits??[]).filter(row=>row.date<=through),
      distributions:{...asset.distributions,
        events:asset.distributions.events.filter(row=>row.ex_date<=through)},
    };
  });
}

export function runHistoricalAccount({cutCalendar,benchmarkHistory,settlementAssets=[],
  loadCut=readAuditedCut,compose=composeHistoricalDevelopmentAccount,onCut=()=>{}}){
  const rows=cutCalendar.rows.map(row=>({
    cut:row.cut,input_status:row.status,
    status:row.status==='excluded'?'excluded':'not-reached',
    ...(row.status==='excluded'?{reason:row.reason}:{}),
  }));
  const eligible=cutCalendar.rows.filter(row=>row.status==='audited-pass');
  requireThat(cutCalendar.schema==='historical-cut-calendar-v1'&&
    cutCalendar.cuts===rows.length&&cutCalendar.every_cut_accounted===true&&
    eligible.length>0&&rows.every((row,i)=>/^\d{4}-\d{2}-\d{2}$/.test(row.cut)&&
      (!i||rows[i-1].cut<row.cut)&&['audited-pass','excluded'].includes(row.input_status)),
  'Expected a complete ordered development calendar');
  const settlements=new Map(settlementAssets.map(asset=>[asset.symbol,asset]));
  requireThat(settlements.size===settlementAssets.length,'Duplicate settlement instrument');
  const calendar=benchmarkHistory.map(row=>row.date)
    .filter(date=>date>=eligible[0].cut);
  const dates=new Map(calendar.map((date,i)=>[date,i]));
  const decisions=[],origins=[];
  let ledger=null,blocked=null;
  const accountThrough=through=>{
    const active=decisions.filter(row=>row.execute<=through);
    const next=replayDevelopmentCashAccount({
      calendar:calendar.slice(0,dates.get(through)+1),
      assets:selectAssets(active,settlements,through),decisions:active,
      costs:DEFAULT_EXECUTION,mandate:DEFAULT_MANDATE,
    },benchmarkHistory.filter(row=>row.date<=through));
    ledger=next;
    if(next.status!=='complete'){
      blocked={date:next.blocked_on,reason:next.issues[0].reason};
      throw Error(blocked.reason);
    }
    return next;
  };

  for(const [i,input] of cutCalendar.rows.entries()){
    if(input.status==='excluded')continue;
    const row=rows[i],cut=row.cut;
    const execute=dates.has(cut)?calendar[dates.get(cut)+1]:null;
    let phase='decision';
    try{
      requireThat(dates.has(cut),`Missing SPY session on ${cut}`);
      const prior=accountThrough(cut);
      const {snapshot,sources}=loadCut(input);
      const origin=compose(snapshot,prior);
      const {proposal}=origin;
      requireThat(['hold','proposed'].includes(proposal.status),
        `Engine did not produce a feasible decision: ${proposal.status}`);
      requireThat(origin.cut===cut&&origin.account_state_sha256===digest(prior),
        'Decision is not bound to the carried account at this close');
      const {generated_at:computedAt,...decisionProposal}=proposal;
      const frozen={...origin,proposal:decisionProposal,sources,
        engine_version:MODEL_VERSION,price_kernel_version:PRICE_KERNEL_VERSION,
        confirmatory_eligible:false};
      const decisionSha=digest(frozen);
      origins.push({...frozen,computed_at:computedAt??null,decision_sha256:decisionSha});
      const positions=proposal.positions.filter(p=>p.weight!==0)
        .map(({symbol,weight})=>({symbol,weight}));
      Object.assign(row,{decision:proposal.status,decision_sha256:decisionSha,next_session:execute,
        origin_nav:prior.nav.at(-1).nav,origin_holdings:prior.nav.at(-1).holdings.length,
        targets:positions});
      phase='settlement';
      requireThat(execute,`Next observed session is missing after ${cut}`);
      decisions.push({cut,execute,model_status:proposal.status,positions,
        account_basis:origin.account_basis,development_decision_sha256:decisionSha});
      accountThrough(execute);
      row.status='reconciled';
    }catch(error){
      row.status=phase==='settlement'?'decision-unsettled':'blocked';
      blocked={cut,phase,date:blocked?.date??(phase==='settlement'?execute:cut),
        reason:error.message};
    }
    onCut(row);
    if(blocked)break;
  }
  return {
    schema:'historical-account-development-replay-v1',status:blocked?'blocked':'complete',
    cuts:rows,blocked,origins,ledger,
    development_period_only:true,confirmatory_eligible:false,
  };
}

function readBenchmark(calendar,root){
  const first=Number(calendar.rows[0].cut.slice(0,4));
  const last=Number(calendar.rows.at(-1).cut.slice(0,4));
  const history=[],sources={};
  for(let year=first;year<=last;year++){
    const bytes=unzip(root,`data/history/prices/SPY/${year}.csv.gz`);
    sources[year]=sha(bytes);
    const [header,...lines]=bytes.toString('utf8').trim().split(/\r?\n/);
    requireThat(header==='date,open,high,low,close,volume','Unexpected SPY archive header');
    for(const line of lines){
      const [date,,,,close]=line.split(',');
      history.push({date,close:Number(close)});
    }
  }
  return {history,sources};
}

export function readArchivedSettlements(manifest,calendar){
  const {coverage_start:start,coverage_end:end,market_sha256:marketHash}=manifest;
  const cut=/^\d{4}-\d\d-\d\d$/;
  requireThat(cut.test(start)&&cut.test(end)&&start<=end,'Invalid settlement coverage');
  const reference=calendar.rows.find(row=>row.cut===end);
  requireThat(reference?.snapshot_sha256===marketHash,
    'Settlement prices must be bound to the audited outcome snapshot');
  const {snapshot}=readAuditedCut(reference);
  const assets=new Map(snapshot.assets.map(asset=>[asset.symbol,asset]));
  return manifest.assets.map(row=>{
    const asset=assets.get(row.symbol),index=asset?.distribution_index;
    requireThat(asset?.currency==='USD'&&asset.later_split_factor_undone===1&&
      Array.isArray(asset.splits)&&asset.splits.every(event=>event.date<start||event.date>end)&&
      index?.complete_ex_date_index===true&&index.coverage_start<=start&&index.coverage_end>=end&&
      Array.isArray(row.source_urls)&&row.source_urls.length>0&&row.source_urls.every(url=>url.startsWith('https://')),
    `Cannot reconcile settlement units or dividend history for ${row.symbol}`);
    const vendorEvents=index.records.filter(event=>event.ex_date>=start&&event.ex_date<=end);
    requireThat(Array.isArray(row.events)&&row.events.length===vendorEvents.length&&
      vendorEvents.every(event=>row.events.some(issuer=>issuer.ex_date===event.ex_date&&
        Math.abs(issuer.amount_per_share-event.amount_per_share)<=0.000500001)),
    `Issuer cash distributions differ from archived ex-dates or amounts for ${row.symbol}`);
    return {
      symbol:row.symbol,currency:asset.currency,
      history:asset.history.filter(price=>price.date>=start&&price.date<=end),
      distributions:{complete:true,currency:asset.currency,coverage_start:start,coverage_end:end,
        events:row.events.map(event=>({...event,kind:'dividend'}))},
    };
  });
}

function main(){
  const {values}=parseArgs({options:{
    'verify-inputs':{type:'boolean'},
    settlements:{type:'string'},
    output:{type:'string',default:'out/historical-account-development.json'},
  }});
  const calendarPath=resolve(ROOT,AUDITS,'calendar.json');
  const calendarBytes=readFileSync(calendarPath);
  const cutCalendar=JSON.parse(calendarBytes);
  const settlementBytes=values.settlements?readFileSync(values.settlements):null;
  const settlements=settlementBytes?JSON.parse(settlementBytes):{assets:[]};
  requireThat(Array.isArray(settlements.assets),'Expected an assets array in settlement inputs');
  const settlementAssets=settlements.schema==='historical-development-archive-settlements-v1'
    ? readArchivedSettlements(settlements,cutCalendar) : settlements.assets;
  if(values['verify-inputs']){
    const rows=cutCalendar.rows.filter(row=>row.status==='audited-pass');
    for(const row of rows)readAuditedCut(row);
    console.log(`Verified ${rows.length} market and volatility snapshots against the recorded audits.`);
    if(settlements.schema==='historical-development-archive-settlements-v1'){
      console.log(`Reconciled archived distribution rows for ${settlementAssets.length} instruments.`);
    }
    return;
  }
  const {history,sources}=readBenchmark(cutCalendar,ROOT);
  const report=runHistoricalAccount({cutCalendar,benchmarkHistory:history,
    settlementAssets,onCut:row=>console.error(`${row.cut} ${row.decision??''} ${row.status}`)});
  report.inputs={calendar_sha256:sha(calendarBytes),benchmark_csv_sha256:sources,
    settlements_sha256:settlementBytes?sha(settlementBytes):null};
  const output=resolve(values.output);
  mkdirSync(dirname(output),{recursive:true});
  writeFileSync(output,JSON.stringify(report,null,1)+'\n');
  const counts={};
  for(const {status} of report.cuts)counts[status]=(counts[status]??0)+1;
  console.log(JSON.stringify({status:report.status,counts,
    observed_through:report.ledger?.observed_through??null,blocked:report.blocked}));
  if(report.status==='blocked')process.exitCode=2;
}

if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url))main();
