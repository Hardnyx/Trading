# Trading · lo que falta

El [plan por resultados de validación predictiva](plan-validacion-predictiva.md), revisado el 8-nov-2026 UTC, establece la ruta crítica y la siguiente entrega. Este backlog conserva el detalle técnico: antes de elegir una tarea, vincularla con un hito y comprobar que elimina un bloqueo de esa ruta.

Backlog actualizado el 29 de octubre de 2026 para el motor 0.35.0, corte de
precios examinado del 28-oct, 260 instrumentos (160 acciones, 100 ETF).
Consultar las pruebas y los cierres en `docs/estado-validacion.md`. Cero
incidencias publicadas o pruebas de software aprobadas no acreditan datos
conciliados ni validez predictiva: BKNG volvió a mezclar bases tras su split
en 0.17.0 sin generar una incidencia. La protección se restaura en 0.18.0.
Este archivo lista **solo lo que falta**. Para el funcionamiento, consultar
`README.md` y `docs/`.
El 26-dic-2026 se cerró el antiguo punto 16 (calendario bursátil) y se
actualizó el de flujos.

## Cómo usar y mantener este archivo

- Antes de trabajar, elige por prioridad (P0 → P2) y comprueba que el
  bloqueo indicado no siga vigente. Dentro de cada prioridad, sigue las
  dependencias y la próxima entrega del plan por resultados.
- Cada punto tiene evidencia y criterio de terminado. No lo marques como
  cerrado sin cumplir ese criterio con datos del corte vigente.
- Al cerrarlo, bórralo de aquí y registra el resultado en
  `docs/estado-validacion.md` y actualiza el hito, fecha, evidencia, pruebas
  y commit en `docs/plan-validacion-predictiva.md`. Si descubres un pendiente
  nuevo, añádelo con su evidencia y dependencia.
- Regla del proyecto: nada se promueve a producción por complejidad. Hace
  falta evidencia prospectiva con información conocida al corte.

## P0 · Bloquean decisiones fiables

### 1. Crecimiento de BPA sin calibrar (el que ordena las acciones)
- **Evidencia:** 160 acciones comparten 33 combinaciones de supuestos de
  crecimiento y múltiplo (36 con 5 %/19×, 30 con 6 %/22×…). Tras la 0.17.0,
  el crecimiento es el principal motor de las anclas. No hay consenso: 0
  activos con `analyst_estimates`; FMP figura como `private_required`.
- **Bloqueo del consenso privado:** licencia y entorno autorizado. La
  historia pública SEC puede prepararse sin esa licencia; no asumir nuevas
  suscripciones ni publicar datos privados.
- **Avance en 0.19.0:** se conservan hasta doce años de BPA anual y sus
  versiones presentadas, sin consultas SEC adicionales. Hay un candidato
  contraído hacia un prior y un contraste secuencial frente a referencias,
  con bandas calculadas solo con errores conocidos en cada origen. Se
  identifican la convención del catálogo, las ediciones y el consenso.
- **Avance en 0.25.0:** el retorno por bloques ya no se usa como esperanza
  directa. Es una señal: equilibrio CAPM más alfa = IC × volatilidad
  residual × puntuación, neutral frente a SPY. Con IC 0,05 declarado, la
  dispersión entre acciones baja de 2,6 a 1,5 pp. El IC es una convención:
  requiere señales individuales selladas y resultados posteriores; los
  sellos agregados de cartera no identifican ese coeficiente.
- **Falta:** vintages originales verificados y evidencia prospectiva. La
  reconstrucción desde companyfacts actual no certifica lo conocido entonces;
  el candidato y sus bandas no se promueven por generar un error histórico.
  También falta normalización de beneficios, cobertura de pérdidas y
  validación del crecimiento al horizonte de inversión, no solo anual.
- **Contraste en 0.33.0:** proxy de señal con BPA anual presentado y precios
  ajustados, 36 orígenes mensuales a 252 sesiones: IC medio 0,037, intervalo
  por bloques [−0,082; 0,082]. No es la señal TTM exacta ni acredita vintages
  o universo histórico. Falta esa reconstrucción completa y el contraste
  prospectivo; no se cambia el IC por el punto estimado del proxy. La
  decisión incluye desde ahora un modelo con IC cero.
- **Contraste TTM en 0.35.0:** 160 respuestas SEC, fórmula de valoración
  actual, dividendos por origen y lag de un día para informes sin hora.
  IC de rangos anual 0,087 en 36 orígenes mensuales, banda descriptiva
  [0,027; 0,134], pero solo tres orígenes anuales sin solapamiento. Frente
  a BPA/precio, diferencia 0,022, banda [−0,070; 0,100]: no se resuelve
  valor incremental. El catálogo y universo siguen siendo actuales; no se
  acredita vintage original, el ancla completa ni un IC calibrado. Falta
  evaluar score/confianza/exposición de la señal completa, además
  de validar el nivel de crecimiento y retorno del benchmark. Véase
  `auditoria-senal-ttm-0.35.md`. No se promueven parámetros.
- **Registro prospectivo incorporado:** primera emisión mensual, señal y
  ancla completas, referencia con IC cero, BPA/precio y ancla SPY. Se
  conservan datos y código por cohorte, se verifica la primera publicación
  Git y se esperan 21/63/252 sesiones sin sustituir sellos o resultados.
  Falta acumular y evaluar resultados maduros; no valida el IC ni el nivel
  de las anclas. Véase `validacion-prospectiva-senales.md`.
- **Terminado cuando:** cada ancla de crecimiento indica su fuente y vintage,
  y existe un error de previsión medido fuera de muestra.

### 2. ETF sin ancla: internacionales, sectoriales con poca cobertura y gastos
- **Avance en 0.22.0:** 15 ETF de renta variable de EE. UU. con holdings
  fechadas de 120 días o menos y al menos 70% del peso en constituyentes con
  ancla obtienen un ancla compuesta (SPY, QQQ, DIA, XLK, VUG, QUAL, VIG,
  DGRO, SCHD…). SPY deja de ser solo comparador.
- **Avance en 0.29.0:** los gastos netos que publica TickerInside junto a
  los holdings se descuentan del ancla compuesta, fechados con esa misma
  observación. EFA y EEM obtienen un ancla por rendimiento de beneficios
  (P/E fechado del emisor + inflación implícita, contraído al prior, neto
  de gastos).
- **Avance en 0.31.0:** ACWX, IJH e IJR toman el mismo ancla, con URLs del
  catálogo oficial de iShares.
- **Avance en 0.33.0:** VTI obtiene un P/E y gastos oficiales de Vanguard,
  con fechas e identidad comprobadas. Usa el mismo bloque de rendimiento de
  beneficios, sin rebajar cobertura ni inventar la distribución de holdings
  ausentes. El colector lo añade en las capturas nuevas.
- **Desde 0.32.0 el mandato por defecto es solo EE. UU.:** lo internacional
  queda fuera de las compras salvo que el usuario elija «global».
- **Falta (para un mandato global):** los fondos país (EWJ, EWZ, INDA, MCHI…) siguen en observación
  hasta tener un límite por riesgo país: el bloque de beneficios daría
  anclas altas a mercados baratos por riesgo político, de gobierno o de
  divisa. IWM queda fuera porque el P/E del emisor excluye a las empresas con
  pérdidas, cerca del 40% del Russell 2000. VEA, VWO y VXUS no son iShares.
  El 24-dic-2026, 21 de los 32 fondos de EE. UU. con composición vigente
  quedan bajo el 70 %: VTI se compra igual por su P/E, y los otros 20 no se
  pueden comprar, de IWM, con un 0 %, a XLY, con un 69,9 %. Los 11 que lo
  pasan van de XLE, con un 70,6 %, y SPY, con un 71,3 %, a DIA, con un
  90,6 %. El margen es pequeño: en 2 de los 38 días sellados con esta
  versión del motor, SPY bajó del 70 % porque 24 activos llegaron con el
  cierre de la víspera (pendiente 17), y los otros 36 se movió entre un
  70,9 % y un 72,1 % ([censo](auditorias/censo-elegibles-2026-12-24.json)).
  El 24-dic le sobraban 1,3 puntos: basta que pierda su pronóstico una de
  las 10 acciones que pesan más que eso en SPY, de AAPL a MU, para que el
  motor no pueda comprarlo. Los gastos provienen de un
  agregador, no del folleto. El bloque de beneficios no distingue
  crecimiento ni ciclo de márgenes por región. La banda supone errores
  perfectamente correlacionados entre constituyentes; falta medir su
  diversificación. El umbral de 70% es operativo.
- **P/E de Vanguard sin lecturas nuevas (28-dic-2026):** la misma ficha trae
  el P/E de los 16 fondos de acciones de Vanguard, fechado al cierre de mes.
  El de VTI, 22,0, es el 22,04 que el motor lee de la página para asesores,
  redondeado. Entre ellos están 8 de los fondos de acciones sin composición
  del pendiente 18 (VT, VV, VO, VB, VBR, VOE, VOT y VBK), que podrían tomar
  la misma ancla que VTI. La página no dice cómo trata a las empresas con
  pérdidas, que es por lo que IWM queda fuera, y VT es global. Usarlo es un
  cambio de universo para después de la activación, con su auditoría de
  entradas congeladas ([ficha](auditorias/paginas-vanguard-2026-12-24.json)).
- **P/E de iShares sin lecturas nuevas (28-dic-2026):** el lector de
  valoración del motor acepta las fichas de 31 fondos de acciones de iShares
  que el refresco ya lee para los repartos, con el P/E y el gasto del
  23-dic. Hoy usa 5, que son esas mismas páginas (ACWX, EEM, EFA, IJH e
  IJR), y el primer mercado con su P/E del 23-dic, el publicado el 25-dic a
  las 02:01 UTC, trae las mismas cifras que las copias. De los otros 26, el
  24-dic el motor no podía comprar 9 de EE. UU. por falta de retorno
  esperado. 8 tomarían con su P/E la misma ancla que VTI, IJH e IJR: ITOT,
  IWB, IWD e IWF, sin composición, que compartirían con IJH e IJR el 20 % de
  emisor desconocido (pendiente 18), e IBB, MTUM, SOXX y USMV, con menos del
  70 % de su composición con pronóstico propio. El noveno es IWM: el P/E de
  iShares deja fuera a las empresas con pérdidas, y no se sabe cuánto pesan
  en los otros 8. DGRO y QUAL ya tienen ancla por su composición, y los
  otros 15 son internacionales o globales, fuera del mandato por defecto.
  Usarlos es un cambio de universo para después de la activación, con su
  auditoría de entradas congeladas
  ([fichas de iShares](auditorias/paginas-ishares-2026-12-24.json)).
