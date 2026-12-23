# Registro: las pérdidas que anuncia el fondo, 1928–2018

**Fecha de registro:** 23-dic-2026 UTC, **antes de ejecutar ningún pronóstico sobre estos datos.** Contrato: [estudio-riesgo-fondo-1928-2018-v1.json](estudio-riesgo-fondo-1928-2018-v1.json).

**Pregunta.** ¿Se cumplen las pérdidas que anuncia el núcleo de precios del fondo, y anticipa cuándo hay más riesgo, en décadas que nunca se usaron para puntuarlo?

**Por qué ahora.** El [orden de acciones](registro-orden-acciones-2011-2022.md) no quedó respaldado y `fondo-v2` no lo usa. Lo que el fondo sí publica es una cifra de riesgo. La [prueba de 2008–2019](registro-riesgo-precios-2008-2019.md) quedó inconclusa por tener solo 102 meses sin solapamiento; el mercado diario de EE. UU. desde 1926 permite usar 763, y 383 para la mezcla del fondo.

**Qué se ejecuta.** El mismo código que usa el fondo, sin cambiar parámetros:

- **Cifra mensual:** `price_risk_replay.mjs`, modelo desplegado, al cierre de cada mes. La pérdida anunciada es la que solo debería superarse el 5 % de las veces en 21 sesiones.
- **Cifra anual:** `engineRisk`, la función que calcula el riesgo que muestra el panel del fondo, al último cierre de cada diciembre y para las 252 sesiones siguientes.

Producción simula 2.000 trayectorias; aquí son 10.000, solo para reducir el ruido de la simulación.

**Dos carteras:**

| Cartera | Composición | Cifra mensual | Cifra anual |
|---|---|---|---|
| Mercado | 100 % acciones de EE. UU. | jun-1928 a abr-2008 | dic-1928 a dic-2018 |
| Mezcla del fondo | 70 % acciones, 25 % Treasury a 10 años, 5 % efectivo | ene-1964 a abr-2008 | dic-1964 a dic-2018 |

La parte mensual termina donde empezó la prueba anterior. La anual llega hasta 2018 para incluir la crisis de 2008; ese periodo ya se había mirado, pero solo a plazos de hasta 21 sesiones.

**Tres afirmaciones y su regla de veredicto:**

- **A · La pérdida mensual se cumple.** *Respaldada* si la prueba de Kupiec no la rechaza en ninguna cartera (Holm al 5 %) y la cota superior exacta del 95 % no pasa del 12 %, el límite de la prueba anterior. *No respaldada* si la rechaza en alguna.
- **B · El modelo anticipa el riesgo.** Se compara con suponer siempre el riesgo promedio conocido hasta esa fecha, con la misma media. La medida es el CRPS, que evalúa la distribución completa. *Respaldada* si mejora con p < 0,05 en las dos carteras. *No respaldada* si no mejora en alguna.
- **C · La pérdida anual se cumple.** *No respaldada* si los años peores que lo anunciado son más del 5 % con p < 0,05 (Holm) en alguna cartera. *Respaldada* si no ocurre y la cota superior exacta en la cartera de mercado, que tiene más años, no pasa del 12 %.

En los demás casos, *inconclusa*.

**Consecuencias, fijadas de antemano:**

- Si A o C fallan porque hay más pérdidas de las anunciadas, se dirá junto a la cifra del fondo y se propondrá un modelo de riesgo corregido, con su propio registro.
- Si A y C se respaldan, el fondo podrá decir que su cifra de pérdida se cumplió en este periodo.
- Si B se respalda, el componente de riesgo queda anotado como predictivo en historia independiente. El registro en vivo continúa.
- En ningún caso cambian los pesos, las órdenes ni los parámetros del fondo.

**Datos.** Mercado: rendimiento diario total de la [biblioteca de Kenneth French](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html), con datos de CRSP. Bono: Treasury a 10 años aproximado desde la tasa diaria DGS10 de FRED, la misma construcción ya registrada para el fondo. El [archivo](../data/historical/fund-risk-holdout-v1/returns.csv.gz) queda fijado por huella SHA-256 y se genera con `python scripts/fund_risk_holdout_inputs.py <zip>`.

**Qué se sabía antes de registrar.** Las grandes caídas del siglo son conocidas, y que la volatilidad se agrupa es un hallazgo antiguo sobre esta misma serie. El parámetro 0,94 lo publicó RiskMetrics en los años noventa, dentro del periodo. La prueba del momento de riesgo usó 1964–2018, pero midió el resultado de una cartera, no este núcleo ni sus pérdidas anunciadas. El código se probó solo con series simuladas.

