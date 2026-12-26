# Seguimiento y actuación ante fallos de validación

Protocolo `monthly-validation-review-v1`, fijado el 29-oct-2026 antes de que
maduren las primeras observaciones del núcleo 1.0.0. Es seguimiento del
modelo emitido: no recalibra parámetros, no cambia carteras y no autoriza
operaciones.

## Qué muestra Riesgo

El panel **Evidencia del modelo** diferencia el núcleo exacto de precios,
el registro mensual de señales y la referencia estadística anterior. Los
p-valores de esa referencia previa no validan el simulador actual.

Los estados posibles son:

| Estado | Significado y actuación |
|---|---|
| Seguimiento no disponible/desactualizado | No se puede comprobar el estado. Se avisa también junto a la propuesta. |
| Evidencia incompleta | Hay fallos de actualización, publicación, conciliación o resultados maduros ausentes. Reparar la trazabilidad antes de interpretar pruebas. |
| Acumulando, sin validar | Hay registros, pero no una muestra suficiente para las pruebas fijadas. Continuar la evaluación en sombra. |
| Sin rechazo, sin validar | No se detecta rechazo con las pruebas disponibles. Revisar precisión, cola y comparación con referencias; no equivale a adecuación. |
| Modelo en revisión | Hay rechazo en la revisión mensual. Suspender nuevas promociones y documentar el diagnóstico antes de cambiar un componente. |

Un informe no corresponde a la sesión si difiere su corte, captura o versión
del núcleo. Cuatro días naturales sin actualizar son el límite operativo
de frescura del informe; no certifican el calendario de la bolsa. Los
fallos de la actualización de datos se conservan hasta una actualización
satisfactoria o una captura nueva. No se emiten señales nuevas usando un
refresh fallido. Un fallo del propio seguimiento puede dejar de publicarse;
el límite de frescura permite detectar ese caso desde el navegador.

## Unidad de evidencia y comprobaciones

Se leen los sellos y primeras puntuaciones de `data/simulator-validation`.
La primera publicación Git debe conservar el mismo blob y preceder al
origen del retorno. Se separan versiones del núcleo y se comprueba la
compatibilidad entre sello y resultado. Un resultado vencido que no está
guardado se marca incompleto; no se presenta como un pronóstico que aún no
ha vencido. Tampoco se rellenan activos desaparecidos con cero.

**Un solo cálculo por versión del núcleo (26-dic-2026).** Cada sello guarda
el hash de su mercado y de su volatilidad, la versión del motor y
`source_kernel_sha256`, una huella de cinco archivos del núcleo. Esa huella
cambia también con ediciones que no mueven ninguna cifra, como el número de
versión en las importaciones, y no cubre el código del motor que fija las
anclas. Los 41 sellos del núcleo 1.0.0, del 27-oct al 24-dic-2026, tienen
3 huellas y 2 versiones del motor (0.34.0 y 0.35.0). Aun así, el código
de hoy los da otra vez todos, cifra a cifra, con su propio mercado, su
volatilidad y su cesta de referencia, recuperados de Git por su hash
([auditoría](auditorias/reproduccion-nucleo-2026-12-24.json),
`scripts/kernel_reproduction_audit.mjs`). Son un solo cálculo, y agruparlos
es correcto. Desde ese día, `npm test` recalcula el primer y el último sello
de la versión vigente y falla si alguna cifra se aparta más de 10⁻⁹ en
términos relativos: un cambio así exige otra versión del núcleo, que deja
aparte la cohorte anterior. La prueba dice que el cálculo no cambió, no que
acierte.

