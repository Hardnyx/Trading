/** What the registered historical tests say, shown next to the figures they are
 * about. A test compares every figure and verdict used here with its audit. */
import { template } from './templates.mjs?v=0.35.0';

const DOCS = 'https://github.com/Hardnyx/Trading/blob/main/docs/';

/** Yearly growth in percent, docs/auditorias/propuesta-web-1966-2022.json. */
export const PROPOSAL_HISTORY = { from: 1966, to: 2022, proposal: '6,7', mix: '9,5' };

/** Dates tested with single stocks allowed, none of them with a purchase:
 * docs/auditorias/cartera-acciones-2011-2022.json (page) and its amendment (registered engine). */
export const STOCKS_HISTORY = { from: 2011, to: 2021, dates: 11 };
const testedDates = () => `en las ${STOCKS_HISTORY.dates} fechas de la prueba, de ${STOCKS_HISTORY.from} a ${STOCKS_HISTORY.to}`;

const RESULTS = 'resultados-economicos-integrales.md', STOCKS_RESULTS = `${RESULTS}#con-acciones-sueltas-permitidas-20112022`;
const notice = (title, message, file) => template('evidence-notice', { title, message, url: DOCS + file });

/** The automatic proposal against simple portfolios, with the fund as the reference. */
export function proposalEvidence(proposal, fund) {
  const h = PROPOSAL_HISTORY;
  const weights = (fund?.target || []).map(t => `${t.symbol === 'CASH' ? 'efectivo' : t.symbol} ${Math.round(100 * t.weight)} %`).join(', ');
  const history = `una vez al año entre ${h.from} y ${h.to}, con fondos reconstruidos, habría rendido un ${h.proposal} % anual. ` +
    `Una mezcla con 70 % en acciones, 25 % en bonos y 5 % en efectivo, un ${h.mix} %. A igual riesgo, empataron.` +
    (weights ? ` Cartera de referencia: la del fondo simulado (${weights}).` : '');
  return proposal.settings?.purchaseTypes
    ? notice('La propuesta automática no ganó a una mezcla simple.', `Seguida ${history}`, RESULTS)
    : notice('Permitir acciones sueltas no tiene ventaja demostrada.',
      `El motor no compró ninguna ${testedDates()}: no se sabe cuánto rendiría una cartera que las lleve, y lo que espera de cada una no tiene respaldo. ` +
      `La versión solo con fondos, seguida ${history}`, STOCKS_RESULTS);
}

/** The option that allows single stocks in the proposal, on or off. */
export function stockSelectionEvidence() {
  return notice('Permitir acciones individuales no tiene ventaja demostrada.',
    `Con los límites por defecto, la propuesta no compró ninguna ${testedDates()}.`, STOCKS_RESULTS);
}

/** The expected return of a single stock. */
export function stockReturnEvidence() {
  return notice('Lo que la página espera de una acción suelta no tiene respaldo.',
    'En 2011–2022, a 1, 3 y 12 meses, el motor no demostró acertar más que la media de cada acción ni ordenarlas mejor que beneficio/precio. A más plazo no se ha medido.',
    'resultados-predictivos-integrales.md');
}
