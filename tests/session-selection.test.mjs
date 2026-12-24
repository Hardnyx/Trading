import test from 'node:test';
import assert from 'node:assert/strict';
import {prepareComposition,validWeights,reconcileStarts} from '../dist/assets/js/composer.mjs?v=0.35.0';
import {expectedGross,withoutSampleLuck,selectWithoutSampleLuck,reconcileSession} from '../dist/assets/js/session-selection.mjs?v=0.35.0';
import {selectReliableCandidate} from '../dist/assets/js/reliable-selection.mjs?v=0.35.0';
import {MODEL_VARIANTS,variantInputs} from '../dist/assets/js/robust-core.mjs?v=0.35.0';
import {generatePaths,evaluatePaths} from '../dist/assets/js/path-model.mjs?v=0.35.0';
import {DECISION_EXPERIMENT_SEEDS} from '../dist/assets/js/robust-decision.mjs?v=0.35.0';
import {signalSourceHashes} from '../scripts/signal_ledger.mjs';

const cut='2026-10-23';
// Deterministic returns with a given daily volatility.
const fund=(symbol,sector,daily,phase,extra)=>{
  let close=100;
  const history=Array.from({length:520},(_,k)=>{
    close*=Math.exp(daily*Math.sqrt(2)*Math.sin(k*(1.3+phase)+phase));
    return {date:new Date(Date.parse(cut+'T12:00:00Z')-(519-k)*86400000).toISOString().slice(0,10),close,adj_close:close,volume:1e6};
  });
  return {symbol,name:symbol,type:'etf',sector,history,price:history.at(-1).close,price_date:cut,dividend_per_share:0,...extra};
};
const bond=(yieldToMaturity,duration)=>({bond_profile:{date:cut,yieldToMaturity,duration,expenseRatio:0}});
const market=()=>({price_as_of:cut,generated_at:cut+'T23:00:00Z',macro:[{id:'DGS3MO',date:cut,value:4}],assets:[
  fund('SPY','Mercado EE. UU.',.011,.2,{}),
  fund('IEF','Treasuries intermedios',.0025,.7,bond(.045,3)),
  fund('SHY','Treasuries cortos',.0006,1.1,bond(.045,1))]});
const settings=horizon=>({seed:19,horizon,volatilityMode:'ewma',
  assetAssumptions:{SPY:{expectedReturn:.06,uncertainty:.06},XLK:{expectedReturn:.06,uncertainty:.06}},
  account:{enabled:true,cash:100000,positions:[]},execution:{minBenefit:100,spreadBps:0,slippageBps:0}});
const prepared=horizon=>prepareComposition(market(),settings(horizon),{},{maxGlobal:1,maxTreasury:1,maxEquity:1});
const at=(x,mix)=>x.assets.map(a=>mix[a.symbol]||0), mean=a=>a.reduce((s,v)=>s+v,0)/a.length;
const sd=a=>{const m=mean(a);return Math.sqrt(a.reduce((s,v)=>s+(v-m)**2,0)/(a.length-1));};

test('the expected return used as control is the one the simulator draws',()=>{
  for(const horizon of [1,3]){
    const x=prepared(horizon),expected=expectedGross(x),sample=generatePaths(x,4000,4242,12),n=sample.steps+1;
    x.assets.forEach((a,i)=>{
      const last=Array.from({length:sample.paths},(_,p)=>sample.gross[i][p*n+n-1]),error=sd(last)/Math.sqrt(last.length);
      assert.ok(Math.abs(mean(last)-expected[i])<=4*error+1e-9,`${a.symbol} a ${horizon} años: ${mean(last)} frente a ${expected[i]}`);
    });
  }
});

test('subtracting the luck of the sample leaves the same expectation with far less noise',()=>{
  const x=prepared(1),expected=expectedGross(x),weights=at(x,{SPY:.4,IEF:.55,CASH:.05}),raw=[],steady=[];
  for(let seed=1;seed<=24;seed++){
    const sample=generatePaths(x,300,seed*7919,12),{pathUtilities}=evaluatePaths(weights,sample,{pathUtilities:true});
    raw.push(mean(pathUtilities));steady.push(mean(withoutSampleLuck(pathUtilities,weights,sample,expected)));
  }
  assert.ok(sd(steady)<sd(raw)/5,`${sd(steady)} frente a ${sd(raw)}`);
  assert.ok(Math.abs(mean(steady)-mean(raw))<4*sd(raw)/Math.sqrt(raw.length));
});

