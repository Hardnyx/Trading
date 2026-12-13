# Fuentes de distribuciones del emisor para los flujos v3

**Hito:** H0.3 v3, bloqueo «verificar flujos» del [protocolo](protocolo-confirmacion-integral-v3.md). **Criterio de aceptación:** cada instrumento que pueda mantener una captura mensual tiene registrada una fuente del emisor. Al vencer las 21 sesiones, `v3_admission.py` debe encontrar para él una observación posterior al horizonte y su margen, sellada por dos autoridades. **Estado (13-dic-2026):** parcial. Hay fuente para 33 de los 100 ETF y para ninguna de las 160 acciones.

## Qué exige la segunda fase

El [libro de efectivo](libro-efectivo-motor-integral.md) registra el derecho al cobro en la fecha exdividendo y el efectivo en la fecha de pago. Si un dividendo no tiene fecha de pago conciliable, el libro se detiene. El índice de Yahoo que ya se sella en cada mercado trae fechas exdividendo e importes, pero no fechas de pago. Por eso la segunda fase de `v3_admission.py` pide una historia del emisor observada y sellada después del horizonte. La pide para cada instrumento de la captura y también para SPY, que es la referencia de la vigilancia de valor neto; el [puente de cuenta](puente-conciliacion-prospectiva.md) ya la exigía.

**Margen por cierres del mercado (corregido el 13-dic-2026).** El auditor cuenta el horizonte en días hábiles, sin feriados bursátiles. Por eso podía dar por vencido el horizonte antes de la sesión 21 y aceptar una observación anterior a ella. Ahora una observación solo cuenta después de 10 días hábiles más. Ejemplo: en el corte del 31-dic-2026, el día hábil 21 es el 29-ene-2027. Como la bolsa cierra el 1-ene y el 18-ene, la sesión 21 es el 2-feb-2027. El auditor cuenta observaciones desde el 13-feb-2027. El margen no certifica un calendario bursátil; lo sustituirá el calendario verificado que pide el puente de cuenta.

## Fuentes registradas

