# Resultados predictivos integrales

**Hito H4.3 del [plan](plan-validacion-predictiva.md).** Versión: 24-dic-2026 UTC. Reúne lo medido sobre rendimientos (H4.1) y riesgo (H4.2), con el número de casos y lo que no se puede afirmar. Todas las reglas de veredicto se publicaron antes de calcular.

## En pocas palabras

- **Rendimiento de acciones sueltas: sin respaldo.** Las seis pruebas del protocolo quedan inconclusas a 1, 3 y 12 meses. La web no las usa por defecto.
- **Riesgo: depende del plazo.** La pérdida anunciada se cumple a un día y a un año. A una semana y a un mes se queda corta.
- **Las cifras que la web muestra con su propuesta** se miden en los [resultados económicos](resultados-economicos-integrales.md#las-cifras-que-muestra-la-página).

## H4.1 · ¿Acierta lo que espera de cada acción?

El motor desplegado, sin cambios, sobre las acciones del S&P 500 al cierre de cada mes, con datos ya publicados en cada fecha y sin quitar las empresas que desaparecieron. Error: frente a la media histórica de cada acción. Orden: frente a beneficio/precio.

| Plazo | Fechas y pronósticos | Error | p | Orden (IC) | p | Veredicto |
|---|---|---|---:|---|---:|---|
| 1 mes | 138 · 55.216 | 1,2 % menos (−0,9 a +3,3) | 0,13 | +0,003 (−0,035 a +0,041) | 0,44 | Inconclusas |
| 3 meses | 136 · 54.345 | 3,4 % menos (−2,9 a +9,7) | 0,13 | +0,009 (−0,052 a +0,070) | 0,37 | Inconclusas |
| 12 meses | 127 · 50.484 | 10,1 % menos (−3,1 a +23,3) | 0,054 | +0,015 (−0,094 a +0,125) | 0,37 | Inconclusas |

A un año, una misma cifra para todas las acciones se equivoca un 2,7 % menos que el motor. La ventaja frente a la media de cada acción viene de ser prudente, no de distinguir unas acciones de otras. [Registro y detalle](registro-horizontes-acciones-2011-2022.md).

## H4.2 · ¿Describe bien el riesgo?

Mercado de EE. UU. (1928–2008) y mezcla 70/25/5 (1964–2008), sin ventanas que se solapen a un mes. «Mejora» compara la distribución completa (CRPS) con suponer siempre el riesgo promedio conocido.

| Plazo | Peores que el 5 % anunciado, mercado | Mezcla | Mejora, mercado | Mejora, mezcla | Lectura |
|---|---|---|---|---|---|
| 1 día | 46 de 959 (4,8 %) | 23 de 532 (4,3 %) | +6,8 %, p < 0,001 | +2,4 %, p < 0,001 | Se cumple y anticipa |
| 1 semana | 85 de 959 (8,9 %) | 52 de 532 (9,8 %) | +4,0 %, p < 0,001 | +0,9 %, p = 0,13 | Se queda corta |
| 1 mes | 78 de 763 (10,2 %) | 33 de 383 (8,6 %) | +1,7 %, p = 0,040 | +1,1 %, p = 0,11 | [No respaldada](registro-riesgo-fondo-1928-2018.md) |
| 1 mes, corregida | 14, 14 y 21 de 312 en Europa, Japón y Asia-Pacífico | — | +6,0 % sobre la anterior, p = 0,018 | — | [Mejora respaldada; cobertura inconclusa](registro-perdida-mensual-v1.md) |
| 1 año | 4 de 91 (4,4 %) | 3 de 55 (5,5 %) | — | — | [Respaldada](registro-riesgo-fondo-1928-2018.md) |

Los plazos de un día y una semana son descriptivos: su lectura no estaba registrada como veredicto.

**Otras medidas, con pocos casos:**

- **Pérdida media del peor 5 % de los meses.** En SPY, 2008–2019, fue 0,7 puntos mayor que la anunciada (−1,0 a +2,9), con solo 8 meses por debajo del límite. En el mercado, 1928–2008, 4,5 puntos mayor, con 78 meses: la cifra mensual también se queda corta en el tamaño.
- **Varianza.** En 2008–2019 el modelo y un EWMA sencillo dan prácticamente la misma puntuación (QLIKE −5,450 y −5,443 en SPY a un mes).
- **Probabilidad de pérdida (Brier).** En acciones sueltas solo hay [8 fechas](validacion-acciones-ampliada.md): mejor que la referencia en 7 de 8 a un mes, 5 de 7 a tres y 4 de 4 a doce. No permite un veredicto.
- **Caída máxima.** En 1900–2018 la mezcla 70/25/5 cayó un 67 % en el peor caso y un 34 % desde 1946. Es [historia](fondo-v2.md), no un pronóstico evaluado.

## Muchas pruebas a la vez

El protocolo v1 junta siete pruebas: estas seis y la [económica](resultados-economicos-integrales.md). Tras corregir por las siete (Holm), ninguna es significativa. La más favorable es la económica: p = 0,041, que corregida queda en 0,29. El protocolo trata estos resultados como descriptivos, porque el motor es posterior a los datos.

## Qué no se puede afirmar

- Que las acciones sueltas no se puedan predecir. Con esta dispersión, a un año haría falta una ventaja de IC cercana a 0,09 para detectarla.
- Que las colas estén calibradas. Un 5 % de 55 años son menos de tres casos.
- Nada sobre la distribución completa de cada acción a tres y doce meses: se midió su valor esperado y su orden, no sus colas. No se amplía porque la propuesta por defecto ya no compra acciones.
- Que esto confirme el motor hacia adelante. Son datos del pasado en su revisión actual. La [prueba en vivo](registro-riesgo-diario-en-vivo.md) sigue abierta.
