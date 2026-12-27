import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {execFileSync} from 'node:child_process';
import {existsSync,mkdtempSync,mkdirSync,readdirSync,writeFileSync,rmSync} from 'node:fs';
import {gzipSync} from 'node:zlib';
import {tmpdir} from 'node:os';
import {join,dirname} from 'node:path';
import {decodeOriginalDecision,selectFirstPublishedCloses,buildForwardAccount,runForwardAccount,
  auditForwardAccount,classifyDailySnapshot,partitionDailyArchives,
  exAnteBeta,buildMonthlyAccount,runMonthlyAccount,auditMonthlyAccount,harmMonitorEligibility,snapshotMonths,
  verifySecondSourceCloses}
  from '../scripts/forward_account_bridge.mjs';
const sha=b=>createHash('sha256').update(b).digest('hex');
const days=['2026-11-30','2026-12-01','2026-12-02','2026-12-03'];
const market={price_as_of:days[0],generated_at:'2026-11-30T22:00:00Z',assets:[
 {symbol:'SPY',price_date:days[0],history:[{date:days[0],close:100}]},
 {symbol:'AAA',price_date:days[0],history:[{date:days[0],close:100}]}]};
const rawMarket=Buffer.from(JSON.stringify(market));
const policy={settings:{asOf:days[0],informationAsOf:days[0],account:{enabled:false},
 capital:1000,execution:{commissionFixed:0,commissionBps:0,spreadBps:0,
 slippageBps:0,capitalGainsTax:0,maxTurnover:1,minTrade:0},
 mandate:{referenceCurrency:'USD',cashYield:0,dividendPolicy:'cash',dividendWithholding:0}}};
const proposal={as_of:days[0],information_as_of:days[0],calibration_end:days[0],
 model_version:'0.35.0',status:'proposed',
 positions:[{symbol:'AAA',weight:.5},{symbol:'CASH',weight:.5}],
 current_account:{capital:1000,positions:[]},trade_plan:{rows:[{symbol:'AAA',side:'buy'}]}};
const json={policy_json:JSON.stringify(policy),proposal_json:JSON.stringify(proposal),
 source_hashes_json:JSON.stringify({}),input_manifest_json:JSON.stringify({})};
const origin={schema:'full-engine-first-capture-v2',
 study:'full-engine-prospective-registration-v2',role:'new-full-engine-only',
 cut:days[0],month:'2026-11',issued_at:'2026-11-30T23:00:00Z',
 market_collected_at:market.generated_at,engine_version:'0.35.0',
 status:'proposed',full_engine_confirmatory_eligible:false,
 predictive_validation:'not-established',...json,
 evidence:{market_sha256:sha(rawMarket),policy_sha256:sha(json.policy_json),
 forecast_sha256:sha(json.proposal_json),model_sha256:sha(json.source_hashes_json),
 inputs_sha256:sha(json.input_manifest_json)}};
const firstPublication={verified:true,first_commit:'a'.repeat(40),
 committed_at:'2026-12-01T00:00:00Z'};
const capture={origin,marketBytes:rawMarket,firstPublication};
const daily=days.slice(1).map((day,i)=>{
 const snapshot={schema_version:1,requested_as_of:day,price_as_of:day,
  collection_mode:'current',collected_at:day+'T22:00:00Z',
  assets:[{symbol:'SPY',currency:'USD',price_date:day,quote:{date:day,close:101+i}},
   {symbol:'AAA',currency:'USD',price_date:day,quote:{date:day,close:100+i*10}}]};
 const bytes=Buffer.from(JSON.stringify(snapshot));
 return {snapshot,bytes,source_sha256:sha(bytes),path:day,
  publication:{verified:true,first_commit:String(i+1).repeat(40),
  committed_at:day+'T23:00:00Z'}};
});
const issuer=symbol=>({schema:'issuer-cash-settlement-v1',symbol,
 currency:'USD',complete:true,original_source_verified:true,
 source_sha256:'b'.repeat(64),coverage_start:days[0],
 coverage_end:days.at(-1),events:[],splits:[]});
const evidence={AAA:issuer('AAA'),SPY:issuer('SPY')};
const sessions={schema:'verified-us-exchange-sessions-v1',
 original_source_verified:true,source_sha256:'f'.repeat(64),sessions:days};

