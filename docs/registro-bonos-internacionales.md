# Registro: las dos anclas de bonos, fuera de EE. UU.

**Fecha de registro:** 25-dic-2026 UTC, **antes de calcular ningún rendimiento, diferencial o pronóstico con estos datos.** Contrato: [estudio-bonos-internacionales-v1.json](estudio-bonos-internacionales-v1.json). Ejecución, una sola vez después de publicar este registro: `python scripts/international_bond_anchor_oos.py`.

**Pregunta.** ¿Las dos afirmaciones de bonos que hoy solo tienen respaldo con datos de EE. UU. se cumplen en otros quince países?

**Por qué.** El dictamen permite «estimar bonos a un año» solo con datos de EE. UU. El motor usa el mismo ancla, el rendimiento al vencimiento, para fondos de bonos de fuera, como BNDX. Y los límites del dictamen dicen que casi toda la evidencia es de EE. UU.

**Qué se prueba.** Cada fin de año, en cada país, con datos anuales en su moneda:

- **Ancla de rendimiento.** Pronóstico: el tipo de interés a largo plazo del año (`ltrate`). Resultado: el retorno total de los bonos del Estado del año siguiente (`bond_tr`). Replica la [prueba de EE. UU.](registro-anclas-valoracion.md): R² +27,9 %, p = 0,006.
- **Diferencial de plazos.** Pronóstico: largo menos corto (`ltrate − stir`). Resultado: el retorno de los bonos menos el de las letras del año siguiente. Replica la [prueba L2](registro-laboratorio-fondo.md): R² +14,6 %, p = 0,0005.

**Países:** Alemania, Australia, Bélgica, Dinamarca, España, Finlandia, Francia, Italia, Japón, Noruega, Países Bajos, Portugal, Reino Unido, Suecia y Suiza. Canadá e Irlanda no tienen retornos de bonos en la base. EE. UU. se muestra aparte, solo para comparar.

**Referencia y muestra.** La referencia es la media de todos los valores ya realizados del país desde 1950. Se pronostican los años 1960 a 2020: 61 años sin solapamiento. Antes de 1950 hubo guerras, impagos e hiperinflaciones, y el archivo tiene huecos justo ahí; esos años no se prueban. La prueba de EE. UU. usó 1900–2018.

**Medida y veredicto.** R² fuera de muestra con todos los países juntos. El azar se mide con Clark-West sobre la media de cada año entre países, para que un mismo golpe a todos cuente una sola vez.

- *Respaldada:* R² > 0 y p < 0,05.
- *No respaldada:* R² ≤ 0.
- *Inconclusa:* lo demás.

Cada afirmación recibe su propio veredicto. Cada país, los periodos 1960–1989 y 1990–2020 y EE. UU. son descriptivos.

**Consecuencias, fijadas de antemano:**

- **Ancla respaldada:** el dictamen permite estimar a un año también los bonos del Estado de estos países, en su moneda.
- **Ancla no respaldada o inconclusa:** ese uso sigue limitado a EE. UU., y el dictamen lo dice.
- **Diferencial respaldado:** la afirmación vale en los dos. La regla de duración sigue apagada; un fondo que la use necesita su propio registro.
- **Diferencial no respaldado o inconcluso:** el dictamen dice que solo tiene respaldo en EE. UU.
- **En todos los casos:** el motor, `fondo-v2` y la sombra `fondo-v3` no cambian.

**Sensibilidad.** Calculada solo con las cifras ya publicadas de EE. UU. Supone que cada país tiene la misma señal que EE. UU., la mitad o ninguna, y que los países se mueven juntos por completo (ρ = 1), a medias (0,5) o poco (0,2). Es la probabilidad de que Clark-West salga significativa:

| Señal en cada país | Ancla, ρ = 1 · 0,5 · 0,2 | Diferencial, ρ = 1 · 0,5 · 0,2 |
|---|---:|---:|
| Igual que en EE. UU. | 56 % · 79 % · 97 % | 90 % · 99 % · 100 % |
| La mitad | 23 % · 34 % · 55 % | 43 % · 64 % · 90 % |
| Ninguna | 5 % · 5 % · 5 % | 5 % · 5 % · 5 % |

Es decir: si los países se mueven muy juntos, el ancla podría salir inconclusa aunque funcione igual que en EE. UU.

**Datos.** [Jordà-Schularick-Taylor Macrohistory Database](https://www.macrohistory.net/database/), release 6, archivada como [extracto](../data/historical/international-bonds-v1/README.md) con su licencia CC BY-NC-SA 4.0 y fijada por huella SHA-256.

**Qué se sabía antes de registrar.**

- Los resultados de EE. UU. de este proyecto, y que tras corregir por 22 pruebas el ancla de rendimiento queda en p = 0,13 y el diferencial en 0,011.
- La literatura estudia desde hace décadas los rendimientos y el diferencial como predictores de los bonos, también entre países (Campbell y Shiller, 1991; Ilmanen, 1995). Los autores de la base construyeron y estudiaron estos retornos (Jordà y otros, 2019). La prueba no es independiente de esa literatura.
- De este archivo solo se miró su estructura, las definiciones de las variables, los años que cubre cada país y la escala de las unidades. No se calculó ni se vio ningún rendimiento, diferencial, pronóstico o error, tampoco de EE. UU.

**Límites.** Son bonos del Estado en moneda local, de unos diez años, no los ETF: BNDX está cubierto a dólares y EMB tiene deuda emergente en dólares. Los tipos son anuales, muchas veces medias del año, así que el pronóstico llega con retraso frente a un rendimiento de fin de año; y algunos retornos se estimaron a partir de rendimientos. Los quince países comparten los golpes de tipos mundiales, así que la muestra efectiva se parece más a 61 años que a 900 países-año. Es la revisión actual de los datos, no lo que se veía en cada fecha. No se permite cambiar el diseño después de ver el resultado.
