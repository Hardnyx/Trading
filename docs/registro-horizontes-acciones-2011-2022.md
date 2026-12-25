# Registro: nivel y orden de las acciones a 1, 3 y 12 meses, 2011–2022

**Fecha de registro:** 24-dic-2026 UTC, **antes de comparar ningún pronóstico con ningún rendimiento a 3 o 12 meses.** Contrato: [estudio-horizontes-acciones-2011-2022-v1.json](estudio-horizontes-acciones-2011-2022-v1.json). **Hito:** H4.1 del [plan](plan-validacion-predictiva.md).

**Pregunta.** Entre 2011 y 2022, ¿el rendimiento que el motor esperaba de cada acción del S&P 500 se acercó más a la realidad que la media histórica de esa acción? ¿Y las ordenó mejor que el simple beneficio entre precio? Se mide a 1, 3 y 12 meses.

**Por qué ahora.** H4.1 estaba bloqueado porque faltaba una muestra con empresas retiradas de la bolsa y al menos 96 fechas. El [panel del orden de acciones](registro-orden-acciones-2011-2022.md) ya cumple las dos cosas. Además, aquel estudio solo miró un mes, y el mandato del motor es a un año.

**Qué se ejecuta.** Los mismos pronósticos ya sellados del motor 0.35.0, sin cambiar nada: 138 cierres de mes, entre 363 y 436 acciones cada uno.

**Seis pruebas** de las siete del [protocolo v1](protocolo-replay-integral-v1.json) (una cola, Holm al 5 %):

| Prueba | Qué compara | Efecto útil |
|---|---|---|
| Nivel a 1, 3 y 12 meses | Error cuadrático del motor frente al de la media histórica de cada acción | 0,5 %, 1,5 % y 5 % menos error |
| Orden a 1, 3 y 12 meses | Correlación de rangos (IC) del motor menos la de beneficio/precio | 0,03 |

La séptima, el valor económico neto (H5.1), tendrá su propio registro. Mientras tanto cuenta como no superada, lo que hace más exigente a las otras seis.

**Reglas de veredicto:**

- *Orden.* Respaldado si Holm lo acepta. No respaldado si no lo acepta y el intervalo del 95 % queda por debajo del efecto útil. Inconcluso en otro caso.
- *Nivel.* Para quedar respaldado, además de Holm, debe ganar con p < 0,05 a un número único igual para todas las acciones. La media de una sola acción es tan ruidosa que casi cualquier cifra moderada la supera; eso no sería saber predecir.

**Consecuencias, fijadas de antemano:**

- Orden respaldado a 3 o 12 meses: se propone una versión que mantenga las acciones durante ese plazo, con su propio protocolo prospectivo.
- Orden no respaldado o inconcluso: las acciones siguen apagadas por defecto y **este orden no se vuelve a probar en este periodo.**
- Nivel a 12 meses no respaldado o inconcluso: se propone que la web avise de que el rendimiento esperado de una acción suelta no tiene respaldo histórico.

Nada cambia de forma automática.

**Datos.** A 3 y 12 meses se encadenan los rendimientos mensuales ya sellados y se sigue a cada empresa aunque cambie de símbolo. Si sale del índice pero sigue cotizando, se usan las mismas fuentes. Si la compran o la retiran, cuenta hasta su última operación y después el dinero queda en letras del Tesoro. Hay 54.348 pronósticos con resultado a 3 meses y 50.487 a 12; faltan 45 y 133. La media histórica empieza en enero de 2008, primer año recopilado. [Datos sellados](../data/historical/holdout-horizons-v1/horizons.csv.gz) y [puntuador](../scripts/holdout_horizon_score.py) quedan fijados por huella SHA-256 en el contrato.

**Qué se sabía antes de registrar.** El orden a un mes ya se había medido: +0,003, inconcluso. También se sabía que las acciones subieron mucho en el periodo y que su media histórica ronda el 16 % anual, por encima de lo que suele esperar el motor. Se revisaron extremos y cobertura de los rendimientos para corregir errores, sin compararlos con ningún pronóstico. El programa solo se probó con datos inventados.

**Potencia.** A 12 meses solo caben unas once ventanas que no se solapan. Con la dispersión ya conocida, una ventaja de 0,03 en el orden pasará casi siempre inadvertida. El nivel puede resolverse mejor.

**Inferencia.** La referencia se simula con el mismo solapamiento de meses; en datos inventados da un 5 % de falsos positivos, como debe. El remuestreo por bloques de v1 se publica como comprobación.

**Límites.** Precios en revisión actual, no originales. No evalúa el riesgo, el optimizador ni el fondo de ETF. Un resultado favorable sería evidencia histórica, no la confirmación prospectiva. No se permite cambiar el diseño después de ver el resultado.

## Resultado (24-dic-2026 UTC)

Registro publicado en [`34f45cb`](https://github.com/Hardnyx/Trading/commit/34f45cb509df81b08a6df23af76394668a639b1d) antes de puntuar. El cálculo se hizo una sola vez con `python scripts/holdout_horizon_score.py`. Detalle: [auditorias/horizontes-acciones-2011-2022.json](auditorias/horizontes-acciones-2011-2022.json).

**Las seis pruebas quedan inconclusas. Lo que el motor espera de cada acción no tiene respaldo, tampoco a un año.**

| Plazo | Error frente a la media de cada acción | p | Error frente a un número único | Orden frente a beneficio/precio (IC) | p |
|---|---|---:|---|---|---:|
| 1 mes | 1,2 % menos (−0,9 a +3,3) | 0,13 | 0,3 % menos | +0,003 (−0,035 a +0,041) | 0,44 |
| 3 meses | 3,4 % menos (−2,9 a +9,7) | 0,13 | 0,4 % menos | +0,009 (−0,052 a +0,070) | 0,37 |
| 12 meses | 10,1 % menos (−3,1 a +23,3) | 0,054 | 2,7 % más | +0,015 (−0,094 a +0,125) | 0,37 |

**Descriptivo:**

- **La ventaja en el nivel es prudencia, no información.** Una misma cifra para todas las acciones se equivoca casi lo mismo que el motor, y a un año algo menos.
- **Se quedó corto.** A un año esperaba un 5,8 % de media y las acciones rindieron un 14,4 %. La media histórica apuntaba a un 18,2 %.
- **El orden no acertó por sí solo.** La correlación del motor con lo que pasó fue de 0,000 a 1 mes, −0,005 a 3 y −0,003 a 12. Dentro de cada sector tampoco ganó a beneficio/precio.
- El remuestreo por bloques de v1 llega a lo mismo: p entre 0,05 y 0,14 en el nivel y entre 0,35 y 0,46 en el orden.

**La potencia era la esperada.** A un año, el error estándar del orden fue de 0,033: haría falta una ventaja cercana a 0,09 para detectarla. No haberla visto no demuestra que sea cero.

**Consecuencias fijadas antes del resultado:** las acciones siguen apagadas por defecto, este orden no se vuelve a probar en 2011–2022 y se propone que la web avise de que el rendimiento esperado de una acción suelta no tiene respaldo histórico. Aprobado por el propietario y aplicado el 25-dic-2026.