test('weekend copy of Friday close is excluded regardless of legacy current label',()=>{
 const friday={...daily[0].snapshot,price_as_of:'2026-11-06',
  requested_as_of:'2026-11-08',collected_at:'2026-11-08T05:38:57Z',
  collection_mode:'current'};
 const classification=classifyDailySnapshot(friday);
 assert.equal(classification.eligible,false);
 assert.equal(classification.reason,'stale-market-close');
 const filtered=partitionDailyArchives([daily[0],{
  snapshot:friday,path:'weekend-legacy-republication'}]);
 assert.equal(filtered.accepted.length,1);
 assert.equal(filtered.excluded.length,1);
 assert.deepEqual(filtered.reasons,{'stale-market-close':1});
 const altered={...friday,collection_mode:'stale_market_close'};
 assert.equal(classifyDailySnapshot(altered).eligible,false);
});
test('pre-close, historical request and absent raw SPY quote cannot qualify',()=>{
 const original=daily[0].snapshot;
 const before={...original,collected_at:'2026-12-01T15:00:00Z'};
 assert.equal(classifyDailySnapshot(before).eligible,false);
 const historical={...original,requested_as_of:'2026-10-01'};
 assert.equal(classifyDailySnapshot(historical).reason,'historical-request');
 const missing={...original,assets:original.assets.filter(a=>a.symbol!=='SPY')};
 assert.equal(classifyDailySnapshot(missing).reason,'benchmark-original-close-missing');
 assert.throws(()=>selectFirstPublishedCloses([{
  ...daily[0],snapshot:{...original,requested_as_of:'2026-12-02'}}]),
  /not its original current-market archive/);
});

test('original hashes and original Git publication bind the proposed orders',()=>{
 const d=decodeOriginalDecision(capture);
 assert.equal(d.decision.positions[0].symbol,'AAA');
 const changed=structuredClone(origin);
 changed.proposal_json=changed.proposal_json.replace('proposed','hold');
 assert.throws(()=>decodeOriginalDecision({...capture,origin:changed}),/Modified original proposal_json/);
 assert.throws(()=>decodeOriginalDecision({...capture,
  firstPublication:{...firstPublication,committed_at:'2026-12-01T15:00:00Z'}}),
  /before the conservative next opening/);
});
test('first publication for a trading date is chosen before a later revised price',()=>{
 const revised=structuredClone(daily[0]);
 revised.snapshot.assets[1].quote.close=900;
 revised.snapshot.collected_at=days[1]+'T23:30:00Z';
 revised.bytes=Buffer.from(JSON.stringify(revised.snapshot));
 revised.source_sha256=sha(revised.bytes);
 revised.publication.committed_at='2026-12-02T00:00:00Z';
 revised.path='later';
 const got=selectFirstPublishedCloses([revised,...daily]);
 assert.equal(got.first.get(days[1]).snapshot.assets[1].quote.close,100);
 assert.equal(got.revisions.length,1);
});
test('one first-published decision becomes an accounting prefix without a refit',()=>{
 const inputs=buildForwardAccount({capture,daily,sessionEvidence:sessions,issuerEvidence:evidence});
 assert.deepEqual(inputs.prepared.calendar,days);
 assert.equal(inputs.prepared.decisions[0].execute,days[1]);
 const result=runForwardAccount(inputs);
 assert.equal(result.status,'complete',JSON.stringify(result.issues));
 assert.equal(result.nav[0].nav,1000);
 assert.equal(result.nav[1].holdings[0].quantity,5);
 assert.equal(result.nav.at(-1).nav,1100);
 assert.ok(result.nav.every(n=>Math.abs(n.identity_residual)<1e-6));
 assert.equal(result.formal_validation,false);
});
test('unobserved first execution session cannot be skipped',()=>{
 assert.throws(()=>buildForwardAccount({capture,daily:daily.slice(1),
  sessionEvidence:sessions,issuerEvidence:evidence}),/lacks its original first-published close/);
});
test('missing issuer settlement source does not become zero dividend income',()=>{
 assert.throws(()=>buildForwardAccount({capture,daily,
  sessionEvidence:sessions,issuerEvidence:{SPY:evidence.SPY}}),
  /Missing verified issuer dividend/);
});
test('a later return cannot change earlier simulated trades',()=>{
 const a=runForwardAccount(buildForwardAccount({capture,daily,sessionEvidence:sessions,issuerEvidence:evidence}));
 const altered=daily.map(row=>({...row,snapshot:structuredClone(row.snapshot)}));
 altered.at(-1).snapshot.assets[1].quote.close=300;
 altered.at(-1).bytes=Buffer.from(JSON.stringify(altered.at(-1).snapshot));
 altered.at(-1).source_sha256=sha(altered.at(-1).bytes);
 const b=runForwardAccount(buildForwardAccount({capture,daily:altered,sessionEvidence:sessions,issuerEvidence:evidence}));
 assert.deepEqual(a.nav.slice(0,-1),b.nav.slice(0,-1));
 assert.deepEqual(a.decisions,b.decisions);
 assert.notEqual(a.nav.at(-1).nav,b.nav.at(-1).nav);
});
test('a sell-off cannot make an unverified issuer or session calendar admissible',()=>{
 assert.throws(()=>buildForwardAccount({capture,daily,
  sessionEvidence:{...sessions,original_source_verified:false},issuerEvidence:evidence}),
  /separately verified exchange-session/);
 assert.throws(()=>buildForwardAccount({capture,daily,
  sessionEvidence:sessions,issuerEvidence:{...evidence,AAA:{...evidence.AAA,
    original_source_verified:false}}}),/verified issuer/);
});
test('the audit of this repository counts its archived origins and certifies no account return',()=>{
 // Each month end adds an origin that same evening, and the Pages deployment runs this
 // suite before publishing: the test must hold with and without one.
 const folder=new URL('../data/confirmatory/full-engine-v2/origins/',import.meta.url);
 const archived=existsSync(folder)?readdirSync(folder).filter(name=>name.endsWith('.json.gz')).length:0;
 process.env.PYTHON??='python3';
 const status=auditForwardAccount();
 assert.equal(status.original_months,archived);
 assert.equal(status.accounts.length,archived);
 assert.equal(status.status==='blocked-no-original-full-engine-capture',archived===0);
 assert.equal(status.causally_certified_origins,0);
 assert.equal(status.formal_validation,false);
 assert.equal(status.predictive_validation,'not-established');
});

