# Resultados económicos integrales

**Hito H5 del [plan](plan-validacion-predictiva.md).** Versión: 25-dic-2026 UTC. Mide si la propuesta automática de la web, seguida una vez al año, gana dinero frente a carteras simples después de costos. [Registro previo](registro-propuesta-web-1966-2022.md), publicado antes de calcular. La opción de permitir acciones sueltas se mide [aparte](#con-acciones-sueltas-permitidas-20112022).

## En pocas palabras

De un dólar invertido en septiembre de 1966 quedarían en septiembre de 2022, sin descontar impuestos ni inflación:

| Cartera | 1 USD se convierte en | Al año | Caída máxima |
|---|---:|---:|---:|
| Mezcla del fondo: 70 % acciones, 25 % bonos, 5 % efectivo | 157 | 9,5 % | −37,6 % |
| Propuesta automática de la web | 38 | 6,7 % | −15,7 % |
| La misma mezcla, rebajada con efectivo al riesgo de la propuesta | 38 | 6,7 % | −16,8 % |

- **La propuesta automática no gana a la mezcla del fondo.** Rinde un 6,7 % al año en vez de un 9,5 %, a cambio de caídas mucho menores.
- **A igual riesgo, empata.** Lo mismo se consigue sin ningún motor, con un 27 % en acciones, un 10 % en bonos y un 63 % en letras del Tesoro, de media.
- **El motivo es la regla, no los costos.** El motor elige lo que mejor resiste en el peor de sus cinco modelos, y ese modelo supone que las acciones rinden como una letra del Tesoro. Por eso compró bonos en 54 de las 56 fechas y acciones en solo dos (tres con el tope de la página).
- **Permitir acciones sueltas no cambia nada.** En 11 fechas de 2011 a 2021 el motor no compró ninguna, y la cuenta quedó muy por debajo de la mezcla del fondo.

## Las cinco comparaciones

Diferencia de crecimiento al año, en puntos y con costos. Se mide con logaritmos, como fijó el protocolo; por eso la primera es de 2,5 puntos y no de 2,8. La segunda lectura usa el [tope de acciones de la página](registro-propuesta-web-1966-2022.md#enmienda-1-24-dic-2026-utc-antes-de-calcular-ningún-resultado). Cada veredicto toma la lectura menos favorable.

| Comparación | Lectura registrada | Con el tope de la página | p | Veredicto |
|---|---|---|---:|---|
| Propuesta automática frente a la mezcla del fondo | −2,5 (−5,4 a +0,4) | −2,6 (−5,4 a +0,4) | 0,97 | **No respaldada** |
| Propuesta automática a igual riesgo | 0,0 (−1,7 a +1,7) | 0,0 (−1,7 a +1,7) | 0,51 | **Inconclusa** |
| Propuesta automática frente a acciones y efectivo con la misma beta | +1,5 (−0,2 a +3,2) | +1,5 (−0,1 a +3,2) | 0,041 | **Inconclusa** |
| Variante frente a la mezcla del fondo | −1,5 (−3,9 a +1,0) | −1,6 (−4,0 a +0,8) | 0,92 | **Inconclusa** |
| Variante a igual riesgo | +0,8 (−0,5 a +2,1) | +1,0 (−0,1 a +2,1) | 0,11 | **Inconclusa** |

La **variante** es la misma regla, pero el modelo más pesimista solo limita el riesgo y no decide.

- **Por tercios del periodo**, la propuesta rindió 1,6, 1,9 y 4,1 puntos menos al año que la mezcla del fondo. A igual riesgo, −0,3, +0,7 y −0,5.
- **Dos comparaciones dependen de cuánto pierda el crédito.** Con la pérdida que supone el motor, menor que la de los fondos reales, todas las diferencias mejoran entre 0,2 y 0,6 puntos. La propuesta ganaría entonces a acciones y efectivo con la misma beta, y la variante, con el tope de la página, ganaría a igual riesgo. No cuenta como respaldo, porque el registro exige la lectura menos favorable.
- **La última comparación con la propuesta es la séptima prueba del protocolo v1.** Por sí sola tendría p = 0,041; corregida por las siete, 0,29.

## Las cuentas

| Cartera | 1 USD | Al año | Volatilidad | Caída máxima | Peor año | Años con pérdida |
|---|---:|---:|---:|---:|---:|---:|
| Propuesta automática | 38 | 6,7 % | 5,1 % | −15,7 % | −14,8 % | 8 |
| Variante | 69 | 7,8 % | 5,3 % | −12,9 % | −7,2 % | 6 |
| Mezcla del fondo, 70/25/5 | 157 | 9,5 % | 11,3 % | −37,6 % | −28,3 % | 12 |
| Mezcla más prudente, 50/45/5 | 108 | 8,7 % | 8,6 % | −24,9 % | −20,0 % | 10 |
| Mezcla del fondo, al riesgo de la propuesta | 38 | 6,7 % | 4,5 % | −16,8 % | −5,0 % | 7 |
| Mezcla del fondo, al riesgo de la variante | 44 | 7,0 % | 4,5 % | −13,9 % | −4,1 % | 8 |
| Solo bonos, AGG 95 % | 30 | 6,3 % | 5,2 % | −15,9 % | −13,8 % | 10 |
| Acciones y efectivo con la misma beta | 16 | 5,1 % | 1,9 % | −4,4 % | −1,6 % | 1 |
| Mantener la primera propuesta | 23 | 5,7 % | 3,0 % | −10,9 % | −9,7 % | 5 |

Son las cuentas de la lectura registrada. Con el tope de la página, la propuesta solo cambia en 5 de las 56 fechas y acaba en 38 USD. La variante lleva un 19 % en acciones en vez de un 14 % y acaba en 63 USD.

- **Al riesgo de la propuesta:** la mezcla del fondo con el efectivo necesario para tener la volatilidad que la propuesta tuvo el año anterior.
- **Misma beta:** acciones y efectivo con la sensibilidad a la bolsa de la propuesta. Es la referencia del [protocolo v1](protocolo-replay-integral-v1.md).
- **Mantener:** la primera propuesta, sin tocarla nunca más.

El [libro](../data/historical/web-proposal-history-v1/ledger.csv) tiene las 112 órdenes, con el dinero antes y después de cada una. Un segundo cálculo, por años en lugar de por días, llega al mismo dinero final.

## En qué se diferencian

| Peso medio | Acciones | Tesoro | AGG | Crédito (LQD, IGSB) | Efectivo | Duración |
|---|---:|---:|---:|---:|---:|---:|
| Propuesta automática | 0,7 % | 11,3 % | 31,2 % | 47,9 % | 8,8 % | 5,3 años |
| Variante | 14,3 % | 8,7 % | 24,3 % | 39,4 % | 13,4 % | 4,3 años |
| Mezcla del fondo | 70,0 % | 0,0 % | 25,0 % | 0,0 % | 5,0 % | 1,3 años |

Frente a acciones y efectivo con la misma beta, la propuesta rinde más, pero también arriesga más: presta a más plazo y a empresas, y su volatilidad es del 5,1 % frente al 1,9 %. Esa diferencia no se puede atribuir a la selección.

## Costos y supuestos

- **Costos:** 0,045 % de lo que se compra o vende (medio diferencial de 5 puntos básicos y 2 de deslizamiento). La propuesta mueve un 47 % de la cartera al año y paga un 0,02 %. Con costos triples, ninguna diferencia cambia más de 0,05 puntos.
- **Efectivo:** rinde como la letra a tres meses, para todas las carteras.
- **Impuestos:** no se descuentan.
- **Límites de la propuesta:** los de la página, hasta 50 % en acciones, 35 % por fondo y al menos 5 % en efectivo. En la lectura registrada, el fondo de acciones no podía pasar del 20 %.
- **Sin propuesta:** en 2002 y 2009 el motor no recomendó ninguna compra y la cuenta pasó el año en efectivo.

## Las cifras que muestra la página

En los 54 años con propuesta:

| | Anunciado | Ocurrió |
|---|---:|---:|
| Rendimiento medio del año | 6,3 % | 7,3 % |
| Años con pérdida | 8,0 | 8 |
| Años peores que el límite del 5 % | 2,7 | 5 |

La probabilidad de pérdida acertó en promedio. El límite del 5 % queda **inconcluso**: se superó en el 9,3 % de los años, pero con 5 casos puede ser azar (p = 0,13; intervalo de 3 a 20 %). El peor año empezó en septiembre de 2021: perdió un 14,8 % y el límite anunciado era un 9,3 %.

## Con los fondos reales

Las 15 decisiones de 2007 a 2021 se repitieron con los precios de los fondos de verdad. Coincide el 84 % de los pesos. La propuesta rindió 2,6 puntos menos al año que la mezcla del fondo (3,9 con los reconstruidos) y, a igual riesgo, 1,0 más (0,1). Quince años no bastan para un veredicto.

## Con acciones sueltas permitidas, 2011–2022

[Registro, enmienda y resultado](registro-cartera-acciones-2011-2022.md). El registro y la enmienda se publicaron antes de calcular ninguna cuenta. Son 11 decisiones, una cada septiembre, con las mayores empresas que tenía el S&P 500 ese día y las cuentas que ya habían presentado. Incluye las que después quebraron o fueron compradas.

Se midieron dos carteras: la que propone la página al activar la opción y la que elige el motor registrado, la «base limpia» que se sella cada día. **Ninguna de las dos compró una sola acción en las 11 fechas.** Con los datos del 24-dic-2026, la página tampoco compra ninguna.

| Cartera | 1 USD | Al año | Volatilidad | Caída máxima | Años con pérdida |
|---|---:|---:|---:|---:|---:|
| Página con acciones permitidas | 1,49 | 3,7 % | 3,9 % | −13,7 % | 2 |
| Motor registrado | 1,27 | 2,2 % | 2,2 % | −4,8 % | 1 |
| Mezcla del fondo, 70/25/5 | 2,82 | 9,9 % | 10,5 % | −24,8 % | 1 |
| La misma mezcla, al riesgo de la página | 1,56 | 4,1 % | 3,4 % | −6,7 % | 0 |

Diferencia de crecimiento al año, en puntos, con costos y corregida por las seis pruebas:

| Comparación | Página con acciones | Veredicto | Motor registrado | Veredicto |
|---|---|---|---|---|
| Frente a la mezcla del fondo | −5,8 (−10,9 a −0,6) | **No respaldada** | −7,2 (−12,1 a −2,1) | **No respaldada** |
| Frente a la misma mezcla a igual riesgo | −0,4 (−2,6 a +1,9) | **Inconclusa** | −0,7 (−1,9 a +0,5) | **No respaldada** |
| Frente a la página sin acciones | 0,0 (0,0 a 0,0) | **No respaldada** | −1,4 (−3,2 a 0,0) | **No respaldada** |

- **El motivo es el mismo:** la cartera tiene que resistir en el modelo más pesimista, que supone que las acciones rinden como una letra del Tesoro.
- **Fue una época buena para las acciones**, y la mezcla del fondo lleva un 70 %. Por eso las dos carteras del motor quedan tan lejos. A igual riesgo la diferencia es pequeña.
- **El último año salió al revés:** el motor quedó en efectivo y la mezcla perdió un 15 %.
- **Los porcentajes los puso el código:** en los 9 años en que invirtió, la página con acciones permitidas propuso lo mismo que sin ellas, y siempre una de las combinaciones del código: dos fondos de bonos al 35 % y un tercero al 25 %, con un 5 % de efectivo. El motor registrado, también en sus 8 años ([censo](auditorias/combinaciones-fijas-1966-2022.json)).

## Qué no se puede afirmar

- **Que el motor no sirva para nada.** A igual riesgo, una ventaja de hasta 2,3 puntos al año sigue siendo posible, y una desventaja de hasta 1,7 también.
- **Que el motor eligiera los porcentajes.** En 49 de los 54 años en que invirtió, 50 con el tope de la página, la propuesta automática fue una de las combinaciones que el código añade a su elección final, con los pesos escritos en él: dos fondos de bonos al 35 % y un tercero al 25 %, con un 5 % de efectivo, en 48, y dos al 35 % con el resto en efectivo en 1. AGG, IGSB y LQD, los fondos que la web proponía por defecto el 24-dic-2026, salieron en 34 años. Con los fondos reales, en los 12 años en que invirtió. La prueba midió sobre todo qué fondos elige el motor con esos pesos ([censo](auditorias/combinaciones-fijas-1966-2022.json)).
- **Que `fondo-v2` rindiera exactamente eso.** La mezcla medida tiene todas sus acciones en EE. UU.; el fondo tiene un 28 % en otros países.
- **Cuánto rendiría una cartera que sí llevara acciones sueltas.** El motor no formó ninguna en las 11 fechas de 2011 a 2021. En 2026 las ha llevado en 10 de sus 41 propuestas diarias selladas, y ninguna ha vencido. Lo que espera de cada una y su orden se midieron [aparte](resultados-predictivos-integrales.md) y no tienen respaldo.
- **Que la historia use exactamente el riesgo de la página.** En los datos del 24-dic-2026, 24 de los 260 activos, entre ellos SPY, usan un modelo de volatilidad ajustado. En la historia todos usan la volatilidad móvil sencilla.
- **Que un inversor de 1966 hubiera podido hacerlo.** El motor es de 2026 y los fondos se reconstruyeron con índices y tipos oficiales.
- **Que se confirme hacia adelante.** Es una prueba con el pasado, y ya se sabía que las acciones ganaron a los bonos.

## Qué se hace con esto

Lo que el registro fijó antes de ver el resultado:

- Se **propone** que la página diga, junto a la propuesta automática, que en esta historia no ganó a una mezcla simple, y que muestre la mezcla del fondo como cartera de referencia. **Aprobado por el propietario y aplicado el 25-dic-2026.**
- El compositor queda como herramienta para explorar, y estas dos reglas no se vuelven a probar en este periodo.
- `fondo-v2` y los pronósticos sellados no cambian.
- Se **propone** que la página diga, junto a la opción de permitir acciones, que en esta prueba activarla no compró ninguna y que no hay ventaja demostrada. **Aprobado por el propietario y aplicado el 26-dic-2026.**

## Reproducir

```sh
node scripts/web_proposal_history.mjs --output=lectura-1                        # unos 45 s por fecha
node scripts/web_proposal_history.mjs --output=lectura-2 --stock-limit=page
python scripts/web_proposal_history_score.py                                    # con las propuestas guardadas
python scripts/web_proposal_history_amended.py
python scripts/web_proposal_history_ledger.py --verify
python scripts/stock_proposal_history_score.py --verify                         # con acciones sueltas permitidas
python scripts/stock_proposal_history_amended.py --verify
```

Resultados completos: [lectura registrada](auditorias/propuesta-web-1966-2022.json) y [segunda lectura con el veredicto final](auditorias/propuesta-web-1966-2022-enmienda-1.json). Con acciones sueltas permitidas: [página](auditorias/cartera-acciones-2011-2022.json) y [motor registrado con el veredicto final](auditorias/cartera-acciones-2011-2022-enmienda-1.json).
