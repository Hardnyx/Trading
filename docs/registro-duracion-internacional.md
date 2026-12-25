# Registro: la regla de duración según la curva, fuera de EE. UU.

**Fecha de registro:** 25-dic-2026 UTC, **antes de calcular ningún rendimiento de la regla, inversión de la curva o diferencia con estos datos.** Contrato: [estudio-duracion-internacional-v1.json](estudio-duracion-internacional-v1.json). Ejecución, una sola vez después de publicar este registro: `python scripts/international_duration_rule.py`.

**Pregunta.** ¿Habría mejorado la parte de bonos, en otros quince países, mantener el bono largo solo cuando su tipo supera al de corto plazo, y letras en caso contrario?

**Por qué.** En EE. UU. la [prueba de entrada](registro-laboratorio-fondo.md#prueba-de-entrada--duración-según-la-curva-19372018) quedó **inconclusa**: +0,31 puntos al año, p = 0,12, con datos mensuales de 1937–2018. La [réplica de las anclas de bonos](registro-bonos-internacionales.md) mostró que el diferencial de plazos anticipa lo que los bonos ganan a las letras en estos países. Falta saber si eso sirve para decidir, que es lo que haría un fondo. Los límites del dictamen dicen además que casi toda la evidencia es de EE. UU.

**Qué se prueba.** Cada fin de año, en cada país, con datos anuales en su moneda:

- **Señal:** el tipo a largo plazo del año (`ltrate`) supera al de corto plazo (`stir`).
- **Regla:** con señal, el año siguiente se mantiene el bono del Estado (`bond_tr`); sin ella, letras (`bill_rate`). Una curva plana cuenta como sin señal.
- **Comparación:** mantener siempre el bono.
- **Costes:** 5 puntos básicos cada vez que la regla cambia de bono a letras o al revés, como en EE. UU.

**Países y años:** los mismos quince de la réplica de las anclas: Alemania, Australia, Bélgica, Dinamarca, España, Finlandia, Francia, Italia, Japón, Noruega, Países Bajos, Portugal, Reino Unido, Suecia y Suiza. Se deciden los años 1960 a 2020: 61 años sin solapamiento. Un país-año entra si están sus dos tipos del año anterior y sus dos retornos. EE. UU. se muestra aparte, solo para comparar.

**Medida y veredicto.** Cada año se promedia, entre los países presentes, la diferencia entre la regla y el bono; la medida es la media de esos 61 promedios. El azar se mide con el mismo bootstrap de la prueba de EE. UU., en bloques de 3 años de media, 10.000 remuestreos y semilla fija. Los bloques son de 3 años porque una curva invertida y lo que rinden los bonos después pueden durar dos o tres años. La caída máxima se mide sobre el promedio entre países de cada parte de bonos.

- *Respaldada:* diferencia > 0, p < 0,05 y la caída máxima de la regla no es peor que la de mantener el bono.
- *No respaldada:* diferencia ≤ 0.
- *Inconclusa:* lo demás.

Es la misma regla de veredicto que en EE. UU. Cada país, los periodos 1960–1989 y 1990–2020 y EE. UU. son descriptivos.

**Consecuencias, fijadas de antemano:**

- **Respaldada:** el dictamen dirá que la regla mejoró los bonos del Estado en quince países con datos anuales. El motor y `fondo-v2` no la usan; un fondo que la use necesita su propio registro, su cohorte y su confirmación en vivo.
- **No respaldada:** el dictamen dirá que fuera de EE. UU. no mejoró a mantener el bono largo, y ningún fondo la usará.
- **Inconclusa:** el dictamen dirá que sigue sin probarse, en EE. UU. y fuera.
- **En todos los casos:** el motor, `fondo-v2` y la sombra `fondo-v3` no cambian, y el veredicto de la prueba mensual de EE. UU. queda como está.

**Sensibilidad.** Calculada solo con las cifras ya publicadas de EE. UU. Supone que cada país tiene la misma señal por año que EE. UU., la mitad o ninguna, y que los países se mueven juntos por completo (ρ = 1), a medias (0,5) o poco (0,2). Es la probabilidad de que la prueba salga significativa:

| Señal en cada país | ρ = 1 · 0,5 · 0,2 |
|---|---:|
| Igual que en EE. UU. | 26 % · 39 % · 63 % |
| La mitad | 13 % · 17 % · 26 % |
| Ninguna | 5 % · 5 % · 5 % |

Es decir: la prueba tiene poca potencia. Lo más probable es que salga inconclusa aunque la regla funcione como en EE. UU. Sí puede salir no respaldada, si en promedio la regla pierde.

**Datos.** El mismo [extracto](../data/historical/international-bonds-v1/README.md) de la [Jordà-Schularick-Taylor Macrohistory Database](https://www.macrohistory.net/database/), release 6, con su licencia CC BY-NC-SA 4.0 y la misma huella SHA-256.

**Qué se sabía antes de registrar.**

- La prueba mensual de EE. UU.: +0,31 puntos al año, p = 0,12, curva plana o invertida en 67 de 984 meses y menor caída máxima con la regla.
- La réplica de las anclas en estos quince países: el diferencial anticipó el exceso de los bonos sobre las letras con R² +6,7 % (p < 0,001), mejor que la media histórica en 12 países y peor en Alemania, Japón y Noruega. Esa ejecución calculó internamente los diferenciales y los excesos, pero su resumen publicado solo tiene puntuaciones.
- Una curva invertida se estudia desde hace décadas como aviso de recesión (Estrella y Hardouvelis, 1991; Estrella y Mishkin, 1998). Después, los bancos centrales suelen bajar los tipos y los bonos largos suben, lo que juega en contra de la regla. El diferencial es un predictor conocido de los bonos (Fama y Bliss, 1987; Campbell y Shiller, 1991). La prueba no es independiente de esa literatura.
- Con estos datos no se contó ningún año con la curva plana o invertida ni se calculó ningún rendimiento de la regla, diferencia o caída, tampoco de EE. UU.

**Límites.** Las decisiones son anuales, con tipos anuales que muchas veces son medias del año: la regla reacciona más tarde que la mensual de EE. UU., y algunos retornos de bonos se estimaron a partir de rendimientos. Son bonos del Estado en moneda local, de unos diez años, no los ETF del fondo. Los costes son 5 puntos básicos por cambio, sin impuestos ni los diferenciales de compra y venta de los años sesenta y setenta. Los quince países comparten los golpes de tipos mundiales, así que la muestra efectiva se parece más a 61 años que a 900 países-año. Es la revisión actual de los datos. La muestra, los costes, la longitud de los bloques y la regla se fijaron antes de calcular, y no se permite cambiarlos después de ver el resultado.

## Resultado (25-dic-2026 UTC)

Registro publicado en [`cb53e2f0`](https://github.com/Hardnyx/Trading/commit/cb53e2f0e53b1e2736153a640344f321aea97e99) antes de calcular; una sola ejecución, a las 16:40 UTC. Resumen: [auditorias/duracion-internacional-1960-2020.json](auditorias/duracion-internacional-1960-2020.json).

| 15 países, 1960–2020 | Con la regla | Siempre el bono |
|---|---:|---:|
| Diferencia media por año | **−0,07 puntos** (p = 0,63) | — |
| Sharpe sobre letras | 0,43 | 0,36 |
| Caída máxima del promedio entre países | −3,7 % | −8,8 % |

**Veredicto: no respaldada.** En promedio, la regla rindió algo menos que mantener el bono largo. Son 913 países-año en 61 años; la regla estuvo en letras en 188 de ellos.

**Por países y periodos.** Mejoró en 8 países y empeoró en 7: desde +1,11 puntos al año en España hasta −0,88 en Noruega y −1,04 en Suecia. Ganó en 1960–1989 (+0,35 puntos, con 108 países-año en letras) y perdió en 1990–2020 (−0,48, con 80). EE. UU., con la misma regla anual y estos datos: +0,21 puntos al año, p = 0,39.

**Lectura.** Que el diferencial anticipe algo de lo que los bonos ganan a las letras ([pregunta 9](registro-bonos-internacionales.md)) no basta para que compense salirse de ellos cuando la curva se aplana o se invierte. La regla subió el Sharpe y redujo la caída porque pasó años en letras, pero rindió un poco menos. Sharpe y caída son descriptivos y no cambian el veredicto. Como estaba registrado, ningún fondo usa la regla y el motor no cambia.

**Lo que no cambia.** El veredicto de la prueba mensual de EE. UU. sigue siendo «inconclusa». Son decisiones anuales con tipos que muchas veces son medias del año, bonos del Estado en moneda local y la revisión actual de los datos.