// Account amendment of 24-dic-2026: one independent account per origin over
// its sessions s0..s21, beside a beta-matched SPY plus cash reference.
const monthCut=days[0];
const past=[],window=[monthCut];
for(const d=new Date(monthCut+'T12:00:00Z');past.length<300;d.setUTCDate(d.getUTCDate()-1))
 if(d.getUTCDay()%6)past.unshift(d.toISOString().slice(0,10));
for(const d=new Date('2026-12-01T12:00:00Z');window.length<22;d.setUTCDate(d.getUTCDate()+1)){
 const day=d.toISOString().slice(0,10);
 if(d.getUTCDay()%6&&day!=='2026-12-25')window.push(day);
}
function trailing(scale,drift=0){
 let spy=400,aaa=50;
 return past.map((date,k)=>{
  if(k){const r=.01*Math.sin(.7*k);spy*=1+r;aaa*=1+scale*r+drift;}
  return {date,spy,aaa};
 });
}
function monthlyOrigin({scale=.5,drift=0,status='proposed',rows=past.length,execution}={}){
 const path=trailing(scale,drift).slice(-rows);
 const market={price_as_of:monthCut,generated_at:'2026-11-30T22:00:00Z',assets:['spy','aaa'].map(key=>({
  symbol:key.toUpperCase(),price_date:monthCut,
  history:path.map(r=>({date:r.date,close:r[key],adj_close:r[key]}))}))};
 const raw=Buffer.from(JSON.stringify(market));
 const sealed=execution?{...policy,settings:{...policy.settings,execution}}:policy;
 const files={policy_json:JSON.stringify(sealed),proposal_json:JSON.stringify({...proposal,status}),
  source_hashes_json:'{}',input_manifest_json:'{}'};
 return {marketBytes:raw,firstPublication,origin:{...origin,status,...files,
  evidence:{market_sha256:sha(raw),policy_sha256:sha(files.policy_json),
   forecast_sha256:sha(files.proposal_json),model_sha256:sha(files.source_hashes_json),
   inputs_sha256:sha(files.input_manifest_json)}}};
}
const lastPast=trailing(.5).at(-1);
const future=(symbol,i)=>symbol==='SPY'?lastPast.spy*(1+.001*i):lastPast.aaa*(1+.003*i);
function monthlyDaily(){
 return window.slice(1).map((day,i)=>{
  const snapshot={schema_version:1,requested_as_of:day,price_as_of:day,
   collection_mode:'current',collected_at:day+'T22:00:00Z',
   assets:['SPY','AAA'].map(symbol=>({symbol,currency:'USD',price_date:day,
    quote:{date:day,close:future(symbol,i+1)}}))};
  const bytes=Buffer.from(JSON.stringify(snapshot));
  return {snapshot,bytes,source_sha256:sha(bytes),path:day,
   publication:{verified:true,first_commit:String(i%9+1).repeat(40),committed_at:day+'T23:00:00Z'}};
 });
}
const monthlySessions={...sessions,sessions:window};
// AAA goes ex-dividend at s5 and pays after s21: the receivable counts at s21.
const monthlyIssuer={SPY:{...issuer('SPY'),coverage_end:window.at(-1)},
 AAA:{...issuer('AAA'),coverage_end:window.at(-1),events:[{kind:'dividend',
  ex_date:window[5],pay_date:'2027-01-15',amount_per_share:.1}]}};
