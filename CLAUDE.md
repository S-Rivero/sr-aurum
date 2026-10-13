# CLAUDE.md — sr-aurum

Guia de trabajo para el asistente. Leer entero antes del primer cambio.

Sistema de trading algoritmico, un operador, capital de USD 1.000 a 3.000.
Objetivo formal: **maximizar CAGR sujeto a una restriccion de drawdown maximo**.
CAGR solo no es optimizable (cualquier edge positivo sube su CAGR con leverage
hasta reventar); el drawdown es la restriccion que hace que el problema este
bien planteado.

---

## 0. Que existe hoy

**Fase 1 cerrada. El sistema NO opera y no toca dinero.**

| Existe | No existe todavia |
|---|---|
| Arbol de reglas con Singletons y alineacion MTF | Ledger |
| 11 indicadores, 31 reglas como plugins (la SMA y `ema_trend_down`, del exploratorio) | Conexion a exchange con claves u ordenes (Fase 4) |
| Config de estrategias en YAML con validacion | Puerto de venue y CostModel |
| Pipeline de indicadores y calculo de warmup | Motor de backtest real (`TradingLoop`) |
| Backtest semilla, sin ledger ni sizing: apertura siguiente, entrada en el flanco, largo y corto, funding, equity por vela (exploratorio, tanda 1) | Research |
| Engine de SQLite con migraciones atomicas | Cualquier cosa que mande una orden |
| Store de velas 1m (`market.db`) desde los dumps de Binance Data Vision con checksum, precios como enteros exactos, cuarentena de velas imposibles | |
| Resampleo verificado contra el 1h de Binance, `load_frames` y `FrameCache` | |
| Huecos detectados y explicados: 51, 0 sin explicar (`docs/research/HUECOS.md`) | |
| Historico de funding con timestamps reales (API publica, solo lectura) | |
| Series externas en `external.db`: oro largo y set de validacion cruzada | |
| Mediciones de PAXG: premio, spread, USDT/USDC, fin de semana (`docs/research/RESULTADO_PAXG.md`) | |
| Indicadores verificados contra TA-Lib, warmups medidos con el store real y margen 1,5x (`docs/research/REFERENCIA_INDICADORES.md`) | |
| CLI `python -m sr_aurum.data` (`sync`, `funding`, `gaps`, `external`, `paxg-aggtrades`, `paxg-report`) | |
| Research exploratorio, tandas 0 a 3: sello del holdout (`research/holdout.py`, corte 2023-10-01), `backtest/position.py`, `backtest/metrics.py`, `research/plateau.py`, `research/decision.py`, `research/benchmarks.py`, el pre-registro (`config/research/exploratorio.yaml`, `research/preregistro.py`: siete familias en dos variantes) y los scripts de `scripts/exploratorio/` (runner, registro, benchmarks, reporte y calibracion sintetica) | El motor de backtest, Fase 2 (diseño escrito, sin aprobar) |
| Research exploratorio, corrido y cerrado (2026-10-09): el registro de las 892 corridas (`docs/research/exploratorio/corridas.jsonl`, `trades/`, `centros.json`), `docs/research/RESULTADO_EXPLORATORIO.md` y los reportes del `strategy-validator` sobre el resultado (v0.1, v0.2 y la pasada paralela v0.2b) | Una estrategia validada: el exploratorio no la dio |

Varias invariantes de la seccion 1 hablan de modulos que todavia no se
escribieron. **Estan ahi como contrato para cuando se escriban, no como
descripcion de lo que hay.** No importes `sr_aurum.ledger` ni
`sr_aurum.venue`: no existen. Las unicas llamadas de red son GET publicos e
idempotentes de datos (`data/download.py`, `data/funding.py`,
`data/external.py`); la capa de ordenes no los reusa (docstring de
`download.py`).

**El research exploratorio esta cerrado (2026-10-09).** Iba entre la Fase 1 y
la Fase 2; plan y pre-registro en `docs/research/EXPLORATORIO_DISENO.md`
(v0.6), resultado en `docs/research/RESULTADO_EXPLORATORIO.md`. Como leerlo:

- **Conclusion formal: GO reducido.** Ninguna de las doce variantes cripto
  paso. Paso una sola de catorce: el cruce de EMAs diario del oro, solo largo
  (F=10, S=200).
