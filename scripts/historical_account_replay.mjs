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

export function runHistoricalAccount({cutCalendar,benchmarkHistory,settlementAssets=[],incumbentsByCut=new Map(),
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
      const held=new Set(prior.nav.at(-1).holdings.map(row=>row.symbol));
      const incumbents=(incumbentsByCut.get(cut)??[]).filter(row=>held.has(row.asset.symbol));
      const origin=compose(snapshot,prior,incumbents.map(row=>row.asset));
      const {proposal}=origin;
      requireThat(['hold','proposed'].includes(proposal.status),
        `Engine did not produce a feasible decision: ${proposal.status}`);
      requireThat(origin.cut===cut&&origin.account_state_sha256===digest(prior),
        'Decision is not bound to the carried account at this close');
      const {generated_at:computedAt,...decisionProposal}=proposal;
      const frozen={...origin,proposal:decisionProposal,sources,
        engine_version:MODEL_VERSION,price_kernel_version:PRICE_KERNEL_VERSION,
        ...(incumbents.length?{incumbent_evidence:incumbents.map(row=>row.evidence)}:{}),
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

function quoteDate(timestamp){
  requireThat(Number.isSafeInteger(timestamp),'Invalid settlement quote timestamp');
  return new Date(timestamp*1000).toISOString().slice(0,10);
}

export function settlementQuoteSeries(response,symbol){
  const result=response?.chart?.result;
  const quote=result?.[0];
  requireThat(response?.chart?.error===null&&Array.isArray(result)&&result.length===1&&
    quote?.meta?.symbol===symbol&&quote.meta.currency==='USD'&&
    quote.meta.exchangeTimezoneName==='America/New_York'&&
    quote.meta.dataGranularity==='1d'&&
    Object.keys(quote.events??{}).every(kind=>kind==='dividends'),
  `Unverified quote identity, currency or corporate action for ${symbol}`);
  const closes=quote.indicators?.quote?.[0]?.close;
  requireThat(Array.isArray(quote.timestamp)&&quote.timestamp.length>0&&
    closes?.length===quote.timestamp.length&&
    closes.every(value=>Number.isFinite(value)&&value>0),
  `Missing daily raw close for ${symbol}`);
  const history=quote.timestamp.map((timestamp,i)=>({
    date:quoteDate(timestamp),close:Number(closes[i].toFixed(6)),
  }));
  requireThat(history.every((row,i)=>i===0||history[i-1].date<row.date),
    `Unsorted or duplicate daily quotes for ${symbol}`);
  const dividends=Object.values(quote.events?.dividends??{}).map(row=>({
    ex_date:quoteDate(row.date),amount_per_share:row.amount,
  })).sort((a,b)=>a.ex_date.localeCompare(b.ex_date));
  return {symbol,currency:'USD',history,dividends};
}

export function reconcileSettlementQuoteExtension(archived,series,receipt,end){
  const {history,dividends}=series;
  const first=history[0]?.date;
  const {archive_cut:bridge}=receipt;
  requireThat(digest(series)===receipt.series_sha256&&first<bridge&&
    history.at(-1)?.date===end&&bridge<end,
  `Quote extension digest or date range differs for ${series.symbol}`);
  const archivedOverlap=archived.history.filter(row=>row.date>=first&&row.date<=bridge)
    .map(({date,close})=>({date,close}));
  requireThat(archivedOverlap.at(-1)?.date===bridge&&
    digest(archivedOverlap)===digest(history.filter(row=>row.date<=bridge)),
  `Quote extension disagrees with audited overlap for ${series.symbol}`);
  return {
    prices:[...archived.history,...history.filter(row=>row.date>bridge)],
    distributions:[
      ...archived.distribution_index.records,
      ...dividends.filter(row=>row.ex_date>bridge),
    ],
  };
}

export function readArchivedSettlements(manifest,calendar,quoteResponses=new Map()){
  const {coverage_start:start,coverage_end:end,market_sha256:marketHash}=manifest;
  const marketCut=manifest.market_cut??end;
  const cut=/^\d{4}-\d\d-\d\d$/;
  requireThat(cut.test(start)&&cut.test(end)&&cut.test(marketCut)&&start<=marketCut&&marketCut<=end,
    'Invalid settlement coverage');
  const reference=calendar.rows.find(row=>row.cut===marketCut);
  requireThat(reference&&reference.snapshot_sha256===marketHash,
    'Settlement prices must be bound to the audited outcome snapshot');
  const {snapshot}=readAuditedCut(reference);
  const assets=new Map(snapshot.assets.map(asset=>[asset.symbol,asset]));
  return manifest.assets.map(row=>{
    const extension=row.quote_extension;
    let asset=assets.get(row.symbol),archiveEnd=end;
    if(extension){
      const prior=calendar.rows.find(r=>r.cut===extension.archive_cut);
      requireThat(prior&&(!asset||prior.cut===marketCut)&&prior.cut<=marketCut&&
        prior.snapshot_sha256===extension.archive_market_sha256&&
        /^https:\/\//.test(extension.source_url)&&quoteResponses.has(row.symbol),
      `Missing audited bridge or local quote response for ${row.symbol}`);
      asset=prior.cut===marketCut?asset:
        readAuditedCut(prior).snapshot.assets.find(asset=>asset.symbol===row.symbol);
      archiveEnd=prior.cut;
    }
    const index=asset?.distribution_index;
    requireThat(asset?.currency==='USD'&&asset.later_split_factor_undone===1&&
      Array.isArray(asset.splits)&&asset.splits.every(event=>event.date<start||event.date>end)&&
      index?.complete_ex_date_index===true&&index.coverage_start<=start&&index.coverage_end>=archiveEnd&&
      Array.isArray(row.source_urls)&&row.source_urls.length>0&&row.source_urls.every(url=>url.startsWith('https://')),
    `Cannot reconcile settlement units or dividend history for ${row.symbol}`);
    const settled=extension
      ? reconcileSettlementQuoteExtension(asset,
        settlementQuoteSeries(quoteResponses.get(row.symbol),row.symbol),extension,end)
      : {prices:asset.history,distributions:index.records};
    const vendorEvents=settled.distributions.filter(event=>event.ex_date>=start&&event.ex_date<=end);
    requireThat(Array.isArray(row.events)&&row.events.length===vendorEvents.length&&
      vendorEvents.every(event=>row.events.some(issuer=>issuer.ex_date===event.ex_date&&
        Math.abs(issuer.amount_per_share-event.amount_per_share)<=0.000500001)),
    `Issuer cash distributions differ from archived ex-dates or amounts for ${row.symbol}`);
    return {
      symbol:row.symbol,currency:asset.currency,
      history:settled.prices.filter(price=>price.date>=start&&price.date<=end),
      distributions:{complete:true,currency:asset.currency,coverage_start:start,coverage_end:end,
        events:row.events.map(event=>({...event,kind:'dividend'}))},
    };
  });
}

export function adjustedIncumbentQuotes(response,series){
  const adjusted=response.chart.result[0].indicators?.adjclose?.[0]?.adjclose;
  requireThat(adjusted?.length===series.history.length&&
    adjusted.every(price=>Number.isFinite(price)&&price>0),
  `Incomplete adjusted closes for ${series.symbol}`);
  return series.history.map((row,i)=>({...row,adj_close:Number(adjusted[i].toFixed(6))}));
}

export function spliceIncumbentHistory(archived,quoted,bridge){
  const byDay=new Map(archived.map(row=>[row.date,row]));
  const overlap=quoted.filter(row=>row.date<=bridge);
  const terminal=overlap.at(-1),archivedTerminal=byDay.get(bridge);
  requireThat(overlap.length>=2&&terminal.date===bridge&&archivedTerminal?.adj_close>0,
    'Missing overlap for adjusted return history');
  const scale=terminal.adj_close/archivedTerminal.adj_close;
  requireThat(overlap.every(row=>{
    const original=byDay.get(row.date);
    return original?.close===row.close&&
      Math.abs(original.adj_close*scale/row.adj_close-1)<=1e-6;
  }), 'Adjusted overlap does not preserve archived daily returns');
  const history=[
    ...archived.map(row=>({...row,adj_close:row.adj_close*scale})),
    ...quoted.filter(row=>row.date>bridge),
  ];
  const last=history.at(-1),decisionScale=last.close/last.adj_close;
  // Remove the common post-cut adjustment factor without changing returns.
  return history.map(row=>({...row,adj_close:row.adj_close*decisionScale}));
}

export function incumbentQuoteHistory(response,series,frozenResponse,cut){
  if(frozenResponse){
    const frozen=settlementQuoteSeries(frozenResponse,series.symbol);
    if(frozen.history.at(-1).date>=cut){
      const overlap=frozen.history.filter(price=>price.date<=cut);
      requireThat(digest(overlap)===digest(series.history.filter(price=>price.date<=cut)),
        `Frozen raw closes differ from settlement evidence for ${series.symbol} at ${cut}`);
      return adjustedIncumbentQuotes(frozenResponse,frozen).filter(price=>price.date<=cut);
    }
  }
  return adjustedIncumbentQuotes(response,series).filter(price=>price.date<=cut);
}

export function readArchivedIncumbents(manifest,settlements,calendar,quoteResponses,frozenResponses=new Map()){
  requireThat(manifest?.schema==='historical-development-incumbents-v1'&&Array.isArray(manifest.rows),
    'Invalid development incumbent manifest');
  const output=new Map();
  for(const row of manifest.rows){
    const {symbol,cut,cusip,cik}=row;
    const settlement=settlements?.assets.find(asset=>asset.symbol===symbol);
    const extension=settlement?.quote_extension;
    const prior=calendar.rows.find(entry=>entry.cut===extension?.archive_cut);
    requireThat(extension&&prior&&prior.snapshot_sha256===extension.archive_market_sha256&&
      /^\d{4}-\d{2}-\d{2}$/.test(cut)&&prior.cut<cut&&cut<=settlements.coverage_end&&
      calendar.rows.some(entry=>entry.cut===cut&&entry.status==='audited-pass')&&
      /^https:\/\//.test(row.index_notice_url),
    `Missing matched valuation and universe evidence for ${symbol}`);
    const previous=readAuditedCut(prior).snapshot.assets.find(asset=>asset.symbol===symbol);
    requireThat(previous?.cik===cik&&previous.type==='stock'&&previous.currency==='USD',
      `Incumbent identity does not match the audited holding for ${symbol}`);
    requireThat(row.fundamentals_source===undefined||row.fundamentals_source==='supplemental-sec',
      `Unknown accounting evidence source for ${symbol}`);
    const factsCut=row.fundamentals_cut??cut;
    requireThat(/^\d{4}-\d{2}-\d{2}$/.test(factsCut)&&factsCut<=cut,
      `Accounting evidence comes from a later cut for ${symbol}`);
    const bytes=row.fundamentals_source==='supplemental-sec'
      ? readFileSync(resolve(ROOT,`data/historical/full-engine-replay-v1/incumbent-fundamentals-${factsCut}.json`))
      : unzip(ROOT,`data/historical/first-cut-fundamentals-v1/${factsCut}.json.gz`);
    const facts=JSON.parse(bytes);
    const member=facts.members.find(asset=>asset.symbol===symbol&&asset.cik===cik&&asset.cusip===cusip);
    requireThat(sha(bytes)===row.fundamentals_sha256&&facts.schema==='first-cut-fundamentals-v1'&&
      facts.cut===factsCut&&member?.status==='available'&&
      member.facts?.eps?.value>0&&Object.values(member.facts).every(fact=>!fact||
        (/^\d{4}-\d{2}-\d{2}$/.test(fact.filed)&&/^\d{4}-\d{2}-\d{2}$/.test(fact.period_end)&&
         fact.filed<=factsCut&&fact.period_end<=factsCut)),
    `Missing dated accounting evidence for ${symbol}`);
    const response=quoteResponses.get(symbol);
    const series=settlementQuoteSeries(response,symbol);
    reconcileSettlementQuoteExtension(previous,series,extension,settlements.coverage_end);
    const quoted=incumbentQuoteHistory(response,series,frozenResponses.get(symbol),cut);
    requireThat(quoted.at(-1)?.date===cut&&digest(quoted)===row.adjusted_prices_sha256,
      `Adjusted history digest differs for ${symbol}`);
    const history=spliceIncumbentHistory(previous.history,quoted,prior.cut);
    const cutoff=new Date(cut+'T00:00:00Z');
    cutoff.setUTCDate(cutoff.getUTCDate()-365);
    const distributions=[
      ...previous.distribution_index.records.filter(event=>event.ex_date<=prior.cut),
      ...settlement.events.filter(event=>event.ex_date>prior.cut&&event.ex_date<=cut),
    ];
    const recent=distributions.filter(event=>event.ex_date>cutoff.toISOString().slice(0,10));
    const asset={
      symbol,name:previous.name,type:previous.type,currency:previous.currency,cik,sector:previous.sector,
      assumptions:previous.assumptions,history,price:history.at(-1).close,price_date:cut,
      financials:{...member.facts,refresh_status:'available'},
      dividend_per_share:recent.reduce((sum,event)=>sum+event.amount_per_share,0),
    };
    const entries=output.get(cut)??[];
    requireThat(!entries.some(entry=>entry.asset.symbol===symbol),`Duplicate incumbent input for ${symbol}`);
    entries.push({asset,evidence:{...row,asset_sha256:digest(asset)}});
    output.set(cut,entries);
  }
  return output;
}

function readQuoteResponses(paths){
  const responses=new Map();
  for(const path of paths){
    const response=JSON.parse(readFileSync(path));
    const symbol=response?.chart?.result?.[0]?.meta?.symbol;
    requireThat(symbol&&!responses.has(symbol),'Missing or duplicate local quote response identity');
    responses.set(symbol,response);
  }
  return responses;
}

function main(){
  const {values}=parseArgs({options:{
    'verify-inputs':{type:'boolean'},
    settlements:{type:'string'},
    incumbents:{type:'string'},
    'quote-response':{type:'string',multiple:true,default:[]},
    'frozen-quote-response':{type:'string',multiple:true,default:[]},
    output:{type:'string',default:'out/historical-account-development.json'},
  }});
  const calendarPath=resolve(ROOT,AUDITS,'calendar.json');
  const calendarBytes=readFileSync(calendarPath);
  const cutCalendar=JSON.parse(calendarBytes);
  const settlementBytes=values.settlements?readFileSync(values.settlements):null;
  const settlements=settlementBytes?JSON.parse(settlementBytes):{assets:[]};
  requireThat(Array.isArray(settlements.assets),'Expected an assets array in settlement inputs');
  const quoteResponses=readQuoteResponses(values['quote-response']);
  const frozenResponses=readQuoteResponses(values['frozen-quote-response']);
  const settlementAssets=settlements.schema==='historical-development-archive-settlements-v1'
    ? readArchivedSettlements(settlements,cutCalendar,quoteResponses) : settlements.assets;
  const incumbentBytes=values.incumbents?readFileSync(values.incumbents):null;
  const incumbentsByCut=incumbentBytes
    ? readArchivedIncumbents(JSON.parse(incumbentBytes),settlements,cutCalendar,quoteResponses,frozenResponses)
    : new Map();
  if(values['verify-inputs']){
    const rows=cutCalendar.rows.filter(row=>row.status==='audited-pass');
    for(const row of rows)readAuditedCut(row);
    console.log(`Verified ${rows.length} market and volatility snapshots against the recorded audits.`);
    if(settlements.schema==='historical-development-archive-settlements-v1'){
      console.log(`Reconciled archived distribution rows for ${settlementAssets.length} instruments.`);
    }
    if(incumbentsByCut.size)console.log(`Verified incumbent evidence for ${incumbentsByCut.size} decision cuts.`);
    return;
  }
  const {history,sources}=readBenchmark(cutCalendar,ROOT);
  const report=runHistoricalAccount({cutCalendar,benchmarkHistory:history,
    settlementAssets,incumbentsByCut,onCut:row=>console.error(`${row.cut} ${row.decision??''} ${row.status}`)});
  report.inputs={calendar_sha256:sha(calendarBytes),benchmark_csv_sha256:sources,
    settlements_sha256:settlementBytes?sha(settlementBytes):null,
    ...(incumbentBytes?{incumbents_sha256:sha(incumbentBytes)}:{})};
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
