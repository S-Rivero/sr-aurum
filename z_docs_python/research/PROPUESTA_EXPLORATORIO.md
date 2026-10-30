# Propuesta: research exploratorio al cierre de la Fase 1

Estado: **propuesta, sin aprobar.** No cambia el orden de `ROADMAP.md` hasta
que Santi lo decida. Este documento es el insumo para que un agente (Opus o
Fable, esfuerzo alto) escriba el plan detallado en
`docs/research/EXPLORATORIO_DISENO.md`.

**Actualizada el 2026-10-05, con la Fase 1 cerrada.** Cambia respecto de la
version anterior: el drawdown es por sleeve (30% conservador, 50% agresivo;
objetivo en backtest 20% y 33%), los sleeves se definen por perfil y no por
activo, y las precondiciones, los datos y los costos se escriben contra lo que
la Fase 1 dejo medido (seccion 3).

---

## 1. Por que existe

El roadmap construye venue, ledger, loop y live (Fases 2 a 5) y recien en la
Fase 6 averigua si hay algo que operar. Si la Fase 6 no encuentra edge, esas
cuatro fases quedaron construidas para una estrategia que no existe.

El exploratorio responde **una sola pregunta**, barata y antes de esas cuatro
fases:

> Con datos reales, costos pesimistas y sin tocar el holdout, ¿existe al menos
> una familia de reglas que le gane al benchmark pasivo ajustado por riesgo, en
> una meseta y en mas de un instrumento?

Y una segunda, que vale casi tanto: **¿que tipo de estrategia es?** La respuesta
define cuanto de las Fases 2 a 5 hace falta construir (seccion 8).

## 2. Lo que NO es

- **No reemplaza la Fase 6.** Ningun resultado de aca se opera. La Fase 6 corre
  igual, con walk-forward anclado, Deflated Sharpe formal, validacion cruzada
  completa y el holdout.
- **No elige parametros.** Elige, como mucho, familias de reglas que merecen la
  Fase 6.
- **No es un motor paralelo.** Ver seccion 5 e invariante 6 de `CLAUDE.md`.
- **No mira el holdout.** Ni una vez, ni "para ver". Si lo toca, lo quema para la
  Fase 6 (invariante 8).

## 3. Precondiciones

1. **Fase 1 cerrada. Cumplida** (rama `Fase_1-Datos`; ver `CLAUDE.md`
   seccion 0). Lo que el exploratorio hereda, y que el plan tiene que usar tal
   cual:
   - **Indicadores verificados contra TA-Lib** (pasos 12 a 15): las senales ya
     no van a cambiar. `docs/research/REFERENCIA_INDICADORES.md`.
   - **Warmups medidos con el store real, margen 1,5x:** EMA 8n, MACD
     9x(slow+signal), RSI 19n, ATR 18n, ADX 23n, SRSI 20n + ventanas, PSAR 413.
     Consecuencia para la grilla: en 1d una EMA(200) pide 1.600 velas antes de
     la primera senal. Con la ventana exploratoria de BTC (~5 anios) quedan
     pocos meses utiles, y en ETH no alcanza. **El plan calcula, por familia y
     por instrumento, cuantas velas quedan despues del warmup, y descarta las
     combinaciones que no dejan muestra** (seccion 8, punto 4).
   - **El PSAR con aceleraciones mas lentas que (0.02, 0.02, 0.2) no esta
     cubierto por su warmup** (`CLAUDE.md` seccion 5): no entra en ninguna
     grilla.
   - **Base real sincronizada hasta 2026-10-01**, 11 series, todos los archivos
     con checksum. Antes de la primera corrida se vuelve a correr `sync`.
   - **Huecos** (`docs/research/HUECOS.md`): los perpetuos estan completos; el
     spot tiene 51 huecos explicados (BTC 0,11% de la serie, ETH y PAXG
     0,045%), simultaneos en todos los pares, casi todos de 2018 a 2021 y uno
     el 2023-03-24. `load_frames(on_gap="raise")` corta cualquier rango que
     los toque: **el plan decide por familia, antes de mirar resultados, entre
     `on_gap="allow"` (buckets incompletos visibles en `n_base`) o acortar el
     rango**, y lo deja en el pre-registro.
   - **Series externas en `external.db`:** oro spot diario desde 1969-06-02 y
     17 series de validacion cruzada, indexadas por disponibilidad (lag de
     publicacion 1 o 14 dias). Algunas arrancan tarde: Henry Hub en 2007,
     plata en 1963, yen en 1971-08-31.
   - **PAXG medido** (`docs/research/RESULTADO_PAXG.md`): spread efectivo
     mediano 4,6 bps (p95 7,9), premio contra el oro con mediana +0,11% y
     desvio absoluto medio 0,5%, y PAXGUSDC descartado (20 veces menos volumen).