- **Ese GO no alcanza por si solo para recortar las Fases 2 a 5** a "solo spot,
  sin perps ni funding" (REDISEÑO acotado del `strategy-validator`, reportes
  `REPORTE_VALIDACION_EXPLORATORIO_RESULTADO_v0.1.md`, `v0.2` y `v0.2b`): en
  verificacion la regla rinde menos que tener oro, un solo trade explica el 78%
  del retorno de descubrimiento y el pase depende del umbral de meseta de un
  cuarto. Un recorte es una decision de Santi escrita en `docs/ROADMAP.md`.
- **No se re-corre ni se ajusta nada de ese exploratorio.** El pre-registro
  (`config/research/exploratorio.yaml`, `holdout.yaml`) y el registro quedan
  como estan. El holdout sigue sin tocar.
- En `RESULTADO_EXPLORATORIO.md` hay bloques escritos a mano (secciones 1, 3 y
  8) que `report.py reporte` pisa si se vuelve a correr sobre ese archivo.

**En curso (2026-10-09): el diseño de la Fase 2, el motor de backtest**
(`docs/FASES.md`, "Fase 2"; diseño escrito y sin aprobar en
`docs/fases/FASE_2_DISENO.md`; rama `fase_2-motor`). Santi cambio el orden y
las fases se renumeraron: primero el motor definitivo, despues el research con
ese motor (Fase 3; la propuesta del exploratorio 2,
`docs/research/PROPUESTA_EXPLORATORIO_2.md`, es su insumo), y solo si algo gana
plata, la conexion a Binance (4), el ledger para operar (5) y el vivo con el
canario (6). Los codigos de requisitos (F2.x, F3.x...) conservan su numero
original por tema; la tabla esta al principio de `docs/FASES.md`. Nada se
construye hasta que Santi apruebe el diseño. Ver seccion 6.

---

## 1. Invariantes duras

No se negocian. Un cambio que las rompa no entra, aunque los tests pasen.

1. **Sin look-ahead.** Toda vela usada para decidir esta CERRADA. El guard
   generico es `tests/test_truncation_invariance.py`: el valor en `t` no puede
   cambiar cuando se agregan velas posteriores a `t`. Un indicador o una regla
   nueva tiene que quedar cubierto ahi.
2. **Ningun `float` toca dinero.** Cuando exista el ledger, todo importe y toda
   cantidad son `Decimal`. El borde con el exchange y con pandas convierte;
   nada mas abajo usa `float`.
3. **La invariante contable es exacta:**
   `capital_inicial + PnL_realizado - fees - funding == capital_actual`.
   Se asierta, no se comenta. Nada de `max(0, ...)` que la esconda.
4. **El exchange es la fuente de verdad.** El estado se reconstruye desde el
   exchange, nunca desde memoria ni desde un archivo suelto. Divergencia de
   reconciliacion fuera de tolerancia = HALT.
5. **Idempotencia por `clientOrderId` deterministico.** Un reintento tras
   timeout no puede duplicar una orden.
6. **Backtest y live comparten codigo de decision.** Si corren logica distinta,
   el gate de tracking error no puede existir: no hay con que comparar.
7. **El sweep verifica mesetas, no elige picos.** Un resultado que se cae al
   mover un lookback de 50 a 55 no es edge, es un accidente.
8. **El holdout se mira UNA sola vez.** Si falla, la estrategia se cayo. No se
   reintenta con otros parametros: eso lo quema para siempre.
9. **Retiros DESHABILITADOS en la API key**, con IP whitelist. Es configuracion
   en el panel de Binance, no codigo, y es el control mas importante que hay.
10. **Nada de secretos ni `.db` en git.** Ver `.gitignore`; el workflow de CI
    lo verifica en cada corrida.

---

## 2. Estructura

