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