- **Qué haría el motor con ese P/E (28-dic-2026, mercado sellado del
  24-dic):** a las entradas congeladas de la propuesta sellada ese día se
  añadieron las 25 lecturas que el motor no usa, todas menos la de IWM. La
  petición de la sellada estudiaría 6 (IBB, ITOT, IWB, IWD, MTUM y USMV),
  que en su muestra ocupan el lugar de 6 acciones (C, GOOGL, HON, INTU, TGT
  y UNH); IWF y SOXX serían comprables, pero quedan fuera de la muestra. La
  de la web estudiaría los 8. Con su P/E, sus anclas van del 5,25 % de SOXX
  al 6,10 % de IWD, por debajo del 6,22 % de SPY, y las de los fondos que
  ya estudiaba no cambian: DGRO y QUAL conservan la de su composición, y
  los 15 internacionales y globales siguen fuera del mandato. La sellada
  sale igual con su semilla y con dos de las otras tres de la auditoría de
  convergencia; con la otra, AGG sustituye a LQD, un 35 %, en una cartera
  que ninguna de las cuatro da sin las lecturas. La de la web sale igual.
  Con las lecturas, ninguna de las cinco corridas compra uno de esos fondos
  ([auditoría](auditorias/valoracion-anadida-2026-12-24.json)). Mide lo que
  el motor haría con esas cifras ese día, no si sus anclas pronostican
  retornos; usarlas sigue siendo un cambio de universo para después de la
  activación.
- **Qué haría el motor con el P/E de Vanguard (28-dic-2026, mismo
  mercado):** con la misma auditoría se añadieron las 15 lecturas de las
  fichas de Vanguard de fondos de acciones que el motor no tiene; el de VTI
  ya lo lee de la página para asesores. Las dos peticiones estudiarían 9
  fondos de EE. UU. que no podían comprar: los 7 de Vanguard sin
  composición del pendiente 18 (VB, VBK, VBR, VO, VOE, VOT y VV), y VNQ y
  VTV, con menos del 70 % de su composición con pronóstico propio. En la
  muestra de la sellada ocupan el lugar de 8 acciones y de XLE. Sus anclas
  van del 5,55 % de VOT al 7,52 % de VBR: 6 pasan el 6,22 % de SPY, y VBR y
  VOE, con un 7,52 y un 7,27 %, también el 7,00 % de IJR, la más alta que
  el motor estudiaba. VIG y VUG conservan la de su composición, y VEA, VT,
  VWO y VXUS siguen fuera del mandato. La sellada sale igual con su semilla
  y con otra de las tres de la auditoría de convergencia; con la tercera,
  AGG sustituye a LQD, un 35 %, y con la cuarta cambia un 70 %, a AGG 35 %,
  LQD 25 %, VTI 20 %, VB 10 %, VBK 5 % y efectivo 5 %. Es la única de las
  cinco corridas con las lecturas que compra fondos añadidos, los dos sin
  composición, que el motor cuenta como emisor desconocido. La de la web
  sale igual
  ([auditoría](auditorias/valoracion-anadida-vanguard-2026-12-24.json)). La
  ficha no dice cómo trata a las empresas con pérdidas, que es por lo que
  IWM queda fuera, y VB, VBK y VBR son de empresas pequeñas, como IWM; y el
  bloque de beneficios da las anclas más altas a los fondos de valor, VBR y
  VOE, sin distinguir si están baratos por su riesgo. Mide lo que el motor
  haría con esas cifras ese día, no si sus anclas pronostican retornos.
- **Terminado cuando:** todo ETF de renta variable comprable tiene ancla con
  fuente y fecha, neta de gastos, o queda en observación con el motivo.

### 3. Renta fija de alto rendimiento, emergente e inflación sin modelo
- **Avance en 0.23.0:** AGG, LQD e IGSB tienen perfil oficial fechado y un
  ancla: TIR − gastos − pérdida esperada de crédito (convención: 0,25%/año
  corporativo IG y 0,08% AGG). Un choque de diferencial por escenario, con
  beta por fondo, se suma al de tasas.
- **Avance en 0.29.0:** HYG (pérdida esperada 2%/año, beta de diferencial
  3) y EMB (0,75%, beta 1,5) tienen perfil del emisor y ancla. TIP usa su
  rendimiento real publicado más la inflación implícita a 10 años; sus
  escenarios mueven la tasa real (tasa − inflación) y la inflación realizada
  se devenga al principal.
- **Falta:** JNK, BKLN, BND, VCIT, VCSH, BIL, VGSH, VGIT y VGLT no son
  iShares y no tienen perfil; MUB es de iShares y tampoco lo tiene en el
  mercado, aunque su ficha lo trae.
  Las convenciones de pérdida, beta, ampliación en recesión y cambio de
  inflación no están calibradas con historia de diferenciales, impagos e
  inflación. Los saltos de tasas de HYG y TIP usan la misma regla que los
  Treasuries.
- **Censo (27-dic-2026, mercado sellado del 24-dic):** sin perfil, el motor
  no tiene retorno esperado para BIL, VGSH, VGIT, VGLT, BND, VCIT, VCSH, MUB,
  JNK ni BKLN y no puede comprarlos; EMB y BNDX quedan fuera del mandato por
  defecto. Los fondos de bonos que puede comprar son los 11 de iShares con
  perfil: SGOV, SHV, SHY, IEI, IEF, TLT, TIP, AGG, LQD, IGSB y HYG. La
  propuesta por defecto de la web, que solo compra fondos, estudia esos 11 y
  los 14 de acciones que se pueden comprar: los 25 fondos comprables
  ([censo](auditorias/censo-elegibles-2026-12-24.json)).
- **Perfiles vencidos (28-dic-2026):** cuando el perfil de un fondo del
  Tesoro pasa de 45 días, el motor toma como su TIR la tasa a dos años si es
  SHY y la de treinta años si es cualquier otro, y conserva la duración
  vieja: a SGOV, SHV, IEI o IEF les daría el rendimiento de un bono a 30
  años. Un fondo de crédito o de inflación con el perfil vencido se queda sin
  precio. En los 136 mercados diarios archivados entre el 24-oct y el 27-dic
  no pasó nunca: el perfil más viejo tenía 4 días. En los 26 cortes de
  desarrollo, con 101 perfiles, pasó tres veces. IEI el 30-sep-2025, a los 47
  días: tomó un 4,77 % cuando su propia TIR era un 3,83 % y la de cinco años,
  un 3,76 %, y la decisión archivada lo compró con un 15 % de la cartera. IEF
  (48 días, 31-dic-2025) y SHV (46 días, 31-mar-2026) no se compraron.
  Repetidas con otra semilla, y con el fondo sin precio o con su propia TIR,
  esas decisiones cambian sin una dirección: el 30-sep-2025, con su propia
  TIR, IEI pasa del 15 al 25 %; sin precio, el motor se queda en efectivo, y
  con la otra semilla el motor publicado no compra IEI. Solo el 31-dic-2025
  dar a IEF su propia TIR deja igual las dos decisiones. El efecto del defecto
  no se separa del ruido de la búsqueda. H4.2 y H5 no lo encuentran: la
  historia 1966–2022 fecha cada perfil en su decisión. Corregirlo cambia
  `research-model.mjs`, que no se toca hasta la activación; después será un
  cambio de modelo, con su cohorte
  ([auditoría](auditorias/perfiles-bonos-vencidos-2026-12-28.json),
  [decisiones repetidas](auditorias/perfiles-bonos-vencidos-decisiones-2026-12-28.json)).
- **Fuente de Vanguard (28-dic-2026):** la página pública de cada uno de los
  seis fondos de bonos de Vanguard sin perfil (BND, VCIT, VCSH, VGIT, VGLT y
  VGSH) carga un archivo con su TIR y su duración al cierre del mes, con
  fecha, además de la rentabilidad SEC y el gasto. Se leyó una vez cada página
  y cada archivo, con al menos 2 segundos entre lecturas; robots.txt lo
  permite y solo se guardan sus SHA-256. El 28-dic, la última TIR era la del
  30-nov. Frente a la curva del Tesoro de ese día, leída al vencimiento medio
  de cada fondo con la regla de la historia 1966–2022, las TIR de VGSH, VGIT y
  VGLT difieren entre −1,4 y 2,4 puntos básicos, y las de BND, VCIT y VCSH
  quedan 46, 106 y 76 puntos por encima, cerca del diferencial ajustado por
  opciones que publica Vanguard (33, 101 y 71). Si el motor leyera hoy esos
  perfiles, trataría a los seis como fondos del Tesoro: a BND, VCIT y VCSH no
  les restaría pérdida esperada ni les aplicaría saltos de diferencial, y
  desde el 15-ene-2027, si no llega la cifra de diciembre, les daría a los
  seis la tasa a 30 años. Usarlos exige un colector, convenciones de crédito,
  una regla para cifras mensuales y corregir la de perfiles vencidos: es un
  cambio de universo y de modelo para después de la activación
  ([sondeo](auditorias/perfiles-vanguard-2026-12-28.json)).
- **Sin lecturas nuevas (28-dic-2026):** la ficha que el refresco ya lee
  para los repartos trae también la TIR, la duración y el vencimiento medio
  de los 7 fondos de bonos de Vanguard, los seis y BNDX, con la fecha del
  cierre de mes, redondeados a una décima. Las 18 cifras de los seis son
  las del archivo de producto, redondeadas. Un colector podría tomarlas de
  la ficha sin peticiones nuevas, con hasta 5 puntos básicos de redondeo en
  la TIR, o del archivo, con una lectura más por fondo y todos sus decimales
  ([ficha](auditorias/paginas-vanguard-2026-12-24.json)).
- **MUB (28-dic-2026):** su ficha, que el refresco ya lee para los repartos,
  la acepta el lector de perfiles del motor, `bond_profiles.parse_profile`:
  TIR media del 4,34 %, duración de 7,16 años y gasto del 0,05 %, del
  23-dic, la víspera de la copia. El motor no tiene convención de crédito
  para MUB: si leyera ese perfil, la trataría como un fondo del Tesoro, sin
  pérdida esperada ni saltos de diferencial. Es deuda municipal: su TIR no
  se compara con la de un bono gravado sin saber la fiscalidad de quien
  invierte. Usarla es un cambio de universo y de modelo para después de la
  activación ([fichas de iShares](auditorias/paginas-ishares-2026-12-24.json)).