| Fuente | Fondos | Recolección | ¿Entra al motor? |
| --- | --- | --- | --- |
| iShares, ficha de producto | 12 ETF de renta fija: AGG, EMB, HYG, IEF, IEI, IGSB, LQD, SGOV, SHV, SHY, TIP, TLT | `scripts/distributions.py` en cada refresco; un archivo por versión de la página | Sí, como `issuer_distributions` de `market.json` (sin cambios) |
| State Street, [`spdr-etf-historical-distributions.xlsx`](https://www.ssga.com/library-content/products/fund-data/etfs/us/spdr-etf-historical-distributions.xlsx) | 21 ETF SPDR: BIL, DIA, JNK, KRE, SPDW, SPEM, SPSM, SPTM, SPY, XBI, XLB, XLC, XLE, XLF, XLI, XLK, XLP, XLRE, XLU, XLV, XLY | `scripts/ssga_distributions.py`, después de todos los sellados del refresco | No; solo auditoría |

## Cómo se guarda la observación de State Street

- **Historias:** `data/distributions/histories/<SÍMBOLO>/<sha256 de los registros>.json`. Cada fila se guarda como la publica el emisor: fecha ex, de registro y de pago, dividendo, ganancias de capital a corto y largo plazo, y frecuencia. Su `observed_at` es la primera vez que se vio esa fila exacta. Si el emisor revisa un importe, la fila revisada lleva la fecha nueva. Las fechas incoherentes se marcan (`dates_out_of_order`) y no se corrigen: hoy son cuatro filas de 2002 a 2008, en BIL, DIA, JNK y XLE.
- **Identidad:** ticker y CUSIP que el libro daba el 13-dic-2026. Un CUSIP distinto bajo el mismo ticker es otro valor y se rechaza.
- **Recibos:** `data/distributions/receipts/ssga/`. Cada recibo guarda el hash y el tamaño del libro, su `Last-Modified` y, para cada fondo, la historia vigente con su hash. Se escribe uno por día de observación y otro el mismo día si cambia una historia. Así, después del horizonte, se puede comprobar que el emisor seguía publicando lo mismo aunque el libro no cambiara. SPY, por ejemplo, solo cambia una vez por trimestre.
- **Auditoría:** `v3_admission.py` acepta un recibo sellado y observado después del horizonte y su margen, siempre que esa observación no sea posterior a su propio sello. El recibo debe nombrar la historia del mismo fondo, con sus bytes actuales y sellada. Al admitir una captura, el auditor lista ya los instrumentos sin fuente registrada (`unregistered_distribution_sources`), sin esperar al vencimiento.
- **Aislamiento:** el paso corre después de todos los sellados, con `continue-on-error` y un límite de 3 minutos. No puede hacer fallar una captura y retrasa su commit como mucho 3 minutos; `ci_workflow_policy.py` lo exige. Solo escribe en `data/distributions/`. No se añade a `market.json`, y una prueba comprueba que ningún archivo del motor lee estas carpetas.

## Cobertura medida (33 propuestas diarias selladas, 23-oct a 11-dic-2026)

La captura mensual archiva la misma propuesta que el sello diario. Estas propuestas muestran, por tanto, qué podría mantener una captura.

| | Solo iShares | iShares y State Street |
| --- | --- | --- |
| Propuestas con todas sus posiciones cubiertas | 8/33 | 25/33 |
| Las mismas, contando SPY como referencia | 0/33 | 25/33 |
| Posiciones cubiertas | 77/127 | 99/127 |
| Peso no efectivo cubierto, sumado | 69,5 % | 90,6 % |

Las ocho propuestas restantes tienen al menos una acción: C (5), AMZN, CMCSA, HON, NFLX (2 cada una) y otras diez con una aparición. VTI, VIG, SCHD, QQQ y QUAL solo aparecen en esas ocho. Son recuentos de cobertura de datos, no porcentajes de validación ni una previsión de lo que tendrá la captura del 31-dic-2026.

## Sin fuente registrada

- **160 acciones.** No hay una fuente uniforme del emisor. Las páginas de relación con inversionistas son heterogéneas, los hechos XBRL de la SEC no traen fechas ex ni de pago, y los comunicados 8-K no siguen un formato común.
- **67 ETF:**
  - 34 iShares no cubiertos (renta variable, MUB, IAU y SLV). El lector de fichas iShares serviría para ellos, pero añadirlos a `DISTRIBUTION_URLS` cambiaría las entradas del motor; haría falta una vía solo de auditoría.
  - 23 Vanguard, 4 Invesco, 3 Schwab, SMH (VanEck) y KWEB (KraneShares).
  - GLD (SPDR) no figura en el libro de State Street. Como IAU y SLV, es un fideicomiso que no hace distribuciones; los tres necesitarían una constancia registrada de que no las hay.

## Decisión pendiente para las acciones

Las alternativas son:

1. Fuente del emisor por compañía (página de inversionistas o comunicado), registrada la primera vez que una captura la mantenga.
2. Una enmienda fechada de v3 que acepte para acciones una historia de bolsa o proveedor con fechas de pago, contrastada con el índice de Yahoo ya sellado.
3. Mantener el requisito tal cual. Las capturas con acciones no pasarían la segunda fase.

Cualquier enmienda debe registrarse antes de leer resultados de la primera captura. En el corte del 31-dic-2026, la sesión 21 cae el 2-feb-2027.

## Límites

- El recibo acredita qué leyó el recolector y cuándo, acotado por el sello. No acredita que el libro coincida con la primera publicación de cada fila.
- No se guardan los bytes originales del libro, unos 0,6 MB por versión. Quedan su SHA-256, su tamaño y su `Last-Modified`. Un tercero solo puede volver a leerlo si descarga una versión idéntica.
- La primera observación por fila empieza con la primera recolección. Las filas que ya estaban entonces no dicen cuándo se publicaron.
- Los CUSIP se fijaron en el primer uso.
- Sin refresco no hay recibo ese día. El [vigilante de cierres](ci-ejecucion-selectiva.md#vigilante-de-cierres-diarios-13-dic-2026) lanza el refresco en cada cierre hábil. Un fallo del paso no hace fallar el refresco. `v3-admission.json` publica tras cada sellado la hora del último recibo (`latest_distribution_receipts`).
