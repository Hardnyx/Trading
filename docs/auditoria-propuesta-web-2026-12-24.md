# Propuesta de la web: solo fondos y sin suerte · 24-dic-2026

**Qué cambia.** Al pulsar **Proponer cartera**, la web ya no compra acciones individuales ni usa su orden al valorar los fondos. Además descuenta la suerte de cada simulación antes de elegir. Las acciones se pueden volver a activar en **Límites de la propuesta**.

**Qué no cambia.** El motor registrado 0.35.0, sus pronósticos sellados, la **base limpia** y `fondo-v2`. **Comparar robustez** hace otra búsqueda, con otra regla, y tampoco lleva esta corrección.

## Por qué

**Acciones.** Es la consecuencia que el [registro 2011–2022](registro-orden-acciones-2011-2022.md) fijó antes de ver el resultado: el orden de acciones no quedó respaldado.

**Suerte.** Quitar las acciones no bastaba. El motor criba las candidatas con 100 escenarios y elige entre las finalistas con 1.000, siempre los mismos. Con tan pocos, el valor de una misma cartera cambia hasta 1.541 USD según la muestra, más que la diferencia entre carteras. Gana la que tuvo suerte, y las volátiles son las que más pueden tener. Cambiar la semilla no lo mostraba, porque la muestra final es fija.

## La corrección

Dentro del simulador, el rendimiento esperado de cada activo se conoce exactamente. Antes de comparar, a cada cartera se le resta lo que ganó o perdió por azar frente a esa media: es una [variable de control](https://beckassets.blob.core.windows.net/product/readingsample/713991/9780387004518_excerpt_002.pdf) (Glasserman 2003, §4.1). Con los mismos 1.000 escenarios, el valor de una cartera pasa a variar como mucho 64 USD.

Las candidatas, los límites, los cinco modelos, las semillas, el desempate por rotación y la confirmación independiente son los registrados.

## Auditoría con entradas congeladas

Mismas búsquedas, dos reglas de elección. El valor es lo que quedaría de 100.000 USD a un año en el peor de los cinco modelos, medido en escenarios que ninguna regla había usado.

La regla nueva eligió **la misma cartera en las catorce comparaciones: AGG 35 %, LQD 35 %, IGSB 25 % y efectivo 5 %**. La web hace tres búsquedas.

| Corte | Búsquedas | Semilla (202610…) | Acciones | Cartera con la regla registrada (más 5 % en efectivo) | Valor | Valor con la nueva |
|---|---:|---|---|---|---:|---:|
| 18-nov | 1 | 24 | permitidas | LQD 35, SPY 35, TIP 25 | 104.146 | 104.713 |
| 18-nov | 1 | 24 | no | LQD 25, XLK 20, IGSB 15, AGG 10, HYG 10, SPY 10, DGRO 5 | 103.807 | 104.711 |
| 18-dic | 1 | 24 | permitidas | AGG 35, SPY 35, IGSB 25 | 104.269 | 104.725 |
| 18-dic | 1 | 24 | no | IGSB 25, LQD 25, IEI 15, XLK 15, IJR 10, QQQ 5 | 104.123 | 104.725 |
| 23-dic | 1 | 24 | permitidas | AGG 35, SPY 35, IGSB 25 | 104.294 | 104.739 |
| 23-dic | 1 | 25 | permitidas | IGSB 35, TIP 35, SHV 25 | 104.376 | 104.739 |
| 23-dic | 1 | 24 | no | LQD 35, IGSB 25, IJR 15, XLK 15, IEI 5 | 104.189 | 104.739 |
| 23-dic | 1 | 25 | no | LQD 35, SPY 35, IGSB 25 | 104.284 | 104.739 |
| 23-dic | 3 | todas | permitidas | IGSB 35, TIP 35, SHV 25 | 104.376 | 104.739 |
| 23-dic | 3 | 24 | no | LQD 30, IGSB 25, XLK 15, IJR 10, QQQ 10, IEI 5 | 104.041 | 104.739 |
| 23-dic | 3 | 25 | no | LQD 35, AGG 20, IJH 15, XLK 15, TIP 5, VUG 5 | 104.097 | 104.739 |
| 23-dic | 3 | 26 | no | LQD 30, XLK 20, IGSB 15, TLT 15, SHY 5, VTI 5, XLE 5 | 104.200 | 104.739 |

- **Corrección:** la cartera elegida mejora entre 363 y 904 USD por cada 100.000, según el propio criterio del motor.
- **Filtro de acciones:** con la corrección, permitirlas o no da la misma cartera. Con la regla registrada, el filtro por sí solo empeoraba la propuesta en todos los casos.
- **Búsqueda:** con la regla registrada, el 23-dic se pasaba de 35 % en SPY a nada de bolsa solo por cambiar la semilla o por hacer tres búsquedas en vez de una. Sin acciones, cada intento daba una cartera distinta.
- **Datos:** con una búsqueda, la misma semilla y acciones permitidas, la regla registrada cambió dos de los tres fondos entre el 18-nov y el 18-dic, y ninguno entre el 18 y el 23-dic.
- **Pesos sin resolver:** quedan entre 1 y 5 alternativas que la simulación no distingue de la elegida, frente a entre 9 y 20.
- **Riesgo:** la cartera nueva es más arriesgada que la que salía el 23-dic con acciones permitidas. Probabilidad de perder en un año: 15 % frente a 2 %. Pérdida media en el peor 5 % de los casos: 6,2 % frente a 0,0 %; el límite del mandato es 20 %.

## Qué no demuestra

Que la propuesta acierte. Solo que ahora elige la mejor según su propio criterio. Ese criterio protege frente al peor modelo, donde la bolsa rinde lo mismo que las letras del Tesoro, y por eso sale una cartera de bonos. A un año, estimar bonos tiene respaldo histórico y estimar acciones no ([dictamen](conclusion-validacion-predictiva.md)). La cartera de referencia sigue siendo `fondo-v2`.

No se usó ningún rendimiento real para elegir la corrección. Las cuatro variantes calculadas constan en el [registro de ensayos](../data/validation/model-trials-v1.json).

## Reproducir

```sh
git show d37f16d8:dist/data/market.json > market.json
git show d37f16d8:dist/data/volatility.json > volatility.json
node scripts/session_selection_audit.mjs market.json volatility.json --seeds=20261024,20261025,20261026
node scripts/session_selection_audit.mjs market.json volatility.json --seeds=20261024,20261025 --starts=1
node --test tests/session-selection.test.mjs
```

Los otros cortes están en `76ed9954` y `024d11ba`, con `--starts=1`. [Resultados completos](auditorias/propuesta-web-2026-12-24.json).
