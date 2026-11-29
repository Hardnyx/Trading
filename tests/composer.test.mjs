import test from "node:test";
import assert from "node:assert/strict";
import {
  composeBasePortfolio as composePortfolio,
  prepareComposition,
  terminalScenarios,
  evaluateWeights,
  validWeights,
  DEFAULT_COMPOSITION_RULES,
} from "../dist/assets/js/composer.mjs?v=0.35.0";
import { triangularQuantile, buildReturnAnchors } from "../dist/assets/js/return-model.mjs?v=0.35.0";
import { mandate } from "../dist/assets/js/policy.mjs?v=0.35.0";

function snapshot() {
  const asOf = "2026-10-23";
  const assets = Array.from({ length: 7 }, (_, i) => {
    const reserve = i === 6,
      symbol = reserve ? "SHY" : String.fromCharCode(65 + i).repeat(3);
    const history = Array.from({ length: 301 }, (_, t) => {
      const date = new Date(Date.UTC(2026, 9, 23) - (300 - t) * 86400000)
        .toISOString()
        .slice(0, 10);
      const close = 100 * Math.exp(0.002 * Math.sin(t / (3 + i)));
      return { date, close, adj_close: close, volume: 1000000 };
    });
    const price = history.at(-1).close;
    return {
      symbol,
      name: symbol,
      type: reserve ? "etf" : "stock",
      sector: reserve ? "Treasuries cortos" : `Sector ${Math.floor(i / 2)}`,
      price,
      price_date: asOf,
      history,
      assumptions: { growth: 0.06, multiple: 15, discount: 0.1, horizon: 3 },
      financials: reserve
        ? {}
        : {
            eps: {
              value: 9 + i * 0.3,
              filed: "2026-09-01",
              period_end: "2026-06-30",
              method: "TTM",
            },
          },
      dividend_per_share: 0,
    };
  });
  return {
    price_as_of: asOf,
    generated_at: "2026-10-24T00:00:00Z",
    assets,
    macro: [{ id: "DGS3MO", date: asOf, value: 4 }],
  };
}

test("an incumbent outside the buy universe is simulated without entering new targets", () => {
  const input = snapshot();
  const incumbent = input.assets[0];
  const options = {
    incumbentOnlySymbols: [incumbent.symbol],
    account: { enabled: true, cash: 900, positions: [{symbol: incumbent.symbol, quantity: 1}] },
  };
  const prepared = prepareComposition(input, options);
  const index = prepared.assets.findIndex(asset => asset.symbol === incumbent.symbol);
  assert.ok(index >= 0);
  assert.ok(prepared.anchors[index].fundamental);
  assert.ok(prepared.current.positions.some(row => row.symbol === incumbent.symbol));
  assert.equal(prepared.buyAllowed[index], false);
  assert.ok(!prepared.anchorUniverse.some(asset => asset.symbol === incumbent.symbol));
  const weights = prepared.assets.map(asset =>
    asset.symbol === incumbent.symbol ? 0.1 : asset.symbol === "CASH" ? 0.9 : 0);
  assert.equal(validWeights(weights, prepared), false);
  assert.equal(validWeights(weights, {...prepared, buyAllowed: prepared.assets.map(() => true)}), true);
  const withoutHolding = prepareComposition(input, {...options, account: undefined});
  assert.ok(!withoutHolding.assets.some(asset => asset.symbol === incumbent.symbol));
});

