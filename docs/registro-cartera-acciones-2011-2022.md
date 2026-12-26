# Registro: la propuesta de la web con acciones sueltas, 2011–2022

**Fecha de registro:** 25-dic-2026 UTC, **antes de pedir ninguna propuesta en las fechas de la prueba.** Contrato: [estudio-cartera-acciones-2011-2022-v1.json](estudio-cartera-acciones-2011-2022-v1.json).

**Pregunta.** Si alguien hubiera permitido acciones sueltas en la web y seguido su propuesta una vez al año, ¿habría ganado a una mezcla simple con los costos restados? ¿Qué añaden las acciones a la propuesta que solo compra fondos?

**Por qué ahora.** Es el hito H5 y la única afirmación del [dictamen](conclusion-validacion-predictiva.md) sin evaluar. El dictamen decía que no se podía porque faltaban precios de empresas retiradas de la bolsa y las cuentas publicadas en cada fecha. Para 2011–2022 ya se reunieron con fuentes gratuitas en el [estudio del orden de acciones](registro-orden-acciones-2011-2022.md).

**Qué se ejecuta.** El mismo código de la página, sin cambiar parámetros, al último cierre de cada septiembre de 2011 a 2021: 11 propuestas con acciones y 11 sin ellas, con los mismos datos. Se compra al cierre siguiente y se mantiene un año. La cuenta termina el 30-sep-2022, antes del periodo en que se desarrolló el motor.

**Qué ve el motor en cada fecha.** Los ocho fondos de EE. UU. con sus precios reales y las mayores empresas del S&P 500 de ese día, con las cuentas que ya habían presentado. Entran tantas empresas como hagan falta para que el motor cubra con pronósticos propios el 71 % del índice, lo mismo que cubren hoy las 160 empresas de la página: entre 171 y 288 según el año. El fondo del índice se valora con sus propias empresas, como en la página. Se conservan las que después quebraron o fueron compradas.

**Comprobado antes de registrar, sin mirar resultados de cartera:**

- El pronóstico de cada empresa en las 11 fechas coincide con el ya sellado en el estudio del orden.
- La ganancia a 12 meses de 1.886 casos coincide con la sellada en el [estudio de horizontes](registro-horizontes-acciones-2011-2022.md); la mayor diferencia es de 0,09 puntos.
- Ningún precio ni documento posterior a la fecha llega al motor.
- En 23 meses las fuentes de precios daban un salto falso, casi siempre por una separación de empresas. Se corrigieron con la rentabilidad ya sellada de ese mes, solo en meses terminados antes de la decisión.

**Con qué se compara.** Todas las referencias operan los mismos días y pagan los mismos costos (5 puntos básicos de horquilla y 2 de deslizamiento):

| Referencia | Composición |
|---|---|
| Mezcla del fondo | 70 % acciones de EE. UU., 25 % AGG, 5 % efectivo |
| Mezcla a igual riesgo | La misma, rebajada con efectivo hasta la volatilidad que tenía la propuesta el año anterior |
| La página sin acciones | La propuesta por defecto de ese mismo día, solo con fondos |

**Tres afirmaciones y su regla de veredicto.** El efecto es la diferencia anual de crecimiento:

- **Crecimiento:** gana a la mezcla del fondo. Ventaja útil: 1 punto al año.
- **Igual riesgo:** gana a la mezcla rebajada. Ventaja útil: 0,5 puntos.
- **Lo que añaden las acciones:** gana a la página sin acciones. Ventaja útil: 0,5 puntos.

Cada una queda *respaldada* si p < 0,05 tras corregir por las tres pruebas (Holm), *no respaldada* si el intervalo del 95 % descarta la ventaja útil, e *inconclusa* en otro caso. Se usa la lectura menos favorable entre bloques de 12 y 24 meses.

**Qué pasa con una empresa que deja de cotizar.** Cuenta hasta su última operación y el dinero queda en letras del Tesoro hasta la decisión siguiente. En tres empresas de 2020 (INFO, XLNX y ALXN) la fuente gratuita termina el 1-jun-2021 aunque seguían cotizando: desde ahí se les asigna lo que rindió el fondo del índice.

**Consecuencias, fijadas de antemano:**

- Sea cual sea el resultado, las acciones sueltas siguen desactivadas por defecto y `fondo-v2` no cambia. Nada de aquí respalda el orden de acciones, que ya se probó en este periodo y quedó inconcluso.
- Si queda respaldada, se propone un registro hacia adelante, porque este periodo ya se había mirado.
- Si no queda respaldada, se propone que la página lo diga junto a la opción de permitir acciones.
- Esta cartera no se vuelve a probar en este periodo.

**Qué se sabía antes de registrar.** El orden de acciones en 2011–2022 quedó inconcluso y su mejor quinta parte rindió 0,5 puntos al año menos que la acción media. La propuesta de solo fondos ya se había medido. En este periodo las acciones de EE. UU. subieron mucho, así que una mezcla con 70 % en acciones era difícil de superar para una propuesta que admite como máximo la mitad en acciones. El programa se cronometró con el 31-mar-2011, una fecha fuera de la prueba.

**Sensibilidad.** Con 11 decisiones solo se detectaría, con 80 % de probabilidad, una ventaja de unos 5 puntos al año. Lo más probable es que alguna afirmación quede inconclusa.

**Límites.** El motor y sus supuestos son de 2026. Los precios y las cuentas son su revisión actual, no la versión original de cada día. Solo hay empresas y fondos de EE. UU.; la página ofrece además fondos de otros países, de sectores y de oro. Sin impuestos y con una decisión al año. Es evidencia retrospectiva, no una confirmación. No se permite cambiar el diseño después de ver el resultado.

