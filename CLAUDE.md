# CLAUDE.md — sr-aurum

Guia de trabajo para el asistente. Leer entero antes del primer cambio.

Sistema de trading algoritmico, un operador, capital de USD 1.000 a 3.000.
Objetivo formal: **maximizar CAGR sujeto a una restriccion de drawdown maximo**.
CAGR solo no es optimizable (cualquier edge positivo sube su CAGR con leverage
hasta reventar); el drawdown es la restriccion que hace que el problema este
bien planteado.

---

## 0. Que existe hoy

**Fase 0 cerrada. El sistema NO opera y no toca dinero.**

| Existe | No existe todavia |
|---|---|
| Arbol de reglas con Singletons y alineacion MTF | Ledger |
| 10 indicadores, 26 reglas como plugins | Conexion a exchange |
| Config de estrategias en YAML con validacion | Store de velas |
| Pipeline de indicadores y calculo de warmup | Motor de backtest real |
| Backtest semilla, sin ledger ni sizing | Research |
| Engine de SQLite con migraciones | Cualquier cosa que mande una orden |

Varias invariantes de la seccion 1 hablan de modulos que todavia no se
escribieron. **Estan ahi como contrato para cuando se escriban, no como
descripcion de lo que hay.** No importes `sr_aurum.ledger` ni
`sr_aurum.venue`: no existen.

Lo que sigue: diseñar la Fase 1. Ver seccion 6.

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
src/sr_aurum/
  rules/                   Arbol de reglas + plugins de indicadores.
    rule_classes.py          Rule / OperatorRule / ExplicitRule / IndicatorRule,
                             RULES_SINGLETONS, INDICATOR_CALC_CATALOG,
                             _align_to_base (semantica MTF), evaluate_tree.
    _helpers.py              Primitivas: EWM, true range, cruces, giros.
    _<indicador>.py          Un plugin por indicador. Se auto-registra.
  pipeline/                Calculo de indicadores y plan de carga de velas.
  config/                  Schema Pydantic + loader YAML.
  persistence/             Conexion SQLite + migraciones por user_version.
  backtest/simple.py       Semilla del SimulatedVenue. NO es el motor final.
tests/                     128 al cerrar Fase 0. Ver seccion 4.
.claude/agents/            Los cuatro gates de revision. Ver seccion 9.
docs/ROADMAP.md            Escalas y decisiones del proyecto. El POR QUE.
docs/FASES.md              Requerimientos por fase. El QUE. LEER antes de cada fase.
docs/PLANTILLA_DISENO_FASE.md  Como se pasa de requerimiento a diseño.
docs/fases/                Diseños detallados, uno por fase.
docs/PLAN_FASE_0.md        Auditoria de Aurum y plan del port.
docs/research/             Investigaciones de universo y hosting, con sus prompts.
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

```bash
pytest                  # TODO, slow incluido. Obligatorio antes de commitear; es lo que corre el CI.
pytest -m "not slow"    # Solo para iterar mientras se trabaja. No vale para commitear.
```

**Que es `slow`:** una funcion de test cuyos casos suman mas de 1 s, o con
algun caso de mas de 0,3 s, medido con `pytest --durations=0`. En la practica:
barridos exhaustivos de truncamiento, property tests de hypothesis, subprocesos
(`python -m`, `git`) y servidores de loopback. Un test nuevo que cruce el umbral
lleva `@pytest.mark.slow`; el marker nunca justifica saltearse la suite completa.

**Los fixtures de paridad NO son fuente de verdad.** Prueban que el port no
cambio numeros. La cadena es: motor viejo de Aurum, plugins de Aurum, estos
CSV, sr-aurum. En ningun eslabon hay una referencia externa.

> **Regla de precedencia:** cuando en Fase 1 se compare contra TradingView,
> talib o pandas_ta y discrepe con un fixture, **gana la referencia externa**.
> El fixture se regenera y se anota el cambio. Un fixture solo sirve para que
> un cambio no pase desapercibido.

---