**El riesgo a una sesión, también (26-dic-2026).** `scripts/risk_ledger.py`
agrupa sus sellos por versión del modelo de riesgo, y cada uno guarda el
hash de su mercado y de su calibración GJR. Con ellos, recuperados de Git,
el código de hoy da otra vez las cifras de los 40 sellos de la versión
1.0.0, del 26-oct al 24-dic-2026: 26 idénticas y 14 con diferencias de
hasta 1,7·10⁻¹⁴ en términos relativos, del orden del redondeo
([auditoría](auditorias/reproduccion-riesgo-una-sesion-2026-12-24.json),
`scripts/risk_ledger_reproduction_audit.py`). El del 26-oct se escribió
antes de que el campo `production` pasara a llamarse `selected_reference`
y se añadiera `model_scope` ([`60cff10b`](https://github.com/Hardnyx/Trading/commit/60cff10b));
con los nombres de hoy coincide en todo. Desde ese día, la batería de
Python recalcula el primer sello con el formato actual y el último de la
versión vigente, y falla si alguna cifra se aparta más de 10⁻⁹ en términos
relativos: un cambio así exige otra versión del modelo de riesgo. La prueba
dice que el cálculo no cambió, no que acierte.

Las pruebas se hacen **por activo o cesta y horizonte**, nunca juntando
activos correlacionados para aumentar artificialmente n. Se selecciona un
subconjunto cronológico sin solapamiento. Los datos faltantes y los huecos
entre ventanas interrumpen la secuencia usada para agrupamiento de excepciones.
Las fechas de un resultado ya congelado sobreviven al desplazamiento de
la ventana histórica del proveedor.

Para cada serie se conservan:

- Tasa de excepciones VaR95 e intervalo binomial exacto de 95%, bajo su
  hipótesis de independencia temporal. Cero excepciones no implica riesgo cero.
- Kupiec como diagnóstico asintótico, junto a una prueba binomial exacta
  para el rechazo de cobertura. Se necesitan 20 orígenes y ningún resultado
  ausente para habilitar esta última; no es un análisis de potencia.
- Christoffersen como diagnóstico asintótico de independencia. Solo entra
  en la familia de revisión con 100 transiciones y cinco excepciones como
  mínimo. Son umbrales operativos declarados, no una garantía asintótica.
- Ganancias de CRPS y QLIKE frente al EWMA sin retorno supuesto, sobre los
  mismos resultados. CRPS tiene una banda aproximada por bloques de cinco
  orígenes cuando hay veinte; las ganancias anteriores son descriptivas.
- Residuo medio de ES y número de observaciones de cola. No se convierte
  una media cercana a cero con pocas colas en validación del ES.

Las curvas acumuladas de la propuesta sellada muestran excepciones y QLIKE
a 1/5/21 sesiones. Sin resultados no se dibuja una curva ficticia de cero.
Si QLIKE no está definido, ese punto no se convierte en cero.

## Revisión mensual y multiplicidad

Los contadores se actualizan con los datos; la decisión formal se congela
con la primera evaluación procesada de cada mes. No se vuelve a probar
dentro del mismo mes para escoger un resultado favorable. Si el refresh
falló, la revisión nueva queda aplazada hasta disponer de una captura apta.

La familia contiene cobertura exacta e independencia para todas las series
emitidas del núcleo actual. Una prueba aún no evaluable permanece en la
familia con p=1 para el ajuste de Holm. El presupuesto del chequeo mensual k
es `0,05 / (k × (k + 1))`; la suma de los presupuestos de revisiones de ese
núcleo no supera 0,05. Holm admite dependencia entre pruebas; el gasto
entre revisiones no presupone independencia temporal de las revisiones.

Esa contabilidad no repara un p-valor mal especificado, un calendario
incompleto o la aproximación asintótica de Christoffersen. El control de
error depende de esas hipótesis, y no es una probabilidad de que el modelo
sea correcto. El índice cuenta también revisiones sin pruebas habilitadas:
es conservador y no se optimiza después de observar los resultados.

## Actuación concreta ante rechazo

1. Conservar el sello, primera puntuación, revisión y datos utilizados.
   Corregir el problema no reescribe esos resultados.
2. Revisar fechas, publicaciones, precios, unidades, muestra ausente y
   error Monte Carlo de los cuantiles emitidos. Un rechazo del núcleo no
   identifica por sí mismo al GJR como causa.
3. Comparar núcleo y EWMA sobre los mismos activos/cestas, fechas y
   horizontes: cobertura, agrupamiento, CRPS, QLIKE y cola. No utilizar el
   p-valor agrupado del registro estadístico legado para escoger ganador.
4. Si EWMA tiene mejor respaldo, preparar la retirada o recalibración del
   componente cuestionado como candidato en sombra. El fallback no se
   promueve solo porque el modelo actual rechace: debe superar su propio
   contraste y los controles de riesgo aplicables.
5. Documentar la decisión, evidencia y criterio de reentrada. Una modificación
   material de la ley o del procedimiento de varianza incrementa la versión
   del núcleo y conserva la cohorte anterior.

La interfaz muestra el aviso de revisión también junto a la propuesta. Los
cálculos siguen disponibles como escenarios de investigación. No se ordena
conservar unos pesos por decreto ni se ejecuta una transición automática.
Una corrección matemática demostrada puede requerir un cambio; no hace
falta esperar a una revisión favorable para corregirla y versionarla.

## Trazabilidad y operación

- Código: `scripts/validation_watch.py`.
- [Estado actual](../dist/data/validation-review.json).
- Revisiones inmutables: `data/validation-reviews/AAAA-MM.kernel-VERSIÓN.json.gz`.
- Se registran hashes de entradas y código, y versiones Python/NumPy/SciPy.
- El workflow de señales actualiza y despliega el informe, incluso si el
  refresh de datos acabó mal. La revisión mensual anterior permanece intacta.

```sh
python -m unittest tests.test_validation_watch
python scripts/validation_watch.py --preview
python scripts/validation_watch.py
```

Fuentes de los diagnósticos: [Kupiec (1995), ficha de la Reserva Federal](https://fedinprint.org/item/fedgfe/34596),
[Christoffersen (1998), artículo original](https://users.ssc.wisc.edu/~behansen/718/Christoffersen1998.pdf)
y [prueba binomial exacta de SciPy](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.binomtest.html).
Los umbrales, calendario y política operativa anteriores son decisiones
de este proyecto, no criterios regulatorios ni calibraciones de mercado.
