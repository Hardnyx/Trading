# Fuentes de distribuciones del emisor para los flujos v3

**Hito:** H0.3 v3, bloqueo «verificar flujos» del [protocolo](protocolo-confirmacion-integral-v3.md). **Criterio de aceptación:** cada instrumento que pueda mantener una captura mensual tiene registrada una fuente del emisor. Al vencer las 21 sesiones, `v3_admission.py` debe encontrar para él una observación posterior al horizonte y su margen, sellada por dos autoridades. **Estado (13-dic-2026):** parcial. Hay fuente para 33 de los 100 ETF. Para las acciones, una [enmienda fechada de v3](protocolo-confirmacion-integral-v3-enmienda-flujos.md) registra los anuncios de dividendo que el emisor presenta a la SEC; solo cubre a las empresas que publican en un 8-K la fecha de registro y la de pago.

## Qué exige la segunda fase

El [libro de efectivo](libro-efectivo-motor-integral.md) registra el derecho al cobro en la fecha exdividendo y el efectivo en la fecha de pago. Si un dividendo no tiene fecha de pago conciliable, el libro se detiene. El índice de Yahoo que ya se sella en cada mercado trae fechas exdividendo e importes, pero no fechas de pago. Por eso la segunda fase de `v3_admission.py` pide una historia del emisor observada y sellada después del horizonte. La pide para cada instrumento de la captura y también para SPY, que es la referencia de la vigilancia de valor neto; el [puente de cuenta](puente-conciliacion-prospectiva.md) ya la exigía.

**Margen por cierres del mercado (corregido el 13-dic-2026).** El auditor cuenta el horizonte en días hábiles, sin feriados bursátiles. Por eso podía dar por vencido el horizonte antes de la sesión 21 y aceptar una observación anterior a ella. Ahora una observación solo cuenta después de 10 días hábiles más. Ejemplo: en el corte del 31-dic-2026, el día hábil 21 es el 29-ene-2027. Como la bolsa cierra el 1-ene y el 18-ene, la sesión 21 es el 2-feb-2027. El auditor cuenta observaciones desde el 13-feb-2027. El margen no certifica un calendario bursátil; lo sustituirá el calendario verificado que pide el puente de cuenta.

## Fuentes registradas

