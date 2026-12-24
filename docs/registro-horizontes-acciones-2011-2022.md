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
