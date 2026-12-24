# Registro: orden de las acciones fuera de muestra, 2011–2022

**Fecha de registro:** 23-dic-2026 UTC, **antes de relacionar ningún pronóstico con ningún rendimiento del periodo.** Contrato: [estudio-orden-acciones-2011-2022-v1.json](estudio-orden-acciones-2011-2022-v1.json).

**Pregunta.** ¿El orden de acciones que calcula el motor desplegado anticipó qué empresas del S&P 500 rendirían más que otras el mes siguiente, entre marzo de 2011 y agosto de 2022? Ese periodo nunca se usó para puntuar el orden: todo el desarrollo se hizo con octubre de 2022 en adelante.

**Por qué ahora.** La prueba prospectiva [v3](protocolo-confirmacion-integral-v3.md) necesita 120 meses. Este contraste histórico responde a la misma pregunta con datos independientes y sin esperar, aunque no la sustituye.

**Qué se ejecuta.** Las mismas funciones de la aplicación (motor 0.35.0), sin cambiar parámetros, en 138 cierres de mes. En cada corte entran solo los miembros del índice en esa fecha, los estados financieros presentados hasta ese día y los precios hasta ese día. El extractor se comparó con la aplicación sobre el mercado actual: 149 acciones, diferencia cero.

**Tres hipótesis** (una cola, Holm al 5 %). La medida es la correlación mensual de rangos (IC) entre el pronóstico y lo que pasó después:

