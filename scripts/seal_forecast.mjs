/**
 * Immutable daily prospective origin, using the first archived market cut.
 * This never calls an order API and does not report real forecasting skill.
 */
import { readFileSync, existsSync, mkdirSync, writeFileSync, readdirSync } from "node:fs";
import { createHash } from "node:crypto";
import { resolve, join, dirname } from "node:path";
import { composeMultiStart } from "../dist/assets/js/composer.mjs?v=0.35.0";
import { referenceRequest } from "../dist/assets/js/reference-preset.mjs?v=0.35.0";
import { adjustedReturn } from "../dist/assets/js/factors.mjs?v=0.35.0";
import { reconcilePortfolioDistributions } from "../dist/assets/js/distribution-ledger.mjs?v=0.35.0";
import { captureMonthlyProposal, recordBlockedMonthlyCapture } from "./capture_full_engine_origin.mjs";

export function nextSessionStart(cutDate){
  if(!/^\d{4}-\d{2}-\d{2}$/.test(cutDate))throw Error("Invalid market cut");
  let day=new Date(cutDate+"T12:00:00Z");
  do day.setUTCDate(day.getUTCDate()+1);
  while([0,6].includes(day.getUTCDay()));
  return day.toISOString().slice(0,10);
}
function newYorkParts(value) {
  const x=Object.fromEntries(new Intl.DateTimeFormat("en-US",{
    timeZone:"America/New_York",year:"numeric",month:"2-digit",day:"2-digit",
    hour:"2-digit",minute:"2-digit",hourCycle:"h23"
  }).formatToParts(new Date(value)).map(p=>[p.type,p.value]));
  return {date:x.year+"-"+x.month+"-"+x.day,
          minutes:Number(x.hour)*60+Number(x.minute)};
}
export function prospectiveEligibility(snapshot, issuedAt){
  const now=new Date(issuedAt), collected=new Date(snapshot.generated_at);
  if(!Number.isFinite(now.getTime()) || !Number.isFinite(collected.getTime()) ||
     collected>now || !snapshot.price_as_of)
    return {eligible:false,reason:"Snapshot not captured before issuance"};
  const date=newYorkParts(issuedAt), next=nextSessionStart(snapshot.price_as_of);
  // An original close must be observed before sealing it; do not accept
  // replayed October prices as if known before the next market session.
  if(date.date<snapshot.price_as_of ||
     (date.date===snapshot.price_as_of && date.minutes<16*60) ||
     date.date>next ||
     (date.date===next && date.minutes>=9*60+30))
    return {eligible:false,reason:"Issuer is outside first subsequent NYSE opening"};
  return {eligible:true,reason:"Original-close-to-next-session-window",
          next_session_start_estimate:next+"T09:30 America/New_York",
          warning:"Weekday calendar is conservative and does not certify exchange holidays."};
}
function hash(bytes){return createHash("sha256").update(bytes).digest("hex")}
export function buildSealedOrigin(snapshot, volatility, marketBytes, volatilityBytes,
                                  now,search={candidates:300,paths:600,finalPaths:3000},
                                  onComputed=null){
  const state=prospectiveEligibility(snapshot,now);
  if(!state.eligible)throw Error("Nonprospective origin: "+state.reason);
  if(volatility.as_of!==snapshot.price_as_of ||
     volatility.source_market_generated_at!==snapshot.generated_at)
    throw Error("Market snapshot and GJR calibration are not same original cut");
  const preset=referenceRequest({...snapshot,volatility});
  const model=composeMultiStart(snapshot,preset.settings,preset.overrides,
                               preset.rules,search);
  if(onComputed)onComputed(model,preset);
  const issueDate=newYorkParts(now).date;
  const maturity=new Date(snapshot.price_as_of+"T12:00:00Z");
  maturity.setUTCFullYear(maturity.getUTCFullYear()+1);
  return {
    schema_version:2,
    origin_type:"first-capture-forward-shadow-no-trading",
    research_only:true,
    issued_at:now,
    issue_ny_date:issueDate,
    original_price_as_of:snapshot.price_as_of,
    market_collected_at:snapshot.generated_at,
    maturity_date:maturity.toISOString().slice(0,10),
    eligibility:state,
    market_sha256:hash(marketBytes),
    volatility_sha256:hash(volatilityBytes),
    engine_version:model.model_version,
    model_settings:{horizon:1,seed:preset.settings.seed,
                    volatility_mode:preset.settings.volatilityMode,
                    mandate:preset.settings.mandate,
                    capital:preset.settings.capital,
                    initial_cost:model.trade_plan?.total??null},
    model_status:model.status,
    positions:model.positions||[],
    forecast:model.metrics ? {
      expected_return:model.metrics.meanReturn,
      median_return:model.metrics.medianReturn,
      p05:model.metrics.p05,p95:model.metrics.p95,
      probability_loss:model.metrics.lossProbability,
      simulated_cvar95:model.metrics.cvar95,
    }:null,
    note:"This is a sealed prior forecast, not proven predictive skill. It may never be silently altered by newer API data.",
  };
}
export function maturityCheck(origin,market){
  if(market.price_as_of<origin.maturity_date)return {status:"immature"};
  const relevant=(origin.positions||[]).filter(p=>p.weight>0&&p.symbol!=="CASH");
  const policy=origin.model_settings?.mandate;
  if(policy?.cashYield>0 && (origin.positions||[]).some(p=>p.weight>0&&p.symbol==='CASH'))
    return {status:'unreconciled_cash_interest',warning:'Observed account interest is required; declared yield is not an outcome.'};
  if(!relevant.length)return {status:"mature_without_risky_positions",realized:0};
  const needsLedger=policy?.dividendPolicy==="cash" || (policy?.dividendWithholding||0)>0 || (policy?.cashYield||0)>0;
  // Fail closed before selecting a maturity session if there is no dividend
  // ledger at all. Ex-post adjusted prices alone cannot supply payment dates.
  if(needsLedger && relevant.some(p=>!market.assets.find(a=>a.symbol===p.symbol)?.distribution_index))
    return {status:"unreconciled_distributions",
      warning:"Missing distribution event index; no probability score assigned."};
  if(origin.schema_version===2 && !policy)
    return {status:"missing_cashflow_policy"};
  if(policy && ((policy.monthlyWithdrawal||0)>0 ||
     (policy.withdrawals||[]).some(r=>r.amount>0) ||
     (policy.referenceCurrency && policy.referenceCurrency!=="USD")))
    return {status:"unreconciled_flows_or_fx"};
  const assets=new Map(market.assets.map(a=>[a.symbol,a]));
  // A 12-month calendar maturity may fall on a Saturday, Sunday or holiday.
  // Select the FIRST observed common trading session on/after maturity.
  const first=assets.get(relevant[0].symbol);
  if(!first)return {status:"missing_delisted_or_unavailable_asset",
                     symbol:relevant[0].symbol};
  const common=(first.history||[]).map(row=>row.date)
    .filter(day=>day>=origin.maturity_date&&day<=market.price_as_of)
    .find(day=>relevant.every(p=>(assets.get(p.symbol)?.history||[])
      .some(row=>row.date===day)));
  if(!common)return {status:"awaiting_trading_session"};
  const reconciliation=needsLedger
    ? reconcilePortfolioDistributions(market.assets,origin.positions,origin.original_price_as_of,common,policy)
    : null;
  if(needsLedger && !reconciliation.available)
    return {status:reconciliation.code==='missing_cash_interest'?'unreconciled_cash_interest':"unreconciled_distributions",warning:reconciliation.reason};
  let sum=0;
  for(const row of relevant){
    const asset=assets.get(row.symbol);
    if(!asset)return {status:"missing_delisted_or_unavailable_asset",symbol:row.symbol};
    const ret=adjustedReturn(asset,origin.original_price_as_of,common);
    if(!Number.isFinite(ret))return {status:"missing_historical_price",symbol:row.symbol};
    sum+=row.weight*ret;
  }
  const cost=origin.model_settings?.initial_cost,
    capital=origin.model_settings?.capital;
  const modeledReturn=reconciliation?.available?reconciliation.return:sum;
  const comparable=(reconciliation?.available || policy?.dividendPolicy==="reinvest") &&
    Number.isFinite(cost) && cost>=0 && capital>cost;
  const net=comparable?(1+modeledReturn)*(1-cost/capital)-1:null;
  return {
    status:"eligible_outcome_approximation",
    actual_maturity_session:common,
    realized_buy_and_hold_gross:sum,
    realized_under_model_conventions:modeledReturn,
    distribution_reconciliation:reconciliation?.available?reconciliation:null,
    realized_after_initial_cost:net,
    // Score only the matching reinvestment convention and the cost sealed
    // at issuance. Old records lacking that policy stay gross diagnostics.
    brier_loss_probability:origin.forecast && comparable
      ? (origin.forecast.probability_loss-Number(net<0))**2:null,
    covered_90_percent_interval:origin.forecast && comparable
      ? net>=origin.forecast.p05&&net<=origin.forecast.p95:null,
    warning:"Ex-post adjusted close and cash flows approximated; this does not establish net trading skill, delisted membership or original vintages.",
  };
}
/** Some distributions are listed up to 7 sessions late: an outcome waits for 10 more closes. */
export function outcomeSettled(market,session,settle=10){
  return new Set(market.assets.flatMap(a=>(a.history||[]).map(row=>row.date))
    .filter(day=>day>session&&day<=market.price_as_of)).size>=settle;
}
function main(){
  const args=new Set(process.argv.slice(2));
  const base=resolve("data/forecasts");
  const marketFile=readFileSync("dist/data/market.json");
  const volatilityFile=readFileSync("dist/data/volatility.json");
  const market=JSON.parse(marketFile.toString("utf8"));
  const volatility=JSON.parse(volatilityFile.toString("utf8"));
  const location=join(base,market.price_as_of+".json");
  mkdirSync(base,{recursive:true});
  if(!args.has("--score") && existsSync(location)){
    console.log("Existing immutable origin retained:",location);
    return;
  }
  if(args.has("--score")){
    const outcomeDirectory=join(base,"outcomes");
    mkdirSync(outcomeDirectory,{recursive:true});
    for(const name of readdirSync(base).filter(p=>/^\d{4}-\d\d-\d\d\.json$/.test(p))){
      const path=join(outcomeDirectory,name);
      if(existsSync(path))continue;
      const record=JSON.parse(readFileSync(join(base,name),"utf8"));
      const result=maturityCheck(record,market);
      if(!["eligible_outcome_approximation","mature_without_risky_positions"].includes(result.status)){
        console.log("Pending outcome",name,result.status);
        continue;
      }
      if(result.actual_maturity_session&&!outcomeSettled(market,result.actual_maturity_session)){
        console.log("Pending outcome",name,"awaiting_late_distributions");
        continue;
      }
      writeFileSync(path,JSON.stringify({
        scored_at:new Date().toISOString(),
        origin_file:name,
        origin_sha256:hash(readFileSync(join(base,name))),
        ...result},null,2)+"\n",{flag:"wx"});
      console.log("New outcome",name,result.status);
    }
    return;
  }
  const now=new Date().toISOString();
  const gate=prospectiveEligibility(market,now);
  if(!gate.eligible && args.has("--skip-ineligible")){
    console.log("No prospective seal:",gate.reason);
    return;
  }
  // Failure evidence must be committed by the refresh workflow before its
  // final failed status is reported; no retrospective retry counts as a seal.
  // The caller rethrows the original error; a receipt that cannot be written
  // is reported next to it instead of replacing it in the job log.
  const blocked=(stage,error,at)=>{
    const reason=String(error?.message??error).replace(/\s+/g,' ').trim().slice(0,500);
    console.error('::error::Prospective '+stage+' failed: '+reason);
    try{
      const result=recordBlockedMonthlyCapture({market,volatility,
        marketBytes:marketFile,volatilityBytes:volatilityFile,
        issuedAt:at,stage,reason});
      if(result.status==='blocked-attempt-recorded')
        console.error('Full-engine blocked attempt archived:',result.path);
      else if(result.status==='already-recorded')
        console.error('First blocked attempt already archived:',result.path);
    }catch(receiptError){
      console.error('::error::Blocked attempt receipt not written: '+
        String(receiptError?.message??receiptError).replace(/\s+/g,' ').slice(0,500));
    }
  };
  let model=null,request=null,origin;
  try{
    origin=buildSealedOrigin(market,volatility,marketFile,volatilityFile,now,
      undefined,(proposal,preset)=>{model=proposal;request=preset;});
  }catch(error){
    blocked('daily-origin-seal',error,new Date().toISOString());
    throw error;
  }
  const completedAt=new Date().toISOString(), completedGate=prospectiveEligibility(market,completedAt);
  if(!completedGate.eligible){
    if(args.has('--skip-ineligible')){console.log('No prospective seal after computation:',completedGate.reason);return;}
    throw Error('Nonprospective completion: '+completedGate.reason);
  }
  origin.issued_at=completedAt;
  origin.issue_ny_date=newYorkParts(completedAt).date;
  origin.eligibility=completedGate;
  if(origin.model_status==="no_feasible"){
    const error=Error("Cannot seal a probability forecast without feasible model");
    blocked('daily-origin-seal',error,completedAt);
    throw error;
  }
  writeFileSync(location,JSON.stringify(origin,null,2)+"\n",{flag:"wx"});
  console.log("Sealed original forward forecast",location,
              "matures",origin.maturity_date,"status",origin.model_status);
  if(market.price_as_of>='2026-11-09'){
    // Only the proposal already computed above is eligible for monthly capture.
    // A blocked attempt is retained separately, never treated as a forecast.
    try{
      const result=captureMonthlyProposal({market,volatility,
        marketBytes:marketFile,volatilityBytes:volatilityFile,
        proposal:model,request,issuedAt:completedAt});
      if(result.status==='first-capture')console.log("Archived full-engine first capture",result.origin);
      else if(result.status!=='not-month-end')console.log("Monthly capture",result.status);
    }catch(error){
      blocked('monthly-full-engine-capture',error,completedAt);
      throw error;
    }
  }
}
if(process.argv[1] && import.meta.url===new URL("file://"+resolve(process.argv[1])).href)
  main();