2. **Holdout sellado ANTES de la primera corrida** (seccion 4).
3. **Hipotesis pre-registradas y commiteadas ANTES de la primera corrida**
   (seccion 6).

## 4. Datos y particion

### Holdout

`ROADMAP.md` dice "apartar los ultimos tres anios". Con la profundidad de
`config/data/universe.yaml` eso choca:

| Serie | Desde (store real) | Si el holdout son los ultimos 3 anios, queda para explorar |
|---|---|---|
| BTC spot | 2018-09-01 | ~5 anios (hasta ~2023-10) |
| ETH spot | 2020-09-01 | ~3 anios |
| SOL, XRP spot | 2022-09-01 | ~1 anio |
| DOGE perp | 2023-09-01 | nada |
| PAXG spot | 2020-08-28 (listado) | ~3 anios, pero el oro se valida sobre XAUUSD diario desde 1969-06 |

**Decision de Santi, no del agente** (seccion 10). Opciones a presentar:

- (a) Fecha de corte comun para todo, por ejemplo `2023-09-01`. Simple; SOL,
  XRP y DOGE casi no aportan a la exploracion.
- (b) Holdout proporcional: el ultimo 30% de cada serie.
- (c) Holdout de 3 anios para BTC, ETH y oro, y SOL, XRP y DOGE usadas
  **solo** como validacion cruzada con parametros fijados en otra serie.

> **Ya definido por Santi: opcion (c).** Las opciones (b) y (a) quedan como
> plan B, con el uso que se explica abajo.

### Como queda la politica del holdout

**1. Se busca solo en BTC, ETH y oro.** Son las series con historia suficiente.
Holdout de 3 anios en cada una; todo lo anterior es la ventana exploratoria,
partida en descubrimiento y verificacion interna como dice mas abajo.

**2. Se comprueba en las monedas chicas.** SOL, XRP y DOGE no se usan para
buscar. Cada familia que pasa en las grandes se corre en las chicas **con los
mismos parametros, sin tocarlos**, para ver si la estrategia aplica a cripto en
general o solo a la moneda donde se encontro. En las chicas se usa solo la parte
anterior al corte del holdout de BTC; lo posterior queda sin mirar.

**3. Que pasa con cada resultado:**

| En las grandes | En las chicas | Que se hace |
|---|---|---|
| Pasa | Pasa | **Prioridad alta.** Candidata para la Fase 6 |
| Pasa | No pasa | **Se guarda con prioridad baja**, no se descarta. Se pasa al plan B |
| No pasa | — | Se cae. No se corre en las chicas |

**4. Plan B, para las de prioridad baja.** Se vuelven a probar con la
particion (b) y despues con la (a), para ver si con mas datos de las monedas
chicas la conclusion cambia. Dos reglas para que el plan B no queme nada:

- **El holdout de BTC, ETH y oro no cambia.** (b) y (a) solo cambian como se
  parten las monedas chicas. Achicar el holdout de las grandes despues de ver
  resultados es elegir el examen conociendo las respuestas.
- **Las corridas del plan B suman al N** en `corridas.jsonl`, marcadas como plan
  B. Probar mas particiones hasta que algo pase es otra forma de buscar el pico.

Una estrategia que solo pasa en el plan B nunca sube a prioridad alta: llega a
la Fase 6 marcada como "funciona en las grandes, dudosa en las chicas".

Sea cual sea, la fecha queda en un archivo versionado (propuesta:
`config/research/holdout.yaml`) commiteado antes de la primera corrida. El
cargador de datos del exploratorio **levanta un error** si un rango pedido cruza
el corte. Eso lleva test.

### Ventana exploratoria

Todo lo anterior al holdout se parte en dos:

