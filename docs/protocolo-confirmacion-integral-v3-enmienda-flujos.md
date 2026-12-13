# Enmienda fechada de v3: flujos de las acciones

**Registro:** 13-dic-2026 UTC. Contrato: [protocolo-confirmacion-integral-v3-enmienda-flujos.json](protocolo-confirmacion-integral-v3-enmienda-flujos.json). Enmienda a [v3](protocolo-confirmacion-integral-v3.json) (sha256 `6ee1533b…`), que no se modifica.

**Estado al registrarla:** ninguna captura mensual, ningún origen elegible y ningún resultado confirmatorio leído. La recolección y la inferencia siguen cerradas. La eligió el propietario del repositorio (opción 2 del informe del 13-dic-2026).

## Qué cambia

Solo cómo verifica la segunda fase de [`v3_admission.py`](../scripts/v3_admission.py) el bloqueo de flujos cuando una captura tiene acciones. Los ETF publican una tabla de distribuciones del emisor; las acciones no. Para ellas se usan los anuncios de dividendo que la propia empresa presenta a la SEC: informes 8-K con punto 2.02, 7.01 u 8.01 y sus anexos EX-99. Esos anuncios dan el importe por acción, la fecha de registro y la fecha de pago. Se cruzan con el índice de fechas ex de Yahoo que guardan los snapshots sellados de `data/snapshots`.

- **Lectura:** [`sec_dividend_declarations.py`](../scripts/sec_dividend_declarations.py) lee los 8-K presentados desde el 1-jul-2026 con la identidad de contacto de `SEC_USER_AGENT` y no funciona sin ella. Cada 8-K se lee una vez. Guarda un historial por acción en `data/distributions/declarations/` y un recibo diario en `data/distributions/receipts/sec/`. Es solo auditoría: nada llega a `market.json` ni al motor.
- **Extracción:** [`sec_dividend_rules.py`](../scripts/sec_dividend_rules.py) cuenta una frase, o una sola de sus cláusulas, cuando nombra exactamente una fecha de pago y una de registro. El importe por acción sale de esa frase o de una de las tres anteriores que hable de un dividendo. No cuentan como importe los de acciones preferentes, depositarias o deuda, el importe anterior de un aumento («de $1,42 a $1,52»), las partes de un total ni las tasas anualizadas. Las frases que siguen siendo ambiguas se descartan.
- **Ventana:** fechas ex posteriores al corte hasta `observe_after(corte)`, el día hábil 31 tras el corte.
- **Cruce:** cada dividendo del índice en la ventana debe coincidir con anuncios que digan lo mismo. El importe debe coincidir con margen de 0,0005 USD tras deshacer splits posteriores; Yahoo redondea a tres decimales y guarda $0,1425 como $0,143. La fecha de registro debe ser la fecha ex o hasta 4 días después; con liquidación T+1 coinciden en días hábiles. Todo anuncio cuya fecha de registro pueda situar su fecha ex en la ventana, hasta donde llegue el índice, debe coincidir con un dividendo del índice.
- **Observación:** deciden el primer historial de anuncios, o el recibo que lo nombra, y el primer snapshot observados después de `observe_after`. Cada uno debe tener un sello RFC 3161 no anterior a su observación declarada. El índice debe llegar al menos 4 días más allá de la ventana, para ver un anuncio cuya fecha de registro caiga en un día sin mercado.
- **Fallo:** un dividendo sin anuncio, con anuncios contradictorios o un anuncio sin dividendo deja la acción, y con ella el origen, sin flujos verificados. No se estima ni se rellena nada.

## Por qué no bolsa ni proveedor

La opción elegida pedía un historial de bolsa o de proveedor con fechas de pago. Ninguno resultó utilizable de forma automática y legítima el 13-dic-2026:

- El historial de dividendos de Nasdaq cierra la conexión a clientes que no son navegadores. No se suplanta un navegador.
- Las condiciones de uso de stockanalysis.com prohíben bots, scrapers y la recogida automática.
- Los eventos de calendario de Yahoo responden 401 sin un token de sesión de navegador y solo dan el próximo dividendo.
- Los datos de investigación de FMP se limitan a repositorios privados, según el README.

Los anuncios del emisor ante la SEC cumplen el mismo fin: fechas de pago automatizables, contrastadas con el historial de Yahoo ya sellado. Además, son documentos oficiales e inmutables.

## Reglas congeladas

`rules_registry` fija el hash de cada versión de las reglas de extracción y cruce. Una regla nueva va en un archivo nuevo, se añade al registro con un commit fechado y solo decide cortes posteriores a su día de registro. Cada origen se decide con la última versión registrada antes de su corte y nunca se vuelve a decidir. Así, ninguna regla escrita después de un corte, con su resultado ya visible, puede admitir o excluir ese origen. Las pruebas fallan si el archivo registrado cambia sin un registro nuevo. La versión 2 decide cortes desde el 14-dic-2026: el primero posible es el 31-dic-2026, y el 30-nov quedó ausente.

