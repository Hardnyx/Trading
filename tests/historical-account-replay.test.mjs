import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {runHistoricalAccount,settlementQuoteSeries,reconcileSettlementQuoteExtension,
  spliceIncumbentHistory,incumbentQuoteHistory}
  from '../scripts/historical_account_replay.mjs';
import {replayCashAccount,replayDevelopmentCashAccount} from '../scripts/full_engine_cash_ledger.mjs';

const dates=['2024-05-31','2024-06-03','2024-06-28','2024-07-01','2024-07-31','2024-08-01'];
const [first,firstTrade,excluded,payment,last,lastTrade]=dates;
const cutCalendar={schema:'historical-cut-calendar-v1',cuts:3,every_cut_accounted:true,rows:[
  {cut:first,status:'audited-pass'},
  {cut:excluded,status:'excluded',reason:'stale holdings'},
  {cut:last,status:'audited-pass'},
]};
const history=(prices)=>dates.map((date,i)=>({date,close:prices[i]}));
const benchmarkHistory=history([400,400,400,400,400,400]);
const asset={symbol:'AAA',currency:'USD',history:history([100,102,101,105,108,110]),
  distributions:{complete:true,currency:'USD',coverage_start:first,coverage_end:lastTrade,
    events:[{kind:'dividend',ex_date:excluded,pay_date:payment,amount_per_share:1}]}};
const digest=value=>createHash('sha256').update(JSON.stringify(value)).digest('hex');
const loadCut=({cut})=>({snapshot:{price_as_of:cut},sources:{market_sha256:'test'}});
const makeOrigin=(snapshot,ledger,proposal)=>({cut:snapshot.price_as_of,
  account_state_sha256:digest(ledger),account_basis:'settled-investable-only',proposal});
const proposal={status:'proposed',positions:[{symbol:'AAA',weight:0.5},{symbol:'CASH',weight:0.5}]};
const base={cutCalendar,benchmarkHistory,loadCut};

test('incumbent risk history reconciles an adjustment factor without joining incompatible returns',()=>{
  const archived=[{date:'2025-09-29',close:30,adj_close:28},
    {date:'2025-09-30',close:31,adj_close:29}];
  const quoted=archived.map(row=>({...row,adj_close:row.adj_close*0.9}));
  quoted.push({date:'2025-10-01',close:32,adj_close:31});
  const joined=spliceIncumbentHistory(archived,quoted,'2025-09-30');
  assert.equal(joined.at(-1).adj_close,32);
  for(const [i,row] of joined.entries()){
    const scale=quoted.at(-1).close/quoted.at(-1).adj_close;
    assert.ok(Math.abs(row.adj_close-quoted[i].adj_close*scale)<1e-10);
  }
  const inconsistent=structuredClone(quoted);
  inconsistent[0].adj_close+=0.01;
  assert.throws(()=>spliceIncumbentHistory(archived,inconsistent,'2025-09-30'),
    /does not preserve archived daily returns/);
});

test('local quote extension must match both its digest and every audited overlapping close',()=>{
  const quoteDays=['2025-09-29','2025-09-30','2025-10-01'];
  const timestamps=quoteDays.map(date=>Date.parse(date+'T14:30:00Z')/1000);
  const response={chart:{error:null,result:[{
    meta:{symbol:'LKQ',currency:'USD',dataGranularity:'1d',exchangeTimezoneName:'America/New_York'},
    timestamp:timestamps,indicators:{quote:[{close:[30,31,32]}]},
    events:{dividends:{event:{date:timestamps[2],amount:0.3}}},
  }]}};
  const series=settlementQuoteSeries(response,'LKQ');
  const archived={history:series.history.slice(0,2),distribution_index:{records:[]}};
  const receipt={archive_cut:quoteDays[1],series_sha256:digest(series)};
  assert.deepEqual(reconcileSettlementQuoteExtension(archived,series,receipt,quoteDays[2]),{
    prices:series.history,distributions:[{ex_date:quoteDays[2],amount_per_share:0.3}],
  });
  const revised=structuredClone(series);
  revised.history[0].close=29;
  assert.throws(()=>reconcileSettlementQuoteExtension(archived,revised,receipt,quoteDays[2]),
    /digest or date range differs/);
  assert.throws(()=>reconcileSettlementQuoteExtension(archived,revised,
    {...receipt,series_sha256:digest(revised)},quoteDays[2]),/audited overlap/);
  response.chart.result[0].events.splits={event:{date:timestamps[2]}};
  assert.throws(()=>settlementQuoteSeries(response,'LKQ'),/corporate action/);
});

