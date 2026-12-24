import { composePortfolio, reconcileStarts } from "./composer.mjs?v=0.35.0";
import { reconcileSession } from "./session-selection.mjs?v=0.35.0";

// One independent search per message, or the reconciliation of their winners
// on common paths (multi-start). The registered reference keeps the engine's
// own final choice; the user's session discounts the luck of the samples.
self.onmessage = (event) => {
  const { id, kind = "compose", registered = false, snapshot, settings, overrides, rules, proposals } = event.data;
  try {
    self.postMessage({
      id,
      proposal: kind === "reconcile"
        ? (registered ? reconcileStarts : reconcileSession)(snapshot, settings, overrides, rules, proposals)
        : composePortfolio(snapshot, settings, overrides, rules, { deferRobustDecision: true }),
    });
  } catch (error) {
    self.postMessage({ id, error: error.message });
  }
};