```
config/strategies/*.yaml   Config de estrategias. FUENTE DE VERDAD, versionada.
config/research/holdout.yaml  Corte del holdout y exposicion conocida. Versionado.
config/research/exploratorio.yaml  Pre-registro del exploratorio: familias, grillas,
                             ventanas, costos y umbrales. NO se edita despues de la
                             primera corrida.
scripts/exploratorio/      Runner, registro, benchmarks, reporte y calibracion del
                             exploratorio. Sin tests propios; leen datos solo por
                             research/holdout.py.
config/data/               Config de datos, versionada:
  universe.yaml              Series de velas 1m (venue, symbol, since).
  external.yaml              Series externas: oro largo y validacion cruzada.
  known_gaps.yaml            Huecos explicados, con motivo. La evidencia esta
                             en docs/research/HUECOS.md.
src/sr_aurum/
  rules/                   Arbol de reglas + plugins de indicadores.
    rule_classes.py          Rule / OperatorRule / ExplicitRule / IndicatorRule,
                             RULES_SINGLETONS, INDICATOR_CALC_CATALOG,
                             _align_to_base (semantica MTF), evaluate_tree.
    _helpers.py              Primitivas: EWM, true range, cruces, giros.
    _<indicador>.py          Un plugin por indicador. Se auto-registra.
  pipeline/                Calculo de indicadores y plan de carga de velas.
  config/                  Schema Pydantic + loader YAML.
  persistence/             Conexion SQLite + migraciones atomicas por user_version.
  backtest/simple.py       Semilla del SimulatedVenue. NO es el motor final.
  backtest/position.py     Aritmetica pura de una posicion (costos, lados, funding,
                             equity). Contrato del exploratorio; no es otro motor.
  backtest/metrics.py      Metricas del exploratorio, puras (semilla de engine/metrics).
  research/holdout.py      Sello del holdout: unica puerta de los scripts a data/.
  research/plateau.py      Centro y vecindad de la meseta (invariante 7).
  research/decision.py     Criterios de la seccion 5 del plan y el tablero.
  research/benchmarks.py   Cartera 50/50, comprar y mantener, deflactor.
  research/preregistro.py  Cargador de config/research/exploratorio.yaml (el pre-registro).
  data/                    Datos de mercado (Fase 1). No importa config ni rules.
    timeframes.py            Catalogo unico de timeframes (lo usa pipeline).
    schema.py                DDL y migraciones de market.db y external.db.
    candles.py               Alta y consulta de velas 1m como enteros; cuarentena.
    download.py              Dumps de Data Vision con checksum, parseo, sync.
    gaps.py                  Huecos: deteccion, clasificacion, reporte.
    resample.py              1m -> superiores, load_frames, FrameCache.
    funding.py               Historico de funding con timestamps reales.
    external.py              Series diarias externas (Stooq, FRED, CSV).
    manifest.py              Modelos y carga de config/data/*.yaml.
    paxg.py                  Mediciones de PAXG (F1.11, F1.12).
    cli.py, __main__.py      `python -m sr_aurum.data <subcomando>`.
data/                      Estado local, FUERA de git (/data/ en .gitignore):
                             market.db, external.db, raw/ con los zips.
tests/                     1237 al cerrar Fase 1; 2076 al cerrar el exploratorio. Ver seccion 4.
  fixtures/indicators/       Paridad: salida congelada de cada _calc_ (regresion).
  fixtures/reference/        Referencia externa: TA-Lib, con generate.py y meta.json.
  fixtures/binance/          Recortes reales de Binance: resampleo y peores
                             inicios del warmup, con su procedencia.
  fixtures/external/         Muestra de Stooq para external.py.
.claude/agents/            Los cinco gates de revision (seccion 9) y dos agentes
                             de trabajo: design-writer (escribe o corrige un
                             diseño) y step-implementer (construye pasos). Como
                             se invocan: docs/ORQUESTADOR_FASES.md, seccion 4.
docs/ROADMAP.md            Escalas y decisiones del proyecto. El POR QUE.
docs/FASES.md              Requerimientos por fase. El QUE. LEER antes de cada fase.
docs/PLANTILLA_DISENO_FASE.md  Como se pasa de requerimiento a diseño.
docs/ORQUESTADOR_FASES.md  Protocolo del PM que reparte los pasos de una fase.
docs/fases/                Diseños detallados, uno por fase, e indice (README).
docs/PLAN_FASE_0.md        Auditoria de Aurum y plan del port.
docs/research/             Investigaciones (universo, hosting, con sus prompts)
                             y resultados de la Fase 1: HUECOS.md,
                             RESULTADO_PAXG.md, REFERENCIA_INDICADORES.md.
                             REPOS_EXTERNOS.md: repos de terceros que sirven de
                             referencia, por fase. LEER su seccion antes de
                             diseñar cada fase.
docs/reportes_agentes/     Reportes de los gates, por agente y version.
```

