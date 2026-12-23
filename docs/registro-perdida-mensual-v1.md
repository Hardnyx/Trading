# Registro: la pérdida mensual corregida del fondo, en Europa, Japón y Asia-Pacífico

**Fecha de registro:** 23-dic-2026 UTC, **antes de calcular ningún pronóstico sobre estos datos.** Contrato: [estudio-perdida-mensual-v1.json](estudio-perdida-mensual-v1.json).

**Pregunta.** ¿Se cumple la pérdida mensual corregida del fondo en tres mercados que el proyecto nunca ha usado a diario?

**Por qué.** La [prueba de 1928–2018](registro-riesgo-fondo-1928-2018.md) respaldó la pérdida anual que muestra el fondo, pero la mensual se quedó corta: el 10,2 % de los meses fueron peores que lo anunciado y debían ser el 5 %.

**Qué se corrige.** El núcleo de precios es el mismo. Cambian dos cosas:

- **Media cero.** La versión anterior supone que seguirá el rendimiento medio de los últimos 500 días. Después de dos años buenos, eso reduce la pérdida anunciada. La cifra anual del fondo ya usa media cero.
- **Días que se encadenan.** Si en los últimos 500 días las subidas y bajadas tendían a repetirse al día siguiente, la pérdida se amplía por √((1+r)/(1−r)). La *r* es esa autocorrelación diaria, limitada entre 0 y 0,5. Si los días no se encadenan, no se amplía nada.

La función es `monthlyLoss`, en `scripts/fund_review.mjs`: la misma que usaría el fondo, con los mismos parámetros.

**Desarrollo.** Con los datos de EE. UU. ya vistos se calcularon dos versiones de la corrección. Estos números no prueban nada, porque la corrección se diseñó mirando dónde fallaba la cifra en esos mismos datos.

| Meses peores que lo anunciado, 1928–2008 | Mercado de EE. UU. (768 meses) | Mezcla 70/25/5 (389 meses) |
|---|---|---|
| Versión que se reemplaza | 87: 11,3 % | 39: 10,0 % |
| Solo media cero | 58: 7,6 % | 28: 7,2 % |
| **Media cero y días encadenados (la elegida)** | **40: 5,2 %** | **18: 4,6 %** |

La primera fila no coincide con la prueba anterior (78 de 763 y 33 de 383) porque aquí el mes se cuenta desde el mismo cierre del pronóstico, y allí desde la sesión siguiente.

**Qué se prueba.** Índices de Europa, Japón y Asia-Pacífico sin Japón, en dólares y con dividendos. El pronóstico se hace al último cierre de cada mes, de junio de 1992 a septiembre de 2021, para las 21 sesiones siguientes: 312 meses sin solapamiento por mercado. La mezcla del fondo con su parte internacional se publica solo como descripción.

**Dos afirmaciones y su regla de veredicto:**

- **A · La pérdida mensual se cumple.** *No respaldada* si en algún mercado los meses peores que lo anunciado son más del 5 % con p < 0,05 (binomial exacta, Holm sobre los tres). *Respaldada* si eso no ocurre y, en los tres, la cota superior exacta del 95 % no pasa del 10 %, el doble de lo anunciado. En la práctica: hasta 20 meses de 312 en cada mercado.
- **B · Mejora a la versión que reemplaza.** Se compara la pérdida del cuantil del 5 %, que castiga tanto quedarse corto como exagerar, promediando los tres mercados cada mes. *Respaldada* si mejora con p < 0,05. *No respaldada* si no mejora en promedio.

En los demás casos, *inconclusa*.

**Consecuencias, fijadas de antemano:**

- Si A queda respaldada y B no sale en contra, el panel del fondo mostrará la pérdida mensual junto a la anual, con esta evidencia.
- En cualquier otro caso no se mostrará ninguna cifra mensual.
- Los pesos, las órdenes y los parámetros del fondo no cambian con ningún resultado.

**Sensibilidad.** Si la tasa real fuera justo del 5 % y los mercados fueran independientes, A quedaría respaldada el 72 % de las veces. Si fuera del 7 %, solo el 6 %. Los tres mercados se mueven en parte juntos, así que son cifras aproximadas.

**Datos.** Rendimientos diarios regionales de la [biblioteca de Kenneth French](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html), revisión de octubre de 2026. El [archivo](../data/historical/fund-monthly-loss-v1/returns.csv.gz) queda fijado por huella SHA-256 y se genera con `python scripts/fund_monthly_loss_inputs.py <carpeta>`. La prueba termina antes de noviembre de 2021, donde empiezan los datos con los que se desarrolló el núcleo.

**Qué se sabía antes de registrar.** Las grandes caídas de estas décadas son conocidas. Los años 1992–2018 ya se habían mirado en EE. UU.: los mercados son nuevos, el periodo no. En noviembre se usaron rendimientos mensuales de mercados desarrollados fuera de EE. UU. para describir la historia del fondo. De estos archivos solo se revisaron fechas, huecos, días sin cambio y cinco filas para comprobar el formato. El código se probó con series simuladas.

**Límites.** Son índices al cierre local, no los fondos que cotizan en EE. UU. Es la revisión actual de los datos. Se prueba un límite de pérdida, no el rendimiento esperado. Es historia no usada, no confirmación en vivo: esa empieza con el cierre del 31 de diciembre de 2026. No se permite cambiar el diseño después de ver el resultado.
