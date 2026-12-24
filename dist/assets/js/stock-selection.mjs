/**
 * Settings of a proposal. The engine's ranking of stocks did not beat
 * earnings/price out of sample (docs/registro-orden-acciones-2011-2022.md),
 * so by default the composer buys only funds and the ranking moves none of
 * them. Registered references and sealed cohorts keep their own settings.
 */
export function compositionSettings({ stockSelection, ...settings }) {
  return stockSelection === "on" ? settings
    : { ...settings, purchaseTypes: ["etf"], informationCoefficient: 0 };
}