- **Qué haría el motor con esos perfiles (28-dic-2026, mercado sellado del
  24-dic):** a las entradas congeladas de la propuesta sellada ese día se
  añadieron los perfiles que traen esas fichas: los de los siete fondos de
  bonos de Vanguard y el de MUB. Antes de correr se fijaron dos variantes:
  el motor tal como es, que trata como fondo del Tesoro a todo fondo de
  bonos sin convención de crédito, y con la convención del fondo de iShares
  que sigue un índice del mismo tipo (BND como AGG, VCIT como LQD y VCSH
  como IGSB). BNDX sigue fuera del mandato; los otros siete entran a estudio
  en las dos peticiones, y en la propuesta sellada sacan de la muestra a
  siete acciones (C, GOOGL, HON, INTU, MSFT, TGT y UNH); en la de la web no
  sale nada. Tal como es, el motor ancla VCIT en un 5,87 % y VCSH en un
  5,47 %, por encima de LQD (5,70 %) e IGSB (5,37 %); como su pérdida
  esperada y su sensibilidad al diferencial son cero, el estrés de crédito
  con que el motor pone a prueba sus candidatas no les cambia nada, y los
  compra: la propuesta sellada cambia con las cuatro semillas, entre el 60 %
  y el 70 % de la cartera, en tres carteras distintas, todas con VCSH y con
  retornos esperados del 4,8 % al 5,8 %; la de la web pasa a LQD 35 %, VCIT
  35 %, VCSH 25 % y efectivo 5 %. Con las convenciones, VCIT queda en un
  5,62 % y VCSH en un 5,22 %, por debajo de LQD e IGSB, y el motor los
  compra igual: las cuatro semillas dan IGSB 35 %, SHY 35 %, VCSH 25 % y
  efectivo 5 %, sin acciones, con un retorno esperado del 4,7 % y una
  probabilidad de cerrar el año con pérdidas del 2,8 %, frente al 5,6 % y el
  23,7 % de la sellada; la web da IGSB 35 %, LQD 35 %, VCIT 25 % y efectivo
  5 %. En 7 de las 10 corridas con perfiles, un fondo de Vanguard y su
  análogo de iShares suman más que el tope del 35 % por fondo: un 60 % o un
  70 %. La regla que impide tener a la vez dos fondos casi iguales solo
  actúa con una correlación de más de 0,95, y la que el motor mide con sus
  precios diarios es de 0,77 entre IGSB y VCSH y de 0,86 entre LQD y VCIT.
  BND, MUB, VGIT y VGSH no entran en ninguna cartera; VGLT, con un 5 % en
  una. Mide lo que el motor haría con esas cifras ese día, no si sus anclas
  pronostican retornos. Antes de usarlas faltan convenciones de crédito para
  BND, VCIT y VCSH, una regla que cuente como una sola exposición a dos
  fondos con los mismos bonos y decidir qué hacer con MUB: es un cambio de
  universo y de modelo para después de la activación
  ([auditoría](auditorias/perfiles-anadidos-2026-12-24.json)).
- **Terminado cuando:** cada fondo de renta fija comprable separa carry,
  efecto de tasas, diferencial y pérdida esperada con fuente y fecha, y las
  convenciones se contrastan con historia de diferenciales e impagos.

### 4. Validación prospectiva sin observaciones maduras
- **Evidencia al corte examinado:** registro diario de referencias
  estadísticas con 3 sesiones selladas y 2 puntuadas (520 activo-días).
  No replica el centro,
  EWMA ni los límites exactos del simulador: falta validar también esa
  distribución y el CVaR de cartera. Pronósticos a 12 meses: 4 sellados y
  0 vencidos. Eventos verificados: 0.
- **Avance 0.34.0:** registro del núcleo exacto 1.0.0 a 1/5/21 sesiones,
  con origen futuro, cestas conjuntas y puntuación CRPS/QLIKE/cobertura/ES
  frente a EWMA. No se reutilizan cohortes anteriores como evidencia de la
  nueva ley de precios. Hay dos sellos y ninguna observación madura del núcleo
  nuevo a 1/5/21 sesiones.
- **Contraste 0.35.0:** reconstrucción cronológica del fallback frente a
  EWMA plano y dinámico. La cesta actual tiene 38 intervalos mensuales no
  superpuestos y dos excepciones; no hay superioridad resuelta en CRPS ni
  suficiente cola para validar ES. No acredita anclas, vintages o CVaR anual.
- **Falta:** acumular resultados, intervalos de cobertura/ES y decisiones
  mensuales predeterminadas; contrastar por subperiodo y con referencias.
  El seguimiento operativo ya conserva cobertura y QLIKE acumulados,
  diagnósticos por serie y revisiones mensuales con ajuste por multiplicidad,
  advertencias visibles y una regla de retirada/recalibración documentada
  en `revision-operativa-validacion.md`. Falta evidencia madura para aplicar
  esa regla y calibrar el riesgo, especialmente ES. Una prueba que no
  rechace con poca muestra no acredita adecuación.
- **Terminado cuando:** haya precisión y evidencia fuera de muestra suficiente
  para cada afirmación, con comparación frente a EWMA y decisión documentada.
  Veinte orígenes no superpuestos y 500 observaciones solo habilitan revisión
  diagnóstica. La ventaja de asignación requiere resultados de cartera netos
  maduros frente a mantener y referencias pasivas bajo el mismo mandato.
- **Medido con historia reconstruida (24-dic-2026):** la propuesta por
  defecto de la web, seguida entre 1966 y 2022, no gana a la mezcla del fondo
  y empata a igual riesgo ([resultado](resultados-economicos-integrales.md)).
  La página lo dice junto a la propuesta desde el 25-dic-2026.
- **Cuenta histórica de señal incorporada (v2):** 48 revisiones con seis cuentas,
  costes base/triples, NAV y composiciones diarios e interrupción ante
  resultados ausentes. USD 141.394 frente a USD 139.741 de BPA/precio sobre
  USD 100.000 iniciales, ventaja sin resolver. La regla es una manga de
  señal bruta al 35%, no el optimizador. Falta la cuenta histórica del
  motor completo: holdings del benchmark para CAPM/IC, perfiles de bonos y
  ETF, calidad/confianza, universo y operaciones corporativas originales,
  más integrar los periodos macro recuperados. No se rellena con datos
  actuales ni se acredita la cartera.
  Véase `auditoria-cuenta-historica-0.35.md`.
- **Recuperación histórica medida (30-oct):** 768/768 combinaciones ALFRED,
  16 series y 48 cortes, verificadas desde sus bytes originales. Se conservan
  30 documentos SPY, incluidos veinte XML N-PORT. Hay holdings previas con
  edad admisible en 26 cortes; otros 22 exceden los 120 días vigentes. Ningún
  XML aporta tickers explícitos: falta un mapa histórico verificable desde
  CUSIP a instrumentos/precios, sin inferirlo del catálogo actual. La matriz
  `data/historical/provider-inputs-v1/readiness.json` mantiene bloqueado el
  motor completo. Recuperar datos no acredita capacidad predictiva.
  También siguen pendientes perfiles de bonos/ETF y calidad contable completa.
  Véase `fuentes-historicas.md`.

## P1 · Modelo frente al documento técnico (`docs/modelo-estocastico-eventos.md`)

5. **GJR sobre residuos factoriales (§4, Fase 1).** En producción se estima
   sobre retornos totales; el GJR residual solo existe en investigación
   (`multifactor_research.py`). 20 de 260 activos aceptados; 65 ajustes con ν
   en el borde (4,0) y 21 con persistencia ≥ 0,99. Falta promover el residual
   con la misma regla walk-forward y reestimar los ajustes en el borde.
6. **Modelo factorial dinámico (§7, Fase 3).** En el navegador solo están SPY
   y el proxy sectorial. Faltan factores de tasas, crédito y USD en B_t;
   volatilidades por factor Σ_f; DCC regularizado y comparado con la matriz
   simple.
7. **Dependencia de cola conjunta.** La simulación usa cópula gaussiana. La
   t bivariante y las coexcedencias solo están en investigación
   (`joint_tail_research.py`). Falta validarlas fuera de muestra e
   integrarlas sin doble conteo.
8. **Saltos condicionales p_{i,t} (§6, Fase 4).** No implementados; solo
   queda el Merton legado como comparador. Falta un procedimiento de
   identificación y un diagnóstico de doble conteo frente a GJR-t.
9. **Eventos y GARCH-X (§5, Fase 2).** `data/events/verified.json` está
   vacío y no hay consenso macro previo al dato. Bloqueado por datos. Falta
   una fuente de consenso con timestamp y la prueba incremental en holdout.
10. **Oro.** DFII10 y DTWEXBGS se añaden al colector en 0.33.0. El candidato
    con cambios rezagados de tasa real y dólar empeora el MSE frente a una
    media histórica en 34 orígenes (R² fuera de muestra −0,057); queda en
    sombra. Falta un ancla económica y contraste de la señal exacta. No se
    habilitan compras con un retorno genérico ni se adopta inflación menos
    gastos como esperanza validada.
11. **Regímenes macro.** Desde 0.23.0 se aplican centrados: añaden
    dispersión y colas, pero no mueven el retorno esperado. Desde 0.29.0 la
    probabilidad de recesión sale de la curva al corte (probit de la Fed de
    Nueva York sobre 10A − 3M; 13% al 27-oct). Falta: las de inflación y
    expansión siguen proporcionales a una convención; las magnitudes siguen
    fijas a mano. También falta contrastar la dispersión generada con la
    historia.
12. **Convenciones sin calibrar.** La vida media de 10 años del re-rating,
    el prior del 6 % y la confianza subjetiva por empresa. Faltaba medir su
    error con vintages, o al menos mostrar la sensibilidad de la propuesta a
    cada una.
    **Medida (27-dic-2026, entradas congeladas):** las tres llegan también a
    los fondos de acciones, cuya ancla sale de las de sus acciones. Con
    [`convention_sensitivity_audit.mjs`](../scripts/convention_sensitivity_audit.mjs)
    se movió cada una sola, para todos los activos, sobre la propuesta
    sellada del 24-dic, con su semilla y su búsqueda: el prior al 4 %, 5 %,
    7 % y 8 %, la confianza a 0,4, 0,5, 0,7 y 0,8, y la vida media a 5, 7,
    14 y 20 años, rejilla fijada antes de correr. La sellada (LQD 35 %,
    SPY 35 %, IGSB 25 % y efectivo 5 %) cambia en 8 de los 12 casos: en 7
    pasa a IGSB 35 %, TIP 35 %, SHV 25 % y efectivo 5 %, la sellada el 21 y
    el 23-dic, un cambio del 70 %, y con la vida media de 5 años cambia un
    45 %, a siete posiciones.
    No responde en un solo sentido: con el prior al 8 %, que sube el ancla
    de SPY del 6,22 % al 7,42 %, la propuesta deja SPY, igual que con el
    4 %, que la baja al 5,02 %. Lo que cambia en los 12 casos es la muestra:
    entre 2 y 7 de los 40 activos que el motor estudia ese día. La de la
    web sale igual en los 12
    ([auditoría](auditorias/sensibilidad-convenciones-2026-12-24.json)).
    Con las otras tres semillas de la auditoría de convergencia, 7 de esos
    8 cambios se repiten con las cuatro, y en 20 de sus 28 corridas sale
    IGSB, TIP y SHV; el de la confianza en 0,4 se repite con tres. El prior
    al 7 % y la vida media de 14 años, que no la cambiaban, la cambian con
    alguna de las otras
    ([semillas](auditorias/semillas-supuestos-2026-12-24.json)).
    En los dos cierres de mes sellados con esta versión (véase el pendiente
    22), el 30-oct, en que las cuatro semillas dan la sellada sin mover
    nada, la cambian con su semilla 7 de los 12, y 4 con las cuatro: el
    prior al 4 %, a IGSB 35 %, SGOV 35 %, TIP 25 % y efectivo 5 %, y la
    confianza en 0,7 u 0,8 y la vida media de 5 años, que ponen TIP en vez
    de IGSB. El 30-nov, en que las otras semillas ya dan otra cartera sin
    mover nada, solo la cambian con las cuatro, cada una frente a su
    corrida sin cambios, el prior al 4 % o 5 % y la vida media de 5 años,
    las tres a esa cartera de IGSB, SGOV y TIP. La de la web, con una
    semilla, sale igual con los 12 los dos días
    ([30-oct](auditorias/semillas-supuestos-2026-10-30.json),
    [30-nov](auditorias/semillas-supuestos-2026-11-30.json)).
    **Falta:** medir el error de cada convención con datos fechados.
