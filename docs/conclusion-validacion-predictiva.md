# Dictamen de validación predictiva

**Versión:** 24-dic-2026 UTC. Es el entregable H6.3 del [plan](plan-validacion-predictiva.md). Se actualiza cuando cambia un veredicto.

## Dictamen

**La capacidad del motor completo para predecir y ganar más que una cartera simple no está acreditada.** Están respaldadas algunas piezas sueltas:

- Lo que rinden los bonos a un año.
- Lo que rinden las acciones a diez años, no a uno ni a cinco.
- La pérdida anual que muestra el fondo.
- Ajustar las acciones por volatilidad, pero solo en EE. UU.

**Elegir acciones individuales no está respaldado.** `fondo-v2` no lo usa y, desde el 24-dic-2026, la propuesta por defecto de la web tampoco.

## Historia: qué dice cada prueba

Cada regla de veredicto se publicó antes de calcular. Son datos del pasado: ninguna de estas pruebas sustituye a una confirmación en vivo.

### 1. ¿Predice los rendimientos?

| Afirmación | Datos | Resultado | Veredicto |
|---|---|---|---|
| El rendimiento al vencimiento anticipa los bonos a un año | Treasury a 10 años, 1900–2018 | R² +27,9 % frente a la media histórica, p = 0,006 | [**Respaldada**](registro-anclas-valoracion.md) |
| El diferencial de plazos anticipa los bonos largos | Treasury, 1937–2018 | R² +14,6 %, p = 0,0005 | [**Respaldada**](registro-laboratorio-fondo.md) |
| Los beneficios anticipan las acciones a un año | S&P 500, 1900–2018 | R² −3,9 %, p = 0,34 | [**No respaldada**](registro-anclas-valoracion.md) |
| Los beneficios anticipan las acciones a cinco años | S&P 500, 1900–2018 | R² −3,1 % | [**No respaldada**](registro-laboratorio-fondo.md) |
| Los beneficios anticipan las acciones a diez años | S&P 500, 1900–2018 | R² +37,2 %, 9 de 10 submuestras a favor | [**Respaldada**](registro-laboratorio-fondo.md) |
| El motor ordena las acciones mejor que beneficio/precio | S&P 500, 2011–2022 | IC +0,003 (−0,035 a +0,040) | [**Inconclusa**](registro-orden-acciones-2011-2022.md) |
| El orden del motor acierta sin contar el mercado | S&P 500, 2011–2022 | IC +0,009 (−0,017 a +0,035) | [**Inconclusa**](registro-orden-acciones-2011-2022.md) |
| Un modelo publicado de la literatura ordena mejor | S&P 500, 2011–2022 | IC +0,001 (−0,018 a +0,021) | [**Inconclusa**](registro-orden-acciones-2011-2022.md) |

### 2. ¿Describe bien las pérdidas?

| Afirmación | Datos | Resultado | Veredicto |
|---|---|---|---|
| La pérdida anual se cumple | EE. UU., 1928–2018 | 4 de 91 años y 3 de 55 peores que lo anunciado; se espera el 5 % | [**Respaldada**](registro-riesgo-fondo-1928-2018.md) |
| La pérdida mensual original se cumple | EE. UU., 1928–2008 | 10,2 % de 763 meses y 8,6 % de 383; se espera el 5 % | [**No respaldada**](registro-riesgo-fondo-1928-2018.md) |
| La pérdida mensual corregida se cumple | Europa, Japón y Asia-Pacífico, 1992–2021 | 14, 14 y 21 meses de 312; la regla admitía 20 | [**Inconclusa**](registro-perdida-mensual-v1.md) |
| La corrección mejora a la original | Los mismos tres mercados | +6,0 %, p = 0,018 | [**Respaldada**](registro-perdida-mensual-v1.md) |
| La pérdida mensual se cumple en SPY y tres cestas | EE. UU., 2008–2019 | Entre 4,9 % y 7,8 % de 102 meses | [**Inconclusa**](registro-riesgo-precios-2008-2019.md) |
| El modelo mejora a un EWMA sencillo | EE. UU., 2008–2019 | CRPS entre 0,3 % y 0,7 % mejor, dentro del azar | [**Inconclusa**](registro-riesgo-precios-2008-2019.md) |
| El modelo anticipa el riesgo del mes siguiente | EE. UU., 1928–2008 | CRPS 1,7 % y 1,1 % mejor, p = 0,040 y 0,11 | [**Inconclusa**](registro-riesgo-fondo-1928-2018.md) |