const month=(capture,extra={})=>({capture,daily:monthlyDaily(),
 sessionEvidence:monthlySessions,issuerEvidence:monthlyIssuer,...extra});

test('the ex-ante beta follows the registered rule',()=>{
 const {decision,originalMarket}=decodeOriginalDecision(monthlyOrigin());
 const beta=exAnteBeta(originalMarket,decision);
 assert.equal(beta.aligned_returns,252);
 assert.ok(Math.abs(beta.beta-.25)<1e-9,String(beta.beta));
 const gap=structuredClone(originalMarket);
 gap.assets[1].history.splice(-10,1);
 assert.equal(exAnteBeta(gap,decision).aligned_returns,250);
 const short=decodeOriginalDecision(monthlyOrigin({rows:126}));
 assert.deepEqual(exAnteBeta(short.originalMarket,short.decision),{beta:null,aligned_returns:125});
 const least=decodeOriginalDecision(monthlyOrigin({rows:127}));
 assert.equal(exAnteBeta(least.originalMarket,least.decision).aligned_returns,126);
 assert.ok(Math.abs(exAnteBeta(least.originalMarket,least.decision).beta-.25)<1e-9);
 // A constant excess return moves the intercept, never the slope.
 const drift=decodeOriginalDecision(monthlyOrigin({drift:.001}));
 assert.ok(Math.abs(exAnteBeta(drift.originalMarket,drift.decision).beta-.25)<1e-9);
 const hold=decodeOriginalDecision(monthlyOrigin({status:'hold'}));
 assert.deepEqual(exAnteBeta(hold.originalMarket,hold.decision),{beta:0,aligned_returns:null});
});
test('each origin has its own account beside a beta-matched SPY and cash reference',()=>{
 const result=runMonthlyAccount(buildMonthlyAccount(month(monthlyOrigin())));
 assert.equal(result.status,'complete',JSON.stringify(result.issues));
 const units=500/future('AAA',1),candidate=units*future('AAA',21)+500+units*.1;
 const reference=250/future('SPY',1)*future('SPY',21)+750;
 assert.ok(Math.abs(result.candidate_nav_s21-candidate)<1e-6,result.candidate_nav_s21+' '+candidate);
 assert.ok(Math.abs(result.reference_nav_s21-reference)<1e-6,result.reference_nav_s21+' '+reference);
 assert.ok(Math.abs(result.monthly_value-(Math.log(candidate/1000)-Math.log(reference/1000)))<1e-12);
 assert.equal(result.reference_spy_weight,result.beta);
 assert.equal(result.formal_validation,false);
 // Units bought at the s1 close are not owed a dividend that goes ex on s1.
 const exAtEntry={...monthlyIssuer,AAA:{...monthlyIssuer.AAA,
  events:[{...monthlyIssuer.AAA.events[0],ex_date:window[1]}]}};
 const entry=runMonthlyAccount(buildMonthlyAccount(month(monthlyOrigin(),{issuerEvidence:exAtEntry})));
 assert.ok(Math.abs(entry.candidate_nav_s21-(candidate-units*.1))<1e-6);
});
test('both accounts pay the sealed base costs on what they buy at s1',()=>{
 const base={commissionFixed:0,commissionBps:0,spreadBps:5,slippageBps:2,
  capitalGainsTax:0,maxTurnover:1,minTrade:0};
 const result=runMonthlyAccount(buildMonthlyAccount(month(monthlyOrigin({execution:base}))));
 assert.equal(result.status,'complete',JSON.stringify(result.issues));
 // Half the 5 bp spread plus 2 bp slippage: 4.5 bp of each trade's notional.
 const rate=4.5e-4;
 // Costs come out of the capital before it is invested: notional = w*C/(1+w*rate).
 const candidateNotional=500/(1+.5*rate),referenceNotional=250/(1+.25*rate);
 assert.ok(Math.abs(result.candidate_trading_cost-rate*candidateNotional)<1e-6,
  String(result.candidate_trading_cost));
 assert.ok(Math.abs(result.reference_trading_cost-rate*referenceNotional)<1e-6,
  String(result.reference_trading_cost));
 assert.ok(result.monthly_value<runMonthlyAccount(buildMonthlyAccount(month(monthlyOrigin())))
  .monthly_value);
});
test('the reference weight is the beta clipped to [0, 1]',()=>{
 const high=buildMonthlyAccount(month(monthlyOrigin({scale:3})));
 assert.ok(Math.abs(high.beta-1.5)<1e-9);
 assert.equal(high.reference_spy_weight,1);
 const low=buildMonthlyAccount(month(monthlyOrigin({scale:-1})));
 assert.ok(low.beta<0);
 assert.equal(low.reference_spy_weight,0);
 assert.ok(Math.abs(runMonthlyAccount(low).reference_nav_s21-1000)<1e-9);
});
test('a monthly account takes only its own 21 sessions; short histories and holds',()=>{
 assert.throws(()=>buildMonthlyAccount(month(monthlyOrigin(),
  {sessionEvidence:{...monthlySessions,sessions:window.slice(0,21)}})),/s0\.\.s21/);
 const short=runMonthlyAccount(buildMonthlyAccount(month(monthlyOrigin({rows:126}))));
 assert.equal(short.status,'absent-short-beta-history');
 assert.equal(short.monthly_value,null);
 assert.equal(short.reference_nav_s21,null);
 const hold=runMonthlyAccount(buildMonthlyAccount(month(monthlyOrigin({status:'hold'}))));
 assert.equal(hold.status,'complete',JSON.stringify(hold.issues));
 assert.equal(hold.reference_spy_weight,0);
 assert.equal(hold.candidate_trades,0);
 assert.ok(Math.abs(hold.monthly_value)<1e-12);
});
function withRepo(body){
 const root=mkdtempSync(join(tmpdir(),'trading-bridge-'));
 const git=(args,at)=>execFileSync('git',['-c','user.name=test','-c','user.email=test@example.invalid',
  '-c','commit.gpgsign=false',...args],{cwd:root,stdio:['ignore','pipe','pipe'],
  env:{...process.env,...(at?{GIT_COMMITTER_DATE:at,GIT_AUTHOR_DATE:at}:{})}});
 const put=(path,bytes)=>{mkdirSync(dirname(join(root,path)),{recursive:true});writeFileSync(join(root,path),bytes);};
 const commit=at=>{git(['add','-A']);git(['commit','-q','-m','archive'],at);};
 const archiveDays=skip=>{
  for(const row of monthlyDaily()){
   if(row.path===skip)continue;
   put('data/snapshots/'+row.path.slice(0,7)+'/'+row.path+'.json',row.bytes);
   commit(row.path+'T23:00:00Z');
  }
 };
 try{
  git(['init','-q']);
  body({root,put,commit,archiveDays});
 }finally{
  rmSync(root,{recursive:true,force:true});
 }
}
test('the audit reads one immutable record set per origin',()=>withRepo(({root,put,commit,archiveDays})=>{
 const base='data/confirmatory/full-engine-v2',capture=monthlyOrigin();
 {
  archiveDays();
  assert.equal(auditMonthlyAccount(root,capture).status,'pending-exchange-calendar-source');
  put(base+'/exchange-sessions/'+monthCut+'.json',JSON.stringify(monthlySessions));
  put(base+'/cashflow-evidence/'+monthCut+'/SPY.json',JSON.stringify(monthlyIssuer.SPY));
  commit();
  const pending=auditMonthlyAccount(root,capture);
  assert.equal(pending.status,'pending-issuer-cashflow-source');
  assert.match(pending.blockers.join(' '),/AAA at 2026-11-30/);
  put(base+'/cashflow-evidence/'+monthCut+'/AAA.json',JSON.stringify(monthlyIssuer.AAA));
  commit();
  const row=auditMonthlyAccount(root,capture);
  assert.equal(row.status,'complete',JSON.stringify(row.blockers));
  assert.equal(row.observed_sessions,21);
  assert.equal(row.monthly_value,runMonthlyAccount(buildMonthlyAccount(month(capture))).monthly_value);
  put(base+'/cashflow-evidence/'+monthCut+'/AAA.json',JSON.stringify({...monthlyIssuer.AAA,events:[]}));
  commit();
  assert.throws(()=>auditMonthlyAccount(root,capture),/overwritten after its first published commit/);
 }
}));
test('a daily snapshot larger than 1 MiB is verified like any other',()=>withRepo(({root,put,commit})=>{
 // Real snapshots are about 5.4 MB; execFileSync keeps 1 MiB of output by default.
 const base='data/confirmatory/full-engine-v2';
 monthlyDaily().forEach((row,i)=>{
  const bytes=i===1?Buffer.from(JSON.stringify({...JSON.parse(row.bytes),padding:'x'.repeat(2<<20)})):row.bytes;
  put('data/snapshots/'+row.path.slice(0,7)+'/'+row.path+'.json',bytes);
  commit(row.path+'T23:00:00Z');
 });
 put(base+'/exchange-sessions/'+monthCut+'.json',JSON.stringify(monthlySessions));
 for(const symbol of ['AAA','SPY'])
  put(base+'/cashflow-evidence/'+monthCut+'/'+symbol+'.json',JSON.stringify(monthlyIssuer[symbol]));
 commit();
 const row=auditMonthlyAccount(root,monthlyOrigin());
 assert.equal(row.status,'complete',JSON.stringify(row.blockers));
 assert.equal(row.observed_sessions,21);
}));
test('a missing first-published close leaves only its origin unscored',()=>withRepo(({root,put,commit,archiveDays})=>{
 const base='data/confirmatory/full-engine-v2';
 archiveDays(window[7]);
 put(base+'/exchange-sessions/'+monthCut+'.json',JSON.stringify(monthlySessions));
 for(const symbol of ['AAA','SPY'])
  put(base+'/cashflow-evidence/'+monthCut+'/'+symbol+'.json',JSON.stringify(monthlyIssuer[symbol]));
 commit();
 const row=auditMonthlyAccount(root,monthlyOrigin());
 assert.equal(row.status,'blocked-account-reconciliation');
 assert.equal(row.monthly_value,null);
 assert.equal(row.observed_sessions,20);
 assert.match(row.blockers.join(' '),/first-published close/);
}));
test('the evening close of a month\'s last day is read from the next month\'s folder',()=>{
 assert.deepEqual(snapshotMonths(['2026-11-30','2026-12-01','2026-12-30']),['2026-11','2026-12']);
 // 30-jun-2027 is s21 of the 28-may-2027 origin; collected after 20:00 New York it is filed in 2027-07.
 assert.deepEqual(snapshotMonths(['2027-05-28','2027-06-01','2027-06-30']),['2027-05','2027-06','2027-07']);
 assert.deepEqual(snapshotMonths(['2026-12-31']),['2026-12','2027-01']);
 assert.throws(()=>snapshotMonths(['2027-02-30']),/Invalid exchange session date/);
});
test('a month-end close filed under the next month completes the account',()=>withRepo(({root,put,commit})=>{
 const base='data/confirmatory/full-engine-v2';
 // A window whose s21 is 31-dic: its evening close is collected on 1-ene UTC and filed in 2027-01.
 const late=[...window.slice(0,3),...window.slice(4),'2026-12-31'];
 assert.equal(late.length,22);
 late.slice(1).forEach((day,i)=>{
  const collected=day==='2026-12-31'?'2027-01-01T03:00:00Z':day+'T22:00:00Z';
  const snapshot={schema_version:1,requested_as_of:day,price_as_of:day,collection_mode:'current',
   collected_at:collected,assets:['SPY','AAA'].map(symbol=>({symbol,currency:'USD',price_date:day,
    quote:{date:day,close:future(symbol,i+1)}}))};
  put('data/snapshots/'+collected.slice(0,7)+'/'+collected.replace(/[-:]/g,'').replace('Z','000000Z')+'.json',
   JSON.stringify(snapshot));
  commit(new Date(Date.parse(collected)+600000).toISOString());
 });
 put(base+'/exchange-sessions/'+monthCut+'.json',JSON.stringify({...monthlySessions,sessions:late}));
 for(const symbol of ['AAA','SPY'])
  put(base+'/cashflow-evidence/'+monthCut+'/'+symbol+'.json',
   JSON.stringify({...monthlyIssuer[symbol],coverage_end:'2026-12-31'}));
 commit();
 const row=auditMonthlyAccount(root,monthlyOrigin());
 assert.equal(row.status,'complete',JSON.stringify(row.blockers));
 assert.equal(row.observed_sessions,21);
}));
test('only origins of the activated cohort from the first eligible cut enter the harm series',()=>{
 const model='c'.repeat(64);
 const activation={first_eligible_cut:'2027-01-29',code_cohort:{model_sha256:model}};
 const at=(cut,sha=model)=>({cut,evidence:{model_sha256:sha}});
 assert.deepEqual(harmMonitorEligibility(null,at('2027-01-29')),
  {harm_monitor_eligible:false,eligibility_blockers:['activation-not-recorded']});
 // The capture that verifies the blocker on 31-dic is never pooled.
 assert.deepEqual(harmMonitorEligibility(activation,at('2026-12-31')).eligibility_blockers,
  ['before-first-eligible-cut']);
 assert.deepEqual(harmMonitorEligibility(activation,at('2027-02-26','d'.repeat(64))).eligibility_blockers,
  ['different-code-cohort']);
 assert.deepEqual(harmMonitorEligibility(activation,at('2027-01-29',null)).eligibility_blockers,
  ['different-code-cohort']);
 assert.deepEqual(harmMonitorEligibility({...activation,first_eligible_cut:null},at('2027-01-29'))
  .eligibility_blockers,['before-first-eligible-cut']);
 for(const cut of ['2027-01-29','2027-02-26'])
  assert.deepEqual(harmMonitorEligibility(activation,at(cut)),
   {harm_monitor_eligible:true,eligibility_blockers:[]});
});