**Config vs estado.** El YAML versionado es config: se lee, se rehidrata, se ve
en el diff quien cambio que parametro y cuando. SQLite es estado durable:
velas, ordenes, fills, posiciones, asientos. No se mezclan. Una estrategia en
una tabla no es auditable; una posicion en un YAML no es durable.

---

## 3. Como se agrega un indicador

Un archivo, nada mas. `src/sr_aurum/rules/_<nombre>.py` con cuatro partes:

1. `_calc_<nombre>(df, spec) -> dict[rol, Series]` y registro en
   `INDICATOR_CALC_CATALOG`.
2. `_pipeline_<nombre>(cfg) -> list[dict]` con `kind`, `timeframe`, params y
   `cols`.
3. `_warmup_<nombre>(cfg) -> int`.
4. Una o mas `IndicatorRule`, cada una con su `_eval_*`.

El `__init__.py` lo descubre solo. No hay switch central que tocar.

Despues, obligatorio:
- Sumar los parametros nuevos a `PARAM_POOL` en `tests/conftest.py`.
- Sumar el kind a `INDICATOR_SPECS` y generar su fixture de paridad.

Si no, fallan `test_every_rule_param_is_covered` y
`test_every_registered_kind_has_a_fixture`, que existen justamente para eso.

---

## 4. Los tests

| Archivo | Que protege |
|---|---|
| `test_truncation_invariance.py` | **Look-ahead.** El guard mas importante. |
| `test_indicator_parity.py` | Regresion del port desde Aurum. |
| `test_rules_tree.py` | Arbol, MTF, validacion, no-mutacion de la config. |
| `test_config_yaml.py` | Rechazo de configs invalidas. |
| `test_backtest.py` | Ciclo de vida de un trade, SL/TP, ejes no soportados. |
| `test_pipeline.py` | Calculo y colocacion de columnas. |
| `test_warmup.py` | Timeframe base y plan de carga. |
| `test_persistence.py` | Pragmas de SQLite y migraciones. |
| `test_holdout_seal.py` | **Holdout.** El sello y el test estatico de que nada lee `data/` por fuera. |
| `test_backtest_position.py` | Costos, lados, funding y equity de una posicion. |
| `test_backtest_metrics.py` | Metricas: exceso de timing, costo de ruptura, CAGR al DD objetivo. |
| `test_research_plateau.py`, `test_research_decision.py`, `test_research_benchmarks.py` | Centro de la meseta, criterios del GO y benchmarks. |
| `test_research_preregistro.py` | El pre-registro versionado: familias, grillas, ventanas y umbrales tal como estan escritos en el plan. |
| `test_exploratorio_integration.py` | Cada celda del pre-registro corre en el motor en las dos variantes, sin look-ahead, y pasa por metricas, meseta y decision. |

```bash
pytest                  # TODO, slow incluido. Obligatorio antes de commitear; es lo que corre el CI.
pytest -m "not slow"    # Solo para iterar mientras se trabaja. No vale para commitear.
pytest -n auto --dist loadfile   # TODO, en paralelo (pytest-xdist): ~25 s en vez de ~60. Vale para commitear.
```

**Que es `slow`:** una funcion de test cuyos casos suman mas de 1 s, o con
algun caso de mas de 0,3 s, medido con `pytest --durations=0`. En la practica:
barridos exhaustivos de truncamiento, property tests de hypothesis, subprocesos
(`python -m`, `git`) y servidores de loopback. Un test nuevo que cruce el umbral
lleva `@pytest.mark.slow`; el marker nunca justifica saltearse la suite completa.

**En paralelo:** `--dist loadfile` mantiene juntos los tests de cada archivo,
que es el orden en que se escribieron. El CI corre en serie, sin `-n`. Un test
nuevo no puede depender de un puerto fijo, de una ruta fuera de `tmp_path` ni
de estado global que deje otro test.

**Los fixtures de paridad NO son fuente de verdad.** Prueban que el port no
cambio numeros. La cadena es: motor viejo de Aurum, plugins de Aurum, estos
CSV, sr-aurum. En ningun eslabon hay una referencia externa.

> **Regla de precedencia:** cuando en Fase 1 se compare contra TradingView,
> talib o pandas_ta y discrepe con un fixture, **gana la referencia externa**.
> El fixture se regenera y se anota el cambio. Un fixture solo sirve para que
> un cambio no pase desapercibido.

