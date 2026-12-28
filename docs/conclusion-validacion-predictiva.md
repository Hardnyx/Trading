# Dictamen de validación predictiva

**Versión:** 25-dic-2026 UTC. Es el entregable H6.3 del [plan](plan-validacion-predictiva.md). Se actualiza cuando cambia un veredicto.

## Dictamen

**La capacidad del motor para predecir y ganar más que una cartera simple no está acreditada.** Seguir la propuesta automática de la web entre 1966 y 2022 habría rendido un 6,7 % al año; la mezcla del fondo, un 9,5 %. A igual riesgo, habrían quedado empatadas. Permitir acciones sueltas no lo cambia: entre 2011 y 2021 el motor no compró ninguna. Están respaldadas algunas piezas sueltas:

- Lo que rinden los bonos del Estado a un año, en EE. UU. y en otros 15 países.
- Lo que rinden las acciones a diez años, no a uno ni a cinco.
- La pérdida anual que muestra el fondo.
- Ajustar las acciones por volatilidad, pero solo en EE. UU.

**Elegir acciones individuales no está respaldado.** `fondo-v2` no lo usa y, desde el 24-dic-2026, la propuesta por defecto de la web tampoco. Cuánto rendiría una cartera del motor que sí las llevara sigue sin saberse.

**La propuesta de hoy descansa en un supuesto que no se puede comprobar.** La sellada y la que la web muestra por defecto llevan un 60 % en fondos de crédito corporativo; con la pérdida de crédito que hizo falta en 2002–2022 no llevarían ninguno. Además, la sellada cambia mucho de un día a otro, y en 21 de sus 26 cambios el propio motor no distinguía la cartera nueva de la anterior; la de la web, con su código de hoy, habría sido la misma del 28-oct al 24-dic (ver [límites](#límites)).

De las 35 afirmaciones evaluadas, 8 están respaldadas, 9 no lo están y 18 quedan inconclusas.

## Historia: qué dice cada prueba

Cada regla de veredicto se publicó antes de calcular. Son datos del pasado: ninguna de estas pruebas sustituye a una confirmación en vivo.

### 1. ¿Predice los rendimientos?

| Afirmación | Datos | Resultado | Veredicto |
|---|---|---|---|
| El rendimiento al vencimiento anticipa los bonos a un año | Treasury a 10 años, 1900–2018 | R² +27,9 % frente a la media histórica, p = 0,006 | [**Respaldada**](registro-anclas-valoracion.md) |
| El rendimiento al vencimiento anticipa los bonos a un año, fuera de EE. UU. | 15 países, 1960–2020 | R² +21,5 %, p < 0,001; mejora en los 15 | [**Respaldada**](registro-bonos-internacionales.md) |
| El diferencial de plazos anticipa los bonos largos | Treasury, 1937–2018 | R² +14,6 %, p = 0,0005 | [**Respaldada**](registro-laboratorio-fondo.md) |
| El diferencial de plazos anticipa los bonos largos, fuera de EE. UU. | 15 países, 1960–2020 | R² +6,7 %, p < 0,001; mejora en 12 de 15 | [**Respaldada**](registro-bonos-internacionales.md) |
| Los beneficios anticipan las acciones a un año | S&P 500, 1900–2018 | R² −3,9 %, p = 0,34 | [**No respaldada**](registro-anclas-valoracion.md) |
| Los beneficios anticipan las acciones a cinco años | S&P 500, 1900–2018 | R² −3,1 % | [**No respaldada**](registro-laboratorio-fondo.md) |
| Los beneficios anticipan las acciones a diez años | S&P 500, 1900–2018 | R² +37,2 %, 9 de 10 submuestras a favor | [**Respaldada**](registro-laboratorio-fondo.md) |
| El motor ordena las acciones mejor que beneficio/precio a un mes | S&P 500, 2011–2022 | IC +0,003 (−0,035 a +0,040) | [**Inconclusa**](registro-orden-acciones-2011-2022.md) |
| El motor ordena las acciones mejor que beneficio/precio a 3 y 12 meses | S&P 500, 2011–2022 | IC +0,009 (−0,052 a +0,070) y +0,015 (−0,094 a +0,125) | [**Inconclusa**](registro-horizontes-acciones-2011-2022.md) |
| Lo que espera de cada acción acierta más que su media histórica, a 1, 3 y 12 meses | S&P 500, 2011–2022 | Error 1,2 %, 3,4 % y 10,1 % menor; p = 0,13, 0,13 y 0,054 | [**Inconclusa**](registro-horizontes-acciones-2011-2022.md) |
| El orden del motor acierta sin contar el mercado | S&P 500, 2011–2022 | IC +0,009 (−0,017 a +0,035) | [**Inconclusa**](registro-orden-acciones-2011-2022.md) |
| Un modelo publicado de la literatura ordena mejor | S&P 500, 2011–2022 | IC +0,001 (−0,018 a +0,021) | [**Inconclusa**](registro-orden-acciones-2011-2022.md) |

### 2. ¿Describe bien las pérdidas?

| Afirmación | Datos | Resultado | Veredicto |
|---|---|---|---|
| La pérdida anual se cumple | EE. UU., 1928–2018 | 4 de 91 años y 3 de 55 peores que lo anunciado; se espera el 5 % | [**Respaldada**](registro-riesgo-fondo-1928-2018.md) |
| La pérdida anual que la web muestra con su propuesta se cumple | EE. UU., 1966–2022, fondos reconstruidos | 5 de 54 años peores que lo anunciado; se espera el 5 % | [**Inconclusa**](resultados-economicos-integrales.md) |
| La probabilidad de perder en un año acierta más que la historia | EE. UU., 1966–2022, fondos reconstruidos | Error 3,5 % menor en la mezcla del fondo y 1,8 % en la propuesta de la web; p = 0,34 y 0,41 | [**Inconclusa**](registro-perdida-caida-1966-2022.md) |
| La caída máxima de 1 de cada 20 años se cumple | EE. UU., 1966–2022, fondos reconstruidos | Peor de lo calculado en 7 de 56 años en la mezcla y 13 de 54 en la propuesta; se espera el 5 % | [**No respaldada**](registro-perdida-caida-1966-2022.md) |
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
| Elegir la duración de los bonos según la curva mejora, fuera de EE. UU. | 15 países, 1960–2020 | −0,07 puntos por año, p = 0,63; mejora en 8 de 15 | [**No respaldada**](registro-duracion-internacional.md) |
| La propuesta automática de la web gana a la mezcla del fondo | EE. UU., 1966–2022, fondos reconstruidos | 6,7 % al año frente a 9,5 %; diferencia de −2,5 puntos (−5,4 a +0,4) en logaritmos | [**No respaldada**](resultados-economicos-integrales.md) |
| La propuesta automática gana a la misma mezcla a igual riesgo | EE. UU., 1966–2022, fondos reconstruidos | 0,0 puntos al año (−1,7 a +1,7) | [**Inconclusa**](resultados-economicos-integrales.md) |
| La propuesta automática gana a acciones y efectivo con la misma beta | EE. UU., 1966–2022, fondos reconstruidos | +1,5 puntos al año, p = 0,041; corregida, 0,29 | [**Inconclusa**](resultados-economicos-integrales.md) |
| Una variante con más acciones gana a la mezcla del fondo | EE. UU., 1966–2022, fondos reconstruidos | −1,5 (−3,9 a +1,0) puntos al año; con el tope de la página, −1,6 (−4,0 a +0,8) | [**Inconclusa**](resultados-economicos-integrales.md) |
| Esa variante gana a la misma mezcla a igual riesgo | EE. UU., 1966–2022, fondos reconstruidos | +0,8 (−0,5 a +2,1) puntos al año; con el tope de la página, +1,0 (−0,1 a +2,1) | [**Inconclusa**](resultados-economicos-integrales.md) |
| La web, con las acciones sueltas permitidas, gana a la mezcla del fondo | EE. UU., 2011–2022, 11 decisiones | 3,7 % al año frente a 9,9 %; no compró ninguna acción | [**No respaldada**](registro-cartera-acciones-2011-2022.md) |
| La web, con las acciones sueltas permitidas, gana a la misma mezcla a igual riesgo | EE. UU., 2011–2022, 11 decisiones | −0,4 puntos al año (−2,6 a +1,9) | [**Inconclusa**](registro-cartera-acciones-2011-2022.md) |
| Permitir acciones sueltas mejora la propuesta de la web | EE. UU., 2011–2022, 11 decisiones | 0,0 puntos: la propuesta fue la misma | [**No respaldada**](registro-cartera-acciones-2011-2022.md) |
| El motor registrado, que también puede comprar acciones sueltas, gana a la mezcla del fondo, a esa mezcla a igual riesgo o a la web sin acciones | EE. UU., 2011–2022, 11 decisiones | −7,2, −0,7 y −1,4 puntos al año; no compró ninguna acción | [**No respaldada**](registro-cartera-acciones-2011-2022.md) |

**Si se corrige por haber hecho muchas pruebas, queda menos.** Entre las treinta y dos con valor p, siguen siendo significativas las dos de bonos fuera de EE. UU. (Holm, p < 0,002) y el diferencial de plazos en EE. UU. (p = 0,015). El rendimiento de los bonos en EE. UU. sube a 0,19 y la regla de volatilidad en EE. UU. a 0,89. Esta corrección se calculó después, como comprobación, y no cambia los veredictos registrados.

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
| Estimar bonos del Estado a un año | Sí, en EE. UU. y en otros 15 países desarrollados, en su moneda. El motor solo tiene ese dato para 12 fondos de iShares en dólares: no para BNDX, que no compra sin un retorno puesto a mano |
| Estimar fondos de crédito corporativo a un año (LQD, IGSB, HYG) | Sin probar, y son lo que más lleva la propuesta: 39 de las 41 propuestas selladas hasta el 24-dic-2026, con un 44 % de media. Para reproducir lo que rindieron AGG, LQD e IGSB hasta 2022 hizo falta restarles entre 0,7 y 0,9 puntos al año más de lo que el motor supone que pierden por crédito. Con esa pérdida, ni la propuesta sellada del 24-dic ni la que muestra la web llevarían ninguno |
| Estimar acciones a diez años | Sí, con datos de EE. UU. El motor no da esa cifra: estima a cinco años como mucho, y a uno y a cinco no está respaldado |
| Seguir la propuesta automática de la web | Para explorar. Es una cartera de bonos: arriesga menos que `fondo-v2` y ha rendido menos. A igual riesgo, no mejora a una mezcla simple. Hoy es casi fija: con su código actual, del 28-oct al 24-dic habría sido siempre AGG, LQD, IGSB y efectivo |
| Elegir acciones con el orden del motor, o por lo que espera de cada una | No. En la web está apagado salvo que alguien lo active, y la web no compró ninguna aun activado: ni en la prueba de 2011 a 2021 ni, con su código de hoy, en los 38 días del 28-oct al 24-dic-2026 ([auditoría](auditorias/estabilidad-propuesta-web-acciones-2026-12-24.json)). La propuesta sellada cada día, que usa la elección final del motor, sí: 10 de las 41 propuestas selladas entre el 23-oct y el 24-dic-2026 llevaron alguna, con un 32 % de media esos días. Esas compras dependen del azar de la búsqueda: de los 7 días con acciones de la versión actual, con otra semilla solo 1 las mantiene. Lo que rindan aún no se sabe |
| Mover la cartera por valoración a uno o cinco años | No |
| Elegir la duración de los bonos por la curva | No. En EE. UU. quedó inconclusa y en otros 15 países no mejoró a mantener el bono largo |
| Anunciar una pérdida mensual | No |
| Leer la probabilidad de perder en un año | Solo como orden de magnitud: no mejora de forma demostrable a la historia |
| Anunciar la caída máxima de un año | No. Se queda corta, y la web no la muestra |
| Reemplazar `fondo-v2` por `fondo-v3` | No, hasta cumplir su registro |

## Límites

- **Potencia.** «Inconclusa» no significa que no funcione. La prueba de volatilidad fuera de EE. UU. habría salido respaldada entre el 42 % y el 76 % de las veces aunque la regla funcionara igual que en EE. UU.
- **Datos.** Son fuentes gratuitas en su revisión actual, no las cifras que se veían en cada fecha. Casi todo es EE. UU.: fuera solo se probaron las dos anclas de bonos, la regla de duración, la pérdida mensual y la regla de volatilidad. Las anclas de bonos de fuera son bonos del Estado en su moneda: el motor no compra ningún fondo de ese tipo. Son índices y bonos aproximados, no los ETF.
- **Crédito.** El ancla de los fondos de crédito es su TIR menos gastos y una pérdida esperada fija: 0,08 % al año en AGG, 0,25 % en LQD e IGSB y 2 % en HYG. No se ha probado, y con la historia disponible no se puede: lo que LQD ganó a bonos del Tesoro de igual sensibilidad a los tipos varió en torno a un 6 % al año entre 2002 y 2022, y distinguir 0,8 puntos al año con un 80 % de probabilidad exigiría unos 350 años de datos. La serie más larga, de AQR con datos de Morningstar desde 1926, no se puede archivar por sus condiciones de uso, y antes de 1949 se calcula a partir de rendimientos, sin impagos. En la reconstrucción de la [pregunta 8](registro-propuesta-web-1966-2022.md), para que AGG, LQD e IGSB rindieran como los fondos reales desde su inicio hasta septiembre de 2022 hizo falta restarles 0,82 %, 1,07 % y 1,16 % al año. La diferencia no es solo crédito: el diferencial de Moody's no es el de cada fondo, e IGSB tuvo un plazo más corto hasta 2018. **La propuesta depende de esa convención.** Con el mercado del 24-dic y dos semillas, la propuesta de referencia lleva un 60 % en LQD e IGSB con la pérdida del motor; con la de 2002–2022 no lleva ninguno y compra bonos del Tesoro y acciones sueltas ([sensibilidad](auditorias/sensibilidad-perdida-credito-2026-12-24.json)). La propuesta que la web muestra por defecto, que solo compra fondos, cambia igual: AGG 35 %, LQD 35 %, IGSB 25 % y efectivo 5 % con la pérdida del motor; AGG 35 %, SHY 35 %, TIP 25 % y efectivo 5 % con la de 2002–2022 ([sensibilidad de la web](auditorias/sensibilidad-perdida-credito-web-2026-12-24.json)). Es una descripción, no una prueba registrada, y no cambia el motor. El 26-dic-2026 el propietario decidió mantener la pérdida del motor en la primera captura: cambiarla es cambiar el modelo, y elegirla con lo visto en 2002–2022 sería ajustarla a resultados conocidos.
- **Estabilidad.** La propuesta que se sella cada día, con la petición de referencia y las acciones permitidas, cambia mucho: entre el 23-oct y el 24-dic de 2026 cambió al menos la mitad de la cartera en 22 de 40 días, con una rotación media del 46 % y 15 carteras distintas en 41 días. Las 38 selladas con la versión actual del motor, desde el 28-oct, se reproducen exactamente con los datos de cada día congelados. Con otra semilla de búsqueda, la propuesta del mismo día cambia de media un 34 % de la cartera, frente al 44 % de un día a otro con esa versión; cambia la mitad o más en 17 de 38 días y solo sale igual en 18. La semilla solo cambia los candidatos que encuentra la búsqueda: la elección final entre ellos usa siempre las mismas trayectorias ([auditoría](auditorias/estabilidad-propuesta-sellada-2026-12-24.json)). El ruido de la fuente, en cambio, no la mueve: con la misma semilla, poner en cada mercado sellado el redondeo que otra descarga de Yahoo dio a sus cierres ajustados, que cambia entre 143.000 y 171.000 filas en como mucho un 1,3e-6, deja igual las 38 propuestas ([auditoría del ruido](auditorias/ruido-fuente-propuesta-sellada-2026-12-24.json)). Los topes que no alcanza la mueven casi solo con su semilla: el 24-dic, con la semilla sellada, poner el de acciones en 40 %, 45 % o 55 %, o el de alto rendimiento en 10 %, 15 % o 30 %, cambia entre el 45 % y el 80 % de la cartera, aunque esa propuesta lleva un 35 % en acciones y nada de alto rendimiento; con otras tres semillas sale la sellada en 16 de 18 corridas ([topes](auditorias/sensibilidad-topes-2026-12-24.json), [semillas](auditorias/semillas-supuestos-2026-12-24.json)). Remunerar el efectivo al 3 % o 4 %, en vez del 0 % por defecto, la cambia un 70 % ([efectivo](auditorias/sensibilidad-efectivo-2026-12-24.json)), y retener un 15 % o más de los repartos, un 35 % ([retención](auditorias/sensibilidad-retencion-2026-12-24.json)). Mover de uno en uno el prior del 6 %, la confianza de 0,6 o la vida media de 10 años de las anclas la cambia en 8 de 12 casos, y no en un solo sentido: con el prior al 4 % o al 8 % sale la misma cartera sin SPY ([convenciones](auditorias/sensibilidad-convenciones-2026-12-24.json)). Estos cambios del efectivo, la retención y las convenciones se repiten con las cuatro semillas, salvo el de la confianza en 0,4, que se repite con tres ([semillas](auditorias/semillas-supuestos-2026-12-24.json)). En los dos cierres de mes sellados con esta versión, el 30-oct y el 30-nov, elegidos antes de correr, solo seis variantes la cambian con las cuatro semillas los tres días: el tope por fondo en 25 % o 30 %, el efectivo al 4 %, la retención del 15 %, el prior al 4 % y la vida media de 5 años, y ninguna da una misma cartera los tres días. El 30-nov, en que otras tres semillas ya dan otras carteras sin mover nada, 31 de las 40 variantes llevan la sellada a una de ellas ([30-oct](auditorias/semillas-supuestos-2026-10-30.json), [30-nov](auditorias/semillas-supuestos-2026-11-30.json)). Esa cartera, IGSB, TIP y SHV, es la sellada el 21 y el 23-dic, y también sale con una de cuatro semillas si la búsqueda tiene cuatro veces más candidatas o trayectorias; con el presupuesto sellado, las cuatro dan la del 24-dic. La elección final del motor no distingue las dos con esos datos ([convergencia](auditorias/convergencia-busqueda-2026-12-24.json)). Estudiar 20, 50 u 80 activos en vez de 40 también la cambia, con las cuatro semillas: con 20 sale esa misma cartera, y con 50 y la semilla sellada el motor no invierte y deja todo en efectivo ([universo](auditorias/sensibilidad-universo-2026-12-24.json)). Con solo las dos carteras delante, esa elección final no sabe cuál es mejor en ninguno de los 20 días en que difieren: estima entre ellas una diferencia mediana del 0,1 % del capital en un año, con un margen de −0,9 % a +1,2 %. De los 26 cambios de un día a otro, 21 no los pedían los datos nuevos: la cartera de la víspera seguía siendo admisible y el motor tampoco la distinguía de la nueva. En 4, un activo de la víspera dejó de estar entre los 40 que el motor estudia ese día, y en 1 SPY no se podía comprar. En ninguno era la de la víspera claramente peor con los datos nuevos ([elección final](auditorias/eleccion-final-propuesta-sellada-2026-12-24.json)). Cuatro de esos cinco son la entrada y la salida del 19-nov y del 17-dic, en que el refresco publicó 24 activos con el cierre de la víspera: el motor los excluyó, y SPY, con menos del 70 % de su composición con pronóstico propio, no se podía comprar. La regla que lo causaba se corrigió el 23-dic ([censo](auditorias/censo-elegibles-2026-12-24.json)). El propio motor lo advierte en cada propuesta, aunque el sello no lo guarda: en los 38 días dejó sin resolver entre 1 y 18 de sus 23 finalistas, y calificó su estabilidad de baja en 34. En 19 días, alguna finalista sin resolver solo compartía con la elegida el 5 % de efectivo. El 24-dic, SPY, LQD e IGSB podían ir cada uno del 0 % al 35 %, y entre esas finalistas aparecían otros 8 fondos y 3 acciones ([rangos](auditorias/rangos-sin-resolver-2026-12-24.json)). La propuesta que la web muestra por defecto no tiene ese problema: con su código de hoy y los mismos datos, habría sido AGG 35 %, LQD 35 %, IGSB 25 % y efectivo 5 % los 38 días, con las dos semillas ([auditoría de la web](auditorias/estabilidad-propuesta-web-2026-12-24.json)). Mover los topes tampoco la cambia, salvo bajar el tope por fondo a 25 % o 30 %, por debajo del 35 % que llevan AGG y LQD: entonces cambia un 35 %. Remunerar el efectivo hasta un 4 % no la cambia, ni retener hasta un 30 % de los repartos, ni mover esas tres convenciones o el número de activos que estudia. El 30-oct y el 30-nov, con una semilla, también cambia solo con el tope por fondo en 25 % o 30 %. Su elección final deja menos dudas: calificó su estabilidad de media en 37 días, con cada finalista sin resolver compartiendo al menos el 65 % con la elegida, y de alta el 24-dic. Es estable, pero no cambió con los datos de esas semanas y cambia por completo con la pérdida de crédito de 2002–2022.
- **Independencia.** Las grandes caídas del siglo y varios de estos hallazgos ya eran conocidos antes de registrar.
- **Propuesta de la web.** Hoy solo puede comprar 25 fondos: 14 de acciones de EE. UU. y 11 de bonos, todos estos de iShares, porque los demás fondos de bonos no tienen perfil y el motor no tiene para ellos un retorno esperado ([censo](auditorias/censo-elegibles-2026-12-24.json)). Se midió con fondos reconstruidos y una decisión al año. Con acciones sueltas permitidas, solo en 11 fechas de 2011 a 2021, con datos gratuitos en su revisión actual. Como el motor no compró ninguna, esa prueba no dice cuánto rendiría una cartera que las llevara.

**Cierre.** H6 sigue abierto. Cambia si una lectura en vivo respalda o contradice una de estas afirmaciones.