test("composition is reproducible, fully invested and respects position, sector and risk limits", () => {
  const input = snapshot(),
    options = { model: "gbm", seed: 765, horizon: 1 };
  const before = JSON.stringify(input);
  const a = composePortfolio(input, options),
    b = composePortfolio(input, options);
  assert.equal(a.status, "proposed");
  assert.deepEqual(a.positions, b.positions);
  assert.deepEqual(a.metrics, b.metrics);
  assert.ok(Math.abs(a.positions.reduce((s, p) => s + p.weight, 0) - 1) < 1e-9);
  assert.ok(a.positions.length <= DEFAULT_COMPOSITION_RULES.maxPositions);
  const sectors = new Map();
  for (const p of a.positions)
    if (!["SHY","CASH"].includes(p.symbol)) {
      const sector = input.assets.find(
        (asset) => asset.symbol === p.symbol,
      ).sector;
      sectors.set(sector, (sectors.get(sector) || 0) + p.weight);
    }
  assert.ok(
    [...sectors.values()].every(
      (w) => w <= DEFAULT_COMPOSITION_RULES.maxSector + 1e-9,
    ),
  );
  for (const p of a.positions)
    assert.ok(p.weight <= (["SHY","CASH"].includes(p.symbol) ? 1 : 0.2) + 1e-9);
  assert.ok(a.metrics.cvar95 <= a.rules.cvarBudget);
  assert.ok(a.metrics.lossProbability <= a.rules.maxLossProbability);
  assert.notEqual(a.settings.seed, a.verification.seed);
  assert.ok(a.calibration_end <= input.price_as_of);
  assert.equal(a.search.method, "reserve-tilts-random-local-exchanges-with-capped-challengers");
  assert.equal(a.search.exhaustive, false);
  assert.equal(a.diagnostics.references.cash.feasible, true);
  assert.ok(a.diagnostics.references.reserve);
  assert.equal(a.diagnostics.references.equity20, null);
  assert.ok(a.diagnostics.selected.largestPosition.weight > 0);
  assert.equal(JSON.stringify(input), before);
});

test("reserve and benchmark comparators respect a tighter SHY cap", () => {
  const result = composePortfolio(
    snapshot(),
    { model: "gbm", seed: 765, horizon: 1 },
    {},
    { reserveCap: 0.5 },
    { candidates: 45, paths: 200, finalPaths: 400 },
  );
  assert.equal(result.selection.published, snapshot().assets.length);
  assert.ok(result.search.reserveTiltsEvaluated > 0);
  const reserve = result.diagnostics.references.reserve;
  assert.ok(reserve);
  assert.equal(reserve.positions.find((p) => p.symbol === "SHY").weight, 0.35);
  assert.equal(reserve.positions.find((p) => p.symbol === "CASH").weight, 0.65);
});

test("lower-SHY alternatives are searched independently and respect their own cap",()=>{
  const result=composePortfolio(snapshot(),
    {model:"gbm",seed:981,horizon:1}, {}, {},
    {candidates:70,paths:160,finalPaths:320});
  const rows=result.diagnostics.concentrationAudit.comparedCaps;
  assert.deepEqual(rows.map(r=>r.cap),[.25,.5,.75]);
  assert.ok(rows.every(r=>r.compared>1));
  assert.ok(result.search.capChallengersExamined>0);
  for(const row of rows){
    if(!row.feasible)continue;
    assert.ok(result.metrics.certaintyEquivalent+1e-6 >= row.certaintyEquivalent,
      "Cannot ignore a verified higher-utility lower-SHY challenger");
    const shy=row.positions.find(p=>p.symbol==="SHY")?.weight||0;
    assert.ok(shy<=row.cap+1e-8);
    assert.ok(row.certaintyEquivalent>0);
  }
});

test("SHY frontiers are nested, monotone, and include the final proposal whenever feasible", () => {
  for (const seed of [125, 765, 2026]) {
    const proposal = composePortfolio(snapshot(),
      { model:"gbm", seed, horizon:1 }, {}, {},
      { candidates:75, paths:160, finalPaths:320 });
    assert.equal(proposal.status, "proposed");
    const caps = proposal.diagnostics.concentrationAudit.comparedCaps;
    const actualShy = proposal.positions.find(p=>p.symbol==="SHY")?.weight ?? 0;
    for (let i=0;i<caps.length;i++) {
      const row = caps[i];
      assert.equal(row.feasible, true);
      assert.ok(row.verifiedPoolSize>0);
      assert.ok(actualShy>row.cap+1e-8 ||
        Math.abs(row.certaintyGapVsSelected)<1e-6,
        "The chosen feasible portfolio must be included under each matching cap");
      if (i) {
        assert.ok(caps[i-1].score<=row.score+1e-10,
          "Nested SHY caps cannot have declining maximized utility");
        assert.ok(caps[i-1].certaintyEquivalent<=row.certaintyEquivalent+1e-6);
      }
      assert.ok(row.certaintyGapVsSelected>=-1e-6);
    }
  }
});