---

## 5. Deuda conocida

**Resuelta en la Fase 1** contra TA-Lib (pasos 12 a 15): la siembra de los EWM
(SMA del periodo), el empate de DM en el ADX (anula los dos) y el warmup del
PSAR (medido con el store real: 275 velas, 413 con margen 1,5x). Ademas
aparecieron y se corrigieron la desviacion poblacional de Bollinger y el flip
del PSAR (pasos 14 y 15) y el 0/0 del ADX con velas planas (paso 18).
Evidencia: `tests/test_indicator_reference.py` (con `XFAIL` vacia) y
`docs/research/REFERENCIA_INDICADORES.md`.

**Abierta, del port:**

- **El rol `vwap`** es un VWAP rolling sobre `period` velas, no el anclado a la
  sesion que muestra TradingView. Los nombres de las reglas sugieren otra cosa.
- ~~**El drawdown del backtest** es sobre trades cerrados~~: resuelta en el
  exploratorio (paso 7). El motor semilla mide el equity y el drawdown por vela,
  mark-to-market, con `equity_curve` de `backtest/position.py`.

**Abierta, de la Fase 1** (detalle en `docs/research/REFERENCIA_INDICADORES.md`,
"Limitaciones", y `docs/research/HUECOS.md`):

- **El warmup del PSAR no escala con la aceleracion.** 413 es para
  (0.02, 0.02, 0.2). Con (0.01, 0.01, 0.1) la convergencia pide hasta 605
  velas en 1h y 419 en 4h: una regla con un PSAR mas lento carga menos
  historia de la que necesita y **ningun test lo detecta**.
- **El peor caso real del MACD (195, XRPUSDT spot 1h) no esta en un recorte.**
  Esta como dato literal (`UNPINNED_WORST_NEED` en
  `tests/test_warmup_sufficiency.py`); si una re-medicion lo cambia, hay que
  cambiar el literal a mano.
- **Los warmups se midieron con parametros canonicos** y sobre lo observado:
  el margen 1,5x no es una cota. 1m, 5m y 15m solo sobre dos dias de datos.
- **Los huecos de spot son simultaneos en todos los pares** y
  `load_frames(on_gap="raise")` corta todo rango que los toque. Que hacer
  (`allow`, acortar el rango o decidir sobre el perpetuo) se decide por
  estrategia y antes de mirar resultados (`HUECOS.md`, conclusiones).

**Abierta, del exploratorio:**

- **Un stop no llena si el extremo de la vela toca exacto su nivel** y el
  nivel quedo corrido un ulp por punto flotante (`backtest/simple.py`). Santi
  decidio no arreglarlo en el motor semilla (2026-10-07): es despreciable y el
  motor de la Fase 2 (motor de backtest) no lo va a tener. Detalle en
  `docs/research/exploratorio/PLAN_ARREGLOS_TANDA1.md`, seccion 2.
- **Tres pendientes chicos del gate del paso 2c**
  (`sync --completar-mensuales`), sin hacer; ninguno es de seguridad.
  D1: con la opcion, el sync lista 41 "faltantes" de PAXG que no son huecos
  (dias anteriores al listado). D2: un diario de completado sin `.CHECKSUM` no
  se vuelve a verificar. D3: faltan dos tests de propagacion de errores.
  Detalle en
  `docs/reportes_agentes/security-reviewer/REPORTE_SEGURIDAD_EXPLORATORIO_PASO2C_v0.1.md`.
- **Lo que el exploratorio dejo anotado para el research (Fase 3)** esta en
  `RESULTADO_EXPLORATORIO.md`, seccion 8, y en el reporte v0.1 del
  `strategy-validator` sobre el resultado: una familia de un solo instrumento
  necesita calibracion propia, el criterio fuera de muestra tiene que comparar
  contra el gate, y la mediana de una vecindad no deberia incluir al centro.
  `Preregistro.runs("chicas")` no arma la etapa si una chica no tiene ventana
  operable (el caso mixto no esta cubierto).

Los pendientes de seguridad de la Fase 1 estan en `docs/FASES.md`, Fase 4 (Conexion a Binance),
"Pendientes heredados de la Fase 1".