**Cuándo se puede registrar otra versión (13-dic-2026).** El recolector escribe los historiales solo con la última versión registrada. Por eso, una versión registrada entre el corte de un origen y su observación dejaría a ese origen sin ningún historial hecho con sus propias reglas. Hasta que el recolector lleve un historial por cada versión pendiente, no se registra una versión nueva entre el corte de un origen decidido con otra anterior y 14 días después de su `observe_after`. Los 14 días cubren caídas del refresco o del sellado. `v3_admission.py` publica cualquier conflicto en `rules_registration_conflicts`, y una prueba lo rechaza. Para el corte del 31-dic-2026, el plazo vence el 26-feb-2027.

**Precisión del mismo día.** Ese plazo vale solo si no hay más cortes. Con capturas mensuales, cada corte abre su plazo antes de que venza el anterior. El corte del 29-ene-2027 bloquea hasta el 29-mar-2027, y el del 26-feb-2027, hasta el 26-abr-2027. Mientras siga la recolección mensual no queda ningún día libre. Por eso, cualquier versión registrada después del 31-dic-2026 exige antes que el recolector escriba un historial por cada versión con orígenes pendientes. La prueba lo comprueba con los dos primeros cortes.

## Bitácora de ensayos

`trial_log` guarda cada versión medida, también las no registradas.

- **Versión 1, borrador no registrado** (commit 04fbfde9, ejecución 49081677013 del 13-dic-2026). Se midió sobre las 160 acciones del snapshot generado el 13-dic-2026 a las 07:04:41 UTC, con 8-K desde el 1-sep-2025 y fechas ex entre el 30-nov-2025 y el 7-dic-2026. De 558 dividendos indexados en 133 acciones, emparejó 121. Solo 22 pagadoras quedaron completas. De las 111 incompletas, 70 no tenían en ningún 8-K una frase de dividendo con fecha de registro y de pago, 17 solo tenían frases descartadas y 24 tenían anuncios leídos que no cubrían todos sus dividendos. Descartó 86 frases: 25 sin importe, 24 con varias fechas, 22 por otra clase de acción y 15 con varios importes. Además, tomó el importe anterior de un aumento en TXN y rechazó por redondeo binario los importes de HPE que Yahoo guarda con tres decimales.
- **Versión 2, registrada.** Lee las redacciones que la versión 1 descartó o leyó mal; cada una es una prueba de [`test_sec_dividend_declarations.py`](../tests/test_sec_dividend_declarations.py). Se midió en la ejecución 49084797261 del 13-dic-2026, sobre el commit 8987140b y con el mismo snapshot archivado (`data/snapshots/2026-12/2026-12-13T070441530417Z.json`) y la misma ventana:
  - Emparejó 154 de los 558 dividendos indexados. Quedaron completas 29 pagadoras y 27 acciones sin dividendos, sin conflictos.
  - De las 104 pagadoras incompletas, 71 no tenían en ningún 8-K una frase de dividendo con fecha de registro y de pago, 4 solo tenían frases descartadas y 29 tenían anuncios leídos que no cubrían todos sus dividendos.
  - Descartó 30 frases: 7 sin importe, 7 con varias fechas, 12 por otra clase de acción y 4 con varios importes.
  - Leyó mal un anuncio: en JNJ tomó como importe la tasa anual anterior ("compared to the previous rate of $5.20 per share"). Ningún dividendo indexado coincidía con él, así que el cruce dejó a JNJ incompleta, que es el lado seguro del error.
  - Es una medición dentro de la muestra: los fallos de la versión 1 en esta misma ventana guiaron la versión 2. No estima la exactitud de la extracción en ventanas nuevas.
