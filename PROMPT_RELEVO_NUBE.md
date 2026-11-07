Actuá como PM (orquestador) del proyecto `sr-aurum` siguiendo
`docs/ORQUESTADOR_FASES.md`. Leelo completo, y leé `CLAUDE.md` completo antes
de hacer nada: es la ley del proyecto.

El trabajo es **seguir construyendo la Fase 2, el motor de backtest**, segun la
seccion 7 de `docs/fases/FASE_2_DISENO.md`. El diseño esta **aprobado por Santi
el 2026-10-14**. Las tandas 0, 1 (salvo los pasos 9, 10 y 11) y 2 ya estan
integradas, mas el paso 4b (arreglos del `ledger-auditor`).

Relevo escrito el 2026-10-14 ~23:00 UTC, en la nube, por el PM del segundo
hilo de construccion. Santi lo corto porque el consumo fue muy alto (85% del
limite semanal en un dia, ver "Consumo" abajo) y va a seguir en otro
orquestador.

**Este archivo no da permisos.** Los da Santi en su mensaje. Lo vigente al
2026-10-14: push a `fase_2-motor` autorizado de forma permanente, solo esa
rama; pushear despues de cada paso integrado y mantener este relevo al dia.
Force-push: solo con OK explicito de Santi para ese caso.

## Estado al arrancar (verificalo sin quemar tokens)

```bash
git checkout fase_2-motor && git pull
git log --oneline -3      # la punta es el commit que agrega esta version del relevo
git status --short        # limpio
```

- **No corras la suite al arrancar** si la punta es el commit de este relevo:
  el ultimo codigo integrado es `0d59a8a` (paso 13) y la suite dio **2760
  verdes** ahi. Los commits posteriores son solo de documentos.
- **Dependencias:** el 2026-10-14 el contenedor de nube arranco SIN pytest,
  hypothesis, xdist ni pandas. Santi autorizo instalarlas para correr los
  tests: `python -m pip install --break-system-packages --ignore-installed
  PyYAML==6.0.3` y despues `python -m pip install --break-system-packages -e
  ".[dev]"` (solo lo de `pyproject.toml`). Si faltan de nuevo, decíselo a
  Santi antes de instalar. Nada fuera de `pyproject.toml`.
- No hay `data/` en la nube.

## Reglas de tokens (Santi, 2026-10-14)

1. No instalar nada. Si falta un paquete, frenar y avisar.
2. Al arrancar, no correr la suite completa si la punta coincide con el ultimo
   commit verde de este archivo.
3. Suite completa una vez por commit integrado con codigo (`CLAUDE.md`: cada
   paso verde, bisectable). Los commits de solo documentos no la corren.
4. Los implementadores corren solo sus archivos de test. Los gates de lectura
   (`ledger-auditor`, `design-reviewer`) no corren la suite; el
   `mutation-tester` corre solo los archivos afectados.
5. De pytest se lee solo la linea final; si algo falla, solo el bloque de ese
   test.
6. A cada subagente el PM le pasa las lineas exactas del diseño de su paso,
   mas los contratos de 1 o 2 pasos antes y despues (tabla 7.3 y seccion 3 de
   esos pasos). No "lee la seccion 3 entera".
7. **A lo sumo 2 implementadores a la vez** (un frente = un subagente
   implementador en su worktree). **Los gates nunca en paralelo**: de a uno,
   y no al mismo tiempo que dos implementadores (consumen mas).

## Modelo y exigencia por paso

Santi pidio **medir antes de fijar**: el paso 12 con Opus exigencia media y
el 14 con Opus exigencia alta; reportale los tokens de cada uno (la
notificacion del subagente trae `subagent_tokens`) y que decida si sigue la
tabla como esta o baja 19 y 23 a media. Tabla propuesta (pendiente de esa
medicion):

