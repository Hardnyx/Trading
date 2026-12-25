# Registro: la probabilidad de perder y la caída máxima que anuncia la web, 1966–2022

**Fecha de registro:** 25-dic-2026 UTC, **antes de comparar ninguna caída anunciada con la que ocurrió.** Contrato: [estudio-perdida-caida-1966-2022-v1.json](estudio-perdida-caida-1966-2022-v1.json).

**Pregunta.** La página anuncia para el año siguiente la probabilidad de perder dinero y la caída máxima. ¿Acierta la primera más que la simple historia? ¿Se supera la segunda más veces de las que dice?

**Por qué ahora.** Es el hito H4, que pide medir la probabilidad de pérdida (Brier) y la caída máxima con su número de casos. La primera solo se había medido con [8 fechas](resultados-predictivos-integrales.md) y la segunda se había informado como historia, no como pronóstico.

**Qué se ejecuta.** El simulador de la página, sin cambiar parámetros, al último cierre de cada septiembre de 1966 a 2021: 56 fechas. Lo anunciado se compara con el año que va del cierre siguiente al cierre posterior a la fecha siguiente, sin operar en medio. Se usan 10.000 simulaciones en lugar de las 1.000 de la página, para reducir el azar del cálculo.

**Tres carteras:** el fondo de acciones de EE. UU., la mezcla del fondo (70 % acciones, 25 % AGG, 5 % efectivo) y la propuesta que la página hizo en cada fecha, ya archivada en el [estudio anterior](registro-propuesta-web-1966-2022.md). En dos fechas no hubo propuesta.

**Dos afirmaciones y su regla de veredicto:**

- **Probabilidad de perder.** Gana a la historia: a la proporción de años ya terminados en que la misma cartera perdió dinero. Se mide con el error de Brier en la mezcla y en la propuesta. *Respaldada* si gana en las dos con p < 0,05 tras Holm; *no respaldada* si en alguna no gana nada; *inconclusa* en otro caso.
- **Caída máxima.** La página anuncia una caída que solo debería superarse en 1 de cada 20 años. Se cuentan los años peores, con cierres diarios, en las tres carteras. *No respaldada* si alguna supera el 5 % con p < 0,05 tras Holm; *respaldada* si ninguna lo hace y la cota superior exacta no pasa del 15 % en las tres; *inconclusa* en otro caso. Con 56 años, tres o menos la respaldan y siete o más apuntan en contra.

**Consecuencias, fijadas de antemano:**

- Si la probabilidad de perder no queda respaldada, el informe de H4 dirá que es un orden de magnitud y no un pronóstico mejor que la historia.
- Si la caída máxima no queda respaldada, el informe y el dictamen lo dirán, y mostrar una cifra de caída exigirá corregir antes el modelo con su propio registro.
- Ningún peso, límite ni parámetro de la página o de `fondo-v2` cambia por esta prueba.

**Qué se sabía antes de registrar.** La propuesta anunció 8,0 años con pérdida y hubo 8; 5 de 54 años fueron peores que el peor 5 % anunciado para el resultado anual. La mezcla perdió en 12 de los 56 años y su mayor caída en todo el periodo fue del 37,6 %; la de la propuesta, del 15,7 %. Las grandes caídas del siglo son conocidas. Se calcularon cuatro fechas para comprobar que el programa repite las cifras archivadas, sin mirar qué ocurrió después.

**Sensibilidad.** Si la caída se superara en el 15 % de los años y no en el 5 %, la prueba lo detectaría unas tres de cada cuatro veces. En la probabilidad de perder solo se distinguiría una diferencia grande.

**Límites.** El motor es de 2026 y se aplica a datos de otras épocas. Los fondos de bonos se reconstruyen con tipos oficiales y las acciones son el mercado de EE. UU. de la biblioteca de Kenneth French, en su revisión actual. El simulador mide la caída con cierres semanales y la prueba con cierres diarios, que es como la vería un inversor; la lectura semanal se informa aparte. 56 años son pocos para sucesos de uno cada veinte. Es historia, no una confirmación. No se permite cambiar el diseño después de ver el resultado.

## Resultado (25-dic-2026 UTC)

Registro publicado en [`eb288d9`](https://github.com/Hardnyx/Trading/commit/eb288d91) antes de comparar ninguna caída. Se puntuó una sola vez.

**La caída máxima que calcula el simulador se queda corta. La probabilidad de perder queda inconclusa: acierta algo más que la historia, dentro del azar.**

**Caída que solo debería superarse 1 de cada 20 años:**

| Cartera | Años | Peores que lo calculado | Se esperaban | Proporción (95 %) | p |
|---|---:|---:|---:|---|---:|
| Fondo de acciones de EE. UU. | 56 | 8 | 2,8 | 14 % (6 a 26) | 0,006 |
| Mezcla del fondo, 70/25/5 | 56 | 7 | 2,8 | 13 % (5 a 24) | 0,021 |
| Propuesta de la web | 54 | 13 | 2,7 | 24 % (13 a 38) | < 0,001 |

Las tres se rechazan tras corregir por las tres pruebas: **no respaldada.**

**Probabilidad de perder dinero en un año:**

| Cartera | Años con pérdida | Los que anunció | Los que diría la historia | Error (Brier), simulador | Error, historia | p |
|---|---:|---:|---:|---:|---:|---:|
| Mezcla del fondo, 70/25/5 | 14 de 56 | 17,5 | 12,2 | 0,191 | 0,198 | 0,34 |
| Propuesta de la web | 8 de 54 | 8,4 | 8,0 | 0,127 | 0,130 | 0,41 |

Gana en las dos, pero la diferencia cabe en el azar: **inconclusa.**

**Dónde falla la caída.** Once de los 13 años peores de la propuesta empezaron entre 1966 y 1986, con los tipos de interés subiendo o muy movidos; desde 1987 fueron 2. En los peores casos la diferencia es grande: en 1973 la mezcla cayó un 30 % y el límite calculado era del 12,5 %; en 2021 la propuesta cayó un 15 % y el límite era del 10 %. Es una lectura posterior al resultado, no otra prueba.

**No se debe a mirar cierres diarios.** Con cierres semanales, el paso del simulador, la mezcla y la propuesta fallan los mismos 7 y 13 años. En el fondo de acciones la cuenta baja a 3 de 56, que sí es lo esperado.

**Caídas de más del 25 %, la cifra que sí se muestra.** El simulador sumaba 5,9 años en el fondo de acciones y hubo 9; en la mezcla, 1,6 y hubo 2; en la propuesta, prácticamente cero y no hubo ninguna.

**Corrección al registro.** El texto decía que la página «anuncia» la caída de 1 de cada 20 años. La calcula, pero no la muestra: en pantalla solo aparece la probabilidad de caer más del 25 %. La prueba no cambia. Los 14 años con pérdida de la mezcla son 12 en el [estudio anterior](resultados-economicos-integrales.md) porque aquí el año empieza una sesión después, en el cierre de la compra; dos años casi planos cambian de signo.

**Consecuencias que se aplican, fijadas antes del resultado:**

- El informe de H4 dice que la probabilidad de perder es un orden de magnitud y que la caída máxima se queda corta. El dictamen lo recoge.
- Mostrar una cifra de caída máxima exigirá corregir antes el modelo con su propio registro.
- Ningún peso, límite ni parámetro cambia.
