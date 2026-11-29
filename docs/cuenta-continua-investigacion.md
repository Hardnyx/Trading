# Decisiones mensuales con estado de cuenta continuo

**Hito:** H3.3, integración de estado patrimonial. **Estado:** prototipo de investigación con pruebas sintéticas; ninguna cohorte confirmatoria nueva está activada.

## Problema y alcance

El \`referenceRequest\` fijo de v2 usa \`settings.account.enabled=false\`, \`capital=100000\` y ninguna posición anterior. Repetirlo cada mes supone abrir una cuenta nueva en efectivo, no gestionar una cartera existente. Aplicar sus pesos después a una cuenta ya invertida cambiaría el problema de decisión y podría atribuir retrospectivamente al motor órdenes que nunca calculó.

El compositor v0.35.0 ya admite un estado explícito: \`settings.account={enabled:true,cash,positions:[{symbol,quantity,costBasis}]}\`. El adaptador \`scripts/continuous_account_origin.mjs\` aprovecha esa interfaz sin modificar el núcleo de precios, la política, las semillas, los límites ni los archivos congelados del protocolo.

**La diferencia entre una cuenta inicial vacía y una cuenta existente puede alterar realmente la decisión.** Por eso el adaptador crea la cohorte distinta \`continuous-account-research-v1\` y no reemplaza los sellos de \`full-engine-prospective-registration-v2\`. Nunca se mezclan resultados de las dos políticas como si fueran un mismo experimento.

## Contrato de continuidad

El operador proporciona el snapshot original del cierre, el resultado íntegro de \`full_engine_cash_ledger.mjs\`, sus bytes exactos y la hora de emisión. \`prepareContinuousAccountRequest\` exige:

1. El último NAV y el snapshot corresponden **al mismo cierre observado**, posterior a la sesión y anterior a la siguiente apertura conservadora; no hay una marca futura en precios, órdenes, flujos ni NAV.
2. El libro termina íntegro en esa fecha, con identidad diaria conciliada, cantidades reales hipotéticas, efectivo liquidado no negativo y ausencia de posiciones ocultas.
3. Cada posición tiene cierre bruto original en USD y cantidad exacta que concilia con \`final_units\`; la suma de valores y efectivo coincide con NAV.
4. No hay dividendos por cobrar pendientes, retenciones diferidas ni otras partidas que \`currentAccount\` no pueda representar. Si los hay, el adaptador **rechaza el nuevo origen**; no los agrega al cash.
5. Se preserva el mandato y el costo del preset de referencia, sin buscar otro seed, horizonte o presupuesto de búsqueda para ajustar el resultado.

Se genera una solicitud de \`composeMultiStart\` con la misma lógica y búsqueda original, pero cuenta habilitada, capital igual al NAV y cantidades traídas del libro. Se registra SHA256 de los bytes del estado previo y se mantiene explícita la condición \`confirmatory_eligible=false\`. \`continuousAccountHandoff\` evita que la fase de investigación altere la semilla o el presupuesto. \`composeContinuousAccountResearch\` es una entrada separada de investigación; **no llama a \`captureMonthlyProposal\`**, no produce un sello v2 y no certifica la fuente ni la primera publicación por sí misma.

## Qué se ha demostrado y qué no

Las pruebas verifican la igualdad entre cantidades y pesos reconstruidos por el propio \`currentAccount\`, la conservación del cash, la ausencia de filtración desde fechas futuras y el rechazo de derechos por cobrar. No existe una secuencia mensual de decisiones nuevas compuesta y sellada con entradas originales. Los hechos de mercado, días feriados, pagos efectivos y cumplimiento de órdenes aún no están certificados.

La cohorte adicional queda asentada en el registro append-only de intentos, sin selección de variante por rendimiento. Antes de proponer pruebas confirmatorias deberán registrarse expresamente su política, origen inicial, calendario, reglas de cuenta, incertidumbre, potencia y muestras futuras independientes, conforme a la [política de sobreajuste](politica-control-sobreajuste.md).

**Pruebas:** \`node --test tests/continuous-account-origin.test.mjs\`. H3.3 no se cierra hasta reproducir una cadena de decisiones mensuales y una cuenta continua con datos de primera captura y todas las partidas reconciliadas.

**Inmutabilidad entre preparación y ejecución:** el adaptador conserva además los SHA256 de la solicitud completa y del snapshot de decisión. Antes de ejecutar el motor, los coteja con sus entradas actuales; así se rechaza un cambio posterior de supuestos, precios o datos de mercado aun cuando se conserve la misma fecha de corte. No son certificados de primera publicación externos.

## Cuenta con derechos por cobrar: cohorte v2 de investigación

`prepareSegregatedAccountRequest` conserva el NAV contable, pero prepara la decisión sobre **NAV invertible = NAV total menos derechos pendientes**. El estado original incluye el importe de cada derecho, su ex-date, pay-date, cantidad e importe por participación. La función exige que cada derecho coincida con un único asiento de devengo ya registrado, que no haya sido pagado y que la suma concilie con el NAV. Un evento con fuente futura, una divergencia o un derecho duplicado provoca rechazo.

El motor v0.35.0 no modifica su ley de retornos ni optimiza los derechos como activos negociables. Solo recibe cantidades y efectivo disponibles en `settings.account`, mientras el informe mantiene `total_account_nav`, `investable_account_nav`, `segregated_receivables`, `account_basis` y el hash del libro. El libro de ejecución reconoce el mismo `account_basis='settled-investable-only'` exclusivamente cuando se identifica la cohorte `continuous-account-research-v2`; no transforma retroactivamente ninguna decisión del protocolo integral v2.

La cohorte anterior `continuous-account-research-v1` sigue rechazando derechos pendientes. Esta modificación es deliberadamente incompatible para propósitos de investigación; no se suman sus resultados. Las pruebas comprueban derechos pendientes, asientos repetidos, cálculos de capital y pagos posteriores sin utilizar retornos para elegir un parámetro. Se mantiene pendiente la certificación del origen independiente, la fecha de primera publicación, el calendario oficial y la cuenta continua sobre sellos reales. El reconocimiento contable de un derecho **no acredita que el emisor realmente lo haya pagado**.

**Prueba de extremo a extremo sintética:** el libro se cierra en el ex-date con 10 USD por cobrar, 500 USD de efectivo y 495 USD en acciones. La solicitud de investigación lleva 995 USD invertibles y conserva un NAV total de 1.005 USD; al siguiente cierre, el rebalanceo de 25 % en acciones utiliza únicamente los 995 USD, y la cuenta conserva el derecho hasta su fecha de pago. La prueba compara literalmente el prefijo de NAV anterior con el de la ejecución completa y exige residuo contable nulo. No certifica precios ni dividendos reales.

## Replay del calendario de desarrollo

`scripts/historical_account_replay.mjs` parte de USD 100.000 en efectivo en el primer corte con entradas auditadas. Cada composición recibe las posiciones y el efectivo conciliados al cierre de decisión, con los dividendos por cobrar segregados del capital invertible. El motor conserva el preset de referencia y su presupuesto de búsqueda. Los 22 cortes excluidos mantienen su motivo registrado y la cuenta sigue contabilizando las sesiones intermedias.

El libro aplica cada rebalanceo al cierre de la primera sesión posterior al corte. Usa el historial de SPY del repositorio para identificar las sesiones y requiere cierres en la misma base de participaciones e historia de liquidaciones para cada posición. El manifiesto de junio a septiembre combina los cierres archivados en la foto auditada del 30 de septiembre de 2024 con las distribuciones declaradas por los emisores. Una compra al cierre del ex-date no devenga esa distribución. El efectivo sin intereses observados se contabiliza a tasa cero.

```bash
node scripts/historical_account_replay.mjs --verify-inputs
node scripts/historical_account_replay.mjs \
  --settlements data/historical/full-engine-replay-v1/settlement-june-september-2024.json
