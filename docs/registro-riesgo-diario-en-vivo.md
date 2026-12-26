# Registro: el riesgo del día siguiente, en vivo

**Fecha de registro:** 23-dic-2026 UTC, **antes de sellar el primer pronóstico.** Contrato: [estudio-riesgo-diario-en-vivo-v1.json](estudio-riesgo-diario-en-vivo-v1.json).

**Pregunta.** ¿Sabe el modelo del fondo, un día antes, cuándo hay más o menos riesgo que de costumbre? ¿Y se cumple su límite de pérdida diaria?

**Por qué esta prueba.** Es la primera confirmación en vivo que puede terminar en meses. La del motor completo necesitaría unos 30 años, porque el [orden de las acciones](registro-orden-acciones-2011-2022.md) acierta demasiado poco para distinguirlo antes del azar. El riesgo cambia más despacio que los precios y se mide todos los días.

**Qué se sella.** Después de cada cierre, la revisión diaria del fondo guarda un archivo en `data/fund/daily-risk/` con:

- el movimiento que el modelo espera mañana para VTI, VXUS y AGG, los tres fondos de `fondo-v2`;
- el movimiento promedio de cada uno en las últimas 1.000 sesiones, unos cuatro años;
- la pérdida que la mezcla solo debería superar uno de cada veinte días.

El archivo se escribe una vez. Autoridades independientes firman su hora minutos después, y solo cuenta si esa firma es anterior a la apertura siguiente. Una sesión perdida se excluye y se informa; nunca se rellena.

**Cuándo se anota el resultado.** Lo que se movió cada fondo se anota diez sesiones después. La fuente de precios tarda en descontar los dividendos: de octubre a diciembre de 2026 llegaron tarde 102 de 221, algunos siete sesiones. Sin esa espera, un dividendo de AGG contaría como una pérdida de más de un día normal.

**Dos afirmaciones y su regla de veredicto:**

- **R1 · El modelo anticipa el riesgo.** Cada día se comparan dos cosas: cuánto se aparta del promedio el riesgo que el modelo esperaba y cuánto se apartó el movimiento real. Si el modelo acierta, el producto de las dos es positivo en promedio; si el riesgo no se puede anticipar, es cero. *Respaldada* si es mayor que cero con la exigencia de cualquiera de las tres lecturas. *No respaldada* si al final no es positivo.
- **R2 · El límite de pérdida diaria se cumple.** Se decide solo con 252 sesiones. *Respaldada* si los días peores que el límite son 15 o menos: la cota superior exacta no pasa del 10 %, el doble de lo anunciado. *No respaldada* desde 20 días.

En los demás casos, *inconclusa*.

| Lectura | Sesiones válidas | Fecha aproximada | Exigencia (p) | R1 respaldada a esa fecha, según 1990–2021 |
|---|---:|---|---:|---:|
| Primera | 63 | mediados de abril de 2027 | 0,010 | 54 % |
| Segunda | 126 | finales de julio de 2027 | 0,015 | 75 % |
| Tercera | 252 | comienzos de febrero de 2028 | 0,025 | 97 % |

Las fechas incluyen la espera de diez sesiones y suponen que se pierde un 7 % de los días, como desde octubre (3 de 41).

**Entre lecturas solo se publica el número de sesiones.** El programa se niega a calcular el resultado antes: `python scripts/fund_daily_risk_verdict.py --status` cuenta y `--look 63` evalúa.

**Falsos aciertos.** En series simuladas con riesgo constante y días extremos, la regla completa habría dado R1 por respaldada el 2,4 % de las veces. Tiene un punto débil: el riesgo viene por rachas largas, y una racha puede coincidir por azar con un pronóstico que no la ve. Con pronósticos de otra época puestos a propósito, la regla se habría equivocado el 28 % de las veces. Por eso R1 respaldada significará «mejor que suponer siempre el riesgo promedio», no «el mejor modelo de riesgo». En cada lectura se publicará además, como descripción, si dentro del periodo los días con más riesgo esperado fueron los que más se movieron. El cálculo está en `scripts/fund_daily_risk_power.py` ([resultado](auditorias/riesgo-diario-en-vivo-potencia.json)).

Si el límite diario se supera de verdad un 5,3 % de los días, como en la historia, R2 quedaría respaldada unas tres de cada cuatro veces.

**Cambios antes de empezar.** La primera versión de este registro ([`ef66b11`](https://github.com/Hardnyx/Trading/commit/ef66b117), 19:40 UTC) anotaba el resultado al día siguiente y daba fechas dos semanas anteriores. La espera se añadió el mismo 23-dic, antes del cierre de la primera sesión, al medir el retraso de los dividendos. Las afirmaciones, la medida y las exigencias son las mismas.

**Cómo se eligió la medida.** Con historia ya examinada (EE. UU., mercados desarrollados y Treasury), por su capacidad de dar una respuesta pronto. Se compararon cuatro medidas, tres promedios (500, 1.000 y 1.250 sesiones) y tres formas de agrupar la cartera. Ninguna sesión de la prueba existía todavía.

**Consecuencias, fijadas de antemano:**

- Si R1 queda respaldada, el plan y el panel del fondo dirán que el pronóstico de riesgo a un día está confirmado en vivo, con su fecha. Si no, dirán que no lo está.
- Si R2 queda respaldada, el panel podrá mostrar el límite de pérdida diaria. Si no, no lo mostrará.
- Los pesos, las órdenes y los parámetros del fondo no cambian con ningún resultado.

**Límites.** No dice nada sobre cuánto rendirá la cartera, si las acciones están bien elegidas o si la mezcla es la mejor. Que el riesgo venga por rachas es un hecho conocido: la prueba confirma que este modelo lo aprovecha, no un descubrimiento. Vale para un día, no para la cifra anual que muestra el fondo. Si cambian el núcleo, la función o los pesos, la prueba termina y sus sesiones no se suman a otra. No se permite cambiar el diseño después de empezar.

**Comprobación del código (26-dic-2026).** Cada sello guarda la versión del núcleo y el hash del mercado, pero no el código. Desde este día, `npm test` recalcula el primer y el último pronóstico sellados con el mercado que usó cada uno, recuperado de Git por su hash, y falla si el código de hoy da otra cifra ([prueba](../tests/daily-risk-reproduction.test.mjs)). También comprueba la política y la versión del núcleo de cada sello. Los dos sellados hasta entonces, del 23 y el 24-dic, se reproducían exactamente. Así, un cambio en la función, en el núcleo o en el generador aleatorio no puede pasar sin que se vea, aunque no cambie la versión del núcleo. No cambia la prueba en vivo.
