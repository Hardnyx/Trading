# Sellado de tiempo independiente de la evidencia prospectiva

**Desde:** 15-nov-2026. **Código:** [`timestamp_evidence.py`](../scripts/timestamp_evidence.py), workflow `timestamp-evidence.yml`. **Datos:** `data/timestamps/`.

## Para qué

El primer bloqueo operativo del [protocolo v3](protocolo-confirmacion-integral-v3.md) exige que los pronósticos originales tengan una **primera captura verificable de forma independiente**. La fecha de un commit de Git la fija quien lo hace; un sello RFC 3161 lo firma una autoridad externa y cualquiera puede comprobarlo con OpenSSL, sin confiar en este repositorio ni en GitHub.

## Cómo funciona

1. Tras cada actualización de mercado, revisión de señales y revisión del fondo, el workflow lista los archivos de evidencia nuevos o cambiados (pronósticos sellados, capturas mensuales del motor, revisiones del fondo, ledgers de señales y riesgo, y las capturas de datos de mercado, holdings y volatilidad).
2. Escribe un manifiesto con el SHA-256 de cada uno y pide a **DigiCert, Sectigo y FreeTSA** que firmen el hash del manifiesto. Exige al menos dos firmas válidas o no registra nada.
3. Guarda el manifiesto y los tokens `.tsr`. La CI rápida verifica todos los tokens en cada cambio.

## Verificar a mano

```bash
openssl ts -verify -data data/timestamps/<sello>.manifest.json -in data/timestamps/<sello>.digicert.tsr -CAfile /etc/ssl/certs/ca-certificates.crt
openssl ts -verify -data data/timestamps/<sello>.manifest.json -in data/timestamps/<sello>.freetsa.tsr -CAfile data/timestamps/freetsa-cacert.pem
sha256sum <archivo listado en el manifiesto>
```

## Qué prueba y qué no

Prueba que cada archivo existía con ese contenido **a más tardar** a la hora firmada. El primer sello, del 15-nov-2026 a las 02:24 UTC, cubre 1.385 archivos existentes; para ellos solo acredita esa fecha, no la de su creación. Desde ahora, cada pronóstico se sella minutos después de emitirse, antes de la siguiente apertura del mercado. No prueba que el pronóstico sea correcto ni que los datos de entrada sean las versiones originales de sus proveedores.

## Fracciones de segundo y sellos perdidos (15-dic-2026)

**Qué pasó.** FreeTSA respondió `HTTP 500` del 7 al 13-dic. Los 13 manifiestos de esos días solo llevan firmas de DigiCert y Sectigo, que siguen cumpliendo el mínimo de dos. El 15-dic a las 17:03 UTC volvió a firmar, y su token verificó contra el certificado fijado. Pero ahora firma con milisegundos («Dec 15 17:03:45.508 2026 GMT»), algo que RFC 3161 permite. Hasta entonces, sus 31 tokens y los de las otras dos autoridades venían en segundos enteros. `v3_admission.py` solo sabía leer segundos enteros y falló. Esa auditoría corría antes del commit, así que las dos ejecuciones de las 17:01 UTC ([49596831626](https://github.com/Hardnyx/Trading/actions/runs/49596831626) y [49596967490](https://github.com/Hardnyx/Trading/actions/runs/49596967490)) firmaron 87 archivos y descartaron los tokens. Esos archivos quedaron pendientes. Ninguna captura mensual estaba afectada. Tras la corrección, un sellado relanzado a mano ([49654783949](https://github.com/Hardnyx/Trading/actions/runs/49654783949)) los cubrió a las 21:44:40 UTC con las tres firmas, y la auditoría leyó la de FreeTSA (21:44:40,855).

**Cambios.**
- `parse_token_time` en [`timestamp_evidence.py`](../scripts/timestamp_evidence.py) lee la hora con o sin fracción. Si la fracción es más fina que un microsegundo, redondea hacia arriba, de modo que «existía a más tardar a esa hora» sigue siendo cierto. Cualquier otro formato da error en lugar de una hora supuesta. `v3_admission.py`, y con él `v3_activation.py` y `v3_cashflow_evidence.py`, leen las horas con esa función.
- En `timestamp-evidence.yml`, la auditoría escribe primero en un archivo temporal y lleva `continue-on-error`. Los tokens se confirman aunque la auditoría falle, y un paso final hace fallar la ejecución después del commit. Si falla, se conserva la auditoría anterior.

**Pruebas.** `tests/test_timestamp_evidence.py` crea dos autoridades locales con OpenSSL, una en segundos enteros y otra en milisegundos, y comprueba que la auditoría lee ambas tal como OpenSSL las imprime. `ci_workflow_policy.py --verify` fija el orden de los pasos: sellado, auditoría tolerante, commit y fallo final.

**Límites.** No cambia las autoridades, el mínimo de dos firmas ni las reglas de admisión. Si dos de las tres autoridades fallan a la vez el 31-dic, no hay sello y el mes no se rellena.
