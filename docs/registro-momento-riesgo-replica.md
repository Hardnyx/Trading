# Registro: ajustar las acciones por volatilidad, en Europa, Japón y Asia-Pacífico

**Fecha de registro:** 23-dic-2026 UTC, **antes de simular ninguna cartera con estos datos.** Contrato: [estudio-momento-riesgo-replica-v1.json](estudio-momento-riesgo-replica-v1.json).

**Pregunta.** ¿La regla de `fondo-v3` mejora el rendimiento por unidad de riesgo en tres mercados donde nunca se ha probado?

**Por qué.** `fondo-v3` baja las acciones cuando el mercado está más agitado de lo normal y las sube cuando está tranquilo. Es la única regla activa con respaldo, y ese respaldo sale de un solo país: [EE. UU., 1964–2018](registro-momento-riesgo.md). Si solo funciona ahí, no debe reemplazar a `fondo-v2`.

**Qué se prueba.** La misma función de la prueba de EE. UU., sin cambios. Cada fin de mes, acciones = 70 % × (volatilidad media anterior ÷ volatilidad actual), entre 60 % y 90 %. El resto va a bonos y un 5 % a efectivo, con costos de 7 puntos básicos. Se compara con 70/25/5 fijo, en cada mercado por separado, de julio de 1995 a diciembre de 2021: 318 meses. Los cinco años anteriores solo sirven para calcular la volatilidad media.

**Medida y veredicto.** La medida es el Sharpe de la mezcla ajustada menos el de la fija, promediado en los tres mercados. El azar se mide sorteando bloques de meses, los mismos en los tres.

- *Respaldada:* mejora media positiva, p < 0,05 y caída máxima media no más de 2 puntos peor.
- *No respaldada:* mejora media nula o negativa.
- *Inconclusa:* lo demás.

**Consecuencias, fijadas de antemano:**

- **Respaldada:** `fondo-v3` sigue como candidato, ya con dos pruebas. Su condición para reemplazar a `fondo-v2` no cambia: 12 objetivos mensuales en vivo y un registro nuevo.
- **Inconclusa:** sigue en sombra y la página dice que solo tiene respaldo en EE. UU.
- **No respaldada:** ya no puede reemplazar a `fondo-v2`, y la página lo dice.
- **En todos los casos:** los pesos, las órdenes y los parámetros de `fondo-v2` no cambian.

**Sensibilidad.** Calculada solo con los meses de EE. UU. ya vistos ([detalle](auditorias/momento-riesgo-replica-potencia.json)). El primer número supone que los tres mercados se mueven a la vez y el segundo, que son independientes.

| Mejora real en estos mercados | Saldría respaldada | Saldría no respaldada |
|---|---:|---:|
| Igual que en EE. UU. (+0,043) | 42 %–76 % | 7 %–2 % |
| La mitad | 19 %–32 % | 25 %–15 % |
| Ninguna | 6 %–7 % | 52 %–55 % |

Es decir: un resultado inconcluso es probable aunque la regla funcione, y con efecto nulo el respaldo falso es algo mayor que el 5 % nominal.

**Datos.** Los rendimientos regionales diarios en dólares ya archivados para la [pérdida mensual](registro-perdida-mensual-v1.md), de la [biblioteca de Kenneth French](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html), fijados por huella SHA-256.

**Qué se sabía antes de registrar.**

- [Moreira y Muir](https://www.nber.org/papers/w22208) informan de que la idea funciona en los índices de 20 países de la OCDE, así que la prueba no es independiente de la literatura. [Estudios posteriores](https://www.lehigh.edu/~xuy219/research/COWY.pdf) encuentran que estas carteras no ganan de forma sistemática.
- En EE. UU., la mejora de 1990 a 2018 fue de +0,083: los mercados son nuevos para la regla; los años, no.
- De estos archivos se habían contado los peores meses para la prueba de la pérdida mensual. No se había calculado ninguna cartera.

**Límites.** Estas bolsas se mueven en parte con la de EE. UU., así que la réplica no es del todo independiente. Cada mercado se ajusta por su propia volatilidad; `fondo-v3` usa la de EE. UU. para todas sus acciones. Los bonos y las letras son de EE. UU. No se permite cambiar el diseño después de ver el resultado.
