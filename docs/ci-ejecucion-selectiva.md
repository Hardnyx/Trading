# Ejecución selectiva de GitHub Actions

**Fecha:** 9-nov-2026. **Propósito:** conservar todas las pruebas sin repetir diagnósticos estadísticos y despliegues de Pages después de cada cambio del repositorio.

**Validar aplicación** (`.github/workflows/check.yml`) se ejecuta al modificar scripts, tests, datos, JSON de protocolos, dependencias o workflows. Mantiene `npm run check`, `npm test`, la batería Python completa y los guards de fuente histórica, registro prospectivo y sobreajuste. Los cambios que solo afectan a documentación Markdown no disparan una ejecución automática, salvo los de `docs/*.md` desde el 26-dic-2026: las pruebas comprueban cifras y frases del dictamen, del plan y de los registros, y un cambio de texto que las rompa tiene que fallar en su propio commit.

**Auditoría integral de investigación (manual)** (`.github/workflows/research-full.yml`) conserva los comandos de la validación extensa anterior: bootstrap, control de error familiar y Holm, potencia, HAC, auditorías de fuentes, reproducción EWMA y publicación de artefactos. Ahora responde únicamente a `workflow_dispatch`. Antes de aceptar un nuevo hito metodológico, ejecutar este workflow manualmente y citar el SHA del commit verificado; un check rápido en verde no sustituye su resultado.

**Deploy to GitHub Pages** (`.github/workflows/pages.yml`) ya no responde directamente a `push`. Los cambios enviados a `main` se publican desde el job `deploy` de Validar aplicación, que solo se ejecuta después de que toda la batería rápida haya pasado en el **mismo commit** (véase la sección del 14-nov-2026). Conserva la ejecución manual, `workflow_call` desde los refresh de datos, señales y archivo histórico, y la comprobación de la compilación publicada.

**Protección de la separación:** `python scripts/ci_workflow_policy.py --verify` y `python -m unittest tests.test_ci_workflow_policy` comprueban los triggers, gates críticos, comandos de auditoría manual y rutas de publicación. El guard no demuestra validez predictiva, disponibilidad de datos originales, rendimiento económico ni cobertura muestral.

**Uso:** GitHub > Actions > Auditoría integral de investigación (manual) > Run workflow > main. Para una comprobación rápida también se puede ejecutar Validar aplicación manualmente. La cuota y el coste efectivo, si los hubiera, deben revisarse en la facturación de GitHub; el repositorio es público y usar ejecutores estándar normalmente no consume minutos privados.

## Comprobación del cambio, 9-nov-2026 (hora de Lima)