- **Primeros 2/3: descubrimiento.** Aca se barre la grilla.
- **Ultimo 1/3: verificacion interna.** Se mira una vez por familia, con los
  parametros del centro de la meseta encontrada en el descubrimiento. No es el
  holdout: es un corte barato para descartar lo obviamente sobreajustado sin
  gastarlo.

### Instrumentos

- **Cripto:** spot de Binance, 1x, solo largo (seccion 5 explica por que
  alcanza).
- **Oro:** la regla se valida sobre XAUUSD diario (serie larga, `external.db`),
  con el costo de ejecucion de PAXG sumado aparte y declarado (ROADMAP,
  "Series de validacion frente a series de ejecucion"). El oro ya no es
  exclusivo del sleeve conservador: es un instrumento mas, y entra en el sleeve
  que corresponda al perfil de la familia.
- **Validacion cruzada liviana:** las familias diarias de tendencia se corren
  tambien, con los mismos parametros, sobre las series `crossval` de
  `config/data/external.yaml` que sean `kind: price`. Solo se reporta la
  expectativa y el signo. No hace falta mas en esta etapa.

## 5. Motor

### Sin motor nuevo

Se extiende `backtest/simple.py`, que es la semilla del SimulatedVenue. **Solo
se le agregan cosas que la Fase 4 va a necesitar igual**, para que el trabajo no
se tire:

| Cambio | Por que | Lo necesita la Fase 4 |
|---|---|---|
| Entrada a la apertura de la vela siguiente | Decision cerrada del roadmap; hoy entra al cierre | Si |
| Equity y drawdown mark-to-market por vela | El DD sobre trades cerrados subestima (deuda conocida) | Si |
| Fill del SL al peor entre el nivel y la apertura si la vela abrio del otro lado | El fill al nivel exacto es optimista con gaps | Si |
| Costo por lado = fee taker + slippage, parametrizable por instrumento | Costos pesimistas | Si, como `CostModel` |
| Exposicion como fraccion del equity (default 1,0) | Para escalar a un DD objetivo | Si, en otra forma |

Lo que **no** se agrega: DCA, short, leverage, fills parciales, minimos de
notional, funding, ledger, `Decimal`.

### Por que alcanza spot, largo, 1x

- El roadmap cierra que **el apalancamiento no crea edge**: es eficiencia de
  margen. Una estrategia que no tiene edge a 1x no lo tiene a 5x.
- Sin perps no hay funding que modelar.
- El short queda fuera del exploratorio. Si el agente de planificacion juzga que
  agregarlo es barato y simetrico, puede proponerlo; cada variante short cuenta
  en el N (seccion 6).

### `float` en el motor

Aca no hay dinero ni ledger: son retornos para comparar familias. `float` es
aceptable **en el exploratorio**, y el documento de diseño lo tiene que decir
explicitamente para que nadie lo herede a la Fase 3.

### Metricas

Las de `ROADMAP.md` seccion 3, todas, mas tres especificas del exploratorio:

