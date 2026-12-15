# Sellado de tiempo independiente de la evidencia prospectiva

**Desde:** 15-nov-2026. **Código:** [`timestamp_evidence.py`](../scripts/timestamp_evidence.py), workflow `timestamp-evidence.yml`. **Datos:** `data/timestamps/`.

## Para qué

El primer bloqueo operativo del [protocolo v3](protocolo-confirmacion-integral-v3.md) exige que los pronósticos originales tengan una **primera captura verificable de forma independiente**. La fecha de un commit de Git la fija quien lo hace; un sello RFC 3161 lo firma una autoridad externa y cualquiera puede comprobarlo con OpenSSL, sin confiar en este repositorio ni en GitHub.

## Cómo funciona

1. Tras cada actualización de mercado, revisión de señales y revisión del fondo, el workflow lista los archivos de evidencia nuevos o cambiados (pronósticos sellados, capturas mensuales del motor, revisiones del fondo, ledgers de señales y riesgo, y las capturas de datos de mercado, holdings y volatilidad).
2. Escribe un manifiesto con el SHA-256 de cada uno y pide a **DigiCert, Sectigo, FreeTSA y, desde el 15-dic-2026, SSL.com** que firmen el hash del manifiesto. Exige al menos dos firmas válidas o no registra nada.
3. Guarda el manifiesto y los tokens `.tsr`. La CI rápida verifica todos los tokens en cada cambio. Desde el 15-dic-2026, cada token se verifica contra la raíz fijada de su autoridad y a la hora que firmó ([detalle](#raíces-fijadas-y-verificación-a-la-hora-firmada-15-dic-2026)).

## Verificar a mano

Cada autoridad tiene su raíz en `data/timestamps/`: `digicert-trusted-root-g4.pem` (DigiCert), `usertrust-rsa-root.pem` (Sectigo), `freetsa-cacert.pem` (FreeTSA) y `sslcom-root-rsa.pem` (SSL.com). `-attime` comprueba los certificados a la hora firmada, no a la de hoy.

```bash
t=$(date -u -d "$(openssl ts -reply -in data/timestamps/<sello>.digicert.tsr -text | sed -n 's/^Time stamp: //p')" +%s)
openssl ts -verify -data data/timestamps/<sello>.manifest.json -in data/timestamps/<sello>.digicert.tsr -CAfile data/timestamps/digicert-trusted-root-g4.pem -attime "$t"
sha256sum <archivo listado en el manifiesto>
```

Para las demás autoridades se cambian el token y la raíz.

## Qué prueba y qué no

Prueba que cada archivo existía con ese contenido **a más tardar** a la hora firmada. El primer sello, del 15-nov-2026 a las 02:24 UTC, cubre 1.385 archivos existentes; para ellos solo acredita esa fecha, no la de su creación. Desde ahora, cada pronóstico se sella minutos después de emitirse, antes de la siguiente apertura del mercado. No prueba que el pronóstico sea correcto ni que los datos de entrada sean las versiones originales de sus proveedores.

## Fracciones de segundo y sellos perdidos (15-dic-2026)

**Qué pasó.** FreeTSA respondió `HTTP 500` del 7 al 13-dic. Los 13 manifiestos de esos días solo llevan firmas de DigiCert y Sectigo, que siguen cumpliendo el mínimo de dos. El 15-dic a las 17:03 UTC volvió a firmar, y su token verificó contra el certificado fijado. Pero ahora firma con milisegundos («Dec 15 17:03:45.508 2026 GMT»), algo que RFC 3161 permite. Hasta entonces, sus 31 tokens y los de las otras dos autoridades venían en segundos enteros. `v3_admission.py` solo sabía leer segundos enteros y falló. Esa auditoría corría antes del commit, así que las dos ejecuciones de las 17:01 UTC ([49596831626](https://github.com/Hardnyx/Trading/actions/runs/49596831626) y [49596967490](https://github.com/Hardnyx/Trading/actions/runs/49596967490)) firmaron 87 archivos y descartaron los tokens. Esos archivos quedaron pendientes. Ninguna captura mensual estaba afectada. Tras la corrección, un sellado relanzado a mano ([49654783949](https://github.com/Hardnyx/Trading/actions/runs/49654783949)) los cubrió a las 21:44:40 UTC con las tres firmas, y la auditoría leyó la de FreeTSA (21:44:40,855).

**Cambios.**
- `parse_token_time` en [`timestamp_evidence.py`](../scripts/timestamp_evidence.py) lee la hora con o sin fracción. Si la fracción es más fina que un microsegundo, redondea hacia arriba, de modo que «existía a más tardar a esa hora» sigue siendo cierto. Cualquier otro formato da error en lugar de una hora supuesta. `v3_admission.py`, y con él `v3_activation.py` y `v3_cashflow_evidence.py`, leen las horas con esa función.
- En `timestamp-evidence.yml`, la auditoría escribe primero en un archivo temporal y lleva `continue-on-error`. Los tokens se confirman aunque la auditoría falle, y un paso final hace fallar la ejecución después del commit. Si falla, se conserva la auditoría anterior.

**Pruebas.** `tests/test_timestamp_evidence.py` crea dos autoridades locales con OpenSSL, una en segundos enteros y otra en milisegundos, y comprueba que la auditoría lee ambas tal como OpenSSL las imprime. `ci_workflow_policy.py --verify` fija el orden de los pasos: sellado, auditoría tolerante, commit y fallo final.

**Límites.** No cambia el mínimo de dos firmas ni las reglas de admisión. Con la [cuarta autoridad](#cuarta-autoridad-sslcom-15-dic-2026), el sello del 31-dic solo falla si tres de las cuatro fallan a la vez durante todos los reintentos; en ese caso el mes no se rellena.

## Raíces fijadas y verificación a la hora firmada (15-dic-2026)

**Antes.** Los tokens de DigiCert y Sectigo se verificaban contra el paquete de raíces TLS del sistema y a la hora actual. Ese paquete no sirve para un estudio de diez años:
- Mozilla retira la confianza web de las raíces por antigüedad, y Ubuntu solo incluye las raíces con esa confianza. DigiCert Assured ID Root CA (2006) ya no está en el paquete de este contenedor. USERTrust RSA (2010), el ancla de Sectigo, y DigiCert Trusted Root G4 (2013) son las siguientes del calendario. Las fechas exactas dependen de Mozilla y no se han verificado aquí.
- Los firmantes actuales caducan en junio (Sectigo) y noviembre (DigiCert) de 2037, antes del veredicto v3. Comprobados a la hora actual, sus tokens dejarían de verificar.
- Además, el paquete entero valía para las dos autoridades. Un token de Sectigo guardado con el nombre de DigiCert también verificaba, así que nada aseguraba que las dos firmas vinieran de autoridades distintas.

**Cambio.** Cada autoridad tiene una raíz fijada por hash en `timestamp_evidence.py`:

| Autoridad | Raíz | SHA-256 del certificado (DER) | Válida hasta |
|---|---|---|---|
| DigiCert | DigiCert Trusted Root G4 | `552F7BDCF1A7AF9E6CE672017F4F12ABF77240C78E761AC203D1D9D20AC89988` | 15-ene-2038 |
| Sectigo | USERTrust RSA Certification Authority | `E793C9B02FD8AA13E21C31228ACCB08119643B749C898964B1746D46C3D4CBD2` | 18-ene-2038 |
| FreeTSA | raíz de FreeTSA (sin cambios) | `A6379E7CECC05FAA3CBF076013D745E327BBBAA38C0B9AF22469D4701D18AABC` | 7-mar-2041 |
| SSL.com (desde el 15-dic-2026) | SSL.com Root Certification Authority RSA | `85666A562EE0BE5CE925C1D8890A6F76A87EC16D4D7D5F29EA7419CF20123B69` | 12-feb-2041 |

`verify_token` comprueba la cadena con `-attime` a la hora firmada del token. Así sirve para `--verify`, para el sellado y para la auditoría v3. Si un token nuevo no verifica, el sellado lo anota como error de esa autoridad en vez de descartarlo en silencio.

**Auditoría con entradas congeladas.** Sobre los 45 manifiestos de `main`, el código anterior y el nuevo dan exactamente la misma hora de sello y los mismos archivos en `token_times`, y la misma auditoría de admisión. Los 45 tokens de DigiCert, los 45 de Sectigo y los 32 de FreeTSA verifican contra su raíz, y ninguno verifica con la raíz de otra autoridad. Comprobados con la hora fijada en el 1-ene-2040, como haría ese día el código anterior, fallan los 90 de DigiCert y Sectigo. Los 32 de FreeTSA aún verifican, porque su firmante caduca en febrero de 2040.

**Pruebas.** `tests/test_timestamp_evidence.py` comprueba los hashes de las tres raíces y que el último manifiesto con tres firmas solo verifica cada token con su propia autoridad. También crea un firmante local que caduca a los tres segundos y comprueba que, tras caducar, OpenSSL rechaza su token a la hora actual («certificate has expired») y `verified_time` lo acepta a la hora firmada.

**Límites.** No se comprueba la revocación de certificados, ni antes ni ahora. Si una autoridad cambia de raíz, sus tokens nuevos no verificarán hasta que un commit revisado añada la raíz nueva. Mientras tanto quedan dos autoridades y el sellado lo anota como error. Los tokens se apoyan en firmas RSA y ECDSA actuales; renovar los sellos antes de que esos algoritmos se debiliten queda fuera de este cambio.

## Cuarta autoridad: SSL.com (15-dic-2026)

**Por qué.** Con tres autoridades y FreeTSA caída una semana, bastaba con que fallara DigiCert o Sectigo para perder un sello. El de la captura del 31-dic no admite reintento después de las 13:30 UTC del 1-ene. Con cuatro, hacen falta dos firmas válidas de cuatro.

**Elección.** Se pidió un sello de un hash aleatorio a cinco autoridades públicas, y todas respondieron. Se descartaron:
- Entrust, porque firma con el mismo certificado que Sectigo («Sectigo Public Time Stamping Signer R37»), así que no es independiente.
- Apple, porque su firmante caduca en enero de 2027 y su CA de sellado en abril de 2027, y su raíz no está en el paquete de Mozilla para contrastarla.
- GlobalSign, porque su raíz R6 caduca en diciembre de 2034, antes del final del estudio.
- Certum, que también es independiente, queda como alternativa. Su token llega con un certificado cruzado que caduca en 2029, así que habría que fijar su raíz autofirmada «Certum Trusted Network CA 2», válida hasta 2046. Con una cuarta autoridad basta.

SSL.com (SSL Corp, Houston) no comparte operador con las otras tres. Su raíz está en el paquete de Mozilla con la misma huella que la del token y vale hasta 2041. Su firmante actual vale hasta junio de 2036.

**Ensayo, no es evidencia.** Sobre un archivo sintético en una raíz temporal fuera del repositorio, las cuatro firmaron, los cuatro tokens verificaron contra su raíz fijada y `token_times` leyó el sello. El token de SSL.com no verifica con ninguna de las otras tres raíces.

**Límites.** Los manifiestos anteriores no tienen token de SSL.com y no lo tendrán. Si SSL.com cambia de raíz, sus tokens nuevos se anotan como error hasta que un commit revisado añada la raíz.