**No portado a proposito:** `rsi_bullish_divergence`. Usaba
`rolling(2*window+1, center=True)`, leia 5 velas al futuro, y sobrevivio un port
entero sin que nadie lo viera. Si se quiere la divergencia, se escribe causal
(pivote confirmado `window` velas despues) y tiene que pasar el guard de
truncamiento.

---

## 6. Roadmap

**El roadmap completo, con las escalas del proyecto y cada fase explicada, vive
en `docs/ROADMAP.md`.** Aca queda solo el resumen.

Fase 0 (hecha) es el stack de senales: reglas, indicadores, config, backtest
semilla, 128 tests.

Fase 1 (hecha) son los datos: store de velas 1m con checksum y cuarentena,
huecos explicados, funding real, series externas, mediciones de PAXG e
indicadores verificados contra TA-Lib con warmups medidos; 1237 tests. Diseño
en `docs/fases/FASE_1_DISENO.md`.

Orden vigente desde el 2026-10-09 (Santi), con las fases renumeradas:

```
1. Datos      (hecha) Store de velas 1m, huecos, funding real, serie larga de
              oro, indicadores verificados contra referencia externa.
2. Motor de backtest   TradingLoop(clock, venue) + venue simulado (spot y
              perpetuo, costos, specs) + libro contable en memoria en Decimal
              con la invariante asertada. Salidas combinadas, apalancamiento,
              carteras con reserva, aportes.  -> gates: ledger-auditor,
              design-reviewer
3. Research   Con ese motor: variantes, test con precios inventados, meseta,
              holdout una vez.  -> gate: strategy-validator
   -- Santi decide si algo gana plata. Si no, se cae o se replantea. --
4. Conexion a Binance   Adaptador real, clientOrderId deterministico, rate
              limit, testnet.  -> gate: security-reviewer
5. Ledger para operar   Diario persistente, recuperacion, reconciliacion
              contra el exchange, halt.  -> gate: ledger-auditor
6. Vivo y canario   WallClock + BinanceVenue, Telegram, kill switch, VPS.
              USD 100 durante seis semanas.
```

Los requisitos de `docs/FASES.md` conservan sus codigos por tema (F2.x venue,
F3.x ledger, F4.x loop, F5.x vivo, F6.x research, FM.x motor).

**Requerimientos detallados por fase: `docs/FASES.md`.** Cada fase se diseña
con `docs/PLANTILLA_DISENO_FASE.md` antes de escribir codigo, y el diseño queda
en `docs/fases/FASE_N_DISENO.md`.

Lo que no es negociable, y lo que cambio:

**Backtest y live son el mismo `TradingLoop(clock, venue)`.**
Backtest es `HistoricalClock + SimulatedVenue(CostModel)`. Live es
`WallClock + BinanceVenue`. Mismo ledger, mismo riesgo, misma decision.
`backtest/simple.py` es la semilla del SimulatedVenue, no un motor paralelo.

**El canario** valida plomeria (que las ordenes salen, que el ledger cierra, que la
reconciliacion da cero, que se recupera de un crash), no economia. Antes corria
en paralelo al research; ahora va despues, y solo si el research encuentra algo
que gane plata: no se construye la conexion al exchange para una estrategia que
no existe.

---

## 7. Lo que NO hacer

- **No agregar un indicador sin sumarlo a `PARAM_POOL` y a los fixtures.**
- **No usar `float` para dinero**, ni siquiera "por ahora".
- **No tratar `config/strategies/dev_smoke.yaml` como una estrategia.** Es un
  fixture de smoke test. Nadie corrio research sobre esa combinacion.
- **No mover config a SQLite** ni estado a YAML.
- **No introducir ORM ni NoSQL.** La persistencia es `sqlite3` con SQL
  explicito: el ledger tiene que poder leerlo de punta a punta una persona que
  audita.
- **No agregar un `except` que se trague un error de dinero.**
- **No elegir parametros por el maximo de una metrica** sin mirar la vecindad.
- **No tocar el holdout** mas de una vez.
- **No reintentar una escritura al exchange sin `clientOrderId`.**
- **No portar mas codigo de Aurum sin auditarlo.** Lo que valia la pena ya esta
  aca; el resto se descarto por razones escritas en `docs/PLAN_FASE_0.md`.

---

## 8. Como se trabaja