```

La salida predeterminada es `out/historical-account-development.json`. Contiene la decisión, las huellas de la foto, la calibración y el estado patrimonial que la originaron. Conserva la hora de cálculo fuera de la huella reproducible de la decisión. También registra el diario, el NAV por sesión y el primer bloqueo con su fecha. El código de salida 2 indica una ejecución parcial con informe. El argumento `--settlements` admite también un JSON con `assets` en el formato del libro de efectivo, con `history`, `distributions` y `splits` por instrumento. La procedencia y la identidad de esas series se verifican al prepararlas.

**Resultado observado el 28 de noviembre de 2026.** Se ejecutó el compositor en el tramo inicial y se amplió la cobertura de liquidaciones sobre las siete posiciones compradas. Al encadenar ambas ejecuciones, las 15 huellas de solicitud coincidieron con las entradas del motor derivadas de la cuenta continua. El diario concilia 460 sesiones hasta el 30 de septiembre de 2024. Los cierres de junio, agosto y septiembre dieron decisiones de mantener posiciones. El replay independiente que reinicia la cuenta en efectivo había propuesto rebalanceos en los tres cortes. El 1 de octubre queda fuera de la cobertura de precios del manifiesto y es la primera sesión pendiente.

El alcance se limita al periodo de desarrollo. Los cierres proceden de revisiones recuperadas posteriormente y los timestamps conservan la fecha real de recuperación. Las decisiones del replay carecen de sello contemporáneo y quedan excluidas de la confirmación prospectiva.

## Continuación hasta diciembre de 2025

El manifiesto ampliado cubre las siete posiciones desde su compra en junio de 2024 hasta el 31 de diciembre de 2025. Los cierres de seis instrumentos proceden de la foto auditada de diciembre de 2025. Para LKQ se enlazan la foto auditada de septiembre y una respuesta posterior con cierres diarios en USD. La verificación exige igualdad con los 21 cierres superpuestos, la huella de la serie normalizada y consistencia de fechas exdividendo e importes con el historial y los emisores. El manifiesto registra las fuentes de los importes y fechas de pago. [Manifiesto de liquidaciones](../data/historical/full-engine-replay-v1/settlement-june-2024-december-2025.json)

```bash
manifest=data/historical/full-engine-replay-v1/settlement-june-2024-december-2025.json
quote=out/lkq-q4-2025-chart.json
url=$(node -p "require('./' + process.argv[1]).assets.find(row => row.symbol === 'LKQ').quote_extension.source_url" "$manifest")
mkdir -p out
curl --fail --location --user-agent 'Mozilla/5.0' "$url" --output "$quote"
node scripts/historical_account_replay.mjs --verify-inputs --settlements "$manifest" --quote-response "$quote"
node scripts/historical_account_replay.mjs --settlements "$manifest" --quote-response "$quote"
```

Se preservaron las 15 decisiones y las 460 sesiones del tramo previo. El compositor volvió a calcular cinco cortes entre diciembre de 2024 y septiembre de 2025 y mantuvo las siete posiciones en todos. El libro acumuló **774 sesiones**, **20 decisiones conciliadas hasta la sesión siguiente** y **69 cobros de dividendos** por USD 5.683,76. Al cierre del 31 de diciembre de 2025 conciliaba USD 101.197,69 de NAV, con una diferencia diaria máxima de aproximadamente USD 0,0000000033.

La decisión del 31 de diciembre quedó bloqueada. El libro valoró las 232,080957 acciones de LKQ a USD 30,200001 por acción. La foto de decisión excluye LKQ después de su salida del S&P 500, efectiva el 22 de diciembre. Falta admitir en el motor el riesgo y la valoración de una posición arrastrada fuera del universo de nuevas compras, con fuentes fechadas al corte. [Anuncio de S&P Dow Jones Indices](https://www.spglobal.com/spdji/en/documents/indexnews/announcements/20251205-1480992/1480992_december2025rebalance.pdf)

## Posiciones fuera del universo hasta marzo de 2026

El modo retrospectivo admite evidencia adicional para posiciones ya existentes que falten en la foto de decisión. El compositor las simula en la cartera de referencia con la misma metodología de riesgo, sin incorporarlas a las referencias transversales ni a los nuevos objetivos. La regla de elegibilidad vigente excluye esas posiciones de un objetivo de rebalanceo y una decisión de mantener conserva las cantidades. El adaptador sólo añade posiciones acreditadas y no sustituye instrumentos en la foto auditada.

Para LKQ, los retornos ajustados concilian sobre las 21 sesiones superpuestas y se reescalan al cierre bruto de cada corte. Para diciembre se emplea el BPA diluido TTM de USD 2,71 de los estados disponibles en octubre. Para marzo se extrajo el BPA diluido de USD 2,35 publicado en el 10-K del 19 de febrero de 2026 con el extractor de hechos existente. El motor recibe únicamente observaciones hasta su fecha de decisión y los pagos posteriores se aplican en el libro. [Manifiesto de posiciones](../data/historical/full-engine-replay-v1/incumbents-december-2025-march-2026.json) · [10-Q de octubre](https://www.sec.gov/Archives/edgar/data/1065696/0001065696-25-000063-index.htm) · [10-K anual](https://www.sec.gov/Archives/edgar/data/1065696/0001065696-26-000012-index.htm)

```bash
manifest=data/historical/full-engine-replay-v1/settlement-june-2024-march-2026.json
incumbents=data/historical/full-engine-replay-v1/incumbents-december-2025-march-2026.json
quote=out/lkq-through-march-2026-chart.json
url=$(node -p "require('./' + process.argv[1]).assets.find(row => row.symbol === 'LKQ').quote_extension.source_url" "$manifest")
mkdir -p out
curl --fail --location --user-agent 'Mozilla/5.0' "$url" --output "$quote"
node scripts/historical_account_replay.mjs --verify-inputs --settlements "$manifest" --incumbents "$incumbents" --quote-response "$quote"
node scripts/historical_account_replay.mjs --settlements "$manifest" --incumbents "$incumbents" --quote-response "$quote"
```

Se conservaron las 20 decisiones y las 774 sesiones anteriores. El motor decidió mantener la cartera el 31 de diciembre de 2025 y el 31 de marzo de 2026, con LKQ representada en ambos cálculos. La decisión de diciembre se concilió en la sesión del 2 de enero. El libro suma **835 sesiones**, **22 decisiones calculadas**, **21 conciliadas hasta la sesión siguiente** y un NAV al 31 de marzo de USD 104.773,37. El 1 de abril es la primera sesión fuera del manifiesto. El caso pertenece al periodo de desarrollo.

## Tramo final del calendario de desarrollo

El manifiesto usa la foto auditada del 30 de septiembre de 2026 y enlaza los cierres de la sesión siguiente mediante huellas y precios brutos superpuestos. Los dividendos con fecha exdividendo en esa sesión se registran como derechos hasta su fecha de pago. Para las decisiones ya archivadas, se conserva la serie ajustada que se usó originalmente. Sus precios brutos hasta cada corte deben coincidir con la serie ampliada. [Manifiesto de liquidaciones](../data/historical/full-engine-replay-v1/settlement-june-2024-october-2026.json)

Los cortes de abril y junio comparten el recibo de hechos financieros de LKQ al 30 de abril. El 10-Q se aceptó a las 15:36:22 de Nueva York. El extractor conservó el BPA diluido anual de USD 2,35 como última observación comparable bajo la etiqueta estándar, e incorporó los hechos trimestrales disponibles. Agosto y septiembre usan los hechos disponibles tras el 10-Q del 30 de julio, con BPA diluido TTM de USD 1,79. [10-Q de abril](https://www.sec.gov/Archives/edgar/data/1065696/000106569626000033/lkq-20260331.htm) · [10-Q de julio](https://www.sec.gov/Archives/edgar/data/1065696/000106569626000044/0001065696-26-000044-index.html)

```bash
manifest=data/historical/full-engine-replay-v1/settlement-june-2024-october-2026.json
prior=data/historical/full-engine-replay-v1/settlement-june-2024-march-2026.json
incumbents=data/historical/full-engine-replay-v1/incumbents-december-2025-september-2026.json
frozen=out/lkq-through-march-2026-chart.json
mkdir -p out
url=$(node -p "require('./' + process.argv[1]).assets.find(row => row.symbol === 'LKQ').quote_extension.source_url" "$prior")
curl --fail --location --user-agent 'Mozilla/5.0' "$url" --output "$frozen" || exit 1
quotes=()
while IFS=$'\t' read -r symbol url; do
  file="out/settlement-october-2026-$symbol.json"
  curl --fail --location --user-agent 'Mozilla/5.0' "$url" --output "$file" || exit 1
  quotes+=(--quote-response "$file")