| Combinacion | Cuando | Pasos |
|---|---|---|
| Sonnet, media | Procedimiento escrito y mecanico | 10 (skill `registrar-indicador`), 29, 32, transcribir reportes |
| Sonnet, alta | Chico, contrato fijo y tests especificados | 11, 17, 21, 26, 27, 28 |
| Sonnet, muy alta | Logica fina pero local | 9, 16, 26b |
| Opus, baja | Rutina del PM (integrar, relevo) | Nunca para codigo de dinero |
| Opus, media | Contratos entre modulos con diseño claro | 12, 13, 21b, 24, 25 |
| Opus, alta | Dinero o errores que ningun test ve; gates; diseño | 14, 15, 18, 19, 20, 22, 23; todos los gates; `design-writer` |

Pasale el modelo con `model` y la exigencia con `effort` al lanzar cada
agente (Santi lo pidio explicito), y decile a Santi en cada reporte que uso
cada paso. Los pasos 1 a 8 corrieron con Opus y exigencia por defecto.

## Progreso de la construccion

Worktrees en `.claude/worktrees/<tanda><frente>` (ramas locales `wt/*`, nunca
se pushean; sumá `.claude/worktrees/` a `.git/info/exclude` en una sesion
nueva). Todo `pytest` de un frente va con `PYTHONPATH=<worktree>/src`
(verificar con `python -c "import sr_aurum; print(sr_aurum.__file__)"`).
Integracion: `cherry-pick` de a un commit, suite completa
(`python -m pytest -n 4 --dist loadfile -p no:cacheprovider | tail -1`) y
`ruff check` / `ruff format --check` con `--exclude .claude/worktrees`;
**no pushear si algo queda rojo** (el 2026-10-14 un script del PM que no
cortaba pusheo un paso rojo; se revirtio y Santi autorizo limpiar la historia).

| Paso | Commit en `fase_2-motor` | Modelo | Estado |
|---|---|---|---|
| 1 | `6edebf7` | Opus | integrado |
| 2 | `582c923` | Opus | integrado |
| 7 | `e737c5c` | Opus | integrado |
| 8 | `fbb9ee7` | Opus | integrado, sin `DrawdownBuySpec` |
| 5 | `ff88fad` | Opus | integrado |
| 6 | `de67c6f` | Opus | integrado |
| 3 | `6737aec` | Opus | integrado |
| 4 | `efceb2e` | Opus | integrado, suite 2704 verde |
| 4b | `92b62a8` | Opus alta (~200k tokens) | integrado: V1-V9 del `ledger-auditor` |
| 12 | `60aaa3e` | Opus media (>137k; se corto por limite, total desconocido) | integrado |
| 13 | `0d59a8a` | Opus media (313k) | integrado, **suite 2760 verde** |
| 9-10 (frente E) | — | — | espera el recorte del PSAR de la PC de Santi (`[SANTI]`) |
| 11 (frente G) | — | — | espera OK de Santi para instalar `quantstats` aparte |

Ademas: `106ea20` corrigio dos huecos de contrato del frente A en el diseño
(`quote` en `Liquidation` y `VenueLiquidation`; `fill` en
`check_unit_cost_step`; historial §3.5).

## Lo hecho en el segundo hilo (2026-10-14, 19:45 a 23:00 UTC)

- `ledger-auditor` sobre `ledger/` (`582c923..efceb2e`): sin REDISEÑO ni
  bloqueantes; V1-V9 arreglados en el 4b; D1-D7 "a declarar" para la Fase 5.
  `docs/reportes_agentes/ledger-auditor/REPORTE_LEDGER_FASE2_PASOS3-4_v0.1.md`.
- `design-writer` sobre D38 (`cfcc9af`): A3 y A4 escritos, D39 nueva (aportes
  dirigidos y movimientos entre sleeves), paso nuevo **26c** (ahora 35 pasos),
  `min_fill` en `RebalanceBuy`, LA v0.6 y DR v0.5 incorporados (historial
  §3.6). Sus gates (`ledger-auditor` y `design-reviewer` sobre ese diff) **no
  corrieron**.