### 3. ¿Sus decisiones rinden más, después de costos?

| Afirmación | Datos | Resultado | Veredicto |
|---|---|---|---|
| Ajustar las acciones por volatilidad mejora la mezcla | EE. UU., 1964–2018 | Sharpe +0,040, p = 0,033 | [**Respaldada**](registro-momento-riesgo.md) |
| La misma regla mejora fuera de EE. UU. | Europa, Japón y Asia-Pacífico, 1995–2021 | Sharpe +0,015, p = 0,30 | [**Inconclusa**](registro-momento-riesgo-replica.md) |
| Elegir la duración de los bonos según la curva mejora | Treasury, 1937–2018 | +0,31 puntos por año, p = 0,12 | [**Inconclusa**](registro-laboratorio-fondo.md) |
| La cartera completa del motor gana a una simple | 48 cortes mensuales | Ninguno reúne todos los datos que se conocían entonces | **Sin evaluar** |

**Si se corrige por haber hecho muchas pruebas, queda menos.** Entre las once con valor p, solo el diferencial de plazos sigue siendo significativo (Holm, p < 0,01). El rendimiento de los bonos queda en el límite (0,064) y la regla de volatilidad en EE. UU. se aleja (0,26). Esta corrección se calculó después, como comprobación, y no cambia los veredictos registrados.

## En vivo: qué se está midiendo

| Medición | Estado | Cuándo se sabrá |
|---|---|---|
| [Riesgo del día siguiente](registro-riesgo-diario-en-vivo.md) de los tres fondos de `fondo-v2` | En marcha: primer pronóstico sellado con el cierre del 23-dic-2026 | Mediados de abril, finales de julio de 2027 y comienzos de febrero de 2028 |
| `fondo-v3` frente a `fondo-v2` | En sombra desde el 14-nov-2026 | Finales de 2027, con 12 objetivos mensuales. Por sí solo dirá poco |
| Pronósticos a doce meses | Sellados, ninguno vencido | Desde octubre de 2027 |
| [Motor completo, protocolo v3](protocolo-confirmacion-integral-v3.md) | Registrado, sin activar | 120 meses, con un 45 % de probabilidad de detectar una mejora de 0,03. Para el 80 % harían falta unos 370 |

## Qué uso permite

| Uso | ¿Hay respaldo? |
|---|---|
| Seguir `fondo-v2` como mezcla fija y diversificada | Sí. Sus pesos no dependen de ningún pronóstico; tampoco promete ganar al mercado |
| Leer la pérdida anual del fondo | Sí, como orden de magnitud. En 2008 el mercado perdió un 37,5 % y lo anunciado era un 32,4 % |
| Estimar bonos a un año y acciones a diez años | Sí, con datos de EE. UU. |
| Elegir acciones con el orden del motor | No. En la web está apagado salvo que alguien lo active |
| Mover la cartera por valoración a uno o cinco años | No |
| Anunciar una pérdida mensual | No |
| Reemplazar `fondo-v2` por `fondo-v3` | No, hasta cumplir su registro |

## Límites

- **Potencia.** «Inconclusa» no significa que no funcione. La prueba de volatilidad fuera de EE. UU. habría salido respaldada entre el 42 % y el 76 % de las veces aunque la regla funcionara igual que en EE. UU.
- **Datos.** Son fuentes gratuitas en su revisión actual, no las cifras que se veían en cada fecha. Casi todo es EE. UU., con índices y bonos aproximados en lugar de los ETF.
- **Independencia.** Las grandes caídas del siglo y varios de estos hallazgos ya eran conocidos antes de registrar.
- **Cartera completa.** Evaluarla exige precios de empresas retiradas de la bolsa y versiones originales de los datos, que no están en fuentes gratuitas.

**Cierre.** H6 sigue abierto. Cambia si una lectura en vivo respalda o contradice una de estas afirmaciones.
