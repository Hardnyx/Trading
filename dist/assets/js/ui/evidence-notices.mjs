/** What the registered historical tests say, shown next to the figures they are
 * about. A test compares every figure and verdict used here with its audit. */
import { template } from './templates.mjs?v=0.35.0';

const DOCS = 'https://github.com/Hardnyx/Trading/blob/main/docs/';

/** Yearly growth in percent, docs/auditorias/propuesta-web-1966-2022.json. */
export const PROPOSAL_HISTORY = { from: 1966, to: 2022, proposal: '6,7', mix: '9,5' };

const notice = (title, message, file) => template('evidence-notice', { title, message, url: DOCS + file });

/** The automatic proposal against simple portfolios, with the fund as the reference. */
export function proposalEvidence(proposal, fund) {
  const h = PROPOSAL_HISTORY, fundsOnly = !!proposal.settings?.purchaseTypes;
  const weights = (fund?.target || []).map(t => `${t.symbol === 'CASH' ? 'efectivo' : t.symbol} ${Math.round(100 * t.weight)} %`).join(', ');
  return notice(fundsOnly ? 'La propuesta automática no ganó a una mezcla simple.' : 'Con acciones sueltas no se ha podido medir, y lo que se espera de cada una no tiene respaldo.',
    `${fundsOnly ? 'Seguida' : 'La versión solo con fondos, seguida'} una vez al año entre ${h.from} y ${h.to}, con fondos reconstruidos, habría rendido un ${h.proposal} % anual. ` +
    `Una mezcla con 70 % en acciones, 25 % en bonos y 5 % en efectivo, un ${h.mix} %. A igual riesgo, empataron.` +
    (weights ? ` Cartera de referencia: la del fondo simulado (${weights}).` : ''), 'resultados-economicos-integrales.md');
}

/** The expected return of a single stock. */
export function stockReturnEvidence() {
  return notice('Lo que la página espera de una acción suelta no tiene respaldo.',
    'En 2011–2022, a 1, 3 y 12 meses, el motor no demostró acertar más que la media de cada acción ni ordenarlas mejor que beneficio/precio. A más plazo no se ha medido.',
    'resultados-predictivos-integrales.md');
}