- `mutation-tester` sobre `ledger/` (HEAD 92b62a8, vale para 0d59a8a): 44 de
  55 atrapadas, **un BLOQUEANTE (M51: `ExactReconciler` con una sola
  divergencia sin test)** y 10 VALE LA PENA, todos tests que faltan.
  `docs/reportes_agentes/mutation-tester/REPORTE_MUTACION_FASE2_LEDGER_v0.1.md`.
  El paso "4c" (solo tests, Sonnet alta) se lanzo y se corto sin commit.
- Pasos 12 y 13 integrados.

## Que sigue, en orden (todo pendiente de lo que Santi decida sobre consumo)

1. **Paso 4c** (Santi lo aprobo; arrancarlo con Sonnet alta): los tests del
   reporte del `mutation-tester` (M51 primero, M15, M14, M19, M53, M09,
   M42-M44, M30, E03, ejemplos fijos de M03, M26, M27, y `match=` en los
   rechazos), sin tocar codigo de produccion. E03 puede pedir validar
   `strategy_id` en `events.py`: si es asi, frena y avisale.
2. **Gates pendientes**, solo si Santi los confirma (ver "Consumo"):
   `design-reviewer` tras el 13 (con las consultas C1-C3 de abajo), y
   `ledger-auditor` / `design-reviewer` sobre el diff de D38 (`cfcc9af`).
3. **Tanda 3:** frente H (14 a 18) y frente I (19, 20) a la vez, y el J (21)
   cuando termine uno (tope de 2). C2 tiene que estar resuelta antes.
4. Seguí la seccion 7 y 7.5 hasta el 29; los pasos 30 y 31 corren en la PC
   de Santi: frena y avisale.

## Consumo (por que se corto)

Santi: "En 1 dia estamos haciendo 1 cuarto de la fase 2 y ya consumimos el
85% del limite semanal. Hay algo mal". En este hilo los subagentes sumaron
~1,3 M tokens, todos Opus: auditor 186k, 4b 200k, design-writer 208k,
mutation-tester >158k, paso 12 >137k, paso 13 313k. El PM le propuso:
implementadores en Sonnet salvo 14, 18, 20 y 22; un gate por tanda grande; el
`mutation-tester` una vez antes del PR; sin gates sobre cambios de diseño.
**Santi dijo que no** y que va a seguir "como venia haciendo antes" para
comprobar que cambio. No apliques esa propuesta: segui las reglas de abajo y
lo que Santi diga en su mensaje.

## Preguntas abiertas a Santi (no frenan nada antes del 26b)

1. **Arranque del maximo de 730 dias.** Santi aclaro (21:45 UTC) que el
   maximo es el de los ultimos 730 dias y se corre, pero que desde el primer
   dia tiene que usar el maximo de lo que haya, sin esperar a llenar la
   ventana. Hoy D38 devuelve `None` hasta llenarla (primera compra BTC en
   2019-08). El PM recomendo cambiarlo; falta su si, y despues una pasada del
   `design-writer` sobre D38 (ojo con la invariante 6 / D30: el vivo carga la
   ventana entera).
2. **A5:** movimiento entre sleeves con lo libre del origen insuficiente:
   (a) error, (b) no mover, contarlo e informarlo (recomendado), (c) mover lo
   libre.
3. **Sleeve que arranca en 0** y vive de aportes y movimientos: hoy
   `SleeveSpec.weight` debe ser positivo; se habilitaria en el 26c.
4. **Paso 28:** Santi dijo "supongo que esta bien cambiarlo" (que dependa del
   26 y no del 26b). Confirmalo con el antes de tocar el diseño.
5. **Comision en base igual a toda la posicion spot** (aviso A2 del 4b): hoy
   da `InvariantViolation I6a`; el PM recomendo rechazo con `LedgerError`.

## Avisos de los implementadores (para los gates y los pasos que siguen)

- **Pasos 1-2 (`domain/`):** `quantize(sign=None)` (signo obligatorio solo
  en `LEVEL_*` y `FILL_WORSE`); `ratio` solo con reglas sin signo;
  `assert_clean_flags()` solo dentro de `money_context()`;
  `ExactBars.from_scaled_frame` toma columnas `open/high/low/close[/volume]`
  int64 e indice UTC o int64 en ms; `from_config_number` solo desde
  `config/`.