**Una fase por vez.** Se diseña con `docs/PLANTILLA_DISENO_FASE.md` a partir de
los requerimientos de `docs/FASES.md`, el diseño se aprueba, y recien despues se
escribe codigo. El diseño queda en `docs/fases/FASE_N_DISENO.md`.

**Una rama por fase**, con pull request. El CI solo corre en pull requests y en
pushes a `main`. El merge es con `--no-ff` y sin squash: cada paso de
construccion es un punto valido para bisectar.

**Un commit por paso de construccion, y cada paso termina con la suite verde.**
Si un paso no se puede verificar solo, son dos pasos.

**Los tests van en el mismo commit que el codigo que prueban.** Un test escrito
despues se escribe para que pase el codigo que existe, no para especificar el
comportamiento. El diseño de los tests si va antes, en la seccion 6 del
documento de diseño. Para property tests eso es literal: la propiedad es la
especificacion y se escribe primero.

---

## 9. Los gates

Cinco subagentes en `.claude/agents/`. **No se invocan solos: hay que pedirlos
por nombre**, y como arrancan con contexto limpio hay que decirles que mirar.
La forma util es "corré el ledger-auditor sobre el diff de esta rama contra
main", no "revisá".

| Agente | Cuando |
|---|---|
| `design-reviewer` | Cuando un modulo funciona, antes de construir el siguiente encima. No en cada commit. |
| `ledger-auditor` | Antes de mergear cualquier cosa que toque dinero. |
| `security-reviewer` | Antes de mergear diffs de red, config o secretos. |
| `strategy-validator` | Antes de aceptar cualquier resultado de backtest. |
| `mutation-tester` | Despues de un paso de construccion o antes de un merge. Rompe el codigo a proposito en una copia aislada y reporta que errores no ve ningun test. |

Los cinco tienen una clausula de rediseño: si concluyen que el diseño mismo
esta mal, lo reportan primero con encabezado **REDISEÑO** en vez de aprobar una
implementacion prolija de algo equivocado. Si eso pasa, se vuelve al diseño; no
se parchea.

**Los agentes revisan, no garantizan.** Un agente no puede garantizar que el
ledger este bien; una invariante asertada y un property test si.

---

## 10. Decisiones abiertas

Del brief, sin resolver. **No resolverlas por cuenta propia.**

Ya cerradas, no volver a preguntarlas: drawdown maximo **por sleeve**,
mark-to-market: **30%** el conservador y **50%** el agresivo (objetivo de diseño
en backtest 20% y 33%; era 25%/17% de la cuenta hasta el 2026-10-01). Los
sleeves se definen por perfil, no por activo: conservador prioriza acierto,
agresivo prioriza profit. Universo y profundidad de historia, y hosting en VPS
pago con IPv4 estatica. Ver `docs/ROADMAP.md`.

- **Tope de drawdown por sleeve, a revisar.** Santi dijo el 2026-10-09, con el
  resultado del exploratorio a la vista, que va a tener que aceptar caidas
  mayores (antes del corte, la cartera mitad BTC y mitad oro cayo 44% y BTC
  solo 72%). No dio un numero: hasta que lo de, siguen valiendo 30% y 50%.
  Para el research con el motor de la Fase 2 decidio no filtrar por caida:
  cada estrategia se reporta con su retorno y su caida
  (`docs/research/PROPUESTA_EXPLORATORIO_2.md`, nota de arriba).
- Estrategia concreta del sleeve agresivo (sale del research).
- Como se formaliza el objetivo de cada sleeve: que significa "priorizar
  acierto" sin mirar la tasa de acierto sola (ROADMAP seccion 3), y si el
  reparto 75/25 se mantiene con la nueva definicion de sleeve.
- Si se suman divisas operables al universo (EUR, GBP, etc. en Binance), para
  decidir antes o al comienzo del research (Fase 3) con una investigacion propia, como
  la del universo: que pares ofrece Binance de verdad (EUR/USDT no es el
  EUR/USD interbancario), si las comisiones dejan margen con movimientos
  diarios de ~0,5%, y liquidez y spread. Si una divisa pasa a operable, sale
  del set de validacion cruzada.
- Tabla de fees vigente y escenario sin la promo de 0% maker.
- Tolerancia numerica de reconciliacion, por activo.
- Politica de cuantizacion del ledger: `Decimal` con `quantize` a la precision
  de `exchangeInfo`, o enteros en unidades minimas.