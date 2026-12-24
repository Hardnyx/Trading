import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,mkdirSync,readFileSync,writeFileSync,rmSync,existsSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {dirname,join,relative,resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
import {gunzipSync} from 'node:zlib';
import {
  monthEndSession,buildFullEngineCapture,preserveFullEngineCapture,
  recordBlockedMonthlyCapture,withinPostCloseWindow,onCutEvening,
  sourceHashMap,interfaceOnly,
} from '../scripts/capture_full_engine_origin.mjs';
import {prospectiveEligibility} from '../scripts/seal_forecast.mjs';
import {referenceRequest} from '../dist/assets/js/reference-preset.mjs?v=0.35.0';

const reg=JSON.parse(readFileSync(new URL('../docs/protocolo-confirmacion-integral-v2.json',import.meta.url)));
const cut='2026-11-30',generated='2026-11-30T22:00:00Z',issued='2026-11-30T23:00:00Z';
const market={price_as_of:cut,generated_at:generated,
  assets:[{symbol:'SPY',price_date:cut,history:[
    {date:'2026-11-27',close:100,adj_close:100},
    {date:cut,close:101,adj_close:101}]}],macro:[]};
const volatility={as_of:cut,source_market_generated_at:generated};
const request={settings:{asOf:cut,informationAsOf:cut,seed:20261024,account:{enabled:false}},
  overrides:{},rules:{}};
const proposal={as_of:cut,information_as_of:cut,calibration_end:cut,
  model_version:'0.35.0',status:'hold',positions:[{symbol:'CASH',weight:1}],
  trade_plan:{orders:[],total:0},settings:{informationAsOf:cut,seed:20261024},
  metrics:{meanReturn:.03,p05:-.1,p95:.2}};
const sourceHashes=Object.fromEntries(Array.from({length:35},(_,i)=>
  ['dist/assets/js/model-'+i+'.mjs','a'.repeat(64)]));
function bundle(){
  return buildFullEngineCapture({market,volatility,
    marketBytes:Buffer.from(JSON.stringify(market)),volatilityBytes:Buffer.from(JSON.stringify(volatility)),
    proposal,request,issuedAt:issued,sourceHashes,registration:reg});
}
test('only the last exchange session of a month qualifies as a cut',()=>{
  assert.equal(monthEndSession('2026-11-30'),true);
  assert.equal(monthEndSession('2026-11-27'),false);
  assert.equal(monthEndSession('2026-11-29'),false);
  // 1-jan-2027 is a holiday in the next month; 31-dec-2026 stays the cut.
  assert.equal(monthEndSession('2026-12-31'),true);
  // Memorial Day 2027 is the last weekday of May; the May cut is the Friday before.
  assert.equal(monthEndSession('2027-05-31'),false);
  assert.equal(monthEndSession('2027-05-28'),true);
  // Good Friday 2029 is the last weekday of March; observed Good Friday 2024 as well.
  assert.equal(monthEndSession('2029-03-30'),false);
  assert.equal(monthEndSession('2029-03-29'),true);
  assert.equal(monthEndSession('2024-03-28'),true);
  // New Year's Day 2028 falls on a Saturday; 31-dec-2027 ends the year and stays open.
  assert.equal(monthEndSession('2027-12-31'),true);
  assert.throws(()=>monthEndSession('2026-02-30'),/Invalid calendar date/);
  assert.throws(()=>monthEndSession('2021-12-31'),/starts in 2022/);
});
test('first original archive binds the proposal to model, policy and raw inputs',()=>{
  const result=bundle(),r=result.candidate;
  assert.equal(r.cut,cut);
  assert.equal(r.issued_at,issued);
  assert.equal(r.full_engine_confirmatory_eligible,false);
  assert.equal(r.forecast_scope.includes('not certified'),true);
  assert.equal(r.evidence.model_sha256.length,64);
  assert.equal(r.evidence.forecast_sha256.length,64);
  assert.equal(JSON.parse(r.proposal_json).metrics.meanReturn,.03);
  assert.equal(JSON.parse(gunzipSync(result.marketArchiveBytes)).generated_at,generated);
});
test('future inputs and backdated or mismatched proposals are rejected before archive',()=>{
  const laterMarket={...market,generated_at:'2026-12-01T01:00:00Z'};
  assert.throws(()=>buildFullEngineCapture({market:laterMarket,volatility,
    marketBytes:Buffer.from(JSON.stringify(laterMarket)),volatilityBytes:Buffer.from(JSON.stringify(volatility)),
    proposal,request,issuedAt:issued,sourceHashes,registration:reg}),/post-close/);
  const oldProposal={...proposal,calibration_end:'2026-12-01'};
  assert.throws(()=>buildFullEngineCapture({market,volatility,
    marketBytes:Buffer.from(JSON.stringify(market)),volatilityBytes:Buffer.from(JSON.stringify(volatility)),
    proposal:oldProposal,request,issuedAt:issued,sourceHashes,registration:reg}),/calibrated/);
  const earlyRequest={...request,settings:{...request.settings,informationAsOf:'2026-12-01'}};
  assert.throws(()=>buildFullEngineCapture({market,volatility,
    marketBytes:Buffer.from(JSON.stringify(market)),volatilityBytes:Buffer.from(JSON.stringify(volatility)),
    proposal,request:earlyRequest,issuedAt:issued,sourceHashes,registration:reg}),/Reference request/);
});
test('first capture bytes are immutable and a second origin in same month is rejected',()=>{
  const root=mkdtempSync(join(tmpdir(),'trading-origin-'));
  try{
    const data=bundle(),first=preserveFullEngineCapture(root,data);
    assert.equal(first.created,true);
    const second=preserveFullEngineCapture(root,data);
    assert.equal(second.created,false);
    assert.ok(existsSync(resolve(root,first.origin)));
    const changed=bundle();
    changed.candidate.evidence.forecast_sha256='b'.repeat(64);
    assert.throws(()=>preserveFullEngineCapture(root,changed),/Immutable full-engine archive differs/);
    const duplicate=bundle();
    duplicate.candidate.cut='2026-11-27';
    assert.throws(()=>preserveFullEngineCapture(root,duplicate),/already exists/);
  }finally{rmSync(root,{recursive:true,force:true});}
});

test('failed month-end proposals leave an immutable non-confirmatory attempt',()=>{
  const root=mkdtempSync(join(tmpdir(),'trading-blocked-origin-'));
  try{
    const args={root,market,volatility,marketBytes:Buffer.from(JSON.stringify(market)),
      volatilityBytes:Buffer.from(JSON.stringify(volatility)),issuedAt:issued,
      stage:'daily-origin-seal',reason:'Cannot seal a probability forecast without feasible model'};
    const first=recordBlockedMonthlyCapture(args);
    assert.equal(first.status,'blocked-attempt-recorded');
    const archived=JSON.parse(readFileSync(resolve(root,first.path),'utf8'));
    assert.equal(archived.original_full_engine_forecast_created,false);
    assert.equal(archived.full_engine_confirmatory_eligible,false);
    assert.equal(archived.future_outcomes,null);
    assert.equal(archived.market_sha256.length,64);
    assert.equal(gunzipSync(readFileSync(resolve(root,
      'data/confirmatory/full-engine-v2',archived.market_archive))).toString('utf8'),
      JSON.stringify(market));
    assert.equal(gunzipSync(readFileSync(resolve(root,
      'data/confirmatory/full-engine-v2',archived.volatility_archive))).toString('utf8'),
      JSON.stringify(volatility));
    const second=recordBlockedMonthlyCapture({...args,reason:'A later diagnostic failure'});
    assert.equal(second.status,'already-recorded');
    assert.deepEqual(JSON.parse(readFileSync(resolve(root,first.path),'utf8')),archived);
    const originalArchive=resolve(root,'data/confirmatory/full-engine-v2',
      archived.market_archive);
    const originalBytes=readFileSync(originalArchive);
    const changedBytes=Buffer.from(originalBytes);
    changedBytes[changedBytes.length-1]^=1;
    writeFileSync(originalArchive,changedBytes);
    assert.throws(()=>recordBlockedMonthlyCapture(args));
    writeFileSync(originalArchive,originalBytes);
    const genuine=preserveFullEngineCapture(root,bundle());
    assert.equal(genuine.created,true);
    assert.throws(()=>recordBlockedMonthlyCapture(args),/already exists/);
  }finally{rmSync(root,{recursive:true,force:true});}
});

test('blocked attempts reject future or unregistered capture inputs',()=>{
  const root=mkdtempSync(join(tmpdir(),'trading-blocked-invalid-'));
  try{
    const args={root,market,volatility,marketBytes:Buffer.from(JSON.stringify(market)),
      volatilityBytes:Buffer.from(JSON.stringify(volatility)),issuedAt:issued,
      stage:'monthly-full-engine-capture',reason:'Missing eligible order'};
    assert.equal(recordBlockedMonthlyCapture({...args,market:{...market,price_as_of:'2026-11-27'}}).status,'not-month-end');
    assert.throws(()=>recordBlockedMonthlyCapture({...args,issuedAt:'2026-12-01T23:00:00Z'}),/post-close/);
    assert.throws(()=>recordBlockedMonthlyCapture({...args,issuedAt:'2026-11-30T19:00:00Z'}),/post-close/);
    assert.throws(()=>recordBlockedMonthlyCapture({...args,issuedAt:'2026-12-01T14:30:00Z'}),/post-close/);
    assert.throws(()=>recordBlockedMonthlyCapture({...args,marketBytes:Buffer.from('{}')}),/do not match/);
    assert.throws(()=>recordBlockedMonthlyCapture({...args,stage:'fake-success'}),/Unknown/);
    assert.deepEqual(existsSync(resolve(root,'data/confirmatory/full-engine-v2/attempts')),false);
  }finally{rmSync(root,{recursive:true,force:true});}
});

test('a month whose last weekday is a holiday keeps its last session as the cut',()=>{
  const root=mkdtempSync(join(tmpdir(),'trading-holiday-month-'));
  try{
    // 31-may-2027 is Memorial Day: the evening of Friday 28-may is the May capture.
    const may='2027-05-28',evening='2027-05-28T21:30:00Z',issue='2027-05-28T22:10:00Z',
      m={...market,price_as_of:may,generated_at:evening,assets:[{symbol:'SPY',price_date:may,
        history:[{date:'2027-05-27',close:100,adj_close:100},{date:may,close:101,adj_close:101}]}]},
      v={as_of:may,source_market_generated_at:evening},
      args={root,market:m,volatility:v,marketBytes:Buffer.from(JSON.stringify(m)),
        volatilityBytes:Buffer.from(JSON.stringify(v)),issuedAt:issue,
        stage:'monthly-full-engine-capture',reason:'Missing eligible order'};
    const recorded=recordBlockedMonthlyCapture(args);
    assert.equal(recorded.status,'blocked-attempt-recorded');
    assert.equal(recorded.path,'data/confirmatory/full-engine-v2/attempts/2027-05-28.json');
    const thursday={...m,price_as_of:'2027-05-27'};
    assert.equal(recordBlockedMonthlyCapture({...args,market:thursday,
      marketBytes:Buffer.from(JSON.stringify(thursday))}).status,'not-month-end');
  }finally{rmSync(root,{recursive:true,force:true});}
});

const windowCases=JSON.parse(readFileSync(new URL('./post-close-window-cases.json',import.meta.url))).cases;
test('monthly clocks: issue window to the next open, market on the cut evening',()=>{
  for(const row of windowCases){
    const label=row.cut+' '+row.instant+' '+row.note;
    assert.equal(withinPostCloseWindow(row.cut,row.instant),row.inside,label);
    assert.equal(onCutEvening(row.cut,row.instant),row.cut_evening,label);
  }
  assert.throws(()=>withinPostCloseWindow('2026-11-30','2026-12-01T12:00:00'),/timezone-aware/);
  assert.throws(()=>onCutEvening('2026-11-30','2026-11-30T22:00:00'),/timezone-aware/);
});
test('the monthly issue window equals the daily seal window minute by minute',()=>{
  for(const cut of ['2026-11-30','2026-12-31','2027-01-29','2026-10-30']){
    const start=Date.parse(cut+'T12:00:00Z');
    for(let minute=0;minute<5*24*60;minute+=7){
      const instant=new Date(start+minute*60000).toISOString();
      assert.equal(withinPostCloseWindow(cut,instant),
        prospectiveEligibility({price_as_of:cut,generated_at:instant},instant).eligible,
        cut+' '+instant);
    }
  }
});
test('inside the window, only a cut-evening snapshot keeps the information date at the cut',()=>{
  // The refresh dates requested_as_of by the New York day of collection and
  // the reference request inherits it; the cohort requires the cut.
  const day=new Intl.DateTimeFormat('en-CA',{timeZone:'America/New_York'});
  for(const cut of ['2026-11-30','2026-12-31','2027-01-29','2027-07-30']){
    const start=Date.parse(cut+'T12:00:00Z');
    for(let minute=0;minute<5*24*60;minute+=11){
      const instant=new Date(start+minute*60000).toISOString();
      if(!withinPostCloseWindow(cut,instant))continue;
      const snapshot={price_as_of:cut,generated_at:instant,
        requested_as_of:day.format(new Date(instant)),assets:[],macro:[]};
      assert.equal(referenceRequest(snapshot).settings.informationAsOf===cut,
        onCutEvening(cut,instant),cut+' '+instant);
    }
  }
});
test('a next-morning refresh leaves only a receipt; a cut-evening one may issue until the open',()=>{
  // November 2026: the refresh for the 30-nov close collected at 07:04 and
  // issued at 07:06 New York on 1-dec. Same clocks, synthetic values.
  const late='2026-12-01T12:04:04.106416+00:00',issue='2026-12-01T12:06:58.984Z';
  const lateMarket={...market,generated_at:late,requested_as_of:'2026-12-01'},
    lateVolatility={...volatility,source_market_generated_at:late};
  const lateArgs={market:lateMarket,volatility:lateVolatility,
    marketBytes:Buffer.from(JSON.stringify(lateMarket)),
    volatilityBytes:Buffer.from(JSON.stringify(lateVolatility)),
    proposal,request,sourceHashes,registration:reg};
  assert.equal(referenceRequest(lateMarket).settings.informationAsOf,'2026-12-01');
  assert.throws(()=>buildFullEngineCapture({...lateArgs,issuedAt:issue}),/cut evening/);
  // Collected at 23:50 New York on the cut day, issued after midnight.
  const evening='2026-12-01T04:50:00Z',afterMidnight='2026-12-01T05:20:00Z';
  const eveningMarket={...market,generated_at:evening},
    eveningVolatility={...volatility,source_market_generated_at:evening};
  const args={market:eveningMarket,volatility:eveningVolatility,
    marketBytes:Buffer.from(JSON.stringify(eveningMarket)),
    volatilityBytes:Buffer.from(JSON.stringify(eveningVolatility)),
    proposal,request,sourceHashes,registration:reg};
  const capture=buildFullEngineCapture({...args,issuedAt:afterMidnight}).candidate;
  assert.equal(capture.issued_at,afterMidnight);
  assert.equal(capture.market_collected_at,evening);
  assert.equal(capture.full_engine_confirmatory_eligible,false);
  assert.throws(()=>buildFullEngineCapture({...args,issuedAt:'2026-12-01T14:30:00Z'}),/post-close/);
  assert.throws(()=>buildFullEngineCapture({...args,issuedAt:'2026-12-01T04:40:00Z'}),/post-close/);
  const preClose={...market,generated_at:'2026-11-30T20:30:00Z'},
    preCloseVolatility={...volatility,source_market_generated_at:'2026-11-30T20:30:00Z'};
  assert.throws(()=>buildFullEngineCapture({...args,market:preClose,volatility:preCloseVolatility,
    marketBytes:Buffer.from(JSON.stringify(preClose)),
    volatilityBytes:Buffer.from(JSON.stringify(preCloseVolatility)),issuedAt:issued}),/cut evening/);
  const root=mkdtempSync(join(tmpdir(),'trading-late-attempt-')),
    openRoot=mkdtempSync(join(tmpdir(),'trading-open-attempt-'));
  try{
    const result=recordBlockedMonthlyCapture({root,market:lateMarket,volatility:lateVolatility,
      marketBytes:lateArgs.marketBytes,volatilityBytes:lateArgs.volatilityBytes,issuedAt:issue,
      stage:'monthly-full-engine-capture',reason:'Monthly market capture was not collected after the close on the cut evening'});
    assert.equal(result.status,'blocked-attempt-recorded');
    const record=JSON.parse(readFileSync(resolve(root,result.path),'utf8'));
    assert.equal(record.issued_at,issue);
    assert.equal(record.market_collected_at,late);
    assert.equal(record.original_full_engine_forecast_created,false);
    assert.equal(record.eligible_full_engine_cuts_added,0);
    assert.throws(()=>recordBlockedMonthlyCapture({root:openRoot,
      market:lateMarket,volatility:lateVolatility,marketBytes:lateArgs.marketBytes,
      volatilityBytes:lateArgs.volatilityBytes,issuedAt:'2026-12-01T14:30:00Z',
      stage:'monthly-full-engine-capture',reason:'after the open'}),/post-close/);
    assert.equal(existsSync(resolve(openRoot,'data/confirmatory/full-engine-v2/attempts')),false);
  }finally{
    rmSync(root,{recursive:true,force:true});
    rmSync(openRoot,{recursive:true,force:true});
  }
});
test('interface-only modules stay out of the code cohort',()=>{
  const root=mkdtempSync(join(tmpdir(),'trading-cohort-'));
  const put=(path,text)=>{
    mkdirSync(dirname(resolve(root,path)),{recursive:true});
    writeFileSync(resolve(root,path),text);
  };
  try{
    put('scripts/seal_forecast.mjs','seal');
    put('scripts/capture_full_engine_origin.mjs','capture');
    put('dist/assets/js/composer.mjs','engine');
    put('dist/assets/js/app.mjs','app');
    put('dist/assets/js/ui/views.mjs','views');
    put('dist/assets/js/ui/nested/panel.mjs','panel');
    const before=sourceHashMap(root);
    assert.deepEqual(Object.keys(before),['dist/assets/js/composer.mjs',
      'scripts/capture_full_engine_origin.mjs','scripts/seal_forecast.mjs']);
    put('dist/assets/js/app.mjs','app changed');
    put('dist/assets/js/ui/views.mjs','views changed');
    put('dist/assets/js/ui/added.mjs','new view');
    assert.deepEqual(sourceHashMap(root),before);
    put('dist/assets/js/composer.mjs','engine changed');
    assert.notDeepEqual(sourceHashMap(root),before);
    put('dist/assets/js/composer.mjs','engine');
    put('dist/assets/js/added-model.mjs','new engine module');
    assert.deepEqual(Object.keys(sourceHashMap(root)).length,4);
  }finally{
    rmSync(root,{recursive:true,force:true});
  }
  for(const path of ['dist/assets/js/ui/views.mjs','dist/assets/js/app.mjs'])
    assert.throws(()=>buildFullEngineCapture({market,volatility,
      marketBytes:Buffer.from(JSON.stringify(market)),
      volatilityBytes:Buffer.from(JSON.stringify(volatility)),proposal,request,issuedAt:issued,
      sourceHashes:{...sourceHashes,[path]:'b'.repeat(64)},registration:reg}),
    /interface files in the code cohort/);
});
test('the capture loads no interface module and imports nothing at run time',()=>{
  // Excluding interface modules is safe only while the capture never loads
  // them. A dynamic import or a worker would hide modules from this walk.
  const repo=fileURLToPath(new URL('..',import.meta.url)),
    seen=new Set(),pending=['scripts/capture_full_engine_origin.mjs','scripts/seal_forecast.mjs'];
  while(pending.length){
    const file=pending.pop();
    if(seen.has(file))continue;
    seen.add(file);
    const text=readFileSync(resolve(repo,file),'utf8');
    assert.doesNotMatch(text,/\bimport\s*\(|\bnew\s+Worker\s*\(|\bimportScripts\s*\(/,
      file+' loads code at run time');
    for(const m of text.matchAll(
      /(?:^|[;\s])(?:import|export)\s[^'"]*?[\s}*]from\s*['"]([^'"]+)['"]|(?:^|[;\s])import\s*['"]([^'"]+)['"]/g)){
      const spec=(m[1]||m[2]).replace(/\?.*$/,'');
      if(spec.startsWith('node:'))continue;
      assert.ok(spec.startsWith('.'),file+' imports a package: '+spec);
      pending.push(relative(repo,resolve(dirname(resolve(repo,file)),spec)).replaceAll('\\','/'));
    }
  }
  const loaded=[...seen].sort(),cohort=sourceHashMap();
  assert.ok(loaded.length>=20,'the walk found the engine modules');
  assert.deepEqual(loaded.filter(interfaceOnly),[]);
  assert.deepEqual(loaded.filter(path=>!(path in cohort)),[]);
});