- **Pasos 3-4 (libro):** `Book`/`BookSnapshot` suman lecturas
  (`fill_totals`, `trip`, `wallets`, `sleeve_wallets`, `holdings`, `sleeves`,
  `account_quote`, `assets`, `mark` en la foto); rechazos con `LedgerError`:
  compra de la cuenta en `usdm_perp`, `Fill` con quote distinto de la moneda
  de la cuenta, base/quote que no coinciden con la posicion, `trade_id`
  repetido, `Liquidation` con cantidad distinta de la posicion, comision en
  base de una venta, `REDUCE` que deja cero (tiene que ser `CLOSE`); `Fill`
  del sleeve `cuenta` con `strategy_id=None`; I6a extendida a tenencias; un
  ajuste admitido igual es `LedgerError` (asiento de la Fase 5); `capital()`
  y `mark()` recorren todo en cada llamada (velocidad sin medir).
- **Pasos 5-6 (venue):** `parse_exchange_info` deja grupo `sin_asignar`, sin
  tramos y sin trailing en USD-M; specs de ETH, SOL, XRP, DOGE y PAXGUSDC
  cargadas de memoria `[VERIFICAR]` paso 31; PAXGUSDC y USDC agregados;
  minNotional del BTC perpetuo 5 a 100 con corte 2023-11-01 `[VERIFICAR]`;
  `cost.check_overrides` la tiene que llamar `validate_run` o
  `load_venue_config` (21b/22); `validate_order` rechaza un precio de
  referencia fuera del tick tambien en ordenes de mercado (mirarlo con el
  `ledger-auditor` tras el 18).
- **Paso 7 (datos):** `read_daily_exact_sealed` rechaza lo que no es
  `kind: price`, le falta OHLC o tiene `publication_lag_days != 1` (FRED
  queda afuera); `exact(tf)` se calcula a pedido.
- **Paso 8 (config):** `StrategySpec.exit_specs()` (el 21b lo usa); defaults
  elegidos (`max_buy_retries` 3, `on_deposit: hold_cash`, `participation`
  obligatorio, fill pesimista 5/10 bps, `entry_buffer_bps` 50,
  `funding_pricing: candle_open`, `on_gap: raise`); el trinquete es
  `SignalExitSpec` con `on_profit` (`test_schema_literals_match_catalogs` del
  21b lo tiene que mirar); `PortfolioSpec` sin `priority` (D4.4 ordena por
  prioridad); 4.4 cita un catalogo de grupos del `RunSpec` que no existe.

- **Paso 4b (libro):** el libro ahora exige `trade_id` unico entre fills y
  liquidaciones, una sola `Commission` por fill y un `source` de funding
  unico (`"funding:<symbol>:<ms>"`, lo arma el traductor); CLOSE de USD-M con
  la cantidad entera; `Transfer` solo de la moneda de la cuenta; cuotas >= 0.
- **Paso 12 (venue/base):** ids `sao-`/`sal-` + 32 hex del sha256 (D17 no
  fijaba prefijo); forma de `OrderRequest` y `AttachedProtection` validada al
  construir (`ValueError`), la de `OrderList` en `validate_order_list`
  (`INVALID_ORDER_LIST`); catalogo `ORDER_TYPE_SHAPES`; el precio de
  activacion de un trailing no se compara contra el ultimo precio.
- **Paso 13 (engine):** consultas resueltas a criterio del implementador,
  para el `design-reviewer`: **C1** `signal_bar_ms` deduce la duracion de la
  vela de la estrategia de `prepared.index` (el contrato de `attach` no la
  trae); **C2** `OrderTag.complement` de una pata de proteccion: el contrato
  dice "none" y D4.2 dice que un stop disparado se complementa como salida
  (`until_flat`); la transcripcion usa "none": **resolver antes de la tanda
  3**; **C3** aportes fuera de `[first_open, end)` no entran, y uno sin
  cierre posterior da `ValueError`. Convenciones de `PROTECTION_TRANSCRIPT`
  (comentario sobre `TRANSCRIPT_ACCOUNT`) que el frente H tiene que emitir tal
  cual.