## Enmienda 1 (25-dic-2026 UTC), antes de calcular ningún resultado

Contrato: [estudio-cartera-acciones-2011-2022-v1-enmienda-1.json](estudio-cartera-acciones-2011-2022-v1-enmienda-1.json).

**Qué se había visto.** Las 22 propuestas, sin calcular ninguna cuenta ni leer ninguna ganancia. **Con las acciones permitidas, la página no compró ninguna acción en ninguna de las 11 fechas.** Propuso los mismos fondos de bonos que sin ellas y, en 2020 y 2021, no propuso nada. Con los datos del 24-dic-2026 hace lo mismo, comprobado también en la propia página.

**Por qué pasa.** La página elige la cartera que mejor resiste en el peor de sus cinco modelos, y el peor supone que las acciones rinden como una letra del Tesoro. Es la misma regla que hace que la propuesta por defecto casi nunca compre el fondo de acciones.

**Qué problema crea.** La prueba registrada responde qué ocurre al activar la opción, pero no mide ninguna cartera con acciones sueltas.

**Qué se añade.** La cartera que calcula el motor registrado con su propia elección final. Es la «base limpia» que la página ofrece para comparar, la que se sella cada día y la que seguirá el [protocolo v3](protocolo-confirmacion-integral-v3.md), y sí puede comprar acciones. Se calcula en las mismas 11 fechas, con los mismos datos, costos y referencias. No se había pedido ninguna en esas fechas.

**Tres afirmaciones más, con la misma regla de veredicto:** gana a la mezcla del fondo, gana a la mezcla a igual riesgo y gana a la página sin acciones. **Las seis se corrigen juntas** (Holm), así que las tres primeras pasan a ser más exigentes. Ninguna se retira.

**Qué se puede prever.** Las dos primeras afirmaciones registradas comparan una cartera de bonos con otra que tiene un 70 % en acciones durante una subida de la bolsa: la primera está perdida de antemano. La tercera da exactamente cero. De la cartera añadida no se sabe nada en estas fechas. Sí se sabe que cambia mucho de un día a otro: en ocho días de diciembre de 2026 llevó acciones sueltas en dos.

**Consecuencias.** Las del registro, para las dos carteras. Además, se propone que la página diga que activar las acciones no las compra.

**Cómo se calcula:** `node scripts/stock_reference_history.mjs` y `python scripts/stock_proposal_history_amended.py`.

## Resultado (25-dic-2026 UTC)

Registro publicado en [`eb288d9`](https://github.com/Hardnyx/Trading/commit/eb288d91) y enmienda en [`08ba508`](https://github.com/Hardnyx/Trading/commit/08ba5084), antes de calcular ninguna cuenta. Cada lectura se puntuó una sola vez. Las cuentas están en los [resultados económicos](resultados-economicos-integrales.md#con-acciones-sueltas-permitidas-20112022).

**El motor no compró acciones sueltas en ninguna de las 11 fechas, ni con la elección de la página ni con la suya propia.** Las dos carteras fueron de bonos y efectivo, y rindieron mucho menos que la mezcla del fondo.

| Afirmación | Diferencia al año, en puntos | p | Veredicto |
|---|---|---:|---|
| Página con acciones permitidas, crecimiento | −5,8 (−10,9 a −0,6) | 1,00 | **No respaldada** |
| Página con acciones permitidas, a igual riesgo | −0,4 (−2,6 a +1,9) | 0,64 | **Inconclusa** |
| Página con acciones permitidas, frente a la página sin ellas | 0,0 | 1,00 | **No respaldada** |
| Motor registrado, crecimiento | −7,2 (−12,1 a −2,1) | 1,00 | **No respaldada** |
| Motor registrado, a igual riesgo | −0,7 (−1,9 a +0,5) | 0,91 | **No respaldada** |
| Motor registrado, frente a la página sin acciones | −1,4 (−3,2 a 0,0) | 0,95 | **No respaldada** |

- **Una queda no respaldada por muy poco.** A igual riesgo, el intervalo del motor registrado llega a +0,48 y la ventaja útil era 0,50.
- **Lo que el motor pierde frente a la página sin acciones no viene de las acciones.** Eligió otros fondos en 5 de las 11 fechas.
- **El último año fue favorable al motor.** Quedó en efectivo y ganó un 1 %, mientras la mezcla perdía un 15 %.

**Qué no responde.** Cuánto rendiría una cartera que sí llevara acciones sueltas: el motor no formó ninguna en estas fechas. En 2026 sí las ha llevado, en 10 de sus 41 propuestas diarias selladas, pero ninguna ha vencido.

**Un límite que no estaba declarado.** En la página, con los datos del 24-dic-2026, 24 de los 260 activos, entre ellos SPY, usan un modelo de volatilidad ajustado. En la historia todos usan la volatilidad móvil sencilla. Pasa lo mismo en el [estudio de 1966–2022](registro-propuesta-web-1966-2022.md).

**Corrección técnica después de puntuar.** El último decimal de las cuentas cambiaba en cada ejecución por el orden de una suma. Se fijó ese orden para que el informe se reproduzca igual; ninguna cifra cambió más de 10⁻¹⁵.

**Consecuencias que se aplican, fijadas antes del resultado:**

- Las acciones sueltas siguen desactivadas por defecto y `fondo-v2` no cambia.
- Se propone que la página diga, junto a la opción de permitir acciones, que en esta prueba activarla no compró ninguna y que no hay ventaja demostrada. Aprobado por el propietario y aplicado el 26-dic-2026.
- Ninguna de las dos carteras se vuelve a probar en este periodo.