**Sensibilidad.** En la cartera de mercado, la prueba mensual rechaza desde 53 meses peores que lo anunciado (6,9 %). Si la tasa real fuera del 7 %, lo detectaría algo más de la mitad de las veces; si fuera del 8 %, casi nueve de cada diez. La anual se respalda con 4 años o menos de 91 y se rechaza desde 10, así que entre medias queda inconclusa.

**Límites.** El fondo también tiene acciones de otros países y un fondo agregado de bonos, sin historia diaria tan larga. La serie es la revisión actual. La cifra anual tiene pocos años independientes. La prueba trata del riesgo, no del rendimiento esperado, la selección ni el valor neto, y la historia no garantiza el futuro. No se permite cambiar el diseño después de ver el resultado.

## Resultado (23-dic-2026 UTC)

Registro publicado en [`5e0ceb7`](https://github.com/Hardnyx/Trading/commit/5e0ceb71ebbe55df422090821469e6a26518daca) antes de ejecutar. Se corrió una vez: `node scripts/fund_risk_holdout.mjs` y `python scripts/fund_risk_holdout_verdict.py`. Detalle: [auditorias/riesgo-fondo-1928-2018.json](auditorias/riesgo-fondo-1928-2018.json).

| Afirmación | Mercado | Mezcla del fondo | Veredicto |
|---|---|---|---|
| **A · La pérdida mensual se cumple** (se espera un 5 % de meses peores) | 78 de 763: 10,2 % (8,2–12,6 %) | 33 de 383: 8,6 % (6,0–11,9 %) | **No respaldada** |
| **B · El modelo anticipa el riesgo** (mejora del CRPS) | +1,7 %, p = 0,040 | +1,1 %, p = 0,11 | **Inconclusa** |
| **C · La pérdida anual se cumple** (se espera un 5 % de años peores) | 4 de 91: 4,4 % (1,2–10,9 %) | 3 de 55: 5,5 % (1,1–15,1 %) | **Respaldada** |

**La cifra que muestra el fondo, la anual, se cumplió.** Los años peores que lo anunciado empezaron en dic-1936, dic-1972, dic-1973 y dic-2007. En esos cuatro, el mercado perdió en promedio un 29,1 %, frente a un 30,2 % anunciado para el peor 5 % de los años. El promedio esconde fallos: en 2008 perdió un 37,5 % y lo anunciado era un 32,4 %.

**La cifra mensual se queda corta.** Los meses peores que lo anunciado fueron el doble de los previstos en la cartera de mercado. A un día la cifra se cumple (4,8 % en el mercado y 4,3 % en la mezcla) y a cinco días ya no (8,9 % y 9,8 %).

**De dónde viene el fallo.** Esto se miró después y no es una prueba ([cálculo](auditorias/riesgo-fondo-1928-2018-seguimiento.json), `python scripts/fund_risk_holdout_followup.py`):

- **El centro del pronóstico.** El ensayo mensual supone que seguirá el rendimiento medio de los últimos 500 días, y tras dos años buenos eso reduce la pérdida anunciada. La cifra anual del fondo no lo hace: usa media cero. Con media cero, los meses peores habrían sido 52 de 763 (6,8 %) y 23 de 383 (6,0 %).
- **Días que se encadenan.** Entre 1964 y 1986, un día de subida o bajada del índice tendía a repetirse al siguiente (autocorrelación de 0,24), y el modelo supone que los días son independientes. Las pérdidas de un mes se acumulaban más de lo previsto. Desde 1987 esa autocorrelación es casi cero, y la cifra mensual se cumplió: 9 de 184 meses en el mercado y 7 de 184 en la mezcla.

**Anticipar el riesgo.** A un día, el modelo mejora con claridad al riesgo promedio (6,8 % y 2,4 %, p < 0,001). A 21 sesiones la ventaja se reduce y en la mezcla del fondo no alcanza el umbral registrado.

**Qué corresponde hacer, según lo registrado:** el panel del fondo dice desde hoy, junto a su cifra de riesgo, que la anual se cumplió y que la mensual se quedó corta. Se propone un modelo mensual corregido, con media cero y un ajuste cuando los días se encadenan, que necesita su propio registro y datos no usados aquí. No cambian los pesos, las órdenes ni los parámetros del fondo.
