# Auditoría de las reglas del protocolo v3

**Hito H0.3 del [plan](plan-validacion-predictiva.md).** Fecha: 25-dic-2026 UTC, antes de la primera captura de fin de mes.

**Qué pide el plan para cerrar H0.3:** reglas de elegibilidad, objetivos, referencias, exclusiones, multiplicidad, revisiones y suficiencia muestral legibles por máquina y comprobadas, sin tocar el protocolo v1 ni los resultados anteriores y sin rebajar umbrales.

**Dictamen: cumplido.** Las 34 reglas del contrato pertenecen a una de las siete clases y 24 comprobaciones verifican que el código hace lo que está registrado.

**Qué no significa.** No prueba que el motor prediga. La prueba en vivo no ha empezado: la inferencia sigue cerrada hasta que exista una primera captura verificable, prevista con el cierre del 31-dic-2026. Esa captura se sigue en H6.1.

| Clase | Qué fija el contrato | Cómo se comprobó |
|---|---|---|
| Elegibilidad | Un corte por mes, su última sesión de bolsa, desde el primer fin de mes posterior a la activación. Mismo motor y mismas fuentes; captura completa y sellada antes de la apertura siguiente | Mayo de 2027 se corta el 28, porque el 31 es festivo. Una captura sin huellas, decisión, datos ni sellos se rechaza. Un motor con otro código no entra en la serie |
| Objetivos | Ganancia total en dólares, con dividendos, 21 sesiones después. Las órdenes se ejecutan al cierre siguiente | Un caso conocido con dividendo y otro con división de acciones dan el valor exacto |
| Referencias | Beneficio/precio para el orden; SPY y efectivo con la misma sensibilidad para la cuenta, con los mismos costos | Las dos puntuaciones ordenan las mismas acciones; el peso de SPY queda entre 0 y 1 |
| Exclusiones | Un mes sin dato se anota con su motivo y retrasa el análisis. Nada se rellena ni se elige por su resultado | Quitar un mes de una serie inventada alarga la espera y lo deja anotado |
| Multiplicidad | Una sola prueba confirmatoria, al 5 %. La vigilancia de daño reparte otro 5 % entre diez miradas | Los niveles del código son los del contrato |
| Revisiones | Una mirada al daño cada 12 meses, diez como máximo, y se para si aparece. Ningún documento admite cambios después de ver resultados | Series inventadas con y sin daño |
| Suficiencia muestral | 120 meses. Antes no se calcula nada y después no entra ningún mes más | Con 119 meses no hay ni media ni valor p; con 121 sale lo mismo que con 120 |

**Cambiar un valor se nota.** Una prueba altera 23 valores del contrato, uno por uno, y exige que la comprobación correspondiente falle. Otras añaden una regla sin clase, rompen una huella o dejan una enmienda sin auditar, y también se detectan.

**Una imprecisión encontrada.** El contrato dice que los meses no se solapan «por construcción». No es exacto: en 40 de los 120 meses, la ventana de 21 sesiones pasa una o dos del corte siguiente, porque hay meses de 19 o 20 sesiones. Dos meses seguidos comparten como mucho un 10 % de sus días. No invalida la prueba, que se calibró con dependencias mayores entre meses (autocorrelación de 0,3). El contrato está congelado y no se edita; queda anotado aquí y la auditoría vigila que no pase de dos sesiones.

**Potencia, ya registrada.** Con 120 meses hay un 80 % de probabilidad de detectar una mejora de 0,03 solo en los casos favorables. Con la dispersión medida en 2011–2022 sería de un 45 % ([detalle](conclusion-validacion-predictiva.md#en-vivo-qué-se-está-midiendo)). El umbral no se cambia por eso.

**Decisiones que aún puede cambiar el propietario.** Siete de las ocho enmiendas se decidieron por delegación suya: el orden de las acciones, su rendimiento, la serie, los cierres de precio (dos), la cuenta mensual y el análisis final. Puede sustituirlas hasta las 21:00 UTC del 31-dic-2026. Sería otra enmienda, y esta auditoría se repetiría.

**Reproducir:** `python scripts/v3_contract_audit.py --verify`. No lee ganancias ni pronósticos.