| Fuente | Fondos | Recolección | ¿Entra al motor? |
| --- | --- | --- | --- |
| iShares, ficha de producto | 12 ETF de renta fija: AGG, EMB, HYG, IEF, IEI, IGSB, LQD, SGOV, SHV, SHY, TIP, TLT | `scripts/distributions.py` en cada refresco; un archivo por versión de la página | Sí, como `issuer_distributions` de `market.json` (sin cambios) |
| State Street, [`spdr-etf-historical-distributions.xlsx`](https://www.ssga.com/library-content/products/fund-data/etfs/us/spdr-etf-historical-distributions.xlsx) | 21 ETF SPDR: BIL, DIA, JNK, KRE, SPDW, SPEM, SPSM, SPTM, SPY, XBI, XLB, XLC, XLE, XLF, XLI, XLK, XLP, XLRE, XLU, XLV, XLY | `scripts/ssga_distributions.py`, después de todos los sellados del refresco | Las historias guardadas, no. Desde el 23-dic-2026 el refresco lee también el libro para completar los cierres ajustados ([detalle](ci-ejecucion-selectiva.md#dividendos-que-llegan-tarde-23-dic-2026)) |
| SEC EDGAR, 8-K del emisor con punto 2.02, 7.01 u 8.01 y anexos EX-99 | Acciones de capturas y de propuestas de los últimos 45 días, con CIK | `scripts/sec_dividend_declarations.py collect`, después de State Street; reglas fijadas por hash en la enmienda | No; solo auditoría |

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

- **Acciones cuyo emisor no publica fechas en un 8-K.** En la medición de las reglas registradas (ejecución 49084797261, 13-dic-2026), 71 de las 133 acciones con dividendos indexados entre el 30-nov-2025 y el 7-dic-2026 no tenían ninguna frase fechada en un 8-K. Entre las que ya aparecieron en propuestas están C, CMCSA, HON, NKE, TFC, EOG y USB. Otras 29, entre ellas CI, PGR y UPS, solo la tenían para parte de sus dividendos. La cifra de 89 que figuró aquí era un error de recuento, e incluía a CI por error. Sus anuncios están en páginas de inversionistas o agencias de noticias, no en la SEC. Los importes por periodo de la API XBRL de la SEC no traen fechas de registro ni de pago. Para medir una segunda vía del emisor, `scripts/sec_periodic_probe.py` aplica las mismas reglas al texto de los 10-Q y 10-K y lee sus hechos iXBRL de fecha de registro y de pago con importe en el mismo contexto. Es solo investigación y no registra nada. Se midió en la ejecución 49105110694 (13-dic-2026) con el mismo snapshot y la misma ventana. Con 8-K y texto juntos quedan completas 45 pagadoras en lugar de 29, y la vía iXBRL no empareja ninguna. Entre las acciones propuestas solo se completan CI y EOG. C, CMCSA, HON, NKE, TFC y USB siguen sin ningún anuncio fechado. La vía no se registra para el corte del 31-dic-2026: las propuestas selladas apenas cambian, y todo origen con acciones esperaría más de cinco meses a sus informes. El detalle está en la [bitácora de la enmienda](protocolo-confirmacion-integral-v3-enmienda-flujos.md#bitácora-de-ensayos).
- **67 ETF:**
  - 34 iShares no cubiertos (renta variable, MUB, IAU y SLV). El lector de fichas iShares serviría para ellos, pero añadirlos a `DISTRIBUTION_URLS` cambiaría las entradas del motor; haría falta una vía solo de auditoría.
  - 23 Vanguard, 4 Invesco, 3 Schwab, SMH (VanEck) y KWEB (KraneShares). Comprobado el 13-dic-2026 con un cliente identificado:
    - Las condiciones de uso de Invesco prohíben robots, minería de datos y el acceso automatizado repetido.
    - Las de Vanguard (investor.vanguard.com) prohíben los dispositivos o programas de acceso automatizado repetido; además, sus fichas se dibujan con JavaScript.
    - schwabassetmanagement.com responde 403, y vaneck.com entra en un bucle de redirecciones.
    - La ficha de KWEB publica fecha ex, de registro y de pago e importe. Su robots.txt no excluye la ficha y no se encontraron condiciones de uso.
  - De todos ellos, en las 33 propuestas solo aparecen VTI, VIG, SCHD, QQQ y QUAL, una vez cada uno y siempre junto a acciones.
  - **Aviso sobre iShares.** Las condiciones de blackrock.com prohíben usar robots, arañas u otros dispositivos automáticos para buscar, vigilar o copiar el sitio sin permiso de BlackRock. Dicen regir www.blackrock.com y no nombran ishares.com, cuyas condiciones propias no se localizaron; su robots.txt no excluye las fichas. El lector de fichas de iShares, que ya alimenta al motor para 12 fondos, es anterior a esta comprobación. No se amplía a otros fondos, y su continuidad queda como decisión del propietario.
    - El 13-dic-2026 (12:40 UTC) se buscaron de nuevo condiciones propias de ishares.com. Un buscador atribuye a las de EE. UU., citadas en la página de condiciones de su herramienta Factor Box, la prohibición de usar robots, agentes automáticos o *scraping* para buscar, vigilar o copiar el sitio. Esa página y la de condiciones de iShares en blackrock.com respondieron 404 al lector. Por eso, la cita no está verificada.
    - Lo que está en juego: las 25 propuestas selladas que solo tienen ETF incluyen al menos un fondo leído de iShares. Esos fondos pesan entre el 60 % y el 95 % de cada cartera, y entre el 63 % y el 100 % de lo que no es efectivo. No hay ruta en la SEC para estas distribuciones: los fondos no presentan 8-K, y los N-CSR dan sumas por periodo sin fechas. Si el lector se detiene, esos orígenes no pasan la segunda fase.
    - Las salidas posibles las decide el propietario: pedir permiso a BlackRock para la lectura automática, mantener el lector bajo su responsabilidad o detenerlo. Para detenerlo sin perder esos orígenes haría falta otra fuente, registrada con enmienda fechada.
  - GLD (SPDR) no figura en el libro de State Street. Como IAU y SLV, es un fideicomiso que no hace distribuciones; los tres necesitarían una constancia registrada de que no las hay.

## Decisión para las acciones (13-dic-2026)

Las alternativas eran:

1. Fuente del emisor por compañía (página de inversionistas o comunicado), registrada la primera vez que una captura la mantenga.
2. Una enmienda fechada de v3 que acepte para acciones una historia de bolsa o proveedor con fechas de pago, contrastada con el índice de Yahoo ya sellado.
3. Mantener el requisito tal cual. Las capturas con acciones no pasarían la segunda fase.

El propietario eligió la opción 2. Ninguna historia de bolsa o proveedor resultó utilizable de forma automática y legítima. Por eso la [enmienda](protocolo-confirmacion-integral-v3-enmienda-flujos.md) usa los anuncios del propio emisor ante la SEC, contrastados con el índice sellado de Yahoo. Se registró antes de cualquier captura mensual y decide cortes desde el 14-dic-2026; en el corte del 31-dic-2026, la sesión 21 cae el 2-feb-2027. Las acciones sin anuncio fechado en un 8-K siguen sin fuente. Una captura que las mantenga no pasa la segunda fase mientras no se registre otra fuente del emisor.

## Huecos en el índice de Yahoo (13-dic-2026)

En todas las instantáneas archivadas que traen su índice, el de Yahoo carece de dos dividendos trimestrales de ACN, AON y CB. Son las 75 de ACN y de AON y las 81 de CB, del 26-oct al 13-dic-2026. Los dividendos que faltan caen todos entre septiembre de 2025 y febrero de 2026. En ACN lo confirma el texto de sus propios 10-K y 10-Q: faltan los $1,63 con registro el 10-oct-2025 y el 13-ene-2026. En AON y CB se deduce de un intervalo de 273 días en pagadoras trimestrales. El refresco copia los eventos del gráfico diario de Yahoo y marca el índice como completo sin comprobarlo. Un barrido de las 230 series con al menos cuatro dividendos desde 2022 buscó intervalos de más de 1,6 veces la mediana. No encontró otro hueco de un trimestre o más en acciones. Los intervalos largos de los ETF se explican por cambios de calendario o por fondos sin distribución.

El hueco tiene dos efectos:

- **Segunda fase.** Ninguna de las tres empresas anuncia con fechas en un 8-K. Una ventana que contuviera uno de esos dividendos habría pasado con cero eventos. Es el primer límite conocido de la [enmienda](protocolo-confirmacion-integral-v3-enmienda-flujos.md#límites-conocidos), ya observado.
- **Entrada del motor.** El dividendo de doce meses que el motor lee de Yahoo (`dividend_per_share`) queda corto. En el snapshot del 13-dic-2026, ACN marca 4,97 USD en lugar de 6,60, y AON, 2,46 USD sin su dividendo de febrero de 2026. En el corte del 31-dic-2026 seguirá corto para ACN y AON, y en el del 29-ene-2027, para AON. Se corrige solo cuando el dividendo que falta sale de los doce meses: el 13-ene-2027 en ACN y a primeros de febrero de 2027 en AON.

No se corrige antes del corte. Cambiaría una entrada del pronóstico, y eso exige una auditoría de entradas congeladas y la decisión del propietario. Ninguna de las tres acciones figuró en las 33 propuestas selladas.

## Límites

- El recibo acredita qué leyó el recolector y cuándo, acotado por el sello. No acredita que el libro coincida con la primera publicación de cada fila.
- No se guardan los bytes originales del libro, unos 0,6 MB por versión. Quedan su SHA-256, su tamaño y su `Last-Modified`. Un tercero solo puede volver a leerlo si descarga una versión idéntica.
- La primera observación por fila empieza con la primera recolección. Las filas que ya estaban entonces no dicen cuándo se publicaron.
- Los CUSIP se fijaron en el primer uso.
- Sin refresco no hay recibo ese día. El [vigilante de cierres](ci-ejecucion-selectiva.md#vigilante-de-cierres-diarios-13-dic-2026) lanza el refresco en cada cierre hábil. Un fallo del paso no hace fallar el refresco. `v3-admission.json` publica tras cada sellado la hora del último recibo (`latest_distribution_receipts`).