13. **Acciones con BPA negativo sin valoración.** INTC, GILD, APD, CRWD,
    TEAM y NET quedan excluidas. Falta una ruta por ventas, margen objetivo y
    dilución con su incertidumbre.

## P1 · Datos

14. **V y FCX sin BPA; BKNG y CRWD sin base de split conciliada; WEC con informe posterior.**
    La recuperación desde el iXBRL original corre, pero no obtiene BPA.
    Hipótesis sin confirmar: BPA por clase de acción con dimensiones (Visa) o
    conceptos no estándar. BKNG (25:1) y CRWD (4:1) quedan bloqueadas aunque
    falte beneficio neto; recuperar componentes reexpresados antes de
    rehabilitarlas. Requiere
    acceso a la SEC con el `SEC_USER_AGENT` del proyecto.
    **Decisión del propietario (27-dic-2026):** V se mantiene como está; no se
    intentará en enero leer su BPA por clase de acción. En la captura ensayada
    del 31-dic queda excluida con «Sin BPA publicado positivo y supuestos
    comparables al corte», igual que FCX y HON.
15. **HON:** acciones declaradas 633,7 M (31-mar-2026) → 316,9 M
    (30-jun-2026), frente a un ajuste del proveedor de 0,9535. Falta un
    documento que lo explique antes de tratarlo como contrasplit.
    **Avance 26-dic-2026:** su BPA de 12 meses (14,78) sumaba el anual 2025
    del 10-K, en la base anterior (7,36; 642 M de acciones implícitas), a
    nueve meses que los 10-Q reexpresaron en la nueva (22,46 − 15,04;
    322 M). Desde el 26-dic el colector lo aparta como `eps_unverified` y no
    lo valora ([auditoría](auditorias/base-por-accion-2026-12-26.json)).
    Volverá a valorarse con el 10-K de 2026, cuyo anual ya estará en la
    nueva base. Sigue faltando el documento para tratar el evento como
    contrasplit. Desde el mismo día la regla cubre también las 15 acciones
    sin acciones de portada en la ventana (varias clases: GOOGL, META, V,
    MA…), con las acciones implícitas; hoy no bloquea ninguna.