- **CAGR al DD objetivo del sleeve.** La fraccion de exposicion que lleva el
  max DD mark-to-market al objetivo de diseño en backtest del sleeve de la
  familia, **20% el conservador y 33% el agresivo** (`ROADMAP.md`, "Drawdown
  maximo"; son 30% y 50% en vivo divididos 1,5), y el CAGR que resulta con esa
  fraccion. Es la metrica que mas directamente responde "¿cuanto rinde con el
  riesgo que acepto?". Como el exploratorio no usa apalancamiento, la fraccion
  se topa en 1,0: si una familia no llega al DD objetivo ni con exposicion
  completa, se reporta su DD real y su CAGR a 1x.
- **Costo de ruptura.** El costo por lado que lleva la expectativa a cero. Si es
  menor al doble del costo pesimista asumido, el edge es fragil.
- **N de configuraciones probadas**, por familia y total.

### Benchmarks

Todos sobre la misma ventana, con los mismos costos de entrada y salida, y con
el set completo de metricas (incluido "CAGR al DD objetivo del sleeve", a 20% y
a 33%, para comparar a igual riesgo con familias de los dos sleeves). Cada uno
responde una pregunta distinta:

| Benchmark | Rol | Pregunta que responde |
|---|---|---|
| 50/50 BTC y oro, rebalanceado cada trimestre (F6.6) | **Gate** (seccion 8) | ¿Le gana a la alternativa pasiva que el proyecto eligio? |
| Comprar y mantener BTC | Informativo | ¿El resultado es edge o solo la suba de BTC? |
| Comprar y mantener oro | Informativo | Lo mismo, para las familias que operan oro |
| Cartera cripto equiponderada (BTC, ETH, SOL, XRP), rebalanceo trimestral | Informativo | ¿Es edge o es beta cripto repartida? |
| S&P 500 | Informativo | ¿Rinde mas que la inversion pasiva mas comun? |
| Letras del Tesoro de EE.UU. a 3 meses (FRED `DTB3`) | Piso | ¿Rinde mas que no arriesgar nada? Tambien es la tasa libre de riesgo del Sharpe |
| Regla trivial: largo en BTC cuando cierra sobre su media de 200 dias, sin optimizar | Informativo, destacado | ¿La complejidad paga? Si una familia no le gana a esta regla, no vale lo que cuesta |
| Retorno real (descontando inflacion de EE.UU., FRED `CPIAUCSL`) | Columna extra | ¿Cuanto crece de verdad el poder de compra? |

Notas para el plan:

- **S&P 500:** `external.yaml` no lo tiene (Stooq renombro el simbolo; las
  acciones de EE.UU. las cubre `NASDAQCOM`). FRED
  publica `SP500` con unos 10 anios de historia, que cubre la ventana cripto.
  Es indice de **precio**, sin dividendos: subestima el retorno total en algo
  mas de 1% anual, y el resultado lo tiene que declarar. Si el plan encuentra
  una fuente de retorno total confiable, mejor.
- La regla trivial tiene parametros **fijos** (200 dias, sin barrer). No suma al
  N porque no se optimiza, pero queda registrada como benchmark.
- Agregar series a `external.yaml` con un rol nuevo (por ejemplo `benchmark`)
  puede tocar el codigo de la Fase 1 (`external.py`, `manifest.py`). El plan
  dice cuanto y lo pone como paso propio. Una serie nueva declara su
  `publication_lag_days` y tiene que pasar el control de saltos (`max_gap_days`
  o `daily_since`): `DTB3` es diaria, pero `CPIAUCSL` es mensual, y el plan
  dice como se lee sin romper ese control. FRED ya esta en la allowlist de
  hosts del fetcher; otra fuente habria que agregarla.

## 6. Hipotesis: pre-registro

Antes de correr, el plan fija **como maximo cinco familias**, cada una con:

- La regla en terminos de las reglas que ya existen (26 reglas, 10
  indicadores). Agregar un indicador cuesta lo que dice `CLAUDE.md` seccion 3;
  el plan tiene que justificarlo si lo propone.
- El timeframe y el sleeve al que apunta. **Los sleeves se definen por
  perfil, no por activo** (`ROADMAP.md`, 2026-10-01): el conservador prioriza
  una tasa de acierto alta y el agresivo prioriza el profit; cualquiera opera
  cualquier instrumento. Como se formaliza "priorizar acierto" sin mirar la
  tasa de acierto sola es una decision abierta (`CLAUDE.md` seccion 10): el
  plan propone un criterio para asignar cada familia a un sleeve (por ejemplo,
  por el par tasa de acierto y payoff medido en descubrimiento) y lo deja para
  que Santi lo apruebe. La columna de la tabla de abajo es el perfil ESPERADO
  de la familia, no una asignacion.
- Una razon estructural de por que podria funcionar (tendencia en el oro,
  momentum en cripto, reversion intradiaria). Sin razon, no entra.
- La grilla: gruesa, a lo sumo 3 parametros libres, 3 a 5 valores por
  parametro, espaciada para que una meseta se pueda ver.

Punto de partida sugerido, que el agente puede cambiar justificando:

| # | Familia | Timeframe | Perfil esperado | Instrumentos |
|---|---|---|---|---|
| H1 | Tendencia: precio o EMA rapida sobre EMA lenta, salida por cruce contrario | 1d | Agresivo (acierto bajo, ganadores grandes) | XAUUSD largo, BTC, ETH |
| H2 | Tendencia con filtro ADX y stop por ATR | 4h | Agresivo | BTC, ETH, SOL |
| H3 | Momentum MACD con filtro de tendencia diario (MTF) | 4h | Agresivo | BTC, ETH |
| H4 | Reversion: RSI o Williams %R sobrevendido con filtro de tendencia diario | 1h | Conservador (acierto alto, ganadores chicos) | BTC, ETH |
| H5 | Reversion a la banda de Bollinger | 1h | Conservador | BTC, ETH |

Con la definicion vieja (sleeve por activo) H1 era "el conservador" porque
operaba oro. Con la nueva, el trend following vive en el 30 o 40 por ciento de
acierto (`ROADMAP.md` seccion 3) y cae del lado agresivo, y la reversion a la
media, con acierto alto y algun perdedor grande, del lado conservador. Que una
familia de acierto alto cumpla ademas el drawdown de 20% es justo lo que el
exploratorio tiene que medir: no se da por hecho.

**Todas las configuraciones que se corren quedan registradas** (familia,
parametros, instrumento, ventana, metricas) en un archivo versionado, por
ejemplo `docs/research/exploratorio/corridas.jsonl`. El N de ese archivo pasa
tal cual a la Fase 6 para el Deflated Sharpe (F6.4). Las corridas que "no
cuentan porque habia un bug" tambien quedan, marcadas.

Una familia que no esta en el pre-registro no se agrega a mitad de camino. Si
aparece una idea nueva, se anota para la Fase 6.

## 7. Nivel de exigencia

El criterio: **se mantiene todo lo que evita engañarse; se relaja todo lo que
solo hace falta para operar.**

### Se mantiene

| Que | Por que |
|---|---|
| Holdout sellado, con error si se cruza | Es irrecuperable si se toca |
| Sin look-ahead: velas cerradas, entrada a la apertura siguiente | Un edge con look-ahead es cero |
| Guard de truncamiento para cualquier regla o indicador nuevo | Invariante 1 |
| Costos pesimistas y sensibilidad al doble | La mayoria de los edges intradiarios mueren en los costos |
| DD mark-to-market por vela | El de trades cerrados miente |
| Meseta, no pico: se reporta la vecindad | Invariante 7 |
| Pre-registro y registro de todas las corridas | Sin N real, cualquier resultado es sospechoso |
| `strategy-validator` sobre el plan y sobre el resultado | Es el gate que existe para esto |

### Se relaja

| Que | Como | Donde se recupera |
|---|---|---|
| Documento de diseño | Una propuesta corta (objetivo: menos de 400 lineas), no la plantilla de 9 secciones completa | Fase 6 |
| Tests | Solo para los cambios del motor que sobreviven a la Fase 4 y para el sello del holdout. Los scripts de barrido y reporte, sin tests | Fase 4 y Fase 6 |
| Gates por paso | Ninguno por paso. `mutation-tester` una vez sobre los cambios del motor; `design-reviewer` una vez, para confirmar que no nacio un motor paralelo | — |
| Walk-forward anclado | Reemplazado por el corte 2/3 y 1/3 | Fase 6 |
| Deflated Sharpe | Se calcula como dato informativo, no como gate | Fase 6 |
| Validacion cruzada | Solo signo y expectativa, solo familias diarias | Fase 6 |
| Sizing | Fraccion fija de exposicion, escalada al DD objetivo del sleeve (20% o 33%) | Fase 4 |
| DCA, short, leverage, funding, fills duales | Fuera | Fases 4 y 6 |
| `Decimal` | `float` | Fase 3 |

### Tiempo

**Timebox: dos semanas de trabajo** desde que se aprueba el plan (la Fase 1 ya
esta cerrada). Si a las dos
semanas no hay respuesta, eso tambien es informacion: se reporta lo que hay y se
decide con eso. No se extiende por defecto.

## 8. Criterios de decision

Los umbrales de abajo son una **propuesta**; el agente puede ajustarlos
justificando y Santi los aprueba **antes** de correr. Decidirlos despues de ver
los resultados es exactamente el sesgo que se quiere evitar.

Una familia **pasa** si, despues de costos pesimistas:

1. En descubrimiento, el centro de su mejor meseta supera al benchmark 50/50 en
   Sharpe **y** en Calmar.
2. **Meseta:** al menos 70% de los vecinos inmediatos (un paso de grilla en cada
   parametro) conservan un Calmar de al menos la mitad del centro.
3. **Verificacion interna:** en el ultimo tercio, con los mismos parametros,
   expectativa positiva y Calmar de al menos la mitad del de descubrimiento.
4. **Muestra:** al menos 30 trades por instrumento en diario, 100 en intradia,
   contados despues del warmup de la familia (seccion 3).
5. **Mas de un instrumento:** los mismos parametros pasan 1 a 3 en al menos dos
   instrumentos, o, para el oro, expectativa positiva en la mayoria de las
   series de validacion cruzada.
6. **Costo de ruptura** de al menos el doble del costo asumido.

Con eso sale una de tres conclusiones:

| Resultado | Significa | Que se hace |
|---|---|---|
| **GO completo** | Pasa alguna familia intradiaria (4h o 1h), del sleeve que sea | Se sigue el roadmap tal cual, con candidatos para la Fase 6 |
| **GO reducido** | Solo pasa tendencia diaria (H1 o similar) | **Las Fases 2 a 5 se recortan**: solo spot, sin perps, sin funding, sin leverage, sin fills duales, un tick por dia. Es mucho menos para construir |
| **NO-GO** | No pasa nada | Antes de construir mas: o se amplian las hipotesis con una razon nueva, o se acepta que la alternativa honesta es el benchmark pasivo rebalanceado, que es casi sin codigo |

El GO reducido es probablemente el resultado mas valioso de todo el ejercicio:
puede ahorrar la mitad del trabajo de las Fases 2 a 5.

## 9. Entregables

1. `docs/research/EXPLORATORIO_DISENO.md`: el plan, lo escribe el agente.
   Incluye el pre-registro de la seccion 6 y los umbrales de la seccion 8.
2. `config/research/holdout.yaml`: el corte, commiteado antes de correr.
3. Los cambios a `backtest/simple.py` de la seccion 5, con sus tests.
4. `docs/research/exploratorio/corridas.jsonl`: todas las corridas.
5. `docs/research/RESULTADO_EXPLORATORIO.md`: por familia, la superficie
   (tabla o heatmap de la meseta), las metricas de la seccion 5 contra los
   benchmarks, la verificacion interna, y la conclusion GO / GO reducido /
   NO-GO con su justificacion.
6. El reporte del `strategy-validator` sobre el resultado, en
   `docs/reportes_agentes/strategy-validator/`.

## 10. Decisiones de Santi

El agente de planificacion **las presenta con opciones y se frena**; no las
resuelve (`CLAUDE.md` seccion 10):

1. Politica del holdout para las series cortas (seccion 4: a, b o c).
   **Cerrada: (c), con (b) y (a) como plan B para las de prioridad baja.**
   Ver "Como queda la politica del holdout" en la seccion 4.
2. Umbrales de la seccion 8.
3. Fee y slippage pesimistas por instrumento. Punto de partida sugerido: 0,10%
   de fee taker mas 0,05% de slippage por lado en cripto spot. En PAXG, el
   paso 16 midio un spread efectivo mediano de 4,6 bps (p95 7,9 bps): medio
   spread por lado son ~2,3 bps en la mediana y ~4 bps en el p95, asi que el
   mismo 0,10% + 0,05% es pesimista tambien para PAXG; el plan lo confirma o
   propone otro numero. La tabla de fees vigente y el escenario sin la promo
   de 0% maker siguen abiertos (`CLAUDE.md` seccion 10): el exploratorio usa
   taker pleno.
4. Si el resultado del exploratorio puede cambiar el alcance de las Fases 2 a 5
   (el caso GO reducido), o solo informa.
5. La lista final de familias del pre-registro.
6. Si algun benchmark ademas del 50/50 pasa a ser gate. Candidatos: la regla
   trivial de la media de 200 dias y las Letras del Tesoro. La propuesta los
   deja como informativos.
7. **Nuevas con la Fase 1 cerrada:**
   - El criterio para asignar una familia a un sleeve (seccion 6), que toca la
     decision abierta de como se formaliza el objetivo de cada sleeve.
   - Que hacer con los huecos de spot por familia: `on_gap="allow"` o acortar
     el rango (seccion 3).
   - Si el reparto 75/25 entre sleeves, que se justificaba en que el
     conservador era el oro con su serie larga, entra en el exploratorio o se
     deja para la Fase 6 (`CLAUDE.md` seccion 10).

## 11. Riesgos

| Riesgo | Como se nota | Que se hace |
|---|---|---|
| Se mira el holdout "sin querer" | El cargador levanta error; test | No hay forma legitima de saltearlo |
| El exploratorio sesga la Fase 6 hacia lo que encontro | Inevitable | Se acepta, y por eso el N del exploratorio se suma al de la Fase 6 |
| Se agregan familias o se mueven umbrales despues de ver resultados | Diff del pre-registro posterior a la primera corrida | Lo agregado no cuenta como resultado, va a la Fase 6 |
| El motor extendido diverge del que va a hacer la Fase 4 | `design-reviewer` | Los cambios se limitan a los de la tabla de la seccion 5 |
| Un "casi pasa" se empuja hasta que pasa | Muchas corridas en la misma familia en `corridas.jsonl` | El N las cuenta; el `strategy-validator` lo mira |
| Se confunde una suba de cripto con edge | La familia no le gana al comprar y mantener | Los benchmarks existen para eso |

---

## 12. Prompt para el agente de planificacion

Pegar en un chat nuevo, con Opus o Fable y esfuerzo alto (la Fase 1 ya esta
cerrada):

```
Planifica el research exploratorio descripto en
docs/research/PROPUESTA_EXPLORATORIO.md.

Antes de escribir nada, lee:
- CLAUDE.md entero, sobre todo las invariantes 1, 6, 7 y 8.
- docs/research/PROPUESTA_EXPLORATORIO.md entero. Es el mandato: el alcance,
  el nivel de exigencia y lo que queda afuera ya estan decididos ahi.
- docs/ROADMAP.md, secciones 1 (capital y definicion de los sleeves,
  universo, drawdown por sleeve, apalancamiento), 3 (metricas) y 6
  (decisiones cerradas).
- docs/FASES.md, Fases 4 y 6, para que lo que propongas no choque con lo que
  esas fases van a construir.
- src/sr_aurum/backtest/simple.py, src/sr_aurum/config/, src/sr_aurum/rules/
  y src/sr_aurum/data/, para saber que reglas, indicadores y cargadores
  existen de verdad.
- config/data/universe.yaml, config/data/external.yaml y
  config/data/known_gaps.yaml, y el estado real de la base:
  docs/research/HUECOS.md, RESULTADO_PAXG.md y REFERENCIA_INDICADORES.md
  (warmups por indicador: definen cuanta muestra queda por familia).

Entregame docs/research/EXPLORATORIO_DISENO.md, de menos de 400 lineas, con:

1. El pre-registro: las familias (maximo cinco), cada una con su regla
   expresada en las reglas existentes, timeframe, perfil esperado,
   instrumentos, razon estructural, grilla, cuantas velas quedan despues del
   warmup en cada instrumento, y que se hace con los huecos de spot. Si
   propones un indicador nuevo, justificalo.
2. Los cambios a backtest/simple.py, con firma y comportamiento, y sus tests.
   Nada que no este en la tabla de la seccion 5 de la propuesta.
3. Como se sella el holdout y el test que lo protege.
4. Como se registran las corridas y como se calculan las metricas, incluidas
   "CAGR al DD objetivo del sleeve" (20% y 33%) y "costo de ruptura". Como se
   calculan los benchmarks de la seccion 5 y de donde sale cada serie.
5. Los umbrales de decision, partiendo de la seccion 8 de la propuesta.
6. Los pasos, cada uno terminando con la suite verde, y en que momento corren
   el design-reviewer, el mutation-tester y el strategy-validator.
7. El formato de RESULTADO_EXPLORATORIO.md.

Reglas:
- No escribas codigo en este paso. Solo el plan.
- Las decisiones de la seccion 10 de la propuesta son de Santi: presentalas
  con opciones y tu recomendacion, y frena ahi. No elijas por el.
- No agregues exigencia que la propuesta relajo a proposito. Si crees que algo
  relajado es peligroso, decilo como riesgo con su razon; no lo reintroduzcas
  en silencio.
- Si algo de la propuesta rompe una invariante de CLAUDE.md, frena y
  explicalo. Las invariantes ganan.
- El plan no mira el holdout ni propone nada que lo requiera.
```
