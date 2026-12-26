// The monthly stock signal never pools seals from different code cohorts
// (docs/validacion-prospectiva-senales.md). A change to any file the signal
// ledger loads gives the next monthly seal a new cohort, so that seal would
// never join the earlier ones. Make such a change only as a recorded model
// change: add the new cohort to ACCEPTED_NEW_COHORTS with the date of its row
// in docs/plan-validacion-predictiva.md.
import test from 'node:test';
import assert from 'node:assert/strict';
import {readdirSync,readFileSync} from 'node:fs';
import {gunzipSync} from 'node:zlib';
import {signalSourceHashes,signalCohort} from '../scripts/signal_ledger.mjs';

const FORECASTS=new URL('../data/signal-validation/forecasts/',import.meta.url);
const PLAN=new URL('../docs/plan-validacion-predictiva.md',import.meta.url);
// Cohort id -> date (YYYY-MM-DD) of the plan row that records the change.
const ACCEPTED_NEW_COHORTS={};

function latestSeal(){
 const files=readdirSync(FORECASTS).filter(name=>/^\d{4}-\d{2}\.json\.gz$/.test(name)).sort();
 assert.ok(files.length>0,'No monthly signal seal found');
 const seal=JSON.parse(gunzipSync(readFileSync(new URL(files.at(-1),FORECASTS))));
 return {...seal,file:files.at(-1)};
}

function changedFiles(sealed,current){
 return [...new Set([...Object.keys(sealed),...Object.keys(current)])].sort()
  .filter(file=>sealed[file]!==current[file])
  .map(file=>`${file} (${!(file in current)?'no longer loaded':!(file in sealed)?'newly loaded':'changed'})`);
}

test('the next monthly signal seal joins the cohort of the latest seal',()=>{
 const seal=latestSeal(),hashes=signalSourceHashes(),cohort=signalCohort(hashes);
 assert.match(seal.cohort_id,/^[0-9a-f]{64}$/);
 if(cohort===seal.cohort_id||Object.hasOwn(ACCEPTED_NEW_COHORTS,cohort))return;
 const files=changedFiles(seal.source_hashes||{},hashes);
 assert.fail(`The code the signal ledger loads differs from the seal in ${seal.file} (cohort ${seal.cohort_id}), `+
  `so the next monthly seal would start cohort ${cohort} and never pool with it. `+
  (files.length?`Files: ${files.join(', ')}. `:'The files are the same: the engine, kernel, reference or protocol changed. ')+
  'Revert the change, or record it as a model change in docs/plan-validacion-predictiva.md '+
  'and add the new cohort to ACCEPTED_NEW_COHORTS in tests/signal-cohort-guard.test.mjs.');
});

test('each accepted new cohort is a full id with the date of a plan row that names it',()=>{
 const plan=readFileSync(PLAN,'utf8');
 for(const [cohort,date] of Object.entries(ACCEPTED_NEW_COHORTS)){
  assert.match(cohort,/^[0-9a-f]{64}$/);
  assert.match(date,/^\d{4}-\d{2}-\d{2}$/);
  const [year,month,day]=date.split('-').map(Number),
   months=['ene','feb','mar','abr','may','jun','jul','ago','sep','oct','nov','dic'];
  const row=plan.split('\n').find(line=>line.startsWith(`| ${day}-${months[month-1]}-${year} `)&&line.includes(cohort.slice(0,8)));
  assert.ok(row,`No plan row dated ${date} names cohort ${cohort.slice(0,8)}`);
 }
});