test('extending settlement preserves the frozen risk input at earlier cuts',()=>{
  const [firstDay,oldCut,newCut]=['2026-03-30','2026-03-31','2026-04-01'];
  const response=(days,close,adjusted)=>({chart:{error:null,result:[{
    meta:{symbol:'LKQ',currency:'USD',dataGranularity:'1d',exchangeTimezoneName:'America/New_York'},
    timestamp:days.map(date=>Date.parse(date+'T14:30:00Z')/1000),
    indicators:{quote:[{close}],adjclose:[{adjclose:adjusted}]},
  }]}});
  const frozen=response([firstDay,oldCut],[30,31],[29,30]);
  const later=response([firstDay,oldCut,newCut],[30,31,32],[28,29,32]);
  const series=settlementQuoteSeries(later,'LKQ');
  assert.deepEqual(incumbentQuoteHistory(later,series,frozen,oldCut),[
    {date:firstDay,close:30,adj_close:29},{date:oldCut,close:31,adj_close:30},
  ]);
  assert.deepEqual(incumbentQuoteHistory(later,series,frozen,newCut).map(p=>p.adj_close),
    [28,29,32]);
  series.history[0].close=29;
  assert.throws(()=>incumbentQuoteHistory(later,series,frozen,oldCut),/Frozen raw closes differ/);
});

test('carries executed units and dividend cash across an excluded decision month',()=>{
  const seen=[];
  const compose=(snapshot,ledger)=>{
    seen.push(ledger);
    return makeOrigin(snapshot,ledger,seen.length===1?proposal:{...proposal,status:'hold'});
  };
  const result=runHistoricalAccount({...base,settlementAssets:[asset],compose});
  assert.equal(result.status,'complete');
  assert.equal(result.confirmatory_eligible,false);
  assert.deepEqual(result.cuts.map(x=>x.status),['reconciled','excluded','reconciled']);
  assert.deepEqual(result.ledger.decisions.map(x=>[x.cut,x.execute,x.decision_kind]),
    [[first,firstTrade,'rebalance'],[last,lastTrade,'hold']]);
  assert.ok(seen[1].final_units.AAA>0);
  assert.equal(seen[1].observed_through,last);
  assert.equal(seen[1].journal.filter(x=>x.type==='dividend-payment').length,1);
  assert.equal(seen[1].journal.find(x=>x.type==='dividend-payment').date,payment);
  assert.deepEqual(result.ledger.final_units,seen[1].final_units);
  assert.ok(result.ledger.total_trading_cost>0);
  assert.ok(result.ledger.nav.every(x=>Math.abs(x.identity_residual)<1e-7));
  assert.ok(result.ledger.decisions.every(x=>!Object.hasOwn(x,'first_publication')));
});

test('blocks at the first missing settlement and keeps the last reconciled state',()=>{
  const result=runHistoricalAccount({...base,compose:(m,b)=>makeOrigin(m,b,proposal)});
  assert.equal(result.status,'blocked');
  assert.deepEqual(result.blocked,{cut:first,phase:'settlement',date:firstTrade,
    reason:'Missing settlement evidence for: AAA'});
  assert.deepEqual(result.cuts.map(x=>x.status),['decision-unsettled','excluded','not-reached']);
  assert.equal(result.ledger.observed_through,first);
  assert.equal(result.ledger.final_cash,100000);
  assert.equal(result.ledger.journal.length,0);
  assert.equal(result.origins.length,1);
});

test('blocks before composing at the next cut after a missing held close',()=>{
  const incomplete={...asset,history:asset.history.filter(row=>row.date!==excluded)};
  const result=runHistoricalAccount({...base,settlementAssets:[incomplete],
    compose:(m,b)=>makeOrigin(m,b,proposal)});
  assert.equal(result.status,'blocked');
  assert.equal(result.blocked.date,excluded);
  assert.equal(result.blocked.phase,'decision');
  assert.equal(result.ledger.observed_through,firstTrade);
  assert.equal(result.origins.length,1);
});

test('wall-clock computation times do not change decision or carried-state identities',()=>{
  const run=generated_at=>runHistoricalAccount({...base,settlementAssets:[asset],
    compose:(m,b)=>makeOrigin(m,b,{...proposal,generated_at})});
  const early=run('2026-11-28T20:00:00Z'),late=run('2026-11-29T01:00:00Z');
  assert.notEqual(early.origins[0].computed_at,late.origins[0].computed_at);
  assert.deepEqual(early.cuts,late.cuts);
  assert.deepEqual(early.ledger,late.ledger);
});

test('retrospective and first-publication receipts are rejected on each other’s entry point',()=>{
  const spy={...asset,symbol:'SPY',history:benchmarkHistory};
  const development={cut:first,execute:firstTrade,model_status:'hold',
    positions:proposal.positions,account_basis:'settled-investable-only',
    development_decision_sha256:'a'.repeat(64)};
  const prospective={...development,forecast_sha256:'b'.repeat(64),
    issued_at:'2024-05-31T21:00:00Z',
    publication:{verified:true,first_commit:'c'.repeat(40),committed_at:'2024-05-31T22:00:00Z'}};
  const inputs={calendar:dates.slice(0,2),assets:[spy]};
  assert.throws(()=>replayCashAccount({...inputs,decisions:[development]}),
    /First forecast publication/);
  assert.throws(()=>replayCashAccount({...inputs,decisions:[prospective]}),
    /First forecast publication/);
  assert.throws(()=>replayDevelopmentCashAccount({...inputs,decisions:[prospective]},benchmarkHistory),
    /without a publication claim/);
});