La separación se publicó en [`5840d04`](https://github.com/Hardnyx/Trading/commit/5840d04d025e9f1d321629c4dae49c2df514944c) y el guard en [`ef13c82`](https://github.com/Hardnyx/Trading/commit/ef13c8220dabd8e712313be77bc6d165569381f2). La [CI rápida 42758137078](https://github.com/Hardnyx/Trading/actions/runs/42758137078) finalizó correctamente: **474 pruebas Python**, 16 pasos correctos, duración del job **1 min 39 s**. El guard `ci_workflow_policy.py --verify` también pasó. El segundo commit no disparó Pages; el [despliegue 42758013286](https://github.com/Hardnyx/Trading/actions/runs/42758013286), activado al modificar su propio workflow, se completó satisfactoriamente. Una actualización automática posterior del snapshot de mercado no alteró los workflows. La auditoría estadística integral sigue disponible mediante ejecución manual, pero **no se volvió a ejecutar en esta modificación**; la evidencia predictiva y las fuentes PIT continúan pendientes.

## Procesos dependientes de Refresh market data (10-nov-2026)

La captura prospectiva de **Stock signal validation** conserva el evento de finalización de **cada** actualización de mercado, incluidas las fallidas o canceladas. La verificación `validation_watch.py` registra los meses sin evidencia y no se suprime para ahorrar tiempo. El despliegue Pages posterior se solicita únicamente si el propio ledger de señales escribió y publicó un commit con evidencia nueva; en caso contrario, se omite la segunda compilación web.

**Finite-pool opportunity uncertainty (shadow)** conserva los diagnósticos y artefactos exploratorios, pero deja de ejecutarse diariamente tras Refresh. Se ejecuta los **domingos a las 02:37 UTC** (sábados 21:37 en Lima), con lanzamientos manuales y por cambios de scripts relevantes. El trabajo observado el 10-nov-2026 duró **2 min 33 s**; la reducción a 4-5 revisiones mensuales en vez de unas 30 implica un ahorro de tiempo de cómputo estimado de 64 a 66 minutos por mes, sin afirmar ahorro facturable real.

El guard `validate_refresh_dependents()` y `tests/test_ci_refresh_dependents.py` evitan la pérdida del registro de errores upstream, la vuelta a los diagnósticos diarios y el despliegue de Pages sin nuevas publicaciones. No se modifican datos históricos, protocolos v1/v2, forecasts ni inferencia confirmatoria.

## Evitar la segunda batería Python de Pages

El primer despliegue generado por `Refresh market data` continúa ejecutando **todo** el conjunto JS y Python. La publicación posterior del ledger prospectivo puede reutilizar esa validación Python **únicamente si** se invocó desde la finalización exitosa del refresh. Aun así, el segundo despliegue ejecuta `npm run check`, `npm test` y la comprobación pública del commit/SHA servido. Para despliegues manuales, cambios directos en Pages o ejecuciones de señales sin refresh exitoso, la batería Python permanece obligatoria. Este ajuste evita repetir una validación que en los dos últimos despliegues diarios tardó aproximadamente dos minutos; no omite la primera validación ni la auditoría prospectiva específica del ledger.

## Evidencia y resultado de la auditoría (10-nov-2026)

Los cuatro cambios de implementación publicados en `main` son [`edac6c1`](https://github.com/Hardnyx/Trading/commit/edac6c1b0b0a4c2968273412f79666736d92bb43), [`d1eb649`](https://github.com/Hardnyx/Trading/commit/d1eb6491341e7392d2c89d3da2cafcd90892e428), [`c412797`](https://github.com/Hardnyx/Trading/commit/c412797dcdcb907d256b7a28538a26e5917015fe) y [`bbb92d3`](https://github.com/Hardnyx/Trading/commit/bbb92d35e2286dafdcec0d24bf260e2af627ae3c). La [CI 42766190724](https://github.com/Hardnyx/Trading/actions/runs/42766190724) se completó: **482 pruebas Python y 16 pasos correctos**, incluida la protección del registro upstream ante manipulación y la ruta condicional de Pages. La auditoría pool lanzada por el cambio de su propio workflow también concluyó correctamente. Un despliegue Pages realizado sobre el SHA anterior a la corrección del guard falló durante sus pruebas Python: no debe contarse como despliegue validado, y la siguiente publicación real comprobará la corrección también en Pages.

La próxima ejecución semanal y la optimización real de la **segunda** batería Python después de un refresh exitoso no se han observado aún, por lo que los ahorros de tiempo estimados no son cifras ejecutadas ni de facturación. H0.3 y H1 permanecen abiertos: este hito es de infraestructura, no una certificación de capacidad predictiva.

## Auditoría estática de coste y cadencia (10-nov-2026)

La política `scripts/ci_workflow_policy.py --verify`, incluida en la CI rápida, examina los **29 workflows**: admite únicamente runners estándar `ubuntu-latest` y `ubuntu-24.04`, exige límites explícitos de duración de hasta 60 minutos y fija el inventario de tres calendarios automáticos: actualización de mercado diaria (23:30 UTC), archivo histórico semanal (sábado 13:17 UTC) y diagnóstico exploratorio de pool semanal (domingo 02:37 UTC). Una ampliación de runners o de cron ahora exige revisar y modificar explícitamente esta política. Las pruebas adversariales verifican que el guard rechaza runners no estándar, timeouts excesivos y cron no aprobados.

Los commits que `refresh-data.yml` y `signal-validation.yml` publican con el `GITHUB_TOKEN` del workflow **no disparan nuevos workflows de `push`** según la regla documentada de GitHub Actions. Por ello, los filtros `dist/**` existentes no implican una segunda ejecución automática por esos commits; las publicaciones se efectúan por los jobs `workflow_call` explícitos. Esta propiedad debe volver a revisarse antes de utilizar un PAT o token de GitHub App para los commits automáticos. El guard es estático y **no consulta cuotas, facturación ni costes observados**, ni garantiza que otros cambios de configuración de la cuenta no introduzcan cargos. Ninguna prueba estadística o contrato predictivo se altera.

## Publicación de Pages tras la CI rápida (14-nov-2026)

**Medición previa (7 días al 14-nov-2026 UTC):** 326 ejecuciones y unos 1.084 minutos de reloj; **Validar aplicación** acumuló 161 ejecuciones (≈539 min) y **Deploy to GitHub Pages** 111 (≈337 min). Cada push que tocaba `dist/**` lanzaba ambos workflows en paralelo, y Pages repetía la instalación de dependencias y las 600+ pruebas Python que la CI rápida ya ejecutaba sobre el mismo commit. Además, la cola `github-pages` no cancela, así que en las ráfagas de pushes se desplegaban versiones intermedias ya obsoletas.

**Cambio.** `pages.yml` pierde el disparador `push`. Validar aplicación añade:

- un paso final `scripts/pages_release_gate.py`, que compara el commit validado con el que declara el `build.json` público y con la punta actual de `main`, y
- un job `deploy` con `needs: checks`, que llama a `pages.yml` con `skip_python_revalidation: true` solo si la puerta lo pide. Pages sigue ejecutando `npm run check`, `npm test` y la verificación del build servido.

La puerta publica cuando algún archivo publicado (`dist`, `package.json`, `scripts/stamp-release.mjs`, `pages.yml`) difiere del build servido; por eso, si un push nuevo cancela un despliegue en curso, el siguiente run correcto lo recupera aunque no toque `dist`. No publica si el sitio ya sirve ese commit o un descendiente, ni si `main` avanzó con commits que cambian archivos publicados, porque esos commits se publican por su propio push o por el flujo automático que los creó. Así no se sobrescriben datos más recientes con un build antiguo. Un commit posterior que solo cambia Markdown o lleva `[skip ci]` no publica nada, así que no bloquea la publicación del commit validado. Si el `build.json` público no se puede leer o el commit servido no está en la historia, **publica**. Con la cancelación de la CI rápida, en una ráfaga solo se despliega el último commit.

`setup-python` guarda en caché las descargas de pip (`requirements-research.txt`) en Validar aplicación y en Pages.

**Lo que no cambia.** Los despliegues manuales y los de `workflow_call` del refresh y del archivo histórico siguen ejecutando la batería Python completa. Signal validation solo la reutiliza tras un refresh exitoso, como antes. `ci_workflow_policy.py --verify` exige ahora que Pages no tenga `push`, que el job `deploy` dependa de `checks` y de la salida de la puerta, y que la puerta compare todas las rutas publicadas y publique ante la duda; `tests/test_pages_release_gate.py` cubre los casos de despliegue cancelado, `main` adelantado, sitio más nuevo y metadatos ilegibles.

**Efecto esperado:** un único workflow por push y ninguna segunda batería Python por despliegue (≈2 min por push con cambios en `dist`). No es una cifra de facturación, porque el repositorio es público y usa runners estándar.

**Primera ejecución (14-nov-2026).** En el run [43616128033](https://github.com/Hardnyx/Trading/actions/runs/43616128033) de `e744687` hubo un solo workflow por push y la batería completa pasó, pero la puerta omitió el despliegue: un commit de documentación con `[skip ci]` había adelantado `main`, y la primera versión suponía que todo commit posterior se publica por sí mismo. Se corrigió la regla y se añadió una prueba de regresión para ese caso. El commit de la corrección, `f0cc134`, citaba `[skip ci]` en su mensaje y GitHub no lanzó la CI por push; se ejecutó Validar aplicación manualmente sobre `main` en lugar de crear un commit vacío.

**Verificación (14-nov-2026).** El run [43618259049](https://github.com/Hardnyx/Trading/actions/runs/43618259049) sobre `f0cc134` pasó la batería completa en el job `checks` (3 min 48 s), la puerta decidió publicar y el job `deploy` (1 min 15 s) omitió los tres pasos Python, ejecutó `npm run check` y `npm test`, desplegó y verificó que el sitio público sirve `f0cc134`. Antes, el mismo push lanzaba un segundo workflow de Pages con su propia instalación de dependencias y las pruebas Python. La caché de pip apenas cambia la instalación (8–10 s antes y después); el ahorro proviene de eliminar el workflow duplicado.

## Un despliegue por actualización de datos (21-nov-2026)

**Medido antes (17–21 nov).** Cada día el refresh, la revisión del fondo y el ledger de señales hacían su propio commit y desplegaban Pages por separado, en menos de 15 minutos: unos 22 minutos facturables al día, de los cuales 7,8 eran los tres despliegues (2,9 + 3,7 + 1,2). El sellado de tiempo corría tres veces. En cada push, Validar aplicación dedicaba 104 s de 4,6 min a recalcular las auditorías de los 26 cortes históricos aunque no hubieran cambiado.

**Cambio.**
- `publish-data.yml` es el único publicador de datos. Corre al terminar la revisión del fondo o el ledger de señales (ambos siguen a cada refresh), pasa por `pages_release_gate.py` contra la punta de `main` y despliega con la batería Python completa solo si el sitio no sirve ya los archivos publicados. Refresh, fondo y señales ya no despliegan. Si los dos terminan casi a la vez, la puerta descarta el segundo despliegue cuando el primero ya publicó la punta.
- El sellado de tiempo corre tras la revisión del fondo y el ledger de señales, no tras el refresh: ambos terminan minutos después y sellan también lo que escribió el refresh, mucho antes de la siguiente apertura que exige el auditor de admisión v3.
- Validar aplicación busca en la caché de Actions una verificación anterior con el mismo hash del código de auditoría y de los archivos de los cortes (fotos, vínculos, fundamentales e informes). Solo recalcula las auditorías si alguno cambió, aunque el cambio lo haya hecho un commit automático que no lanzó la CI.
- La auditoría exige que cada decisión registre la versión del motor que la tomó, no que coincida con la actual; así una versión nueva del motor no invalida decisiones archivadas.

`ci_workflow_policy.py --verify` exige que refresh, fondo y señales no desplieguen, que el publicador use la puerta y la batería Python completa, y que las señales sigan comprometiendo su evidencia. **Esperado:** un despliegue al día en lugar de tres (unos 4 minutos menos) y una corrida de sellado menos; en pushes sin cambios en los cortes, Validar aplicación pasa de 4,6 a unos 3 minutos. Pendiente de observar en las próximas ejecuciones.

### Resultado observado (22-nov a 12-dic-2026) y segundo ajuste (13-dic-2026)

**Observado en 21 días.** El publicador corrió dos veces al día y la puerta descartó la segunda en la mayoría de los días: un despliegue diario salvo cuando los commits de fondo y señales llegaron separados. La caché de las auditorías de cortes se aprovechó: la verificación se omitió en los pushes sin cambios en los cortes y se ejecutó en los que los tenían. Aparecieron tres gastos evitables:

- **5 despliegues fallidos** con errores transitorios de GitHub («Fetching artifact metadata failed», «Deployment failed, try again later»). La web quedó un día atrasada en esas fechas.
- **El archivo histórico semanal se colgó** el 28-nov y el 5-dic hasta el límite de 30 minutos, sin salida: un servidor que entrega bytes con cuentagotas mantiene vivo el socket aunque cada lectura tenga timeout.
- **El refresh corrió sábados y domingos** sin cierres nuevos, y cada corrida arrastró revisión del fondo, ledger, sellado y publicación.

**Ajuste.**
- `pages.yml` reintenta una vez el despliegue tras 60 s si GitHub falla, en el mismo run.
- `history_archive.py` corta cada descarga que supera 180 s en total, deja de empezar símbolos nuevos tras 15 minutos (los restantes quedan declarados como no intentados) e imprime su avance. Su publicación pasa por `publish-data.yml`, que ya no es solo diario.
- El refresh programado corre de lunes a viernes (`30 23 * * 1-5`).

**Retraso de los crons de GitHub.** En esas tres semanas el cron de las 23:30 UTC se lanzó entre 3 y 23 horas tarde; los semanales de minutos menos concurridos (`37 2 * * 0`, `17 13 * * 6`) también llegaron unas 7–8 horas tarde. El refresh del cierre del 30-nov empezó el 1-dic a las 11:58 UTC, fuera de la ventana del mismo día que exige la captura mensual registrada, y esa captura no se produjo. Mover el minuto no garantiza la ventana; queda como decisión pendiente (disparo externo o adaptar la captura a la regla de admisión v3).

## Vigilante de fin de mes (13-dic-2026)

> Ampliado el mismo día a todos los cierres hábiles y renombrado a `close-watchdog.yml`, `close_watchdog.py` y `test_close_watchdog.py`; ver [vigilante de cierres](#vigilante-de-cierres-diarios-13-dic-2026). Esta sección conserva la decisión original.

**Decisión pendiente resuelta sin disparador externo.** Hay dos piezas:

- **Reloj de la captura mensual.** Sigue exigiendo un mercado recogido tras el cierre en la fecha de Nueva York del corte, porque la petición de referencia toma de ahí su fecha de información y la cohorte exige que sea el corte. La emisión puede terminar hasta la siguiente apertura, como el sello diario, y un intento fallido deja recibo en esa ventana. Una prueba local con las entradas del 30-nov mostró que ampliar solo la ventana no habría salvado noviembre. Detalle en [primera captura](primera-captura-motor-integral.md#november-2026-month-lost-not-filled).
- **`month-end-watchdog.yml`.** Corre cada 3 horas los días 26 a 31 (`47 */3 26-31 * *`). Si el último día hábil del mes ya cerró, pasadas las 16:30 de Nueva York, y nadie recogió el mercado después, lanza `refresh-data.yml` por `workflow_dispatch` con `GITHUB_TOKEN`; ese evento sí crea ejecuciones. No lanza nada si hay un refresh en cola o en curso, ni si el corte ya tiene sello, captura o recibo. Hasta las 23:00 de Nueva York el refresh aún puede producir la captura. Después, y hasta 25 minutos antes de la apertura o del límite v3 de las 13:30 UTC, solo puede dejar el sello diario y un recibo; la salida del script lo indica en `dispatch_can_capture`.

**Por qué cada 3 horas.** Un cron único a hora fija no basta. El del refresh, a las 23:30 UTC, solo recoge el mercado en la fecha del corte si se retrasa menos de 4,5 horas en verano o 5,5 en invierno, menos lo que tarda la recogida. Con una entrada cada 3 horas, si GitHub retrasa todas las ejecuciones lo mismo (hasta un día), alguna cae entre las 16:30 y las 23:00 de Nueva York del corte. `tests/test_month_end_watchdog.py` lo comprueba en pasos de 10 minutos para cinco cierres de 2026-2027, con horario de invierno y de verano. Son unas 48 ejecuciones de pocos segundos al mes. El repositorio es público y usa runners estándar.

- **Sellos de respaldo.** Los sellos RFC 3161 llegan tras la revisión del fondo y el ledger de señales, que siguen al refresh por `workflow_run`. GitHub documenta que un `workflow_dispatch` hecho con `GITHUB_TOKEN` siempre crea la ejecución. No dice expresamente que esa ejecución dispare sus sucesores por `workflow_run`; se espera que sí, pero es una inferencia. Además, el sellado falla si firman menos de dos autoridades (FreeTSA faltó en 10 de 41 manifiestos). Por eso, si la captura o el recibo del fin de mes existe y algún archivo no figura con su hash actual en un manifiesto, el vigilante lanza `timestamp-evidence.yml` hasta 25 minutos antes del límite v3 de las 13:30 UTC.

**Guard.** `ci_workflow_policy.py --verify` fija ese cron. Exige además que el vigilante solo tenga `actions: write`, sin `contents: write`, commits ni push, y que sus dos únicos POST lancen `refresh-data.yml` y `timestamp-evidence.yml` sobre `main`, cada uno tras comprobar que ese workflow no tiene ejecuciones activas.

**Comprobación local con datos reales (13-dic-2026, no es evidencia).** Se usaron las entradas archivadas del 30-nov con los relojes movidos a las 23:50 de Nueva York del corte. El motor (236 s), la captura y su archivo pasan todas las comprobaciones. `prospective_study_registry.py` concilia los archivos y `v3_admission.py` reproduce todos los hashes. Con un sello simulado a las 12:30 UTC la captura se admite y con uno a las 13:31 UTC se rechaza. No se ejecutaron el sellado real ni la publicación en Git.

**Límites.** La CI aún no lo ha ejecutado; la primera prueba real es el cierre del 31-dic-2026. El mes se pierde, y no se rellena, si GitHub no inicia ninguna ejecución entre las 16:30 y las 23:00 de Nueva York del corte, si los retrasos no son uniformes o si falla el propio refresh. Un disparador externo a GitHub sigue siendo posible, pero requiere un servicio y un token que el repositorio no tiene. Los cierres ordinarios no están cubiertos. Los sellos diarios de propuesta (`data/forecasts`) y de riesgo (`data/risk-forecasts`) de los cierres del 1 y el 2-dic se perdieron porque el refresh empezó después de la siguiente apertura, con 18,9 y 22,7 h de retraso. El simulador, que emite con dos sesiones de antelación, solo perdió el del 2-dic.

## Vigilante de cierres diarios (13-dic-2026)

> Ampliado el 15-dic-2026: el vigilante lanza ahora los sucesores del refresh que lanza y se mantiene activo alrededor de cada cierre de fin de mes; ver [sucesores y espera](#sucesores-del-refresh-lanzado-y-espera-de-fin-de-mes-15-dic-2026). Esta sección conserva la decisión del 13-dic.

**Cambio.** El vigilante cubre ahora todos los cierres hábiles, no solo el último del mes. `close-watchdog.yml` («Market close watchdog») corre cada 3 horas todos los días (`47 */3 * * *`) y ejecuta `scripts/close_watchdog.py`. El workflow de fin de mes no llegó a ejecutarse antes del cambio de nombre.

- **Cierre ordinario.** Desde las 16:30 de Nueva York, si el cierre no tiene sello y nadie ha recogido el mercado después, lanza `refresh-data.yml`. Puede hacerlo hasta 25 minutos antes de la apertura del siguiente día hábil, porque los sellos diarios vencen a las 09:30 de Nueva York (`prospectiveEligibility` en `seal_forecast.mjs`). Si un refresh falla antes de su commit, el mercado publicado no cambia y la siguiente ejecución dentro de la ventana lo relanza. Deja de lanzar cuando una recogida posterior al cierre trae la sesión del corte (`price_as_of`). Si llega sin ella, por festivo o porque el proveedor aún no publicó el cierre, vuelve a lanzar hasta que una recogida hecha 4 horas después del cierre asentado siga sin la sesión. Un festivo cuesta así dos o tres refresh y nunca un bucle.
- **Fin de mes.** Como antes: hasta las 23:00 de Nueva York el refresh aún puede producir la captura; después solo deja el sello diario y un recibo. El límite de lanzamiento pasa a ser la apertura menos 25 minutos también en fin de mes; en invierno son las 14:05 UTC en lugar de las 13:05. Un recibo emitido en esa hora ya no se sella antes del límite v3, pero el sello diario sigue siendo válido. Una primera recogida sin la sesión del corte ya no cierra el mes: la captura toma su corte de `price_as_of`, así que esa recogida no deja recibo, y el vigilante vuelve a lanzar. El sellado de respaldo no cambia.

**El cron del refresh se mantiene por ahora.** La propuesta aprobada era quitarlo. GitHub documenta que un `workflow_dispatch` hecho con `GITHUB_TOKEN` crea la ejecución, pero no dice si esa ejecución dispara sus sucesores por `workflow_run` ([disparar un workflow](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/trigger-a-workflow), [eventos](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows)). Si no los dispara y no hay cron, dejarían de correr la revisión del fondo, el ledger de señales, el sellado y la publicación.

- Mientras tanto, el vigilante lanza el refresh primero y la ejecución del cron llega horas después como duplicado.
- Coste: un refresh más por día hábil, con sus sucesores. La revisión del fondo omite un corte ya revisado. El ledger y el sellado solo hacen commit si hay cambios; el refresh casi siempre los tiene, porque cambia la hora de recogida.
- Condición para quitar el cron: que el historial de Actions muestre una ejecución de `Refresh market data` lanzada por `github-actions[bot]`, seguida de `Simulated fund review` y `Stock signal validation (prospective)` con evento `workflow_run`. La primera oportunidad es el cierre del lunes 14-dic.

**Reproducción sobre el historial de `main` (13-dic-2026, no es evidencia).** Se aplicó `decide()` en cada entrada del cron entre el 16-nov y el 12-dic, con el `market.json` y los sellos de `main` en ese instante, suponiendo que cada ejecución arranca a su hora. Habría lanzado el refresh a las 21:47 UTC en los 20 cierres hábiles, también el 1 y el 2-dic, cuyos sellos diarios se perdieron, y una vez en el festivo del 26-nov. En los 20 cierres el cron llegó más tarde, así que con el cron mantenido cada día hábil tendría un refresh duplicado. La reproducción no modela los retrasos del propio vigilante.

**Guard.** `ci_workflow_policy.py --verify` fija los dos crons (`47 */3 * * *` y `30 23 * * 1-5`). Mantiene las restricciones del vigilante: solo `actions: write`, sin `contents: write`, commits ni push, y dos únicos POST a `refresh-data.yml` y `timestamp-evidence.yml` sobre `main`, cada uno tras comprobar que ese workflow no tiene ejecuciones activas. Exige también el paso final, sin condición, que hace fallar al vigilante tras un refresh fallido lanzado por él. `tests/test_close_watchdog.py` simula retrasos uniformes de 0 a 24 h, en pasos de 10 minutos, en siete cierres ordinarios y cinco de fin de mes. Los ordinarios incluyen un viernes, una víspera de festivo y los días junto a los dos cambios de hora de 2027.

**Límites.**

- La CI aún no lo ha ejecutado.
- Un cierre se pierde, y no se rellena, si no arranca ninguna ejecución del vigilante ni del cron entre el cierre y 25 minutos antes de la siguiente apertura, o si fallan todos los refresh de la ventana.
- Los refresh lanzados por el vigilante tienen como actor a `github-actions[bot]`. GitHub avisa a quien lanza una ejecución y, en las programadas, a quien escribió el cron ([notificaciones](https://docs.github.com/en/actions/concepts/workflows-and-actions/notifications-for-workflow-runs)); no dice nada de las lanzadas por el bot. Por eso el último paso del vigilante falla si el último refresh completado lo lanzó el bot y terminó en `failure`, `timed_out` o `startup_failure`. Ese fallo del vigilante sí se avisa, en cada ejecución, hasta que un refresh posterior termine sin fallo.
- El calendario es de días hábiles, sin festivos de la bolsa.
- Son unas 56 ejecuciones del vigilante por semana, de pocos segundos cada una.

## Sucesores del refresh lanzado y espera de fin de mes (15-dic-2026)

**Observación del 14 y el 15-dic.**

- El vigilante corrió el 15-dic a las 12:14 UTC ([49537446679](https://github.com/Hardnyx/Trading/actions/runs/49537446679)). Lanzó el refresh del cierre del lunes 14-dic ([49537625278](https://github.com/Hardnyx/Trading/actions/runs/49537625278)), con `github-actions[bot]` como actor. El refresh terminó con éxito a las 12:23 UTC. Su commit [`d9e69db`](https://github.com/Hardnyx/Trading/commit/d9e69db50d926019b87c87cd1ae004d315fa22a2) dejó los sellos diarios antes de la apertura de las 14:30 UTC: riesgo a las 12:20:04, propuesta a las 12:23:10 y simulador a las 12:23:12 UTC. La entrada del cron del lunes, a las 23:30 UTC, seguía sin arrancar 15,6 horas después. Sin el vigilante, ese cierre se habría perdido.
- No arrancó ningún sucesor por `workflow_run`: ni la revisión del fondo, ni el ledger de señales, ni el sellado, ni la publicación. Los archivos del 14-dic quedaron sin sello RFC 3161 hasta el siguiente sellado. Queda así contestado lo que la documentación de GitHub no decía: un refresh lanzado con `GITHUB_TOKEN` no dispara sus sucesores.
- Entre el 13-dic a las 06:47 UTC y el 15-dic a las 15:00 UTC vencieron 19 entradas del cron del vigilante. GitHub arrancó 3, a las 22:20, 14:57 y 12:14 UTC; el hueco mayor fue de 21,3 horas. Con una ejecución al día a hora variable, la tarde de un fin de mes (16:30–23:00 de Nueva York, 6,5 horas) recibe una ejecución más o menos uno de cada cuatro meses (6,5/24). Es una estimación con tres observaciones, no una medida. Con los retrasos recientes, de 8 a 13 horas, el cron del refresh tampoco llega a esa tarde.

**Cambio.**

- **Sucesores.** Tras lanzar un refresh, el vigilante espera a que termine (`close_watchdog.py --wait-for`, que consulta la API cada 30 s). Si el refresh terminó con éxito, lanza la revisión del fondo y el ledger de señales. Cuando ambos terminan, lanza el sellado y la publicación. Es el orden de `workflow_run`. El ledger recibe `not-requested` como estado del refresh, y `validation_watch.py` lo trata igual que un refresh correcto. Las esperas acaban 45 minutos después de la decisión; si una se agota, el sellado y la publicación se lanzan igualmente.
- **Espera de fin de mes.** Desde 27 horas antes de que asiente un cierre de fin de mes, cada ejecución duerme hasta 50 minutos y lanza la siguiente, salvo que ya haya otra en cola (`hold`). Después del cierre, la cadena sigue mientras quede un refresh o un sello por lanzar para ese corte; mira cada 20 minutos y nunca pasa del límite de sello v3. Termina en cuanto la captura o el recibo tienen sello de dos autoridades, cuando un festivo agota los reintentos o al llegar ese límite. Las 27 horas cubren cualquier hueco entre ejecuciones programadas de hasta 27 horas.
- El paso de espera corre aunque falle un paso anterior (`!cancelled()`), así que un lanzamiento fallido no corta la cadena.
- El límite del trabajo pasa de 5 a 55 minutos.

**Coste.** Cada cierre de fin de mes ocupa hasta unas 28 horas de runner, casi todo durmiendo. Son hasta 33 ejecuciones encadenadas antes del cierre y unas pocas después. Una ejecución que lanza un refresh dura entre 10 y 15 minutos en lugar de unos segundos, según lo que tarden el refresh y sus sucesores. El repositorio es público y usa runners estándar.

**Guard.** `ci_workflow_policy.py --verify` fija, para cada paso que lanza algo:

- su condición exacta;
- las comprobaciones que preceden a su primer lanzamiento;
- los workflows que lanza, en orden.

Esos pasos son cinco: el refresh; la revisión y el ledger; el sellado y la publicación; el sellado de respaldo; el propio vigilante. El guard exige además el límite de 55 minutos y sigue prohibiendo `contents: write`, commits y push. `tests/test_ci_workflow_policy.py` rechaza 28 mutaciones, más un lanzamiento adelantado a su comprobación y uno añadido.

`tests/test_close_watchdog.py` comprueba dos cosas:

- Una sola ejecución programada en las 27 horas previas alcanza, encadenando, una ejecución que aún puede capturar la tarde del corte. Se prueba en cuatro fines de mes de invierno y de verano, con hasta 2 minutos de cola por ejecución.
- Las esperas, contra una API simulada.

Fuera del repositorio, se ejecutaron los pasos bash del workflow con un `gh` y una API simulados en siete escenarios; el orden de los lanzamientos fue el esperado.

**Límites.**

- La CI aún no ha ejecutado los pasos nuevos. Los sucesores se probarán en el próximo refresh que lance el vigilante; la espera, el 30 y el 31-dic.
- Las ejecuciones encadenadas tienen como actor a `github-actions[bot]`, y GitHub no avisa a nadie de sus fallos. Solo avisa la siguiente ejecución programada, a través del paso final si falló un refresh lanzado por el vigilante.
- Si GitHub no arranca ninguna ejecución programada en las 27 horas previas al cierre ni dentro de su tarde, el mes se pierde y no se rellena.
- El cron del refresh se mantiene como respaldo. Cada día hábil sigue teniendo un refresh duplicado.
- Lanzar los sucesores no cambia datos, sellos ni reglas de admisión.

**Primera cadena completa en vivo (15-dic-2026, 22:07–22:23 UTC).**

- La entrada del cron de las 21:47 UTC no había arrancado a las 22:07. El vigilante se lanzó a mano ([49659499683](https://github.com/Hardnyx/Trading/actions/runs/49659499683)). Esta ejecución no dice nada de la puntualidad del cron.
- Lanzó el refresh del cierre del 15-dic a las 22:08:47 ([49659725599](https://github.com/Hardnyx/Trading/actions/runs/49659725599)), que terminó con éxito a las 22:16:42.
- A las 22:16:54 y 22:16:56 lanzó la revisión del fondo ([49661292879](https://github.com/Hardnyx/Trading/actions/runs/49661292879)) y el ledger de señales ([49661296598](https://github.com/Hardnyx/Trading/actions/runs/49661296598)).
- Cuando ambos terminaron, a las 22:18:29 y 22:18:31, lanzó el sellado ([49661592489](https://github.com/Hardnyx/Trading/actions/runs/49661592489)) y la publicación ([49661596430](https://github.com/Hardnyx/Trading/actions/runs/49661596430)).
- Las seis ejecuciones terminaron con éxito. Las lanzadas por el vigilante tienen como actor a `github-actions[bot]`.
- La decisión del vigilante fue la esperada para un cierre que no es de fin de mes: corte 2026-12-15, `dispatch=true`, `stamp=false` y `hold=false`. Se omitieron el sellado de respaldo y la espera, y no hubo otra ejecución del vigilante.
- Sellos diarios del cierre: riesgo a las 22:13:54 y propuesta a las 22:16:27 UTC, elegible hasta la apertura del 16-dic. A las 22:19:48, DigiCert, Sectigo, FreeTSA y SSL.com firmaron los 24 archivos nuevos ([`d9b19f4`](https://github.com/Hardnyx/Trading/commit/d9b19f41)).
- Queda comprobado en CI el camino de los sucesores. La espera de fin de mes sigue sin probar hasta el 30 y el 31-dic.

**Preparación del 31-dic (25-dic-2026).**

- **Arranques.** Desde el 15-dic a las 15:00 UTC, GitHub arrancó 30 ejecuciones programadas del vigilante, todas correctas. El hueco mayor fue de 11,5 horas. La espera de fin de mes necesita una sola en 27 horas.
- **Ensayo.** `python scripts/month_end_rehearsal.py --work <carpeta nueva>` ejecuta la tarde del corte en una copia desechable del repositorio, con los comandos escritos en estos workflows y el reloj adelantado ([detalle](primera-captura-motor-integral.md)). No prueba el planificador de GitHub, los proveedores ni las autoridades de sellado reales.
- **Fallo encontrado.** Una prueba de JavaScript exigía cero capturas de fin de mes en el repositorio. Pages ejecuta esa batería antes de publicar. Desde el 31-dic, la página se habría quedado en el cierre anterior y cada push posterior habría fallado. Ahora cuenta las capturas archivadas.

## Historias de distribuciones de State Street en el refresh (13-dic-2026)

**Cambio.** `refresh-data.yml` ejecuta `scripts/ssga_distributions.py` después de todos los sellados y antes del commit de datos, con `continue-on-error` y un límite de 3 minutos. Descarga el libro público de distribuciones de los ETF SPDR, guarda en `data/distributions/` las historias de 21 fondos del universo y un recibo por día de observación, y no toca `market.json`. El commit existente ya incluye `data/distributions`, y el sellado de `timestamp-evidence.yml` cubre esa carpeta. Motivo y cobertura: [fuentes de distribuciones del emisor](fuentes-distribuciones-emisor.md).

**Guard.** `ci_workflow_policy.py --verify` exige ese paso exacto: después de `seal_forecast.mjs --skip-ineligible` y de `simulator_validation.mjs --skip-ineligible`, antes del commit, con `continue-on-error`, 3 minutos y ninguna otra invocación del script. Un cambio en el script lanza el refresh por `push`, como los demás recolectores.

**Límite.** Un fallo del paso se ve solo como paso fallido dentro de un refresh aprobado. El vigilante de cierres no lo detecta, y ese día puede quedar sin recibo. Para que una avería persistente no pase inadvertida hasta el vencimiento, `v3-admission.json` publica tras cada sellado la hora del último recibo (`latest_distribution_receipts`).

## Anuncios de dividendo de la SEC en el refresh (13-dic-2026)

**Cambio.** Tras el paso de State Street, `refresh-data.yml` ejecuta `scripts/sec_dividend_declarations.py collect` con `continue-on-error`, un límite de 6 minutos y la identidad de contacto `SEC_USER_AGENT` (secreto o variable del repositorio; nunca un correo escrito en el código). Lee los 8-K nuevos de las acciones mantenidas por capturas mensuales o propuestas de los últimos 45 días y guarda historias y un recibo en `data/distributions/`. No toca `market.json`. Entre los dos recolectores, el commit del refresh se retrasa como mucho 9 minutos. Reglas y cruce: [enmienda fechada de v3](protocolo-confirmacion-integral-v3-enmienda-flujos.md).

**Guard.** `ci_workflow_policy.py --verify` exige los dos pasos en ese orden, después de ambos sellados y antes del commit, cada uno con su límite, su `continue-on-error` y una sola invocación del script. Exige también que el script y sus reglas lancen el refresh por `push`.

**Medición aparte.** `sec-dividend-probe.yml` (manual, o por `push` que cambie el lector, las reglas o sus pruebas) mide la extracción sobre dividendos pasados con el snapshot archivado `data/snapshots/2026-12/2026-12-13T070441530417Z.json`. Cada revisión de las reglas deja así una ejecución y un artefacto; el resultado se anota en la bitácora de la enmienda y en el plan. No escribe en el repositorio.

**Mediciones en cola (13-dic-2026).** `sec-periodic-probe.yml` mide con el mismo snapshot si los 10-Q y 10-K dan fechas de dividendo, en texto o en hechos iXBRL. Corre en tres partes seguidas de 60 minutos como máximo (`max-parallel: 1`). Las dos mediciones comparten el grupo de concurrencia `sec-edgar-research` sin cancelar, así que una espera a la otra. Cada cliente de investigación espera 0,35 s entre peticiones y el recolector del refresh 0,15 s. Así, aunque una medición coincida con el refresh, la misma identidad de contacto no supera las 10 peticiones por segundo que admite EDGAR (2,9 + 6,7 por segundo). `ci_workflow_policy.py --verify` exige la cola, la ejecución de una parte a la vez y que ninguna de las dos tenga cron; una prueba comprueba la suma de ritmos.

## Fichas de producto de iShares, Vanguard y KraneShares en el refresh (25-dic-2026)

**Cambio.** Tras el paso de la SEC, `refresh-data.yml` ejecuta `scripts/issuer_page_distributions.py` con `continue-on-error` y un límite de 5 minutos. Lee las fichas de 56 ETF que no cubrían el lector del motor ni State Street (58 desde que se añadieron IAU y SLV, el mismo día), como mucho una vez por día UTC y editor, y guarda historias y recibos en `data/distributions/`. No toca `market.json`. Entre los tres recolectores, el commit del refresh se retrasa como mucho 14 minutos; los refrescos del 18 al 25-dic duraron entre 6 y 10 minutos, con un límite de 30. Acceso, contraste y límites: [fuentes de distribuciones del emisor](fuentes-distribuciones-emisor.md#fichas-de-producto-de-ishares-vanguard-y-kraneshares-25-dic-2026).

**Guard.** `ci_workflow_policy.py --verify` exige el paso después de los otros dos, antes del commit, con su límite, su `continue-on-error` y una sola invocación del script, y que un cambio del script lance el refresh por `push`. El ensayo de fin de mes (`scripts/month_end_rehearsal.py`) lo salta, como a los demás pasos que llaman a un proveedor.

## Sellos antes de la auditoría de admisión (15-dic-2026)

**Cambio.** En `timestamp-evidence.yml`, la auditoría v3 (`v3_admission.py`) lleva `continue-on-error` y escribe primero en `$RUNNER_TEMP`. Así, los tokens ya firmados se confirman aunque la auditoría falle, y un paso final hace fallar la ejecución después del commit. Motivo: el 15-dic, dos ejecuciones descartaron los tokens de 87 archivos porque la auditoría no sabía leer una hora de FreeTSA con milisegundos ([incidente](sellado-tiempo-evidencia.md#fracciones-de-segundo-y-sellos-perdidos-15-dic-2026)). Un token no se puede volver a firmar con la misma hora.

**Guard.** `ci_workflow_policy.py --verify` exige, en este orden y una sola vez cada uno: el sellado sin `continue-on-error`, la auditoría tolerante que escribe en el temporal, el commit de `data/timestamps` y el paso final con `exit 1`, que debe ser el último. Las pruebas de `tests/test_ci_workflow_policy.py` rechazan diez variantes: sin tolerancia, escritura directa, condición o salida cambiadas, paso final ausente, movido o seguido de otro, auditoría ausente, duplicada o movida tras el commit.

## Registro de activación en el sellado (26-dic-2026)

**Cambio.** En `timestamp-evidence.yml`, después del commit de los tokens y antes del paso final, un paso corre `v3_activation.py record --once-admitted` cuando la auditoría de admisión terminó bien. Mientras ninguna captura esté admitida, o si el registro ya existe, no escribe nada. Si escribe el registro y este verifica, lo confirma solo en su propio commit y lo publica en `main`. Si no verifica, lo borra y falla. Motivo: hasta ese día el registro se escribía a mano, y uno escrito a partir del 29-ene-2027 habría dejado fuera enero ([protocolo](protocolo-confirmacion-integral-v3.md#preparación-de-la-activación-15-dic-2026)). Lo sella el siguiente sellado. Una tarde que dirige el vigilante tiene uno solo, lanzado por el bot; los pares de sellados que siguen a la revisión del fondo y al ledger llegan con el refresh programado.

**Guard.** `ci_workflow_policy.py --verify` exige que el paso aparezca una sola vez, entre el commit de los tokens y el paso final, solo tras una auditoría correcta, sin `continue-on-error`, añadiendo solo `data/confirmatory/v3-activation.json`, y que un push fallido haga fallar la ejecución. Las pruebas de `tests/test_ci_workflow_policy.py` rechazan once variantes.

## Cierres que el refresh dejaba atrás y refresh duplicado (23-dic-2026)

**Observado del 15 al 23-dic.** Varias recogidas hechas después del cierre trajeron la sesión anterior en los 260 activos a la vez (`stale_market_close`): el 17-dic a las 20:07, el 18-dic a las 21:29, el 21-dic a las 20:08 y el 22-dic a las 20:54 y a las 22:32, siempre en horario de Nueva York. Otras recogidas a horas parecidas sí trajeron el día. El vigilante tomaba una sesión que seguía faltando 4 horas después del cierre por festivo o caída del proveedor y dejaba de lanzar el refresh. Así se perdió el sello diario del 22-dic, aunque fue un día con sesión. El 17 y el 21-dic los salvó el cron duplicado del refresh, que llegó 2–3 horas después.

**Causa, corregida el mismo día.** La primera explicación, que Yahoo cambiaba `meta.currentTradingPeriod` a la sesión siguiente, se dedujo de las horas y no era la causa. La respuesta cruda del 23-dic a las 16:57 UTC la muestra: Yahoo deja vacío (`null`) el cierre de la barra diaria unas horas después de terminar la sesión y lo rellena más tarde. Al mediodía del 23-dic seguía vacía la del 22-dic en los 160 símbolos consultados; el 18-dic la barra estaba a las 17:34 y ya no a las 21:29 de Nueva York. Desde 2022 no falta ninguna otra sesión en los 260 activos, así que el hueco es temporal. La misma respuesta conserva el precio oficial de la sesión en `regularMarketPrice` y su hora.

**Cambio en el refresh.** `finished_close` usa ese precio como cierre de la última sesión cuando la barra diaria falta, con cuatro condiciones: la fecha es posterior a la última barra publicada y no pasa del corte, la sesión terminó según el reloj de Nueva York, la hora de la cotización es la del cierre (13:00 en media sesión) y han pasado 15 minutos. `price_source` anota en cada activo si el precio viene de la barra diaria o de la cotización de cierre. Si ese día hay una distribución que el proveedor aún no ha descontado, `apply_pending_dividend` la descuenta de los cierres ajustados anteriores. `bar_still_open` mantiene el cambio de la mañana, decidir con el reloj de Nueva York si la barra del día sigue abierta, porque es correcto aunque no fuera la causa.

**Cambio en el vigilante.** `close_watchdog.py` consulta el calendario NYSE de la Regla 7.2 (`exchange_calendar.closed_days`). Un día hábil que el calendario da por cerrado no se lanza nunca; el 25-dic ya no costará dos o tres refresh. Un día con sesión que la recogida aún no trae se reintenta hasta el límite previo a la apertura, con al menos 40 minutos entre recogidas; con el relleno anterior solo debería hacer falta si falla el proveedor. En fin de mes la espera continúa mientras quede un reintento pendiente. Antes, en un 31-dic con el proveedor atrasado, el vigilante habría dejado de intentarlo a las 20:30 de Nueva York y el mes se habría perdido.

**Cron del refresh.** Pasa de `30 23 * * 1-5` a `30 23 26-31 * *`. Los demás días el vigilante es el único que lanza el refresh, y los reintentos de arriba sustituyen al rescate que hacía el cron duplicado. En los días que pueden contener un corte de fin de mes sigue como vía independiente del código del vigilante. Del 15 al 23-dic los siete cierres hábiles tuvieron dos refresh, con la cadena completa repetida, unos 16 minutos por día; quedan unos 17 duplicados menos al mes.

**Pendiente de medir el 30 y el 31-dic.** La espera del vigilante mantiene un runner ocupado desde 27 horas antes del cierre de fin de mes hasta que la captura tiene sus sellos, en ejecuciones encadenadas de hasta 50 minutos: unas 30 horas de runner al mes, más que todos los refresh del mes. Es gratis en un repositorio público y protege la captura mensual, así que no se toca antes del 31-dic. Después se medirá su duración real y se valorará una espera sin runner, por ejemplo un entorno con temporizador.

**Arranque de la espera (30-dic-2026, observado hasta las 20:02 UTC).**

- La espera del cierre del 31-dic se abría a las 18:30 UTC. La última ejecución programada anterior arrancó a las 17:19 ([52801042052](https://github.com/Hardnyx/Trading/actions/runs/52801042052)) y decidió `hold=false` («no month-end close within the hold horizon»): faltaban más de 27 horas para el cierre.
- A las 19:07 la entrada del cron de las 18:47 no había arrancado y no había ninguna ejecución en cola. El vigilante se lanzó a mano una vez ([52819982233](https://github.com/Hardnyx/Trading/actions/runs/52819982233)). A las 19:09:05 decidió `hold=true` («month-end close settles within the hold horizon»), con corte candidato 2026-12-29, y durmió hasta las 19:59:05.
- A las 19:59:09 lanzó la siguiente ([52828779824](https://github.com/Hardnyx/Trading/actions/runs/52828779824)), con `github-actions[bot]` como actor. Arrancó a las 19:59:19, 8 segundos después de terminar la primera, y entró en la espera a las 20:00:49. A las 20:02 la entrada del cron de las 18:47 seguía sin arrancar.
- **Margen frente al límite de 55 minutos.** El trabajo de la primera duró 51 min 34 s. Los 50 minutos de espera cuentan desde la decisión, que llega después del `checkout`. En las 52 ejecuciones del vigilante del 13 al 30-dic, del arranque del trabajo al final del `checkout` pasaron entre 55 y 101 segundos (mediana 73). Con un `checkout` de unos 5 minutos, el límite cancelaría la espera antes de lanzar la siguiente, y la cadena dependería de la siguiente ejecución programada. No pasó en ninguna de las 52.

**Primer cierre diario lanzado desde la espera (30-dic-2026, observado hasta las 22:37 UTC).**

- **La cadena siguió sola.** A las 20:50:51, la ejecución lanzada por `github-actions[bot]` lanzó la tercera ([52837454001](https://github.com/Hardnyx/Trading/actions/runs/52837454001)), que decidió a las 20:52:24 y durmió hasta las 21:42:24. Entonces lanzó la cuarta ([52845873219](https://github.com/Hardnyx/Trading/actions/runs/52845873219)).
- **Cierre del 30-dic.** La cuarta decidió a las 21:43:58 y a las 21:44:00 lanzó el refresh ([52846119811](https://github.com/Hardnyx/Trading/actions/runs/52846119811)), que terminó con éxito a las 21:53:08. A las 21:53:37 y 21:53:38 lanzó la revisión del fondo ([52847616755](https://github.com/Hardnyx/Trading/actions/runs/52847616755)) y el ledger de señales ([52847620213](https://github.com/Hardnyx/Trading/actions/runs/52847620213)). Cuando terminaron, a las 21:56:12 y 21:56:13, lanzó el sellado ([52848016492](https://github.com/Hardnyx/Trading/actions/runs/52848016492)) y la publicación ([52848020164](https://github.com/Hardnyx/Trading/actions/runs/52848020164)). Las seis terminaron con éxito; la última, la publicación, a las 22:04:54.
- **Sellos.** La propuesta diaria del 30-dic se emitió a las 21:52:49, con el mercado recogido a las 21:49:34, y es elegible hasta la apertura del 31-dic. A las 21:57:40, DigiCert, Sectigo, FreeTSA y SSL.com firmaron su manifiesto ([`0e29d448`](https://github.com/Hardnyx/Trading/commit/0e29d448)).
- **Después.** La cuarta volvió a la espera a las 21:56:14 y a las 22:33:59 lanzó la quinta ([52854005333](https://github.com/Hardnyx/Trading/actions/runs/52854005333)). Su trabajo duró 51 min 25 s, con la espera de los sucesores incluida. La quinta entró en la espera a las 22:35:29.
- **Cron.** A las 22:37 seguían sin arrancar las entradas de las 18:47 y las 21:47. Desde las 17:19, todas las ejecuciones las lanzó la propia cadena.
- Es el camino de la tarde del 31-dic sin la captura. Faltan la captura, su sello antes del 2027-01-01T13:30Z y que la cadena dure hasta entonces.

**La cadena durante la noche (30 al 31-dic-2026, observado hasta las 13:02 UTC).**

- **Ejecuciones.** Del 30-dic a las 19:07 al 31-dic a las 12:20 se crearon 21 ejecuciones del vigilante: la primera a mano, 18 lanzadas por `github-actions[bot]` y 2 programadas, creadas a las 00:07 y a las 07:27. Las 20 terminadas acabaron con éxito. La última ([52963543947](https://github.com/Hardnyx/Trading/actions/runs/52963543947)) decidió `hold=true` a las 12:21:56 y seguía en la espera.
- **Las programadas no duplicaron la cadena.** Cada una esperó en el grupo de concurrencia. La ejecución anterior la vio en cola al despertar y terminó sin lanzar otra («Another watchdog run is queued; it keeps watching.»). La programada decidió `hold=true` y lanzó la siguiente: [52867645326](https://github.com/Hardnyx/Trading/actions/runs/52867645326) tras [52861716859](https://github.com/Hardnyx/Trading/actions/runs/52861716859), y [52923506603](https://github.com/Hardnyx/Trading/actions/runs/52923506603) tras [52921265883](https://github.com/Hardnyx/Trading/actions/runs/52921265883).
- **Margen.** Los 20 trabajos terminados duraron entre 51 min 23 s y 51 min 52 s, al menos 3 min 8 s por debajo del límite de 55. El `checkout` tardó entre 79 y 107 segundos. En total suman 17,2 horas de runner.
- **Refresh de respaldo.** El cron del refresh (`30 23 26-31 * *`) arrancó a las 03:48:10, 4 h 18 min tarde, y terminó con éxito a las 03:56:44 ([52896494319](https://github.com/Hardnyx/Trading/actions/runs/52896494319)), con sus sucesores por `workflow_run`. Desde el 30-dic, ningún commit modificó ni borró un archivo de `data/forecasts`, `data/risk-forecasts`, `data/simulator-validation` ni `data/confirmatory/full-engine-v2`.
- **La tarde del 31-dic.** `sleep_until` toma el menor de dos instantes: 50 minutos después de la decisión o las 21:30, cuando se asienta el cierre de fin de mes. Con el mercado del 30-dic, `close_watchdog.py --now` da `hold=true` y espera hasta las 21:30 para cualquier decisión entre las 20:57 y las 21:29:30. A las 21:31:40 da `dispatch=true` y `dispatch_can_capture=true` para el corte 2026-12-31.

## Cambios solo de interfaz (23-dic-2026)

**Observado.** Dos envíos del 23-dic (`ae1edf1` y `ef66b11`) cambiaron un texto del panel del fondo, en `dist/assets/js/ui/`. Los dos lanzaron cuatro investigaciones que no usan la interfaz: evidencia de investigación, incertidumbre del conjunto finito, cuentas TTM y señal de acciones. Son unos 9 minutos de runner por envío.

**Cambio.** Esas cuatro siguen arrancando con cualquier cambio del motor (`dist/assets/js/**`), pero ya no con `dist/assets/js/ui/**` ni con `dist/assets/js/app.mjs`. Ningún script de investigación importa esos archivos. La validación rápida y la composición en navegador real sí siguen cubriendo la interfaz.

## Sesión vacía entre dos cierres (23-dic-2026)

**Observado.** A las 19:44 UTC del 23-dic Yahoo seguía listando el 22-dic sin cierre, más de 22 horas después de la sesión. Con el arreglo de `finished_close`, el refresh de esa noche habría publicado el 23-dic pegado al 21. Los evaluadores cuentan sesiones por barras y guardan cada resultado una sola vez: habrían anotado para siempre movimientos de dos días como si fueran de uno.

**Cambio.** `fill_blank_sessions` recupera las sesiones vacías de los últimos diez días que el calendario NYSE da por abiertas. Usa primero el cierre ya publicado en `market.json`, con el factor de un posible split. Si no lo hay, usa `chartPreviousClose` del gráfico de un día de la sesión siguiente, y solo si ese gráfico es de esa sesión. En 16 fondos y acciones coincidió con la última operación de las 15:55 del 22-dic. `recovered_sessions` anota en cada activo las fechas recuperadas. Cuando Yahoo rellena la barra, vuelve a mandar la barra.

**Si no se puede recuperar**, el activo conserva su última historia completa y el vigilante repite el refresh. Es preferible perder un sello a publicar un hueco.

## Dividendos que llegan tarde (23-dic-2026)

**Observado.** De los 221 dividendos con fecha entre el 20-oct y el 21-dic, 102 no estaban descontados en el primer mercado publicado que incluía su fecha. Los mensuales de los fondos de bonos tardaron hasta 7 sesiones. Mientras faltan, el dividendo parece una pérdida.

**Efectos y cambios:**

- **Valor del fondo.** La cuenta avanzaba de un cierre al siguiente y perdía para siempre lo que llegaba tarde. El 21-dic publicaba 97.310,86 $ cuando eran 98.017,17 $: −2,7 % en lugar de −2,0 %. `replayFund` recalcula ahora la cuenta desde las compras registradas con los precios ajustados vigentes. Las revisiones guardadas no se reescriben; la página muestra la serie corregida y lo dice.
- **Resultados puntuados.** El núcleo de riesgo (`simulator_validation.mjs`), el riesgo a una sesión (`risk_ledger.py`) y las propuestas a 12 meses (`seal_forecast.mjs`) esperan 10 sesiones después del vencimiento antes de escribir una puntuación. Las escritas antes no se borran: cada una recibe, pasado ese plazo, una versión asentada en `settled/` con el hash de la original, y los resúmenes usan esa. Con los datos del 22-dic:

  | Medida | Escrita al vencer | Asentada |
  | --- | ---: | ---: |
  | Núcleo, 1 sesión: excepciones del VaR 95 % (objetivo 5 %) | 10,0 % | 9,3 % |
  | Núcleo, 5 sesiones: excepciones del VaR 95 % | 13,5 % | 11,0 % |
  | Núcleo, 21 sesiones: excepciones del VaR 95 % | 10,5 % | 8,4 % |
  | Riesgo a una sesión: QLIKE medio | 2,83 | 2,40 |

  Las conclusiones no cambian: el núcleo no supera a la referencia EWMA en ningún horizonte y los dos modelos de riesgo a una sesión quedan cortos en las colas.
- **Prueba en vivo del riesgo.** Aplica la misma espera ([registro](registro-riesgo-diario-en-vivo.md)).

- **Precios publicados.** El dividendo que falta también entra en la volatilidad del activo y la infla, sobre todo en los fondos de letras. Desde hoy, `apply_issued` (`scripts/distributions.py`) descuenta de los cierres ajustados los repartos que iShares o State Street ya publican y Yahoo aún no lista. Cubre 12 fondos de renta fija de iShares y 21 SPDR. En el corte del 22-dic corrige TIP, BIL y JNK: BIL pasa de −0,33 % a +0,02 % ese día. El último reparto que figura en las dos fuentes debe coincidir; si no, no se toca la serie. Aplicada a los mercados publicados desde noviembre, la regla habría descontado en su primer día los 14 fondos mensuales que cubre.

**Pendiente.** Los fondos de Vanguard (VTI y VXUS entre ellos) y las acciones siguen dependiendo de Yahoo: las condiciones de Vanguard no permiten la lectura automática ([fuentes](fuentes-distribuciones-emisor.md)). Su valor queda por debajo del real hasta 7 sesiones y se corrige solo cuando Yahoo lista el reparto.

## Refresh en cola y cron tardío (27-dic-2026)

**Observado.** El cron de respaldo del refresh (`30 23 26-31 * *`) corrió por primera vez el sábado 26-dic. La ejecución [52046068895](https://github.com/Hardnyx/Trading/actions/runs/52046068895) se creó el 27-dic a las 02:43:43 UTC, 3 h 14 min tarde, y terminó bien a las 02:51:55. Sin sesión ese día, trajo el mismo cierre del 24-dic, las mismas 155 acciones con BPA y las mismas distribuciones y perfiles de los 12 fondos de bonos de iShares. Sus 12 historias nuevas solo existen porque cambian los bytes de la página, que dan el nombre del archivo.

**Retraso del cron.** Las seis ejecuciones programadas del 16 al 26-dic llegaron entre 2,9 y 4,5 h tarde. Del 30-nov al 15-dic fueron entre 4,6 y 22,7 h, y del 5 al 29-nov entre 3,1 y 7,5 h. La captura exige recoger el mercado en la fecha de Nueva York del corte. En invierno el cron recoge a tiempo si arranca antes de unas 04:54 UTC del día siguiente, con unos 6 minutos hasta la recogida: un retraso de menos de 5,4 h. Las seis de diciembre lo habrían cumplido, pero el retraso cambió de una semana a otra. No es un pronóstico.

**El problema.** Con esos retrasos, el 31-dic el cron repetirá el refresh unas horas después de la captura. Un refresh que espera en el grupo `actualizar-datos` empieza con el commit de su propio evento, no con el `main` del momento en que arranca. Lo muestra el registro de la ejecución [40212233528](https://github.com/Hardnyx/Trading/actions/runs/40212233528) del 25-oct: descargó `00de6d26` cuando `main` ya tenía siete commits más, entre ellos `d1109a6f`, el commit de datos del refresh al que esperaba. Después rebasa su commit con `-X theirs`, que en cada conflicto se queda con la versión del job. Si las dos ejecuciones sellan el mismo cierre, la segunda reemplaza sin error el sello diario, los de riesgo y simulador y, en fin de mes, la captura. No había pasado nunca: ningún archivo de esas carpetas se ha modificado ni borrado en todo el historial. El 31-dic bastaba con que GitHub creara la ejecución del cron mientras corría un reintento del vigilante, por ejemplo con el proveedor atrasado.

**Cambio.**
- `refresh-data.yml` hace checkout de `main`, como ya hacían la revisión del fondo, el ledger, el sellado y los archivos del emisor.
- Tras el rebase, el paso del commit compara su resultado con `origin/main`. Si modifica o borra algún archivo de las ocho carpetas que añade, no publica: queda el primer sello y la ejecución falla sin push. Las carpetas son `data/snapshots`, `data/volatility-parameters`, `data/forecasts`, `data/holdings`, `data/simulator-validation`, `data/risk-forecasts`, `data/distributions` y `data/confirmatory/full-engine-v2`. Un duplicado que no sella nada nuevo sigue publicando su mercado.

**Guard y pruebas.**
- `ci_workflow_policy.py --verify` exige el checkout de `main`, el texto exacto de la comprobación antes del push y que cada carpeta `data/` que añade el paso esté en la lista. `tests/test_ci_workflow_policy.py` rechaza diez mutaciones.
- `tests/test_refresh_write_once.py` ejecuta el script del paso tal como está escrito, en clones de un remoto local. Un refresh desfasado falla y deja el primer sello. Uno posterior desde `main`, o uno desfasado que no sella nada nuevo, publica su mercado. Ninguno puede editar ni borrar un sello. Con el workflow anterior, el refresh desfasado termina bien y su sello y su captura sustituyen a los primeros.
- El ensayo de fin de mes repite el refresh tras la captura, a las 02:40 UTC del día siguiente: primero desde el commit anterior a la captura, donde empezaba una ejecución en cola, y después desde `main`, con los sucesores. En `e124c70a` pasó las 21 comprobaciones en 15,8 minutos. El refresh desfasado falló en el paso del commit sin publicar nada: habría reemplazado la captura y sus dos entradas, el sello diario, los de riesgo y simulador, y puntuaciones de riesgo y del simulador ya asentadas, que vuelve a escribir con otra hora. El refresh desde `main` publicó su mercado con la captura intacta, y tras sus sucesores la captura siguió admitida.

**Primera ejecución.** El refresh [52050542159](https://github.com/Hardnyx/Trading/actions/runs/52050542159), que lanzó el push de `ba4e1e4f`, descargó `refs/heads/main` en lugar del commit del evento, pasó la comprobación sin rechazar nada y publicó `54b9b591`.

**Límites.** La regla solo cubre lo que publica el refresh. No impide un push a mano. Los demás escritores ya usan `ref: main` y rebase sin `-X theirs`, así que un conflicto los hace fallar en lugar de imponer su versión. `history-archive.yml` sigue con el commit del evento y `-X theirs`; solo escribe `data/history` y su inventario, que se reescriben por diseño y no forman parte de la captura.