- **H1.** El rendimiento esperado del motor ordena mejor que el simple beneficio por acción entre precio. Es la prueba única de v3. Efecto útil: 0,03.
- **H2.** El alfa del motor ordena el rendimiento que queda después de descontar el mercado. Efecto útil: 0,02.
- **H3.** Un modelo publicado, con coeficientes fijos de otro autor, ordena ese mismo rendimiento: [Lewellen (2015)](https://nowpublishers.com/article/Details/CFR-0024), modelo 2, acciones grandes. Usa tamaño, valor contable, momento, emisión de acciones, devengos, rentabilidad y crecimiento del activo. Efecto útil: 0,02.

**Reglas de veredicto:**

- *Respaldada:* Holm la acepta. *No respaldada:* no la acepta y el intervalo del 95 % queda por debajo del efecto útil. *Inconclusa:* lo demás.
- El orden del motor solo se declara respaldado si H1 y H2 se respaldan y ambas conservan p < 0,05 comparando cada acción con las de su sector. Las tablas de crecimiento y múltiplos por sector se escribieron en 2026, sabiendo qué sectores habían ido bien.
- El modelo publicado pasa a candidato si H3 se respalda con media de al menos 0,02, sigue siendo positiva después de la muestra del artículo (dic-2013) y supera al motor en las mismas acciones.

**Consecuencias, fijadas de antemano:**

- Motor respaldado: se mantienen las apuestas por acción y se activa v3 sin cambios.
- Motor no respaldado o inconcluso: se propone que las acciones individuales dejen de mover las carteras publicadas hasta tener evidencia prospectiva.
- Modelo publicado candidato: se propone una versión del motor que lo use, con su propio protocolo prospectivo.

Nada cambia de forma automática.

**Datos.** Identidad, precio y peso de cada miembro salen de los informes que los fondos índice presentaron a la SEC. Los precios diarios vienen de archivos públicos y se aceptan solo si coinciden con ese precio presentado. Quedan 68.279 meses-empresa, 55.219 con pronóstico del motor (entre 363 y 436 acciones por mes). Los rendimientos van del cierre de la sesión siguiente al corte hasta el cierre siguiente al corte posterior, con dividendos, y conservan las empresas compradas o excluidas del índice. En 91 casos de división o fusión se calculó, con precios negociados, lo que recibió el accionista. El [panel de pronósticos](../data/historical/holdout-ranking-v1/panel.csv.gz), los [rendimientos](../data/historical/holdout-ranking-v1/outcomes.csv.gz) y el [puntuador](../scripts/holdout_ranking_score.py) quedan fijados por huella SHA-256 en el contrato.

**Qué se sabía antes de registrar.** Los rendimientos del periodo ya estaban calculados para comparar fuentes y corregir errores; ningún programa los relacionó con un pronóstico. El puntuador se probó con datos inventados y con los rendimientos reales barajados dentro de cada mes. El artículo usa datos hasta dic-2013, así que los primeros 33 meses se solapan con su muestra.

**Potencia.** Con la dispersión habitual, el error estándar rondará 0,009–0,010: un efecto de 0,03 se detecta unas cuatro de cada cinco veces; uno menor, a menudo no.

**Límites.** Precios en revisión actual, no originales. No evalúa el nivel de los rendimientos esperados, el riesgo, el optimizador ni el fondo de ETF. Un resultado favorable sería evidencia histórica, no la confirmación prospectiva. No se permite cambiar el diseño después de ver el resultado.

## Resultado (23-dic-2026 UTC)

Registro publicado en [`b77e23a`](https://github.com/Hardnyx/Trading/commit/b77e23a8c499ae7a30fcf0ebec484cb14bac1660) antes de puntuar. El cálculo se hizo una sola vez con `python scripts/holdout_ranking_score.py`. Detalle: [auditorias/orden-acciones-2011-2022.json](auditorias/orden-acciones-2011-2022.json).

**Las tres hipótesis quedan inconclusas. El orden de acciones del motor no queda respaldado y el modelo publicado no pasa a candidato.**

| Hipótesis | IC medio mensual | Intervalo 95 % | p (una cola) | IC medio dentro de cada sector | Veredicto |
|---|---:|---|---:|---:|---|
| H1 · motor menos beneficio/precio | +0,003 | −0,035 a +0,040 | 0,44 | −0,004 | Inconclusa |
| H2 · alfa del motor, sin el mercado | +0,009 | −0,017 a +0,035 | 0,24 | −0,002 | Inconclusa |
| H3 · modelo publicado, sin el mercado | +0,001 | −0,018 a +0,021 | 0,44 | −0,000 | Inconclusa |

**Descriptivo:**

- **En dinero, nada a favor.** La quinta parte de acciones con mejor alfa rindió 0,5 puntos por año menos que el promedio de las mismas acciones, después de costos (error estándar: 1,9 puntos).
- **La ventaja no duró.** Antes de 2014 el alfa dio un IC de +0,047 y desde 2014, de −0,003. El modelo publicado dio +0,034 y −0,009.
- **El alfa del motor es casi beneficio/precio.** Sus órdenes tienen una correlación media de 0,84, así que apuesta por acciones baratas en beneficios, un estilo que en este periodo no ganó.
- **El rendimiento esperado del motor sigue a la beta** (correlación de rangos media de 0,69). Por eso H1 sube y baja con el mercado (correlación de 0,57 con su rendimiento mensual) y es la medida más ruidosa.
- **Una característica destaca:** las empresas que recompran acciones rindieron más que las que emiten (IC +0,026, p = 0,004). Es una entre ocho y se miró después; sirve como idea para otro estudio, no como prueba.
- Con solo los precios sin discrepancias o las 160 mayores empresas, ninguna conclusión cambia.

**La prueba fue menos sensible de lo previsto.** El registro suponía una dispersión mensual de 0,10–0,12; la real fue 0,19 en H1, 0,14 en H2 y 0,11 en H3. Con ella, el efecto útil se detectaba el 34–55 % de las veces en H1, el 27–46 % en H2 y el 41–62 % en H3 ([cálculo](auditorias/orden-acciones-2011-2022-seguimiento.json), `python scripts/holdout_ranking_followup.py`). No haberlo detectado no demuestra que el efecto sea cero. Sí hace poco creíble una ventaja grande: los intervalos dejan fuera más de 0,040 en H1, 0,035 en H2 y 0,021 en H3.

**Qué implica para v3.** H1 es la prueba única de v3. Con la dispersión medida, sus 120 meses detectarían una mejora de 0,03 solo el 45 % de las veces; para llegar al 80 % harían falta unos 370 meses, cerca de 30 años.

**Consecuencia fijada antes del resultado:** se propone que las acciones individuales dejen de mover las carteras publicadas hasta tener evidencia prospectiva. `fondo-v2` ya tiene apagada la selección de acciones y no cambia. La decisión es del dueño del proyecto.

**Aplicada el 24-dic-2026:** la propuesta por defecto de la web ya no compra acciones ni usa su orden. Se pueden volver a activar en la página ([auditoría](auditoria-propuesta-web-2026-12-24.md)).