// Close amendment of the account, 24-dic-2026: a session or an instrument without a
// first-published close takes the close of the stamped month-end history.
const second=entries=>new Map(entries.map(([day,symbol,close])=>
 [day+'|'+symbol,{close,capture_cut:'2026-12-31',market_sha256:'c'.repeat(64)}]));
test('a session without a snapshot takes the second source and keeps the account value',()=>{
 const full=runMonthlyAccount(buildMonthlyAccount(month(monthlyOrigin())));
 const gap=monthlyDaily().filter(row=>row.path!==window[7]);
 const filled=runMonthlyAccount(buildMonthlyAccount(month(monthlyOrigin(),{daily:gap,
  secondSource:second([[window[7],'SPY',future('SPY',7)],[window[7],'AAA',future('AAA',7)]])})));
 assert.equal(filled.status,'complete',JSON.stringify(filled.issues));
 assert.equal(filled.monthly_value,full.monthly_value);
 const built=buildMonthlyAccount(month(monthlyOrigin(),{daily:gap,
  secondSource:second([[window[7],'SPY',future('SPY',7)],[window[7],'AAA',future('AAA',7)]])}));
 assert.deepEqual(built.candidate.sourceManifest.second_source_closes.map(x=>x.date+'|'+x.symbol),
  [window[7]+'|SPY',window[7]+'|AAA']);
 assert.equal(built.candidate.sourceManifest.daily_first_publications.length,20);
 // Without the close of every instrument the session still blocks the account.
 assert.throws(()=>buildMonthlyAccount(month(monthlyOrigin(),{daily:gap,
  secondSource:second([[window[7],'SPY',future('SPY',7)]])})),/lacks its original first-published close/);
 // An eligible snapshot of that evening published after the next open still blocks it.
 const late=monthlyDaily().map(row=>row.path!==window[7]?row:
  {...row,publication:{...row.publication,committed_at:window[8]+'T15:00:00Z'}});
 assert.throws(()=>buildMonthlyAccount(month(monthlyOrigin(),{daily:late,
  secondSource:second([[window[7],'SPY',future('SPY',7)],[window[7],'AAA',future('AAA',7)]])})),
  /not verified before the conservative next opening/);
});
test('a stale quote takes the second source, which never replaces a first-published close',()=>{
 const stale=monthlyDaily().map(row=>{
  if(row.path!==window[9])return row;
  const snapshot=JSON.parse(row.bytes);
  const aaa=snapshot.assets.find(a=>a.symbol==='AAA');
  aaa.price_date=aaa.quote.date=window[8];
  const bytes=Buffer.from(JSON.stringify(snapshot));
  return {...row,snapshot,bytes,source_sha256:sha(bytes)};
 });
 assert.throws(()=>buildMonthlyAccount(month(monthlyOrigin(),{daily:stale})),
  /first-published close is missing for AAA/);
 const full=runMonthlyAccount(buildMonthlyAccount(month(monthlyOrigin())));
 const filled=runMonthlyAccount(buildMonthlyAccount(month(monthlyOrigin(),{daily:stale,
  secondSource:second([[window[9],'AAA',future('AAA',9)]])})));
 assert.equal(filled.monthly_value,full.monthly_value);
 assert.throws(()=>buildMonthlyAccount(month(monthlyOrigin(),{secondSource:second([[window[9],'SPY',1]])})),
  /second-source close was recorded where a first-published close exists for SPY/);
});
function putSecondCapture(put,{history,splits={},generated='2026-12-31T22:10:00Z',tamper=false,cut='2026-12-31'}){
 const base='data/confirmatory/full-engine-v2';
 const market={generated_at:generated,price_as_of:'2026-12-31',assets:Object.entries(history).map(([symbol,rows])=>
  ({symbol,currency:'USD',splits:splits[symbol]||[],history:Object.entries(rows).map(([date,close])=>({date,close}))}))};
 const raw=Buffer.from(JSON.stringify(market));
 put(base+'/inputs/2026-12-31.market.json.gz',gzipSync(raw));
 put(base+'/origins/2026-12-31.json.gz',gzipSync(Buffer.from(JSON.stringify({cut,
  input_market_archive:'inputs/2026-12-31.market.json.gz',
  evidence:{market_sha256:tamper?'0'.repeat(64):sha(raw)}}))));
 return sha(raw);
}
function secondRecord(rows,marketSha){
 return JSON.stringify({schema:'account-second-source-closes-v1',cut:monthCut,missing:[],
  closes:rows.map(([date,symbol,close])=>({date,symbol,close,capture_cut:'2026-12-31',market_sha256:marketSha}))});
}
function secondSourceRepo(body){
 return withRepo(({root,put,commit,archiveDays})=>{
  const base='data/confirmatory/full-engine-v2';
  archiveDays(window[7]);
  put(base+'/exchange-sessions/'+monthCut+'.json',JSON.stringify(monthlySessions));
  for(const symbol of ['AAA','SPY'])
   put(base+'/cashflow-evidence/'+monthCut+'/'+symbol+'.json',JSON.stringify(monthlyIssuer[symbol]));
  body({root,put,commit,base});
 });
}
test('the audit recomputes each second-source close from the archived month-end history',()=>secondSourceRepo(
 ({root,put,commit,base})=>{
  // AAA split 2-for-1 after the session: the history states it per later share.
  const marketSha=putSecondCapture(put,{history:{SPY:{[window[7]]:future('SPY',7)},AAA:{[window[7]]:future('AAA',7)/2}},
   splits:{AAA:[{date:'2026-12-30',ratio:2}]}});
  put(base+'/close-evidence/'+monthCut+'.json',
   secondRecord([[window[7],'SPY',future('SPY',7)],[window[7],'AAA',(future('AAA',7)/2)*2]],marketSha));
  commit();
  const row=auditMonthlyAccount(root,monthlyOrigin());
  assert.equal(row.status,'complete',JSON.stringify(row.blockers));
  assert.equal((row.observed_sessions),20);
  assert.equal(row.second_source_closes,2);
  assert.equal(row.monthly_value,runMonthlyAccount(buildMonthlyAccount(month(monthlyOrigin()))).monthly_value);
 }));