17. **Precios de fuente única.** Yahoo es un endpoint no oficial y no hay
    otro proveedor. Desde el 24-dic-2026, la «segunda fuente» de los
    cierres de v3 es la historia que archiva la captura de fin de mes
    siguiente: otra observación de Yahoo, no otro proveedor
    ([protocolo](protocolo-confirmacion-integral-v3.md)). Cubre un cierre
    que la foto diaria no publicó, no un error ni una caída de Yahoo: si
    Yahoo cambia su respuesta o deja de servirla, no hay precios ni
    capturas. Falta un segundo proveedor y su conciliación.
    **Evidencia (27-dic-2026):** las fichas de producto de iShares que el
    refresco ya descarga para los repartos traen el cierre oficial del
    fondo («Closing Price», con su fecha) y el NAV. En las 34 guardadas el
    24-dic, el cierre del 23-dic coincide al céntimo con el de Yahoo en los
    34 fondos. La ficha de SPY de State Street, guardada el 13-dic, trae
    también el cierre oficial de la bolsa principal: 703,50 $ el 10-dic,
    el mismo que Yahoo, con unos días de retraso. Las fichas no
    se guardan en el repositorio, solo su huella, así que su lectura no se
    puede repetir desde Git. El 28-dic se archivó lo que se leyó en esas 34
    copias, guardadas entre las 20:37 y las 20:39 UTC, con sus huellas: los
    34 cierres coinciden también con los que el archivo diario publicó
    primero, que son los de la cuenta de v3
    ([fichas de iShares](auditorias/paginas-ishares-2026-12-24.json)).
    **Cierres de la víspera (medido el 27-dic-2026):** de los 100 mercados
    publicados del 27-oct al 27-dic, 3 traían activos con el cierre de la
    sesión anterior y no el del día, sin ningún error: 24 activos el 19-nov,
    TEAM el 3-dic y los mismos 24 el 17-dic. El 3-dic se publicó después
    otra versión completa; el 19-nov y el 17-dic fueron días sellados. Los
    24 son 14 acciones (META, ABBV, NOW, PANW, UBER, ANET, CRWD, WDAY, TEAM,
    DDOG, NET, DELL, HPE y PSX) y 10 fondos (XLC, XLRE, SGOV, QUAL, MTUM,
    DGRO, BNDX, INDA, KWEB y SPSM). El motor excluye un activo sin el cierre
    del día, así que esos dos días no pudo comprar SPY: con esas acciones
    fuera, solo el 67,2 % y el 65,8 % de su composición tenía pronóstico
    propio, menos del 70 % que pide su ancla (pendiente 2). Las dos
    propuestas selladas no llevan SPY, y 4 de los 5 cambios de un día a
    otro en que la cartera de la víspera ya no era admisible son la entrada
    y la salida de esos dos días; en el quinto, el 4-dic, HON salió de los
    40 activos que el motor estudia (pendiente 20)
    ([censo](auditorias/censo-elegibles-2026-12-24.json)). Las dos colecciones se hicieron por la noche en
    Nueva York, y la regla de entonces descartaba la barra del día mientras
    la hora fuera anterior al fin de sesión que Yahoo declara para cada
    símbolo, que Yahoo mueve a la sesión siguiente por la tarde. Desde el
    23-dic la regla usa la hora de Nueva York
    ([`6ac28fe9`](https://github.com/Hardnyx/Trading/commit/6ac28fe9)), y
    ninguno de los 13 mercados publicados después trae cierres de la
    víspera. Las respuestas de Yahoo no se guardan, así que esa causa no se
    puede comprobar del todo. El refresco sigue sin avisar cuando un activo
    llega sin el cierre del día, y la captura de fin de mes solo lo
    comprueba en SPY. Otras 3 veces retrocedió el mercado entero: se publicó
    uno con la sesión anterior a la del ya publicado, el 28-oct a las 00:14
    UTC (la del 26-oct tras la del 27-oct), el 16-dic a las 10:19 (la del
    14-dic tras la del 15-dic) y el 19-dic a las 02:30 (la del 17-dic tras
    la del 18-dic). Ningún sello usó esos mercados, y desde el 23-dic no ha
    vuelto a pasar.
    **Vanguard como segundo proveedor (28-dic-2026):** el archivo de
    producto de cada fondo de bonos de Vanguard leído para el pendiente 3
    trae también un año de cierres de mercado y de NAV. En sus 250 sesiones,
    del 29-dic-2025 al 24-dic-2026, los 1.500 cierres de los seis fondos
    coinciden con los que el refresco archivó de Yahoo: 1.466 al céntimo y
    29 en que Vanguard da medio céntimo y Yahoo lo redondea hacia arriba.
    Los otros 5 son del 8-dic-2026, y el error es del emisor: ese día su
    precio de mercado repite el del 7-dic en cinco fondos, mientras su NAV
    baja como el cierre de Yahoo. Vanguard tiene 23 de los 100 fondos, así
    que su archivo puede servir de segunda fuente para ellos, aunque también
    se queda quieto y la conciliación necesita su propia regla. No cubre las
    acciones ([conciliación](auditorias/cierres-vanguard-yahoo-2026-12-28.json)).
    **La ficha que ya lee el refresco (28-dic-2026):** la página pública de
    cada uno de los 23 fondos de Vanguard, que `issuer_page_distributions.py`
    lee para los repartos como mucho una vez al día, trae también el último
    cierre de mercado y el NAV, cada uno con su fecha. En las copias
    guardadas el 24-dic entre las 20:45 y las 20:46 UTC, después del cierre
    anticipado de ese día, los 23 cierres eran todavía los del 23-dic, y
    coincidían al céntimo con los del archivo semanal de Yahoo. Con los que
    el archivo diario publicó primero, que son los de la cuenta de v3,
    coincidían 22: para BNDX publicó 46,925 $, con medio céntimo, y la
    página da 46,93 $. La página solo trae el último cierre y un mes de NAV,
    21 sesiones, no de cierres, así que la comparación exige guardar el
    cierre en cada lectura; el archivo de producto solo hace falta para un
    año de historia ([ficha](auditorias/paginas-vanguard-2026-12-24.json)).
    **Hacer, después de la activación de v3**, porque toca el refresco:
    anotar en los errores del mercado cada activo sin el cierre del día y
    repetir su descarga antes de publicar, y no publicar un mercado con una
    sesión anterior a la del publicado. Además,
    guardar ese cierre y su fecha en cada lectura, sin peticiones nuevas, y
    comparar cada cierre de Yahoo con el del emisor cuando lo haya. Cubriría
    los fondos de iShares, de State Street y de Vanguard; no las acciones.
    No cambia la cuenta de v3, que
    solo puede usar otra fuente con una enmienda.
    **Terminado cuando:** un mes de lecturas diga cuántos cierres coinciden
    y cada diferencia tenga explicación.
18. **Holdings:** 49 de 100 ETF sin composición. Falta cobertura oficial del
    emisor y auditoría de clasificación sectorial.
    **Diagnóstico (27-dic-2026, mercado sellado del 24-dic):** de los 49, 26
    son de bonos, oro o plata, donde lo que cuenta no es la composición: los
    de bonos necesitan un perfil, que 11 no tienen (pendiente 3), y el oro
    (pendiente 10) y la plata no tienen ancla. Los otros 23 son de acciones:
    17 de EE. UU., 3 internacionales y 3 globales. Entraron en el universo sin entrar en la lista `EQUITY_ETFS`
    de [`etf_holdings.py`](../scripts/etf_holdings.py), que pide la
    composición de 51 fondos a TickerInside, una transcripción de los
    ficheros del emisor o del N-PORT de la SEC. Sin composición, de los 17
    de EE. UU. solo IJH e IJR se pueden comprar, porque tienen el P/E de
    iShares: el motor cuenta todo su peso como emisor desconocido, y juntos
    no pueden pasar del 20 % (el menor entre `maxPosition` y `maxGlobal`):
    con ese mercado, IJH al 20 % es admisible y al 25 % no, y lo mismo IJH e
    IJR juntos. Los otros 15 no tienen ningún retorno esperado y el motor no
    puede comprarlos, y los 6 internacionales y globales quedan fuera del
    mandato por defecto ([censo](auditorias/censo-elegibles-2026-12-24.json)). Un fondo con composición puede
    llegar al 35 %, si el 70 % de ella tiene pronóstico propio (pendiente 2).
    **Hacer, después de la activación de v3:** añadir esos 23 a la lista si
    la fuente los sirve, con una auditoría de entradas congeladas, porque
    cambia lo que el motor puede comprar. Las dos condiciones se cumplen
    desde el 28-dic-2026 (párrafos «Fuente» y «Qué haría el motor», más
    abajo): falta añadirlos después de la activación, con cohorte nueva.
    **Terminado cuando:** los 23 tengan composición fechada en el mercado,
    o se anote cuáles no la tienen en la fuente.
    **Caducidad (27-dic-2026, mercado sellado del 24-dic):** el motor solo
    usa la composición de un fondo si tiene como mucho 120 días en la fecha
    de información. 11 de los 51 fondos con composición la reciben del
    N-PORT de la SEC, que se hace público cada trimestre, 60 días después
    de cerrarlo, así que llega con entre unos 60 y 150 días. QQQ, RSP y
    SPLV conservan la de octubre: el proveedor sirve ahora la de su N-PORT,
    más antigua (el 27-dic, al 30-sep, 31-jul y 31-ago), y el refresco no
    acepta una fecha anterior a la guardada. Si no llega otra más reciente,
    la captura del 31-dic ya no usará la composición de SCHD; la del
    29-ene, tampoco la de KWEB, SMH, VEA, VTI, VTV y VUG; la del 26-feb,
    tampoco la de QQQ, RSP y SPLV; y la del 31-mar, tampoco la de VIG, VNQ,
    VWO y VXUS: 14 fondos. Solo cuatro cambian algo: SCHD, VUG, QQQ y VIG
    se quedan sin un retorno esperado fundamentado y salen de lo que el
    motor puede comprar. VTI se sigue valorando por su P/E, y los otros
    nueve ya estaban fuera, por el mandato limitado a EE. UU. o por
    composición insuficiente. Con los datos del 24-dic, la sellada sale
    igual con los 1, 7 y 10 primeros y cambia un 65 % con los 14; la de la
    web sale igual en los cuatro casos
    ([auditoría](auditorias/caducidad-composicion-2026-12-24.json)). Un
    N-PORT nuevo publicado antes de un corte devuelve la composición a su
    fondo. Es la regla del motor congelado y no se cambia antes de la
    activación: un límite que cubra el calendario del N-PORT sería un
    cambio de modelo, con cohorte nueva.
    **Fuente (28-dic-2026):** la fuente sirve la composición de los 23.
    Sus respuestas del 28-dic, pedidas una a una con 2 s de pausa entre
    las 06:28 y las 06:29 UTC, están
    [archivadas](auditorias/respuestas-composicion-2026-12-28/manifest.json)
    con su SHA-256, y las 23 pasan las reglas con que el recolector acepta
    una composición (`parse_fund`, que
    [`holdings_records.py`](../scripts/holdings_records.py) aplica a las
    archivadas). 13 la transcriben del emisor, al 23 o al 24-dic, y 10 del
    N-PORT de la SEC: VT al 31-oct, VB, VBK, VBR, VO, VOE, VOT y VV al
    30-sep, y SCHB y SCHX al 31-ago. Si se añaden después de la
    activación, el primer corte de fin de mes que puede usarlas es el del
    29-ene: con el límite de 120 días, y si no llega otra más reciente,
    ese corte no usaría las 9 del N-PORT al 30-sep o al 31-ago (121 y 151
    días).
    **Transcripción (28-dic-2026):** de los 50 fondos cuya composición la
    fuente transcribe de iShares (31) o de SPDR (19), los 37 del mercado
    generado el 28-dic y 13 de los 23, el emisor servía el 28-dic, entre
    las 07:14 y las 07:16 UTC, el mismo archivo que la fuente dice haber
    leído: el mismo SHA-256 en los 50. En los 30 de acciones de EE. UU.,
    cada posición está en el archivo con su ticker («BRK.B» donde el
    archivo escribe «BRK B»), con un peso que difiere en menos de 0,0001
    puntos porcentuales: la fuente da cuatro decimales. Solo en IJH copia
    el peso que muestra el archivo, redondeado a centésimas. Deja fuera
    las líneas que el archivo muestra sin peso, de menos de 0,005 % cada
    una: en IWB, IWD e IWF suman un 0,26, un 0,12 y un 0,14 %. En los 20
    internacionales y globales, cuyos tickers la fuente reescribe, cada
    peso tiene en el archivo una línea que difiere en menos de 0,0002
    puntos, y quedan fuera de 0 a 3 líneas por fondo, con un 0,12 % como
    mucho (una línea sin ticker de EWZ)
    ([auditoría](auditorias/transcripcion-composicion-2026-12-28.json); de
    los archivos solo se guarda el SHA-256). Es una copia fiel de los
    archivos de ese día; no muestra que el archivo del emisor sea correcto
    ni dice nada de ningún pronóstico.
    **Qué haría el motor (28-dic-2026, mercado sellado ese día):** a las
    entradas congeladas de la propuesta sellada el 28-dic se añadieron esas
    23 composiciones. Se pidieron ese mismo día, antes del cierre, y tenían
    menos de 120 días: el motor podía usarlas todas. De los 17 fondos de EE.
    UU., solo VV, con un 73 % de su peso en acciones con pronóstico propio,
    e IWF, con un 71 %, llegan al 70 % que el motor exige. Otros 6 se quedan
    entre el 61 % de IWD y el 68 % de SCHX, y los 9 de empresas medianas y
    pequeñas, por debajo del 30 %; de ellos, IJH e IJR conservan la
    valoración por su P/E que ya tenían. Los 6 internacionales y globales
    siguen fuera del mandato. La petición de la sellada estudiaría VV, con
    un ancla del 6,55 %, que en su muestra ocupa el lugar de DGRO; IWF sería
    comprable, pero queda fuera de la muestra. La de la web estudiaría VV e
    IWF, con un 6,38 % y un 6,47 %. La sellada sale igual con su semilla y
    con dos de las otras tres de la auditoría de convergencia. Con la
    cuarta, que sin las composiciones daba otra cartera, de 7 posiciones
    además del efectivo, cambia un 70 %, a AGG 35 %, SPY 35 %, IGSB 25 % y
    efectivo 5 %: otra de las combinaciones fijas del pendiente 20, que
    ninguna de las cuatro da sin ellas. La de la web sale igual, y ninguna
    de las cinco corridas compra un fondo añadido
    ([auditoría](auditorias/composicion-anadida-2026-12-28.json)). En el
    corte del 29-ene, la composición de VV tendría 121 días y el motor ya no
    la usaría si no llega otra más reciente. Mide lo que el motor haría con
    esas composiciones ese día, no si sus anclas pronostican retornos;
    añadirlas al recolector sigue siendo un cambio de universo para después
    de la activación.
19. **Flujos y fiscalidad:** desde el 23-dic-2026 los cierres ajustados
    descuentan los pagos que ya publica el emisor y Yahoo aún no lista en 12
    ETF de renta fija de iShares y 21 SPDR; los demás dependen del índice de
    Yahoo. Para verificar los flujos de v3 hay fuente del emisor registrada en
    91 de los 100 ETF, solo como auditoría
    ([fuentes](fuentes-distribuciones-emisor.md)). Sigue sin haber fiscalidad
    por instrumento ni jurisdicción. La retención del 0 % es un supuesto
    pendiente, no una exención.
    **Medida (27-dic-2026, entradas congeladas):** el modo `withholding` de
    [`cap_sensitivity_audit.mjs`](../scripts/cap_sensitivity_audit.mjs)
    repitió las dos propuestas del 24-dic con una retención del 10 %, 15 %,
    20 % y 30 % sobre todos los repartos, rejilla fijada antes de correr; el
    30 % es lo que EE. UU. retiene por ley a los no residentes sin convenio.
    El motor aplica el mismo tipo a todos los repartos: no distingue, por
    ejemplo, los de intereses de fondos de bonos, que esa ley puede eximir.
    La sellada sale igual con el 10 %; con el 15 % o más cambia un 35 %:
    entra AGG con un 35 %, sale IGSB y LQD baja del 35 % al 25 %, y sus
    repartos bajan del 3,29 % al 3,09 % al año. La de la web, que reparte un
    4,40 %, sale igual con las cuatro
    ([auditoría de la retención](auditorias/sensibilidad-retencion-2026-12-24.json)).
    Con las otras tres semillas de la auditoría de convergencia, la sellada
    cambia igual: con el 20 % dan las cuatro semillas esa cartera, y con el
    15 % y el 30 %, tres de las cuatro
    ([semillas](auditorias/semillas-supuestos-2026-12-24.json)).
    En los dos cierres de mes sellados con esta versión (véase el pendiente
    22), el 30-oct, en que las cuatro semillas dan la sellada sin mover
    nada, los cuatro tipos la cambian con las cuatro semillas, cada uno a
    una sola cartera: con el 10 %, 15 % o 20 %, TIP sustituye a IGSB, un
    25 % de la cartera, y con el 30 % sale AGG 35 %, SPY 35 %, LQD 25 % y
    efectivo 5 %, un 35 %. El 30-nov, en que las otras semillas ya dan otra
    cartera sin mover nada, solo el 15 % la cambia con las cuatro, cada una
    frente a su corrida sin cambios, y a tres carteras distintas. La de la
    web, con una semilla, sale igual con los cuatro los dos días
    ([30-oct](auditorias/semillas-supuestos-2026-10-30.json),
    [30-nov](auditorias/semillas-supuestos-2026-11-30.json)).
    **Falta:** la fiscalidad por instrumento y jurisdicción, y que el
    propietario declare la retención de su cuenta.

## P2 · Optimización y operativa

20. **Identificación de la propuesta (prioridad P0 de fiabilidad).** La
    auditoría congelada de 0.33.1 mide 55–75% de capital cambiado entre
    semillas. En 0.34.0 se corrigen aleatoriedad acoplada, centrado t de
    precios y selección base seguida de veto de una sola candidata. Se
    publica el conjunto de rankings no resueltos y su rango de pesos;
    En 0.35.0, la rotación solo desempata si la cota de pérdida económica
    frente al líder queda dentro del umbral del mandato. No se sustituye
    crecimiento por mínimo riesgo cuando el ranking es incierto.
    **Evidencia nueva:** entre cierres 27 y 28-oct, el mismo motor 0.35.0
    reasigna el 70% de una propuesta desde efectivo. En 3.000 escenarios
    comunes por modelo, la diferencia en el peor caso es USD 16,67 y USD 1,97
    según el corte, con intervalos aproximados que abarcan cero. La cuenta
    hipotética ya invertida rechaza esa transición. No se ha demostrado que
    nueva información económica justifique el giro; los pesos siguen poco
    determinados. Véase `auditorias/allocation-cuts-0.35.0.json`.
    **Falta:** contrastar universos, cortes nuevos, supuestos y cobertura de
    la búsqueda finita. La cota del desempate compara con el líder estimado.
    Desde el 29-oct hay un diagnóstico separado de todo el conjunto finito:
    19 cestas, dos semillas de 2.000 escenarios por modelo, líderes que
    reasignan el 60% y cotas superiores de oportunidad USD 862/764 frente
    al umbral USD 100. Ninguna cesta resuelve ese umbral. Se cuantifica esa
    incertidumbre de Monte Carlo aproximada; falta reducirla y extenderla
    a búsqueda y parámetros. Véase `auditoria-incertidumbre-seleccion-0.35.md`.
    Un ensayo antitético reduce las cotas mínimas a USD 292/432 con igual
    coste de evaluaciones, todavía sobre USD 100. Queda en sombra; faltan
    más cortes, retiros, suelos y divisa antes de incorporarlo a selección
    o confirmación. El contraste ampliado con semilla nueva y dos cierres
    contiguos reduce las cotas a USD 117/117 en crecimiento y USD 10/18 en
    preservación con 8.000 trayectorias. El primero sigue sobre USD 100;
    resolver una comparación finita no valida sus retornos. Véase
    `auditoria-precision-mandatos-0.35.md`. Véase
    `auditoria-reduccion-ruido-0.35.md`.
    La sensibilidad económica de 17 casos conserva datos y candidatas:
    prima cero resta USD 669 y crecimiento ×0,5/×1,5 mueve aproximadamente
    USD −518/+518 en la cesta publicada. El IC cambia los líderes aunque
    no su centro de índice. Falta calibración de esos parámetros y de
    crédito; la prueba no convierte los niveles de estrés en estimaciones.
    Véase `auditoria-supuestos-economicos-0.35.md`.
    También falta atribuir cada cambio importante a datos, corrección
    o evidencia. El redondeo de la fuente queda descartado: con la misma
    semilla no cambia ninguna de las 38 propuestas selladas desde el
    28-oct ([auditoría](auditorias/ruido-fuente-propuesta-sellada-2026-12-24.json)). Los supuestos sin validar, en cambio, sí la
    mueven: con las entradas congeladas del 24-dic y su semilla, mover de
    uno en uno los topes cambia la sellada en 8 de 16 casos, el rendimiento
    del efectivo en 2 de 4, la retención de los repartos en 3 de 4, tres
    convenciones de las anclas en 8 de 12 y el número de activos que
    estudia en 3 de 4; la de la web cambia en 2 de 16, 0 de 4, 0 de 4,
    0 de 12 y 0 de 4 (pendientes 22, 19 y 12, y el párrafo siguiente).
    **Universo, medido el 27-dic-2026 con entradas congeladas:** el modo
    `universe` de [`cap_sensitivity_audit.mjs`](../scripts/cap_sensitivity_audit.mjs)
    repitió las dos propuestas del 24-dic con el motor estudiando 20, 30,
    50 u 80 activos en vez de 40; el motor admite de 20 a 80, y la rejilla
    se fijó antes de correr. La muestra guarda unos fondos de comparación
    fijos y llena el resto por valoración y por sector. La sellada sale
    igual con 30. Con 20 pasa a IGSB 35 %, TIP 35 %, SHV 25 % y efectivo
    5 %, la sellada el 21 y el 23-dic; con 80, a IGSB 35 %, SHY 35 %,
    TIP 25 % y efectivo 5 %, la misma que con el efectivo remunerado al
    3 % o 4 %. Con 50 no invierte: la cartera que encuentra no pasa el
    control de pérdidas extremas (CVaR) en dos de los cinco modelos con que
    el motor la comprueba, y se queda todo en efectivo. Ninguna de esas
    carteras lleva un activo que falte en la muestra de 40: los que entran
    cambian la búsqueda, no lo que compra. La de la web sale igual con los
    cuatro: solo puede estudiar 25 fondos, y con 20 salen 6 que no lleva
    ([auditoría](auditorias/sensibilidad-universo-2026-12-24.json)).
    **Supuesto o semilla (27-dic-2026):** la semilla también guía la
    búsqueda, así que mover un supuesto puede cambiar la cartera que
    encuentra con una semilla y no la que encuentra con otras. Con las otras
    tres semillas de la auditoría de convergencia, fijadas antes de correr,
    y el mismo presupuesto,
    [`assumption_seed_audit.mjs`](../scripts/assumption_seed_audit.mjs)
    repitió la sellada en las 40 variantes; sin mover ningún supuesto, las
    cuatro semillas dan la sellada. De los 24 casos en que un supuesto la
    movía con su semilla, 17 la mueven con las cuatro: el efectivo al 3 % o
    4 %, la retención del 15 % o más, estudiar 20, 50 u 80 activos, el tope
    por fondo en 25 % o 30 % y 7 de los 8 cambios de las convenciones. Los
    otros 7 la mueven solo con algunas: los topes de acciones en 40 %, 45 %
    o 55 % y de alto rendimiento en 10 %, 15 % o 30 %, que la propuesta no
    alcanza, con 1 o 2 de las cuatro, y la confianza en 0,4, con 3. De los
    16 casos en que no la movía, otra semilla sí la mueve en 5. Que un
    supuesto la mueva con las cuatro semillas no dice adónde: solo en 5 de
    esos 17 dan las cuatro la misma cartera. Con 20 activos dan IGSB, TIP y
    SHV, y con 50 solo la semilla sellada deja todo en efectivo
    ([semillas](auditorias/semillas-supuestos-2026-12-24.json)).
    **Otros días (28-dic-2026):** se repitió todo, también con las cuatro
    semillas, en los dos cierres de mes sellados con esta versión del motor,
    el 30-oct y el 30-nov, elegidos por esa regla antes de correr (véase el
    pendiente 22). El 30-oct, en que las cuatro semillas dan la sellada sin
    mover nada, la cambian con su semilla 16 de las 40 variantes, 13 con las
    cuatro, y otra semilla cambia 6 de las 24 restantes. El 30-nov las otras
    tres ya dan otras carteras sin mover nada, y las 40 la cambian con su
    semilla, 31 hacia una de esas carteras; frente a la corrida sin cambios
    de cada semilla, solo 7 la cambian con las cuatro, y en 23 las cuatro
    dan solo carteras que alguna semilla ya da sin mover nada. Estudiar 20
    o 50 activos la cambia el 30-oct con las cuatro semillas; el 30-nov,
    ningún tamaño. Seis variantes la cambian con las cuatro semillas los
    tres días: el tope por fondo en 25 % o 30 %, el efectivo al 4 %, la
    retención del 15 %, el prior al 4 % y la vida media de 5 años; ninguna
    da una misma cartera los tres días
    ([30-oct](auditorias/semillas-supuestos-2026-10-30.json),
    [30-nov](auditorias/semillas-supuestos-2026-11-30.json)).
    **Atribución de los cambios de un día a otro (27-dic-2026):** de los 26
    cambios entre días seguidos con esta versión del motor, en 21 la
    cartera de la víspera seguía siendo admisible y la elección final no la
    distinguía de la nueva: los puso la búsqueda. Los otros 5 los forzaron
    los datos del día: 4 son la entrada y la salida del 19-nov y del
    17-dic, cuando 24 activos llegaron con el cierre de la víspera
    (pendiente 17), y en 1, el 4-dic, HON salió de los 40 activos que el
    motor estudia. Así, ningún cambio vino de que el motor viera peor la
    cartera de la víspera con los datos nuevos
    ([elección final](auditorias/eleccion-final-propuesta-sellada-2026-12-24.json),
    [censo](auditorias/censo-elegibles-2026-12-24.json)).
    **Combinaciones fijas (28-dic-2026, entradas congeladas):** la elección
    final no elige solo entre lo que encuentra la búsqueda: el código le
    añade carteras con los pesos escritos, cada par de fondos de bonos o SPY
    al 35 %, solo o con un tercero al 25 %, y el resto en efectivo.
    [`fixed_mix_audit.mjs`](../scripts/fixed_mix_audit.mjs) repitió las 38
    propuestas selladas con esta versión del motor, y la que la web propone
    por defecto esos días, con sus entradas congeladas; su copia de la
    elección final dio la del motor en las 76 corridas. La sellada es una de
    esas combinaciones en 31 de los 38 días y la de la web en los 38, y la
    búsqueda no había encontrado ninguna. Con la misma búsqueda y sin ellas,
    la sellada cambia esos 31 días, un 71 % de media, y el 21-dic se queda
    en efectivo; la de la web cambia los 38, un 47 %. Con ellas, la de la
    web es la misma cartera los 38 días y la sellada son 12 distintas; sin
    ellas serían 14 y 34. Con sus propios modelos, sin validar, el motor
    valora la combinación fija por encima de lo que elige sin ella en 26 de
    esos 31 días y en los 38 de la web: la búsqueda no llega a esas carteras
    sencillas. Los otros 5 días, lo que
    elige sin ellas vale para el motor hasta un 0,14 % del capital más, pero
    con ellas no llega a la ronda final, en la que ocupan entre 10 y 15 de
    las 23 plazas
    ([auditoría](auditorias/combinaciones-fijas-2026-12-24.json)). En esos
    días el modelo elige los fondos y el código pone los porcentajes. No
    dice qué pesos serían los correctos: quitar o cambiar esas combinaciones
    sería un cambio de modelo, con su cohorte.
    **En la prueba de 1966–2022 (28-dic-2026):** la propuesta automática de
    la web fue una de esas combinaciones en 49 de los 54 años en que
    invirtió, 50 con el tope de acciones de la página, y en los 12 años con
    fondos reales ([censo](auditorias/combinaciones-fijas-1966-2022.json)).
    En la de 2011–2022 con acciones permitidas, lo fue en los 9 años en que
    invirtió la página, con acciones o sin ellas, y en los 8 del motor
    registrado. El censo solo lee los pesos de las decisiones registradas:
    no dice si la búsqueda sola las habría encontrado.
    La coincidencia de semillas con la política nueva no prueba
    que los pesos estén identificados ni que generen mejores retornos.
21. **Comparación robusta.** La selección ordinaria evalúa todas las
    candidatas descubiertas bajo cinco modelos, mandato completo y estrés
    Student solo de riesgo; tiene confirmación independiente y cotas de
    muestreo. El panel minimax separado sigue limitado a crecimiento USD
    sin flujos. **Convergencia, medida el 27-dic-2026 con entradas
    congeladas:** [`search_convergence_audit.mjs`](../scripts/search_convergence_audit.mjs)
    repitió la búsqueda sellada del 24-dic con 4 semillas y tres
    presupuestos fijados antes de correr: el sellado, cuatro veces las
    candidatas y cuatro veces las trayectorias de búsqueda. Con el sellado,
    las 4 semillas dan la sellada. Con cualquiera de los dos mayores, una de
    las 4 da IGSB 35 %, TIP 35 %, SHV 25 % y efectivo 5 %, la propuesta
    sellada el 21 y el 23-dic: más presupuesto no hace que las semillas
    coincidan más. Con esos datos, la elección final del propio motor no
    distingue las dos carteras: pone primero la sellada, pero la pérdida
    de oportunidad de la otra va de −1.091 $ a +1.160 $ sobre 100.000 $,
    con 28 $ como estimación central, y el umbral de indiferencia es de
    100 $ ([auditoría](auditorias/convergencia-busqueda-2026-12-24.json)).
    Cuatro veces el presupuesto no es el límite de la búsqueda.
    **Alcance (28-dic-2026, entradas congeladas):** además de una posición
    del 20 % en cada activo que puede comprar, la búsqueda prueba carteras
    que reparten el capital, salvo el efectivo mínimo, en pasos de 5 % entre
    hasta 7 activos elegidos al azar, hasta completar el 65 % de su
    presupuesto, y gasta el resto en intercambios de un 5 % a partir de una
    de sus 8 mejores candidatas.
    [`search_reach_audit.mjs`](../scripts/search_reach_audit.mjs) repitió
    las búsquedas de la auditoría de combinaciones fijas, los 38 días de la
    sellada y de la web, y describió las candidatas que entregan a la
    elección final, sin las mezclas pasivas: 29.084 y 32.563. El 90 % y el
    93 % llevan 6 o 7 posiciones además del efectivo, y la mediana pone un
    25 % en la mayor. Solo 25 y 63 llevan dos al 35 %, el tope por activo,
    como las combinaciones fijas. La más cercana a la combinación fija
    elegida lleva de 4 a 7 posiciones y difiere de ella en entre un 20 % y
    un 50 % de la cartera en la sellada, con mediana del 35 %, y en entre un
    25 % y un 35 % en la de la web
    ([auditoría](auditorias/alcance-busqueda-2026-12-24.json)). La búsqueda
    explora sobre todo carteras repartidas, y las concentradas que elige el
    motor le llegan por las combinaciones del código. Describe dónde busca,
    no dónde están las buenas carteras ni qué rinden; cambiar el generador
    sería un cambio de modelo, con su cohorte.
    **Falta:** cobertura de toda incertidumbre de parámetros y
    dependencia, demostración de convergencia o alcance de la búsqueda,
    extensión del panel y validación económica fuera de muestra. Se retira
    el pendiente de buscar alternativas cuando falla la única candidata
    base: ya se contrasta un conjunto finito, sin afirmar óptimo global.
22. **Topes prudenciales sin validar** (Treasury 60 %, renta variable 50 %,
    35 % por instrumento) y efectivo al 0 % por defecto. Con los anclajes
    del 27-oct, la reproducción con seis posiciones alcanza 50% en acciones.
    Faltaba un análisis de sensibilidad de los topes, o que el usuario
    los confirmara explícitamente. Desde 0.30.0, alto rendimiento y emergente
    (HYG, JNK, BKLN, EMB) tienen un tope combinado de 20%, editable; tampoco
    está validado. Falta un límite por riesgo país.
    **Medida (27-dic-2026, entradas congeladas):**
    [`cap_sensitivity_audit.mjs`](../scripts/cap_sensitivity_audit.mjs)
    movió cada uno de los cuatro topes, de uno en uno, 5 y 10 puntos arriba
    y abajo, con el mercado, la volatilidad, la semilla y la búsqueda de la
    propuesta sellada del 24-dic. La rejilla se fijó antes de correr y se
    publican las 32 variantes. Sin cambios, el cálculo repite la sellada:
    SPY 35 %, LQD 35 %, IGSB 25 % y efectivo 5 %. La sellada cambia en 8 de
    las 16 variantes. Con el tope por fondo en 25 % o 30 % cambia el 75 % de
    la cartera; con 40 % o 45 % sale igual, así que ese día el 35 % no lo
    impone el tope. Con el de acciones en 40 %, 45 % o 55 %, o el de alto
    rendimiento en 10 %, 15 % o 30 %, cambia entre el 45 % y el 80 %, aunque
    la propuesta no llega a ninguno de los dos: lleva un 35 % en acciones
    y nada de alto rendimiento, y con
    [otra semilla](auditorias/estabilidad-propuesta-sellada-2026-12-24.json)
    sale igual. Con 60 % de acciones o 25 % de alto rendimiento también sale
    igual. Cada paso de la búsqueda consulta los topes, así que mover uno
    cambia las candidatas que encuentra (véase el pendiente 20).
    El de Treasuries no la cambia. Con las otras tres semillas de la
    auditoría de convergencia, los seis topes que no alcanza dan la sellada
    en 16 de 18 corridas: lo que cambiaba era lo que encontraba la búsqueda
    con la semilla sellada. Bajar el tope por fondo a 25 % o 30 % la cambia
    con las cuatro, pero cada una da otra cartera; subirlo al 45 % o bajar
    el de Treasuries al 50 % la cambia con alguna de las otras
    ([semillas](auditorias/semillas-supuestos-2026-12-24.json)). La propuesta por defecto de la web solo
    cambia con el tope por fondo en 25 % o 30 %, un 35 % de la cartera; en
    las otras 14 variantes sale AGG 35 %, LQD 35 %, IGSB 25 % y efectivo
    5 %. De las 38 propuestas selladas con esta versión del motor, 36 tienen
    algún fondo en el 35 %, 10 están en el tope de Treasuries, 1 en el de
    acciones y ninguna en el de alto rendimiento
    ([auditoría](auditorias/sensibilidad-topes-2026-12-24.json)). Es una
    descripción con un día y una semilla por petición; no dice qué topes son
    los correctos. Con el efectivo, que por defecto no rinde nada, se hizo
    lo mismo: remunerado al 1 % o 2 % la sellada sale igual; al 3 % o 4 %
    cambia un 70 %, a IGSB 35 %, SHY 35 %, TIP 25 % y efectivo 5 %, con
    las cuatro semillas. La de la web sale igual con los cuatro. En ninguna corrida pasa el efectivo
    del mínimo del 5 %, aunque las letras a tres meses rendían ese día un
    4,46 % ([auditoría del efectivo](auditorias/sensibilidad-efectivo-2026-12-24.json)).
    **Otros días (28-dic-2026):** en 20 de los 38 días con esta versión del
    motor, otra semilla ya cambia la sellada sin mover nada, y esos días
    mover un supuesto se confunde con el azar de la búsqueda. El 24-dic no:
    las 4 semillas de la
    [auditoría de convergencia](auditorias/convergencia-busqueda-2026-12-24.json)
    dan la sellada. Por eso se repitieron las cinco auditorías, con las
    cuatro semillas, en los dos cierres de mes sellados con esta versión,
    elegidos por esa regla antes de correr: el 30-oct, en que las cuatro
    dan la sellada, y el 30-nov, en que no. El 30-oct la sellada es la del
    24-dic, y solo la cambia el tope por fondo en 25 % o 30 %, con las
    cuatro semillas y otra cartera con cada una; los otros 14 topes la
    dejan igual con su semilla, y con las otras tres, en 39 de 42 corridas.
    El 30-nov, sin mover nada, las otras tres dan LQD 35 %, SPY 35 % y
    TIP 25 % o IGSB 25 %, con efectivo 5 %, y cambian el 85 % o el 60 % de
    la sellada. Ese día los 16 topes la cambian con su semilla, 13 hacia
    una de esas carteras; frente a la corrida sin cambios de cada semilla,
    solo el tope por fondo en 25 % o 30 % la cambia con las cuatro. El
    efectivo al 4 %, menos de lo que rendían las letras a tres meses
    (4,16 % y 4,32 %), la cambia los dos días con las cuatro semillas y deja
    un 30 % sin invertir: IGSB 35 % y TIP 35 % el 30-oct, e IGSB 35 % y
    SHY 35 % el 30-nov. Del 1 % al 3 % no la cambia el 30-oct con ninguna
    semilla, y el 30-nov solo con la sellada. La de la web, con una
    semilla, cambia los dos días solo con el tope por fondo en 25 % o 30 %,
    un 45 % y un 30 %
    ([30-oct](auditorias/semillas-supuestos-2026-10-30.json),
    [30-nov](auditorias/semillas-supuestos-2026-11-30.json),
    [topes del 30-oct](auditorias/sensibilidad-topes-2026-10-30.json) y
    [del 30-nov](auditorias/sensibilidad-topes-2026-11-30.json)).
    **Tope por fondo, no por exposición (28-dic-2026):** con los perfiles de
    Vanguard añadidos a las entradas congeladas del 24-dic, en 7 de las 10
    corridas un fondo de Vanguard y su análogo de iShares suman un 60 % o un
    70 %, y la regla contra fondos casi iguales no los separa (pendiente 3).
    **Sin tope para el crédito (28-dic-2026):** el motor limita los fondos
    del Tesoro al 60 % y el alto rendimiento y la deuda emergente al 20 %,
    pero no los fondos de crédito con grado de inversión ni los mixtos. Con
    las entradas del 24-dic, su comprobación de topes rechaza TLT 35 %,
    IEF 30 %, SHY 30 % y efectivo 5 %, y acepta LQD 35 %, IGSB 35 %,
    HYG 20 %, AGG 5 % y efectivo 5 %, un 90 % en fondos de crédito.
    **Pesos escritos en el código (28-dic-2026):** el 35 % de la sellada del
    24-dic es el peso que el código da a cada fondo de las combinaciones que
    la elección final añade, y no depende del tope por fondo mientras este
    no baje del 35 %. La sellada es una de esas combinaciones en 31 de los
    38 días con esta versión del motor (pendiente 20).
    **Falta:** que el propietario confirme los topes y el rendimiento del
    efectivo o una validación de cada uno. Tres días y cuatro semillas
    describen cuánto mueve cada supuesto la propuesta; no dicen qué valor
    es el correcto.
23. **Operativa.** Faltan lotes enteros y precios ejecutables, conciliación
    con el broker, una política integrada de salida/reentrada por tesis
    invalidada y deshacer cambios de composición.

## P2 · Ingeniería y documentación

26. **Extractor Bloomberg** mencionado en la documentación pero inexistente
    en el repositorio. Requiere un equipo con licencia; sus datos no deben
    publicarse en Pages.
27. **Tamaño del repositorio (medido el 27-dic-2026).** Bloquea H6 a
    plazo: la cuenta de v3 exige la historia Git completa
    (`forward_account_bridge.mjs` rechaza un clon superficial), y 15
    flujos la clonan entera, entre ellos `check.yml` en cada push y
    `signal-validation.yml` tras cada refresco.
    **Evidencia:** el repositorio se creó el 24-oct-2026 y GitHub ya le
    cuenta 1,5 GB. Del 27-nov al 27-dic, los objetos comprimidos que
    alcanza `main` pasaron de 1.079 a 1.604 MiB: 278 MiB de
    `dist/data/market.json.gz` y 167 MiB de `dist/data/market.json`, con
    46 commits de cada uno. La copia gzip pesa 5,6 MiB por versión y Git
    no la puede comprimir contra la anterior. El JSON, de 31,7 MB, añade
    unos 3,6 MiB por versión porque la fuente reescribe el cierre ajustado
    aunque no cambie nada: entre los dos refrescos del cierre del 24-dic
    (27-dic, 02:49 y 03:32 UTC), 172.107 de sus 326.300 filas históricas,
    en 230 de los 260 activos, cambiaron una mediana de 1,0e-7 y como
    mucho 1,1e-6 en términos relativos. Es redondeo de Yahoo, no
    información. Las fotos diarias de `data/snapshots`, 542 MB sin
    comprimir, ocupan 27 MiB. GitHub recomienda no pasar de 10 GB en disco
    y sus ejecutores estándar tienen 14 GB de SSD. A 0,5 GB al mes se
    llegaría a 10 GB hacia mediados de 2028; v3 necesita 120 meses desde
    enero de 2027.
    **Paso 1, sin efecto en ninguna entrada:** dejar de guardar
    `market.json.gz` en Git y generarlo en `pages.yml` antes de subir la
    página. Su único lector es la página (`app.mjs`, que vuelve al JSON si
    falta); ningún sello, captura, cuenta ni prueba lo lee. Quita algo más
    de la mitad del crecimiento. Se aplica después de la activación
    de v3 y no antes del cierre del 31-dic, porque toca el paso que hace el
    commit de la captura.
    **Paso 2, pendiente de decisión:** aun sin la copia gzip, el JSON y lo
    demás añadirían unos 0,25 GB al mes, unos 30 GB en 120 meses. Las
    salidas son conservar el cierre ajustado ya publicado cuando el nuevo
    solo difiere por debajo de la precisión de la fuente, que cambia el
    tratamiento de una entrada y exige una auditoría con entradas
    congeladas y quizá una enmienda; guardar menos versiones del mismo
    cierre; o llevar los mercados publicados a otro almacén con su huella.
    Ninguna se aplica sin registro. Para la primera, el 27-dic se puso en
    las 38 propuestas selladas desde el 28-oct el redondeo de otra descarga
    y ninguna cambió
    ([auditoría](auditorias/ruido-fuente-propuesta-sellada-2026-12-24.json));
    eso no prueba que no cambie ninguna otra.
    **Medida del paso 2 (27-dic-2026, en repositorios aparte):**
    [`market_history_pack_size.py`](../scripts/market_history_pack_size.py)
    rehízo las 47 versiones de `market.json` del 27-nov al 27-dic y midió
    sus paquetes con `git repack -adf` en un hilo, que repite el tamaño.
    Tal como se guardaron ocupan 121 MB. Conservando el cierre ajustado
    publicado donde la descarga nueva lo movía menos de 1e-5, entre 144.090
    y 173.956 filas por versión, ocupan 20 MB (−84 %); con los deltas en
    orden de llegada de `git fast-import`, 12 MB frente a 116 (−90 %).
    Guardar solo la primera versión de cada cierre deja 55 MB (−55 %), pero
    pierde lo que trae un refresco posterior del mismo cierre: el 25-dic,
    el segundo del cierre del 24-dic trajo un reparto y posiciones nuevas
    de fondos. Con las dos cosas, 14 MB (−89 %). Sin el redondeo, los dos
    refrescos del 27-dic (02:49 y 03:32 UTC) solo difieren en horas de
    observación y huellas. Las fotos diarias no llevan historia de precios
    y no ganan nada.
    **Lo que queda tras los pasos 1 y 2:** unos 100–110 MiB al mes en vez
    de 528. Son 20 MiB de fotos diarias, 11 de las 135 versiones de
    `plan-validacion-predictiva.md`, unos 20 de datos de investigación y
    unos 30 de lo demás. A ese ritmo el repositorio tendría unos 14–16 GB
    en marzo de 2037, cuando se decide el último mes de v3. Para no pasar
    de 10 GB tendría que crecer menos de unos 65 MiB al mes, así que haría
    falta algo más. La tercera salida no sirve para las fotos diarias sin
    una enmienda: la cuenta de v3 usa el cierre que el archivo diario
    publicó primero, y el puente lo comprueba en Git. Un clon parcial sin
    blobs (`--filter=blob:none`) ocupa 3,7 MiB con los 1.225 commits, y la
    comprobación de primera publicación del puente funciona en él, porque
    trae cada archivo al pedirlo. Eso evitaría el límite de disco de los
    ejecutores en los trabajos que no leen versiones antiguas, pero no el
    de GitHub.
    **Las fotos diarias, medidas igual:** las 43 de diciembre hasta el
    27-dic suman 234,5 MB y este clon las guarda en 21,5 MB, 11 de ellas
    sin delta. Reempaquetadas caben en 3,6 MB (−83 %): entre dos refrescos
    del mismo cierre solo cambian unas 950 horas de observación y huellas.
    Si GitHub las guardara así, lo que queda tras los pasos 1 y 2 bajaría a
    unos 82–92 MiB al mes, unos 12–13 GB en marzo de 2037. Cómo guarda
    GitHub los objetos no depende del repositorio: la cifra que manda es el
    `size` de su API
    ([medida](auditorias/paquete-fotos-2026-12-hasta-2026-12-27.json)).
    **Otro límite, el disco de los ejecutores (medido el 27-dic-2026):**
    cada ejecución escribe en disco todos los archivos actuales. En
    `1411c287` son 19.413 archivos y 1,25 GB; en `8438af89`, 31 días
    antes, 915 MB. En esos 31 días crecieron 336 MB, 256 de ellos de fotos
    diarias: 43 del 1 al 27-dic, de 5,45 MB cada una, porque cada refresco
    guarda la suya. Los 15 flujos con `fetch-depth: 0` traen además la
    historia, 1,5 GB según GitHub. A ese ritmo, un clon completo llenaría
    los 14 GB de SSD de los ejecutores hacia enero de 2028, algo antes si
    se cuentan dependencias y temporales; tras los pasos 1 y 2, que casi no
    cambian el árbol, hacia febrero de 2029. Los flujos que solo traen el
    último commit, como el refresco, llegarían solo con el árbol hacia
    2030. Las tres fechas caen dentro de v3. Comprimidas, las fotos de
    diciembre ocuparían unos 26 MB (−89 %); no archivar las que repiten la
    anterior salvo horas y huellas quitaría solo 7 de 43. Las dos cosas
    cambian el archivo diario que lee la cuenta de v3 y piden una
    enmienda. Sin enmienda cabe una extracción parcial (`sparse-checkout`)
    en los flujos que no leen fotos antiguas, pero al menos
    `v3_admission.py` y el puente leen fotos de meses anteriores desde el
    disco y tendrían que leerlas desde Git.
    **Terminado cuando:** el crecimiento medido en un mes sin cambios de
    código deje la historia completa por debajo de 10 GB hasta el último
    mes que v3 necesita, y un clon completo quepa hasta entonces en el
    disco de los ejecutores, sin cambiar ninguna entrada sin su auditoría.
28. **Aviso cuando una autoridad de sellado deja de firmar (revisado el
    27-dic-2026).** El sello de la captura necesita dos de cuatro
    autoridades. Si una cambia de raíz o cae, `timestamp_evidence.py` borra
    su token y anota el error solo en la salida de la ejecución; el sello
    sigue con las demás y nadie lo ve. Así se puede volver, sin aviso, a la
    situación de antes del 15-dic, cuando bastaba con que fallara una
    segunda para perder el mes
    ([sellado](sellado-tiempo-evidencia.md)).
    **Evidencia:** los 71 manifiestos de `main` verifican. DigiCert y
    Sectigo firman los 71; FreeTSA, 58, porque del 7 al 13-dic respondió
    `HTTP 500`; SSL.com, los 26 desde que se añadió el 15-dic. El token de
    Sectigo trae el certificado cruzado de su raíz R46 con la raíz fijada,
    válido hasta enero de 2038. Los firmantes actuales caducan entre junio
    de 2036 (SSL.com) y noviembre de 2037 (DigiCert); sus tokens siguen
    verificando porque se comprueban a la hora firmada.
    **Preparado (27-dic-2026):** [`timestamp_authority_watch.py`](../scripts/timestamp_authority_watch.py)
    lee los manifiestos en orden y avisa de cada autoridad que falte en los
    dos últimos seguidos desde que firmó por primera vez, o que no haya
    firmado nunca; con `--github`, el aviso sale como advertencia de la
    ejecución y en su resumen. Solo cuenta los tokens: `timestamp_evidence.py
    --verify` los verifica. Con los 71 manifiestos de `main`, habría avisado
    de FreeTSA desde el segundo manifiesto sin su token, el 8-dic, hasta el
    último, el 13-dic: 12 avisos seguidos. Una prueba de punta a punta sella
    tres veces con una autoridad simulada que firma la primera vez y luego
    devuelve tokens inválidos: el sello sigue con las otras dos y el aviso
    aparece con el segundo manifiesto sin ella. Aún no lo ejecuta ningún
    flujo.
    **Hacer:** después de la activación de v3, porque toca el paso de
    sellado, ejecutarlo con `--github` en la ejecución de sellos y en el
    vigilante, que así lo repite mientras dure.
    **Terminado cuando:** una autoridad que falta en dos manifiestos
    seguidos produzca un aviso en la ejecución; la prueba con la autoridad
    simulada ya pasa.
