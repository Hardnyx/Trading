# Protocolo confirmatorio v3 del motor integral

**Registro:** 15-nov-2026 UTC. Contrato: [protocolo-confirmacion-integral-v3.json](protocolo-confirmacion-integral-v3.json). **Estado:** metodología registrada; recolección e inferencia cerradas.

**Por qué existe.** La familia de siete pruebas de [v2](protocolo-confirmacion-integral-v2.json), que no se modifica, no pudo calibrarse: sus horizontes de 63 y 252 sesiones se solapan entre orígenes mensuales. Con solo 21 sesiones, el método KVB no mostró exceso de error hasta AR(1) 0,6 ([calibración](registro-calibracion-familia-21.md)). Los umbrales y meses salen de [potencia y materialidad](potencia-v3-familia-21.md).

**Qué afirma y cómo.**

- **Prueba confirmatoria única, `ranking_ic:21`:** ¿el motor ordena acciones mejor que BPA/precio? Prueba KVB unilateral con α = 0,05 tras 120 meses maduros elegibles. «Respaldada y material» exige p < 0,05 y mejora media ≥ 0,03 de IC.
- **Vigilancia de daño, `net_economic_value:21`:** cada 12 meses, prueba unilateral de que la cuenta neta del motor no pierde frente a SPY más efectivo con igual beta, con α = 0,005 por revisión (10 revisiones). Si detecta daño, se deja de usar cualquier apuesta del motor en carteras publicadas. Nunca afirma ventaja.
- **Descriptivo:** el error de pronóstico (`return_mse:21`) y los informes anuales, sin valores p.

**Qué hereda de v2 sin cambios:** cortes mensuales, referencias, objetivo de pronóstico, ejecución al cierre siguiente, costos, cohorte de código y reglas de admisión.

**Por qué sigue cerrado.** Ya se resolvieron la inferencia calibrada y los umbrales económicos. Faltan los bloqueos operativos de v2: publicar los pronósticos originales con primera captura verificable de forma independiente y verificar las vintages originales de fuentes, ajustes, holdings y flujos. El primer origen elegible será el primer corte mensual posterior a un commit fechado que registre ambos verificados.

**Lo que no promete.** Con 120 meses, la potencia del 80 % solo se alcanza en escenarios de dispersión favorables. Ninguna regla permite alargar la muestra, cambiar umbrales o mirar resultados intermedios de la prueba confirmatoria.

## Estado de los bloqueos operativos (15-nov-2026)

- **Primera captura verificable de forma independiente:** mecanismo listo. Cada evidencia se sella con RFC 3161 ([sellado](sellado-tiempo-evidencia.md)), y [`v3_admission.py`](../scripts/v3_admission.py) admite una captura mensual solo si sus hashes se reproducen desde los archivos guardados y un sello firmado por al menos dos autoridades es anterior a la siguiente apertura posible. Se cumplirá con la primera captura mensual sellada (cierre de noviembre de 2026; no ocurrió, ver 13-dic-2026).
- **Vintages, ajustes, holdings y flujos:** para orígenes prospectivos, las entradas son las capturadas por el propio motor tras el cierre y selladas antes de la apertura, lo que acredita qué datos existían al decidir; no certifica que sean idénticos a la primera publicación de cada proveedor. Los flujos de la cuenta se reconstruyen con historias de distribuciones de los emisores observadas y selladas después del horizonte; el auditor lo comprueba al vencer las 21 sesiones.

El resultado de la auditoría se publica tras cada sellado en `data/timestamps/v3-admission.json`. La activación formal de la cohorte requiere un commit fechado que registre la primera captura admitida.

## Estado de los bloqueos operativos (13-dic-2026)

- **Noviembre de 2026 no tiene captura.** La actualización del cierre del 30-nov empezó 12,5 h tarde, a las 07:04 de Nueva York del 1-dic. El sello diario es válido, pero la captura mensual se rechazó y no quedó origen ni recibo. No se rellena ni se reconstruye. [Detalle](primera-captura-motor-integral.md#november-2026-month-lost-not-filled).
- **Reglas de reloj aclaradas, sin cambiar el contrato ni el motor.** El mercado debe recogerse tras el cierre en la fecha de Nueva York del corte, porque la fecha de información de la petición de referencia es el día de recogida. La emisión puede terminar hasta la siguiente apertura, como en el sello diario. Un intento fallido deja recibo en toda la ventana entre el cierre y la apertura.
- **Vigilante de cierres.** `.github/workflows/close-watchdog.yml` lanza la actualización existente mientras ninguna recogida posterior al cierre de un día hábil traiga esa sesión; empezó cubriendo solo el último del mes. Si la captura existe pero falta su sello de dos autoridades antes del límite, lanza el sellado. La CI no lo ha probado aún. En local, con las entradas reales del 30-nov y los relojes movidos a la tarde del corte, la captura pasa todas las comprobaciones y `v3_admission.py` reproduce sus hashes; no es evidencia.
- **Auditoría.** `v3-admission.json` lista cada fin de mes vencido como `captured`, `blocked-attempt` o `absent`. Noviembre de 2026 figura como `absent`.
- **Próxima oportunidad:** cierre del 31-dic-2026, con sello antes del 2027-01-01T13:30Z. Hasta que una captura sea admitida, el bloqueo sigue abierto.
- **Fuentes de flujos para la segunda fase.** Solo los 12 ETF de renta fija de iShares tenían historia del emisor, y SPY no; ninguna de las 33 propuestas diarias podía reconstruir su cuenta y su referencia. Desde hoy, `scripts/ssga_distributions.py` guarda las historias de 21 ETF SPDR, SPY incluido, desde el libro de State Street. Lo hace solo para auditoría, sin tocar las entradas del motor, con un recibo sellado por día de observación. La cobertura pasa a 25 de 33 propuestas; las otras ocho tienen acciones, que siguen sin fuente del emisor. El auditor exige ahora también SPY y cuenta las observaciones después de un margen de 10 días hábiles por cierres del mercado. [Detalle](fuentes-distribuciones-emisor.md). No cambia el contrato ni el motor.
- **Enmienda fechada para los flujos de las acciones.** El propietario eligió la opción 2. Como ninguna historia de bolsa o proveedor se podía leer de forma automática y legítima, la [enmienda del 13-dic-2026](protocolo-confirmacion-integral-v3-enmienda-flujos.md) usa los anuncios de dividendo que el emisor presenta a la SEC en 8-K. Los cruza con el índice de Yahoo ya sellado, con reglas fijadas por hash que deciden cortes desde el 14-dic-2026. Se registró sin ninguna captura mensual ni resultado leído, y no cambia la prueba, la muestra, los umbrales ni el motor. Las acciones cuyo emisor no publica fechas en un 8-K siguen sin fuente: en la medición del borrador, 89 de 133 pagadoras.
- **Calendario de sesiones.** [`exchange_calendar.py`](../scripts/exchange_calendar.py) deriva las sesiones de NYSE de la Regla 7.2 publicada en el Federal Register y guarda su texto oficial con hash. De 2022 al 11-dic-2026 coincide con las 1241 sesiones que muestran los cierres de SPY, AAPL e IGSB, con el cierre extraordinario del 9-ene-2025 anotado. En el corte del 31-dic-2026, la sesión 21 es el 2-feb-2027. Da al puente de cuenta el `exchange-sessions.json` que exige. [Detalle](calendario-sesiones-nyse.md).