## 5. Deuda conocida, heredada del port

Esta escrita en el codigo donde corresponde. Se resuelve en Fase 1, contra
referencia externa.

- **Siembra de los EWM.** `_apply_ewm` arranca la recursion en el primer valor;
  TradingView y talib siembran con una SMA del periodo. Afecta a EMA, MACD,
  RSI, ATR, ADX y SRSI.
- **Empate de DM en el ADX.** `_calc_adx` resuelve el empate exacto a favor de
  `dm_plus`; Wilder anula los dos. Ademas el orden de las dos lineas importa: la
  segunda lee el `dm_plus` ya modificado.
- **Warmup del PSAR.** Es un 300 fijo sin justificacion escrita. El propio
  boceto de Aurum decia 30. Hay que medirlo.
- **El rol `vwap`** es un VWAP rolling sobre `period` velas, no el anclado a la
  sesion que muestra TradingView. Los nombres de las reglas sugieren otra cosa.
- **El drawdown del backtest** es sobre trades cerrados, no mark-to-market.
  Subestima el real. El DD que decide el gate se calcula por vela.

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

```
1. Datos      Store de velas 1m (venue, symbol, timeframe, ts_ms). Huecos.
              Funding con timestamps reales. Serie larga de oro.
              Verificacion de indicadores contra referencia externa.
2. Venue      Puerto + CostModel por venue (spot / usdm_perp).
              Decimal desde el borde. clientOrderId deterministico.
3. Ledger     Decimal, diario de eventos, invariante asertada, hypothesis,
              reconciliacion.  -> gate: ledger-auditor
4. TradingLoop  TradingLoop(clock, venue) + SimulatedVenue + fills duales.
5. Live + canario   WallClock + BinanceVenue. El canario ARRANCA ACA.
6. Research   Sweep por meseta, walk-forward anclado, holdout, Deflated
              Sharpe, validacion cruzada.  -> gate: strategy-validator
```

**Requerimientos detallados por fase: `docs/FASES.md`.** Cada fase se diseña
con `docs/PLANTILLA_DISENO_FASE.md` antes de escribir codigo, y el diseño queda
en `docs/fases/FASE_N_DISENO.md`.

Dos cosas que no son negociables en el orden:

**Backtest y live son el mismo `TradingLoop(clock, venue)`.**
Backtest es `HistoricalClock + SimulatedVenue(CostModel)`. Live es
`WallClock + BinanceVenue`. Mismo ledger, mismo riesgo, misma decision.
`backtest/simple.py` es la semilla del SimulatedVenue, no un motor paralelo.

**El canario corre EN PARALELO al research, no despues.** Valida plomeria (que
las ordenes salen, que el ledger cierra, que la reconciliacion da cero, que se
recupera de un crash), no economia. Con USD 100 y minimos de notional no hay
muestra ni fills representativos. Son dos validaciones distintas y tardan
distinto: el canario son 6 semanas de calendario, el research es trabajo. Por
eso se solapan.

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

- Estrategia concreta del sleeve agresivo (sale del research).
- Como se formaliza el objetivo de cada sleeve: que significa "priorizar
  acierto" sin mirar la tasa de acierto sola (ROADMAP seccion 3), y si el
  reparto 75/25 se mantiene con la nueva definicion de sleeve.
- Si se suman divisas operables al universo (EUR, GBP, etc. en Binance), para
  decidir antes o al comienzo de la Fase 6 con una investigacion propia, como
  la del universo: que pares ofrece Binance de verdad (EUR/USDT no es el
  EUR/USD interbancario), si las comisiones dejan margen con movimientos
  diarios de ~0,5%, y liquidez y spread. Si una divisa pasa a operable, sale
  del set de validacion cruzada.
- Tabla de fees vigente y escenario sin la promo de 0% maker.
- Tolerancia numerica de reconciliacion, por activo.
- Politica de cuantizacion del ledger: `Decimal` con `quantize` a la precision
  de `exchangeInfo`, o enteros en unidades minimas.