test('a volatile fund no longer wins because its sample was lucky',()=>{
  const snapshot=market(),wide={maxGlobal:1,maxFund:1,maxTreasury:1,maxEquity:1,maxSector:1,maxPosition:1,maxLossProbability:.7,cvarBudget:.4};
  snapshot.assets.push(fund('XLK','Tecnología',.018,.4,{}));
  const x=prepareComposition(snapshot,settings(1),{},wide),
    volatile=[{symbol:'XLK',weight:.35},{symbol:'CASH',weight:.65}],sound=[{symbol:'IEF',weight:.35},{symbol:'CASH',weight:.65}],
    // Which one is better under the worst model, on other and more paths.
    scores=MODEL_VARIANTS.map((variant,k)=>{
      const model=variantInputs(x,variant),sample=generatePaths(model,1500,97+k,12),expected=expectedGross(model);
      return [volatile,sound].map(mix=>{const weights=at(x,Object.fromEntries(mix.map(p=>[p.symbol,p.weight])));
        return mean(withoutSampleLuck(evaluatePaths(weights,sample,{pathUtilities:true}).pathUtilities,weights,sample,expected));});});
  assert.ok(Math.min(...scores.map(r=>r[1]))>Math.min(...scores.map(r=>r[0])));
  const symbols=r=>r.positions.map(p=>p.symbol).sort();
  assert.deepEqual(symbols(selectReliableCandidate(x,[volatile,sound],{paths:1000,validWeights})),['CASH','XLK']);
  assert.deepEqual(symbols(selectWithoutSampleLuck(x,[volatile,sound])),['CASH','IEF']);
});

test('the session keeps the registered limits and confirmation, and defers to the engine without candidates',()=>{
  const snapshot=market(),options=settings(1),rules={maxGlobal:.35,maxTreasury:.7},x=prepareComposition(snapshot,options,{},rules),
    pool=[[{symbol:'SPY',weight:.35},{symbol:'CASH',weight:.65}]],
    found=reconcileSession(snapshot,options,{},rules,[{status:'proposed',positions:pool[0],candidate_pool:pool,diagnostics:{}}]);
  assert.equal(found.status,'proposed');
  assert.ok(validWeights(at(x,Object.fromEntries(found.positions.map(p=>[p.symbol,p.weight]))),x));
  assert.equal(found.diagnostics.robustDecision.seed,DECISION_EXPERIMENT_SEEDS.confirmation);
  assert.equal(found.diagnostics.reliableSelection.method,'registered-pool-with-expected-return-control');
  const none=[{status:'infeasible',positions:[],candidate_pool:[]}];
  assert.deepEqual(reconcileSession(snapshot,options,{},rules,none),reconcileStarts(snapshot,options,{},rules,none));
});

test('the worker keeps the engine choice for the registered reference and discounts luck in the session',async()=>{
  const sent=[],previous=globalThis.self;
  globalThis.self={postMessage:message=>sent.push(message)};
  try{
    await import('../dist/assets/js/composer-worker.mjs?v=0.35.0');
    const pool=[[{symbol:'SPY',weight:.2},{symbol:'CASH',weight:.8}]],
      message={id:1,kind:'reconcile',snapshot:market(),settings:settings(1),overrides:{},rules:{maxGlobal:.35},
        proposals:[{status:'proposed',positions:pool[0],candidate_pool:pool,diagnostics:{}}]};
    for(const registered of [true,undefined])globalThis.self.onmessage({data:{...message,registered}});
  }finally{globalThis.self=previous;}
  assert.deepEqual(sent.map(m=>m.error),[undefined,undefined]);
  assert.deepEqual(sent.map(m=>m.proposal.diagnostics.reliableSelection.method),
    ['all-models-finite-pool-with-independent-confirmation','registered-pool-with-expected-return-control']);
});

test('the engine that identifies the sealed forecasts does not import this rule',()=>{
  assert.equal(Object.keys(signalSourceHashes()).some(path=>path.includes('session-selection')),false);
});