- **Corrección del 13-dic-2026.** Al registrarse, esta bitácora y los límites conocidos decían que 89 pagadoras no tenían en ningún 8-K una frase con fecha de registro y de pago. En realidad, 89 eran las incompletas sin frases descartadas, e incluían 19 con anuncios leídos (CI entre ellas); la cifra correcta era 70. La corrección se añadió a `corrections` sin reescribir el texto registrado. Era un recuento descriptivo: ninguna regla, parámetro ni decisión de admisión lo usó.
- **Rutas de informes periódicos, medidas y no registradas.** Se midieron en la ejecución 49105110694 del 13-dic-2026, con el commit 3f2c99d2, en tres tramos sucesivos y 5473 peticiones. Son una fuente distinta de la registrada. Necesitarían una enmienda nueva con su propia regla de observación, porque estos informes se presentan semanas o meses después de los dividendos que describen. La sonda aplicó las reglas de la versión 2, sin cambios, al documento principal de 669 informes presentados desde el 1-sep-2025: 519 10-Q, 149 10-K y un 10-Q/A. Usó las mismas 133 pagadoras, el mismo snapshot y la misma ventana:
  - Con solo 8-K emparejó 154 dividendos y completó 29 pagadoras, lo mismo que la medición de la versión 2.
  - Con solo el texto de los informes emparejó 179 y completó 34. Con 8-K y texto juntos emparejó 242 y completó 45. Las 16 nuevas son ABBV, AMT, BAC, BKNG, CI, DE, DHR, EOG, FAST, GS, HUM, ICE, MPC, PFE, TMUS y WEC. Ninguna pagadora completa con 8-K dejó de estarlo.
  - En ACN, el texto destapó un dividendo que falta en el índice de Yahoo: $1,63 con registro el 13-ene-2026. Otros anuncios del texto no tuvieron dividendo indexado por diferencias de representación. Yahoo junta en un dividendo de $7,45 los de $1,30 y $6,15 que CME pagó con registro el 10-mar-2026. En FDX, Yahoo reexpresó tras la escisión de 2026 dos dividendos de $1,45. Además, el 10-K de PSX da dos fechas de registro (23 y 25-feb-2026) para un mismo dividendo.
  - La vía iXBRL no emparejó ninguno. Solo 38 informes de 9 pagadoras etiquetan fechas de dividendo, y nunca en el contexto de un importe por acción.
  - Entre las acciones de las 33 propuestas diarias selladas del 23-oct al 11-dic-2026, solo CI y EOG pasan a estar completas. C, CMCSA, HON, NKE, TFC y USB no tienen ningún anuncio fechado en ninguna ruta, y C figura en 5 de las 8 propuestas con acciones. Las pseudoventanas mensuales que superarían la segunda fase pasarían de 260 a 262 de 330.
  - **Decisión: no se registra para el corte del 31-dic-2026.** Las propuestas selladas apenas cambian. A cambio, todo origen con acciones esperaría un informe periódico que puede llegar más de cinco meses después de su ventana. El trimestre que contiene la ventana puede cerrar hasta tres meses después, y el 10-K se presenta hasta 60 días más tarde, o 75 con prórroga. Un registro posterior exige primero llevar un historial por cada versión pendiente (véase arriba). La medición es dentro de la muestra: misma ventana y mismo snapshot.

Estas mediciones prueban la extracción sobre dividendos pasados. No leen ningún resultado confirmatorio ni dicen nada sobre la capacidad predictiva del motor.

## Qué no cambia

La prueba `ranking_ic:21`, sus umbrales y la muestra de 120 meses; la vigilancia de daño; las referencias; la ejecución; los costos; la cohorte de código; la primera fase del auditor; y las historias de emisor para los ETF y SPY.

## Límites conocidos

- No se detecta un dividendo que falte a la vez en los anuncios y en el índice. Ya ha ocurrido. En todas las instantáneas archivadas que traen su índice (75 de ACN y de AON y 81 de CB, del 26-oct al 13-dic-2026), el de Yahoo carece de dos dividendos trimestrales de cada una de estas acciones:
  - ACN: 10-oct-2025 y 13-ene-2026.
  - AON: noviembre de 2025 y febrero de 2026.
  - CB: septiembre y diciembre de 2025.

  En ACN lo confirman sus propios 10-K y 10-Q. En AON y CB se deduce de un intervalo de 273 días en pagadoras trimestrales. `distribution_index` las marca igualmente con `complete_ex_date_index`, que el refresco pone siempre. Ninguna de las tres tiene anuncios fechados en un 8-K, así que una ventana con uno de esos dividendos habría pasado con cero eventos. Los dividendos posteriores sí entraron en el índice: el de AON del 2-nov-2026 aparece en el snapshot del 3-nov. Se buscaron huecos en las 230 series con al menos cuatro dividendos desde 2022, marcando los intervalos de más de 1,6 veces la mediana. No salió ningún otro hueco de un trimestre o más en acciones.
- Las empresas que anuncian dividendos sin 8-K dejan sus acciones sin flujos verificados. En la medición de la versión 2, 71 de las 133 acciones con dividendos indexados no tenían ninguna frase fechada en un 8-K y otras 29 solo para parte de sus dividendos. Ninguna regla de extracción las cubre: hace falta otra fuente del emisor, que exigiría un registro nuevo. Véase [fuentes de distribuciones](fuentes-distribuciones-emisor.md).
- Yahoo también reexpresa importes anteriores por escisiones (spin-offs). Un importe reexpresado no se empareja y deja la acción sin flujos verificados en esa ventana.
- La tolerancia de 4 días y el margen de la ventana no certifican un calendario bursátil.
- Esto es una entrega técnica. No aporta evidencia predictiva ni económica.