done < <(node -e "for (const row of require('./' + process.argv[1]).assets) console.log(row.symbol + '\t' + row.quote_extension.source_url)" "$manifest")
node scripts/historical_account_replay.mjs --verify-inputs --settlements "$manifest" --incumbents "$incumbents" --frozen-quote-response "$frozen" "${quotes[@]}"
node scripts/historical_account_replay.mjs --settlements "$manifest" --incumbents "$incumbents" --frozen-quote-response "$frozen" "${quotes[@]}"
```

**Resultado observado el 29 de noviembre de 2026 en Lima.** Se cotejaron las huellas de las 22 decisiones anteriores y se comprobó la igualdad exacta de las primeras 835 sesiones del libro y sus asientos. Las cuatro decisiones restantes se calcularon con el preset y el presupuesto de búsqueda de referencia.

| Corte de 2026 | Decisión | Sesión conciliada |
|---|---|---|
| 30 de abril | Mantener siete posiciones | 1 de mayo |
| 30 de junio | Mantener siete posiciones | 1 de julio |
| 31 de agosto | Mantener siete posiciones | 1 de septiembre |
| 30 de septiembre | Mantener siete posiciones | 1 de octubre |

El libro pasa de 21 a **26 decisiones conciliadas hasta la sesión siguiente**, con **962 sesiones** desde el 30 de noviembre de 2022 hasta el 1 de octubre de 2026. Los 22 cortes excluidos conservan su motivo. En los 26 cortes auditados hubo 25 decisiones de mantener y una propuesta de compra ejecutada al cierre siguiente, el 3 de junio de 2024. Las siete compras tuvieron un costo simulado total de USD 42,73. El libro contabilizó 100 cobros de dividendos por USD 8.033,35. El residuo diario máximo fue de USD 0,0000000034 al redondear por exceso.

Al 1 de octubre el NAV fue USD 102.661,93, con USD 13.031,22 de efectivo liquidado y USD 140,83 en derechos de SGOV y TLT pagaderos el 6 de octubre, fuera del periodo contable. Los importes describen una sola trayectoria retrospectiva. La reconstrucción utiliza series recuperadas posteriormente. Para la confirmación se requieren pronósticos originales con sellos independientes y fuentes verificadas.