test('a second-source close the archive does not reproduce blocks only its origin',()=>{
 for(const variant of ['close','hash','split-after-collection','capture-cut']){
  secondSourceRepo(({root,put,commit,base})=>{
   const history={SPY:{[window[7]]:future('SPY',7)},AAA:{[window[7]]:future('AAA',7)}};
   const marketSha=putSecondCapture(put,{history,tamper:variant==='hash',
    cut:variant==='capture-cut'?'2026-12-30':'2026-12-31',
    splits:variant==='split-after-collection'?{AAA:[{date:'2027-01-04',ratio:2}]}:{}});
   const aaa=variant==='close'?future('AAA',7)+1:variant==='split-after-collection'?future('AAA',7)*2:future('AAA',7);
   put(base+'/close-evidence/'+monthCut+'.json',
    secondRecord([[window[7],'SPY',future('SPY',7)],[window[7],'AAA',aaa]],marketSha));
   commit();
   const row=auditMonthlyAccount(root,monthlyOrigin());
   assert.equal(row.status,'blocked-account-reconciliation',variant);
   assert.match(row.blockers.join(' '),{hash:/does not reproduce its capture/,'capture-cut':/names another cut/}[variant]||
    /not in the history archived/,variant);
  });
 }
 assert.throws(()=>verifySecondSourceCloses('.',{schema:'other',cut:monthCut,closes:[],missing:[]},monthCut),
  /Invalid second-source close record/);
 assert.throws(()=>verifySecondSourceCloses('.',JSON.parse(secondRecord([['2026-12-07','SPY',1]],'c'.repeat(64)).replace(
  '"capture_cut":"2026-12-31"','"capture_cut":"2027-01-29"')),monthCut),/Invalid second-source close for SPY/);
});
