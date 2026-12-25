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