test("concentration diagnostics cannot relax the mandate's original SHY limit", () => {
  const result = composePortfolio(snapshot(),
    {model:"gbm",seed:405,horizon:1},{},
    {reserveCap:.5},{candidates:65,paths:160,finalPaths:320});
  const caps=result.diagnostics.concentrationAudit.comparedCaps;
  assert.deepEqual(caps.map(row=>row.cap),[.25,.5]);
  assert.ok(caps.every(row=>row.positions.every(p=>
    p.symbol!=="SHY" || p.weight<=.5+1e-8)));
  assert.ok((result.positions||[]).every(p=>
    p.symbol!=="SHY"||p.weight<=.5+1e-8));
  if(result.status==="proposed") {
    const selected=result.positions.find(p=>p.symbol==="SHY")?.weight||0;
    if(selected<=.5+1e-8)
      assert.ok(Math.abs(caps.at(-1).certaintyGapVsSelected)<1e-6);
  }
});

test("conservative cash baseline is verified under all SHY concentration limits", () => {
  const r=composePortfolio(snapshot(), {model:"gbm",seed:131,horizon:1},
    {},{}, {candidates:85,paths:160,finalPaths:300});
  const limits=r.diagnostics.concentrationAudit.comparedCaps;
  assert.deepEqual(limits.map(row=>row.cap),[.25,.5,.75]);
  assert.ok(limits.every(row=>row.feasible),
    "Each frontier must contain a feasible all-cash portfolio");
  assert.ok(limits.every(row=>row.verified>0));
  assert.ok(limits.every(row=>row.compared>0));
  assert.ok(limits.every(row=>row.positions.every(p=>
    p.symbol!=="SHY" || p.weight<=row.cap+1e-8)));
});

test("uncalibrated SPY is a visible comparator, never a buy recommendation", () => {
  const input=snapshot();
  input.assets.push({
    ...structuredClone(input.assets[0]),
    symbol:"SPY",name:"Broad US market",type:"etf",
    sector:"Índice amplio",financials:{},bond_profile:null,
  });
  const prepared=prepareComposition(input, {horizon:1,model:"gbm"});
  assert.equal(prepared.selection.benchmarkOnlyProxy,"SPY");
  const spy=prepared.assets.findIndex(a=>a.symbol==="SPY");
  assert.ok(spy>=0);
  assert.equal(prepared.buyAllowed[spy],false);
  assert.match(prepared.anchors[spy].source,/Solo|Índice comparador/);
  const proposed=composePortfolio(input,{horizon:1,model:"gbm",seed:133},{},{},
    {candidates:90,paths:160,finalPaths:300});
  assert.ok(proposed.diagnostics.references.equity20);
  assert.equal(proposed.diagnostics.references.equity20.researchOnly,true);
  assert.ok(proposed.diagnostics.references.equity20.positions.some(p=>p.symbol==="SPY"));
  assert.ok(!(proposed.positions||[]).some(p=>p.symbol==="SPY"));
});

test("uncalibrated ETF cannot be newly purchased until return and uncertainty are explicit", () => {
  const cut = snapshot();
  const etf = structuredClone(cut.assets[0]);
  etf.symbol = "GLD";
  etf.name = "Gold";
  etf.type = "etf";
  etf.sector = "Oro";
  etf.financials = {};
  cut.assets.push(etf);
  const blocked = prepareComposition(cut, { model: "gbm" });
  assert.ok(blocked.excluded.some((row) => row.symbol === "GLD" &&
    row.reason.includes("sin retorno esperado fundamentado")));
  assert.ok(!blocked.assets.some((asset) => asset.symbol === "GLD"));
  const approved = prepareComposition(cut, {
    model: "gbm",
    assetAssumptions: { GLD: { expectedReturn: 0.025, uncertainty: 0.15 } },
  });
  assert.ok(approved.assets.some((asset) => asset.symbol === "GLD"));
  assert.equal(approved.anchors.find((anchor) => anchor.symbol === "GLD").annual, 0.025);
});

test("future prices and unpublished earnings never enter an ex ante composition", () => {
  const input = snapshot();
  input.assets[0].financials.eps.filed = "2026-10-24";
  for (const a of input.assets)
    a.history.push({
      date: "2026-10-24",
      close: 9000,
      adj_close: 9000,
      volume: 1,
    });
  const prepared = prepareComposition(input, { model: "gbm" });
  assert.ok(!prepared.assets.some((a) => a.symbol === "AAA"));
  assert.ok(
    prepared.assets.every((a) =>
      a.history.every((r) => r.date <= input.price_as_of),
    ),
  );
  assert.ok(prepared.anchors.every((a) => Number.isFinite(a.mu)));
  assert.ok(prepared.calibrationEnd <= input.price_as_of);
});

