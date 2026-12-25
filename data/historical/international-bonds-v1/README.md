# Bonos públicos de 16 países, 1870–2020 (JST, release 6)

`jst-r6-bonds.csv.gz` es un extracto, sin otros cambios, de la **Jordà-Schularick-Taylor Macrohistory Database**, release 6, descargada el 24-dic-2026 UTC de <https://www.macrohistory.net/database/> (`JSTdatasetR6.xlsx`, SHA-256 `c1bb91fe56ea50d4f27af5c0fc897d481e89ae38ce41eaecab62134c9354981d`).

**Modificaciones:** solo se conservan siete columnas (`country`, `iso`, `year`, `ltrate`, `stir`, `bond_tr`, `bill_rate`) y los 16 países que publican retornos de bonos; Canadá e Irlanda no los tienen. Los valores se copian sin cambios; las celdas vacías siguen vacías. Se reconstruye con `python scripts/international_bond_inputs.py JSTdatasetR6.xlsx`.

**Licencia:** [Creative Commons Attribution-NonCommercial-ShareAlike 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/) (CC BY-NC-SA 4.0). Este extracto se distribuye bajo la misma licencia, solo con fines no comerciales y sin garantía. El resto del repositorio no cambia de licencia por incluirlo.

**Citas que pide la base de datos:**

- Òscar Jordà, Moritz Schularick y Alan M. Taylor. 2017. «Macrofinancial History and the New Business Cycle Facts». En *NBER Macroeconomics Annual 2016*, vol. 31, ed. Martin Eichenbaum y Jonathan A. Parker. Chicago: University of Chicago Press.
- Para los retornos: Òscar Jordà, Katharina Knoll, Dmitry Kuvshinov, Moritz Schularick y Alan M. Taylor. 2019. «The Rate of Return on Everything, 1870–2015». *Quarterly Journal of Economics* 134(3): 1225–1298.

**Uso:** [registro de la pregunta 9](../../../docs/registro-bonos-internacionales.md). No es una entrada del motor ni de los fondos.