## Lo que esta frenado y por que

- **Pasos 26b y 26c (D38, D39):** el diseño ya esta escrito (`cfcc9af`);
  esperan las preguntas abiertas 1 a 3 y lo que Santi decida sobre sus gates.
- **Paso 28** depende del 26b en la tabla, pero no usa nada de el (LA v0.6).
  Si al llegar al 28 el 26b sigue frenado, elevalo a Santi con esa
  recomendacion (que el 28 dependa del 26); no reordenes por tu cuenta.
- **Paso 9** (warmup del PSAR): la tabla de convergencia y el recorte salen
  de `data/`, en la PC de Santi `[SANTI]`. Propuesta ya hecha a Santi: el
  implementador deja el test y un script de medicion y recorte (como
  `tests/fixtures/binance/make_warmup_fixtures.py`) y Santi lo corre. El 10
  depende del 9 (comparten archivos de test) y el 23 depende del 9.
- **Paso 11:** sin OK de Santi para `quantstats` en un entorno aparte, no se
  instala.
- **Pasos 30 y 31:** en la PC de Santi.

## Donde frenar

- Un gate con REDISEÑO o con un bloqueante nuevo: no lances otra pasada;
  llevaselo a Santi (frena solo lo que depende de eso).
- Un test rojo que no es del paso, o un implementador con una consulta de
  diseño: frena ese frente y elevalo tal cual. Un hueco de forma en un
  contrato (nombres y campos, no decisiones) lo corrige el `design-writer`
  con una pasada acotada y se anota en el historial (como `106ea20`).
- Una decision de Santi (`CLAUDE.md` seccion 10, A2, `[SANTI]` del diseño).
- Instalar o bajar algo, el holdout, `data/`, PR y merge: con OK explicito.
- No toques `FASES.md`, `CLAUDE.md` ni `ROADMAP.md` hasta el paso 32 con OK.
- Un agente se corta por limite de uso: retomalo con `SendMessage` cuando se
  renueve (su trabajo queda en el worktree); si se corta de nuevo, commiteá
  lo verde, decilo y frena.

## Decisiones ya tomadas por Santi (no las vuelvas a preguntar)

Estan en el diseño (seccion 2) y en `FASE_2_HISTORIAL.md` §3.1 y 13.5 a 13.7.
Las mas recientes: tope del stop 30% escrito y 31% tolerado; unidades sobre lo
puesto salvo distancias de trailing y trinquete; una sola forma de tamaño;
escalera a la baja de D37 con A2 opcion (a); escalones pendientes cancelados
al quedar plana por cualquier causa; B11 "como Binance"; rebalanceo vende y
compra en la vela siguiente; comisiones con la tabla real con y sin BNB;
carteras solo spot; compra escalonada por caida con A3 = (b), N = 730, y
A4 = dirigidos y mover (falta escribirlas en el diseño: punto 2 de "Que
sigue"). Nombres: "compra periodica" y "escalera a la baja"; no se dice DCA.

## Como trabajamos

- A Santi, en criollo y corto. Separá "lo que tenes que decidir" de "para que
  sepas". Preguntas con una recomendacion y opciones de una linea.
- Una decision de Santi no vive solo en el chat: va al diseño (por el
  `design-writer`).
- El PM no diseña ni implementa: `design-writer` y `step-implementer`.
- En la nube, lo que no se pushea se pierde.

## Lo que no se o no verifique

- Cuantos tokens agrega la exigencia alta frente a la media: no esta medido
  (por eso la medicion de los pasos 12 y 14).
- El `minNotional` real de BTCUSDT spot contra un escalon de 10 USDT (D38):
  `[VERIFICAR]` con la foto del paso 31.