test("reversing past return direction does not turn a historical winner into a forecast anchor", () => {
  const original = snapshot(),
    reversed = structuredClone(original);
  for (const asset of reversed.assets) {
    const last = asset.history.at(-1).adj_close;
    for (const row of asset.history) {
      row.adj_close = (last * last) / row.adj_close;
      row.close = row.adj_close;
    }
  }
  const a = prepareComposition(original, { model: "gbm" }),
    b = prepareComposition(reversed, { model: "gbm" });
  assert.deepEqual(a.anchors, b.anchors);
  for (let i = 0; i < a.covariance.length; i++)
    for (let j = 0; j < a.covariance.length; j++)
      assert.ok(Math.abs(a.covariance[i][j] - b.covariance[i][j]) < 1e-10);
});

test("terminal scenarios preserve the configured annual anchor at zero diffusion and no jumps", () => {
  const inputs = {
    assets: [{ symbol: "AAA" }, { symbol: "SHY" }],
    covariance: [
      [0, 0],
      [0, 0],
    ],
    options: {
      model: "gbm",
      horizon: 1,
      driftMode: "manual",
      uncertainFundamentals: false,
      jumpIntensity: 0,
      jumpMean: 0,
      jumpVol: 0,
    },
    anchors: [
      { annual: 0.1, low: 0.1, high: 0.1 },
      { annual: 0.04, low: 0.04, high: 0.04 },
    ],
  };
  const metrics = evaluateWeights(
    [0.5, 0.5],
    terminalScenarios(inputs, 100, 1),
  );
  assert.ok(Math.abs(metrics.meanReturn - 0.07) < 1e-12);
  assert.equal(metrics.cvar95, 0);
  assert.equal(metrics.lossProbability, 0);
});

test("a tight risk budget keeps cash and an impossible capital floor returns no proposal", () => {
  const p = composePortfolio(
    snapshot(),
    { volatilityMode: "legacy", jumpIntensity: 3, jumpMean: -0.5, jumpVol: 0.15 },
    {},
    { cvarBudget: 0.001, maxLossProbability: 0.001 },
    { candidates: 50, paths: 500, finalPaths: 1000 },
  );
  assert.ok(["hold", "proposed"].includes(p.status));
  assert.ok(p.metrics.cvar95 <= 0.001 + 1e-12);
  assert.ok(p.metrics.lossProbability <= 0.001 + 1e-12);
  assert.ok(Math.abs(p.positions.reduce((sum,r)=>sum+r.weight,0)-1)<1e-8);
  // A tight risk budget can still allow a genuinely low-risk instrument;
  // forcing 100% CASH would encode the desired answer in the test.
  const impossible=composePortfolio(snapshot(),{mandate:{capitalFloor:200000}}, {}, {}, {candidates:30,paths:100,finalPaths:100});
  assert.equal(impossible.status,"no_feasible");
  assert.equal(impossible.positions,undefined);
  assert.throws(
    () => prepareComposition(snapshot(), {}, {}, { maxCorrelation: 1.2 }),
    /límites/,
  );
});

test("fundamental uncertainty remains bounded and degenerates to the central anchor when bounds coincide", () => {
  assert.equal(triangularQuantile(0, -0.2, 0.1, 0.4), -0.2);
  assert.equal(triangularQuantile(1, -0.2, 0.1, 0.4), 0.4);
  assert.equal(triangularQuantile(0.7, 0.1, 0.1, 0.1), 0.1);
  for (let i = 0; i <= 100; i++) {
    const r = triangularQuantile(i / 100, -0.2, 0.1, 0.4);
    assert.ok(r >= -0.2 && r <= 0.4);
  }
});

test("cash earns the declared net account yield and nothing else", () => {
  const cash = { symbol: "CASH", type: "cash", history: [] };
  const [unpaid] = buildReturnAnchors([cash], { mandate: mandate({}) });
  assert.equal(unpaid.annual, 0);
  assert.match(unpaid.source, /0% declarado/);
  const [paid] = buildReturnAnchors([cash], { mandate: mandate({ cashYield: 0.035 }) });
  assert.equal(paid.annual, 0.035);
  assert.equal(paid.low, paid.high);
  assert.ok(Math.abs(paid.mu - Math.log1p(0.035)) < 1e-12);
  assert.match(paid.source, /3[.,]50% neto/);
  assert.throws(() => mandate({ cashYield: -0.01 }), /efectivo/);
  assert.throws(() => mandate({ cashYield: 0.5 }), /efectivo/);
});
