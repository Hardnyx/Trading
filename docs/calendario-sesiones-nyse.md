# Calendario verificado de sesiones de la NYSE

**Hito:** H0.3 v3, bloqueo «verificar flujos». El [puente de cuenta](puente-conciliacion-prospectiva.md) exige un calendario de sesiones verificado por separado y no admite deducir feriados de los precios. **Criterio de aceptación:** un calendario derivado de una fuente oficial, guardada con su hash, que reproduzca los feriados que publica la bolsa y todas las sesiones observadas. **Estado (13-dic-2026):** listo. `exchange-sessions/<corte>.json` se generará para cada captura, porque el puente lo pide desde el corte de esa captura; desde el 24-dic-2026 hay uno por corte y nunca se reescribe.

## Fuente

- **Regla:** NYSE Rule 7.2, tal como la publicó la SEC en el Federal Register: 86 FR 55068, documento 2021-21742, SR-NYSE-2021-56, Release No. 34-93183. [`exchange_calendar.py fetch`](../scripts/exchange_calendar.py) descarga el texto oficial de [govinfo.gov](https://www.govinfo.gov/content/pkg/FR-2021-10-05/html/2021-21742.htm). Lo guarda en `data/confirmatory/exchange-calendar/` con su SHA-256 y comprueba que siga diciendo las tres frases de la regla que se usan. El sellado diario lo cubre como el resto de la evidencia.
- **Por qué no nyse.com:** los términos de uso de ICE, que rigen nyse.com, prohíben robots, arañas y la extracción automatizada sin permiso escrito. La lista de feriados que publica la NYSE se leyó una sola vez, el 13-dic-2026, y solo como comprobación en las pruebas.

## Regla aplicada

- **Feriados:** Año Nuevo, Martin Luther King Jr., Presidents' Day, Viernes Santo, Memorial Day, Juneteenth, Independencia, Labor Day, Acción de Gracias y Navidad. Las fechas federales siguen 5 U.S.C. 6103; el Viernes Santo es dos días antes de la Pascua occidental.
- **Fin de semana:** un feriado en sábado cierra el viernes anterior y uno en domingo el lunes siguiente. La excepción por fin de periodo contable mensual o anual deja abierto un viernes que cierra mes. Por eso, con Año Nuevo en sábado, el 31 de diciembre abre, como publica la NYSE para 2028.
- **Desde 2022:** Juneteenth se añadió para 2022. El código no aplica la regla a años anteriores.
- **Cierres extraordinarios:** no están en la regla. Se listan uno a uno con su anuncio oficial; hoy solo el 9-ene-2025, duelo nacional por Jimmy Carter. Si aparece uno nuevo sin listar, esa sesión queda sin cierre observado y el puente se bloquea hasta registrarlo con un commit fechado. Los precios nunca añaden ni quitan una sesión por sí solos.

## Comprobaciones

- Reproduce los feriados de 2026 y 2027 que publica la NYSE, y que en 2028 no se observa Año Nuevo.
- Reproduce las 1241 sesiones con cierre de SPY, AAPL e IGSB del 3-ene-2022 al 11-dic-2026, sin ninguna diferencia. Las pruebas fijan los 40 días hábiles sin cierre de 2022 a 2025.
- La sesión 21 tras el corte del 31-dic-2026 es el 2-feb-2027, la fecha que ya usaba el margen del auditor.

## Uso

`python scripts/exchange_calendar.py sessions --cut AAAA-MM-DD` escribe la evidencia `verified-us-exchange-sessions-v1`. Incluye `original_source_verified`, el hash de la fuente y las sesiones desde el corte hasta la sesión 21. El puente exige además un cierre publicado por primera vez para cada sesión y ninguno fuera de ellas, así que contrasta la regla con los precios archivados.

## Corte de fin de mes (15-dic-2026)

`month_end_session` toma la última sesión de cada mes según la regla sola, sin la lista de cierres extraordinarios, porque la captura decide el corte la misma tarde y aún no puede conocerlos. `monthEndSession` hace lo mismo dentro de [`capture_full_engine_origin.mjs`](../scripts/capture_full_engine_origin.mjs), y una prueba compara ambas versiones en los 468 meses de 2022 a 2060. El registro prospectivo, `v3_admission.py` y el vigilante de cierres usan la versión de Python. Frente al último día hábil, solo cambian los meses en que ese día es festivo. Dentro de la ventana de v3 son mayo de 2027, marzo de 2029 y mayo de 2032, con cortes el 28-may-2027, el 29-mar-2029 y el 28-may-2032. En el pasado, marzo de 2024: el 29-mar fue Viernes Santo y SPY no cerró ese día. [Protocolo v3](protocolo-confirmacion-integral-v3.md#preparación-de-la-activación-15-dic-2026).

## Límites

- No sustituye el margen de 10 días hábiles de la segunda fase de `v3_admission.py`. Cambiarlo exigiría una enmienda fechada y el margen ya es conservador.
- Las medias sesiones (cierre a las 13:00) cuentan como sesiones ordinarias.
- Un cambio futuro de la Regla 7.2 exige guardar el nuevo texto oficial y revisar el código.
- Es una entrega técnica. No aporta evidencia predictiva ni económica.
