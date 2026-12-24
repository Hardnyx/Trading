# Registro: la propuesta automática de la web frente a una mezcla simple, 1966–2022

**Fecha de registro:** 24-dic-2026 UTC, **antes de pedir ninguna propuesta en fechas pasadas.** Contrato: [estudio-propuesta-web-1966-2022-v1.json](estudio-propuesta-web-1966-2022-v1.json).

**Pregunta.** Si alguien hubiera seguido una vez al año la propuesta que la web hace por defecto, ¿habría ganado a una mezcla simple de los mismos fondos, con los costos restados?

**Por qué ahora.** Es el hito H5 y la única afirmación del [dictamen](conclusion-validacion-predictiva.md) sin evaluar. Antes no se podía: la propuesta usaba acciones sueltas. Desde hoy usa [solo fondos](auditoria-propuesta-web-2026-12-24.md), y esos sí se pueden reconstruir muchos años atrás con datos gratuitos.

**Qué se ejecuta.** El mismo código de la página, sin cambiar parámetros, al último cierre de cada septiembre de 1966 a 2021: 56 propuestas. Se compra al cierre siguiente y se mantiene un año. Con los datos del 23-dic-2026 el programa devuelve la misma propuesta que la página (AGG 35 %, LQD 35 %, IGSB 25 %, efectivo 5 %).

**Dos reglas**, con las mismas búsquedas:

- **Actual.** El motor elige la cartera que mejor resiste en el peor de sus cinco modelos. El peor supone que las acciones no rinden más que una letra del Tesoro. Por eso, en la práctica, siempre propone bonos.
- **Variante.** Ese modelo solo limita el riesgo y no decide qué cartera es mejor. Es un ajuste que ya existe en el código del fondo. Hoy propondría un 20 % en acciones.

**Los fondos antes de que existieran.** Cada fondo de bonos se reconstruye como un bono del plazo que tiene hoy, revalorado cada día con los tipos oficiales. Los de crédito añaden el diferencial de Moody's y pierden cada año lo necesario para rendir lo mismo que el fondo real desde que existe (2002–2007) hasta 2022. Las acciones son el mercado de EE. UU. de la [biblioteca de Kenneth French](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html). El efectivo rinde como la letra a tres meses, para todos por igual.

**Con qué se compara.** Todas las referencias operan los mismos días y pagan los mismos costos:

| Referencia | Composición |
|---|---|
| Mezcla del fondo | 70 % acciones de EE. UU., 25 % AGG, 5 % efectivo |
| Mezcla a igual riesgo | La misma, rebajada con efectivo hasta la volatilidad que tenía la propuesta el año anterior |
| Acciones y efectivo con la misma beta | La referencia del [protocolo v1](protocolo-replay-integral-v1.md) |

**Seis afirmaciones y su regla de veredicto.** El efecto es la diferencia anual de crecimiento:

- **Crecimiento**, para cada regla: gana a la mezcla del fondo.
- **Igual riesgo**, para cada regla: gana a la mezcla rebajada. Es la comparación que decide, porque una cartera de bonos arriesga menos.
- **Protocolo v1**, solo la regla actual: gana a acciones y efectivo con la misma beta.
- **Pérdida mostrada**, solo la regla actual: los años peores que el 5 % que anuncia la página no son más del 5 %.

Las cinco primeras quedan *respaldadas* si p < 0,05 tras corregir por el número de pruebas (Holm: cuatro en las reglas y siete en v1, junto con las seis del [estudio de acciones](registro-horizontes-acciones-2011-2022.md)). Quedan *no respaldadas* si el intervalo del 95 % descarta una ventaja útil: 1 punto al año en crecimiento y 0,5 en las demás. En otro caso, *inconclusas*. Cada una usa la lectura menos favorable entre bloques de 12 y 24 meses y entre dos pérdidas de crédito: la calculada con los fondos reales y la que supone el motor, que es menor.

La sexta es *no respaldada* si los años peores superan el 5 % con p < 0,05, y *respaldada* si no ocurre y la cota superior exacta no pasa del 15 %.

**Consecuencias, fijadas de antemano:**

- Si la regla actual no queda respaldada a igual riesgo, se propone que la página lo diga junto a la propuesta automática y muestre la mezcla del fondo como cartera de referencia.
- Si solo la variante queda respaldada, se propone como regla por defecto, en una versión nueva con su propio registro.
- Si ninguna queda respaldada, el compositor sigue como herramienta para explorar y estas dos reglas no se vuelven a probar en este periodo.
- `fondo-v2` y los pronósticos sellados no cambian. Nada cambia en la página sin aprobación del propietario.

**Qué se sabía antes de registrar.** En este periodo las acciones de EE. UU. ganaron a los bonos, y la mezcla 70/25/5 ya se había medido en 1900–2018. El resultado de crecimiento es, por tanto, previsible en parte. Se compararon los fondos reconstruidos con los reales desde 2002 y se calcularon volatilidades para conocer la sensibilidad. No se pidió ninguna propuesta pasada ni se calculó ninguna cuenta.

**Sensibilidad.** Con 80 % de probabilidad se detectaría una ventaja de crecimiento de 3,7 puntos al año en la regla actual y de 2,7 en la variante. A igual riesgo, de 2,4 y 1,7. Una ventaja menor puede quedar inconclusa.

**Calidad de los datos.** Entre 2002 y 2022 la correlación mensual con los fondos reales es de 0,97 a 0,99 en los del Tesoro y en acciones, 0,93 en AGG, 0,89 en LQD y 0,75 en IGSB, que hasta 2018 tenía un plazo más corto. Las 15 decisiones de 2007 a 2021 se repiten con los precios de los fondos reales.

**Límites.** El motor y sus supuestos son de 2026: la prueba muestra cómo decide esta regla con datos de otras épocas, no lo que un inversor habría podido hacer entonces. Solo hay activos de EE. UU., y `fondo-v2` tiene además un 28 % en acciones de otros países. El rendimiento esperado de las acciones usa la fórmula que la web aplica a los fondos con beneficio/precio publicado, no la suma de sus empresas. Sin impuestos y con una decisión al año. Es evidencia retrospectiva, no una confirmación. No se permite cambiar el diseño después de ver el resultado.
