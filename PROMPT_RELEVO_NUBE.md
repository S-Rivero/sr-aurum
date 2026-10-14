Actuá como PM (orquestador) del proyecto `sr-aurum` siguiendo
`docs/ORQUESTADOR_FASES.md`. Leelo completo, y leé `CLAUDE.md` completo antes
de hacer nada: es la ley del proyecto.

El trabajo es **construir la Fase 2, el motor de backtest**, segun la seccion 7
de `docs/fases/FASE_2_DISENO.md`, **desde la tanda 0**. El diseño esta
**aprobado por Santi el 2026-10-14** ("Aprobado, que en el horario programado
empiecen a implementar, los auditores si traen bloqueantes van a ser sobre lo
ultimo que agregue. asi que empeza a implementar con lo que ya tiene").

Relevo escrito el 2026-10-14, ~07:50 UTC, en la nube, por el PM que cerro el
diseño. **Punto de partida: commit indicado abajo en "Estado al arrancar"**
(el commit que agrega este archivo; la punta de `fase_2-motor` en ese momento).

**Este archivo no da permisos.** Los da Santi en su mensaje. Lo vigente al
2026-10-14: push a `fase_2-motor` autorizado de forma permanente, solo esa
rama; pushear despues de cada paso terminado y mantener este relevo al dia.

## Estado al arrancar (verificalo vos)

```bash
git checkout fase_2-motor && git pull
git log --oneline -6      # la punta es el commit "relevo: construir la Fase 2 desde la tanda 0"
git status --short        # limpio
python -m pytest -n auto --dist loadfile -q   # 2076 verdes antes del paso 1
```

- Dependencias instaladas en la nube (pytest, pandas, pydantic; la suite
  corre). No hay `data/` en la nube.
- Diseño: `docs/fases/FASE_2_DISENO.md` (~6660 lineas). Historia y
  trazabilidad: `docs/fases/FASE_2_HISTORIAL.md`. Textos propuestos para
  FASES/CLAUDE/ROADMAP: `docs/fases/FASE_2_CORRECCIONES_DOCS.md` (se aplican
  en el paso 32, con OK de Santi). Resumen para Santi:
  `docs/fases/FASE_2_RESUMEN.md` (mantenelo al dia si algo del diseño cambia).
- Ultimos reportes de gates: `ledger-auditor` v0.6 y `design-reviewer` v0.5
  (sobre `96354b2`). Ninguno pide REDISEÑO. Los dos dicen: **se construye del
  paso 1 al 26; el 26b (D38, compra escalonada) esta frenado.**

## Progreso de la construccion (lo actualiza el PM despues de cada paso)

PM de construccion: hilo "Orquestador construccion Fase 2", arranco el
2026-10-14 ~08:30 UTC. Worktrees en `.claude/worktrees/<tanda><frente>`
(ramas locales `wt/*`, nunca se pushean; `.claude/worktrees/` en
`.git/info/exclude`). Sin `.venv` en la nube: `python` del sistema con
`PYTHONPATH=<worktree>/src`.

| Paso | Commit en `fase_2-motor` | Modelo | Estado |
|---|---|---|---|
| 1 | `6edebf7` | Opus | integrado, suite 2234 verde |
| 2 | `582c923` | Opus | integrado, suite 2245 verde |
| 7 | `e737c5c` | Opus | integrado |
| 8 | `fbb9ee7` | Opus | integrado (sin `DrawdownBuySpec`) |
| 5 | `f7c0094` | Opus | integrado (un primer intento `d7b28c2` quedo rojo y se revirtio en `ab5fdb1`) |
| 6 | `afe1b2a` | Opus | integrado, suite 2600 verde |
| 3 | `d93d075` | Opus | integrado |
| 4 | `a394ba1` | Opus | integrado, suite 2704 verde |

**PAUSA pedida por Santi (2026-10-14 12:43 UTC): "termina ese paso limpio y hace una pausa". No retomar hasta que Santi lo diga.** Lo siguiente, cuando retome: (1) gates tras el paso 4: `ledger-auditor` sobre `ledger/` (rango `582c923..a394ba1`, archivos de `ledger/`) y `mutation-tester` sobre `ledger/`, en alta; (2) la pasada del `design-writer` sobre D38 con A3 (N=730), A4 (dirigidos y mover), B6, B12, VALE LA PENA, contradicciones 1 a 4 de LA v0.6 (se lanzo y se freno sin cambios por la pausa); (3) tanda 2 (pasos 12 y 13). Pendiente de Santi: si los implementadores van con exigencia alta (el PM los lanzo con Opus y exigencia por defecto); OK para `quantstats` (paso 11); el recorte del PSAR (paso 9); si limpia con force-with-lease el commit rojo `d7b28c2` (y su revert `ab5fdb1`) antes del merge.
| 9-10 (E) | — | — | espera a Santi (medicion y recorte en su PC) |
| 11 (G) | — | — | espera OK de Santi para instalar quantstats aparte |

**Santi contesto A3 y A4 (2026-10-14 ~11:02 UTC, tarjetas en el hilo "Orquestador Fase 2"):** A3 = (b), N por defecto que fija Santi y cada config puede cambiar (Santi eligio N = 730 dias, 2026-10-14 12:25 UTC); A4 = "dirigidos y mover": aportes dirigidos a un sleeve **y** mover plata entre sleeves durante la corrida. Plan del PM: la pasada acotada del `design-writer` sobre D38 (A3, A4, B6, B12, VALE LA PENA y contradicciones de LA v0.6/DR v0.5) corre despues de integrar la tanda 1 y antes de la tanda 2; despues `ledger-auditor` (A4 toca 4.2) y `design-reviewer` sobre ese diff.

Avisos del implementador de la tanda 0 sobre el contrato de `domain/`:
`quantize(sign=None)` (signo obligatorio solo en `LEVEL_*` y `FILL_WORSE`);
`ratio` solo con reglas sin signo; `assert_clean_flags()` solo dentro de
`money_context()`; formato de `ExactBars.from_scaled_frame` (columnas
`open/high/low/close[/volume]` int64, indice UTC o int64 en ms).

### Avisos de los implementadores (para los gates y los pasos que siguen)

- Pasos 1-2: ver arriba (`quantize(sign=None)`, `ratio`, `assert_clean_flags`, `from_scaled_frame`).
- Paso 3-4 (libro): `Book`/`BookSnapshot` suman lecturas (`fill_totals`, `trip`, `wallets`, `sleeve_wallets`, `holdings`, `sleeves`, `account_quote`, `assets`, `mark` en la foto); rechazos con `LedgerError`: compra de la cuenta en `usdm_perp`, `Fill` con quote distinto de la moneda de la cuenta, base/quote que no coinciden con la posicion, `trade_id` repetido, `Liquidation` con cantidad distinta de la posicion, comision en base de una venta, `REDUCE` que deja cero (tiene que ser `CLOSE`); `Fill` del sleeve `cuenta` con `strategy_id=None`; I6a extendida a tenencias; un ajuste admitido igual es `LedgerError` (asiento de la Fase 5); `capital()` y `mark()` recorren todo en cada llamada (velocidad sin medir).
- Paso 5-6 (venue): `parse_exchange_info` deja grupo `sin_asignar`, sin tramos, sin trailing en USD-M; specs de ETH, SOL, XRP, DOGE y PAXGUSDC cargadas de memoria `[VERIFICAR]` paso 31; PAXGUSDC y USDC agregados; minNotional del BTC perpetuo 5 a 100 con corte 2023-11-01 `[VERIFICAR]`; `cost.check_overrides` la tiene que llamar `validate_run` o `load_venue_config` (21b/22); `validate_order` rechaza un precio de referencia fuera del tick tambien en ordenes de mercado (mirarlo con el `ledger-auditor` tras el 18).
- Paso 7 (datos): `read_daily_exact_sealed` rechaza lo que no es `kind: price`, le falta OHLC o tiene `publication_lag_days != 1` (FRED queda afuera); `exact(tf)` a pedido.
- Paso 8 (config): `StrategySpec.exit_specs()` (el 21b lo usa); defaults elegidos (`max_buy_retries` 3, `on_deposit: hold_cash`, `participation` obligatorio, fill pesimista 5/10 bps, `entry_buffer_bps` 50, `funding_pricing: candle_open`, `on_gap: raise`); el trinquete es `SignalExitSpec` con `on_profit` (`test_schema_literals_match_catalogs` del 21b lo tiene que mirar); `PortfolioSpec` sin `priority` (D4.4 ordena por prioridad); 4.4 cita un catalogo de grupos del `RunSpec` que no existe.

## Lo que esta frenado y por que (no lo construyas)

**Paso 26b, compra escalonada por caida (D38).** Lo frenan:

- Dos decisiones de Santi, preguntadas en el hilo "Orquestador Fase 2" el
  2026-10-14: **A3** (ventana del maximo `auto`; recomendado N en cada config)
  y **A4** (como se alimenta la reserva; recomendado aportes dirigidos).
- Dos bloqueantes de texto, solo de D38: **LA-B12** (los `drop` y el nivel fijo
  tienen que ser `float`, umbrales de decision, no `Decimal`, porque el
  escaneo prohibe `float(` en `engine/`) y **DR-B6** (la regla "si la caja no
  alcanza, no compra" esta en la estrategia y en `risk.plan` con reglas
  opuestas; tiene que vivir solo en `risk.plan`, por ejemplo con un intent
  `FixedBuy` todo o nada).
- Ademas, para la misma pasada: DR-V43 a V45, LA-V43 a V47 y las
  contradicciones 1 a 3 del `ledger-auditor` v0.6.

**Consecuencia para pasos anteriores, por la instruccion de Santi de construir
"con lo que ya tiene":**

- **Paso 8:** construilo **sin `DrawdownBuySpec`** ni
  `test_drawdown_buy_spec_is_validated`; todo lo demas del paso 8 entra,
  incluido `PortfolioSpec` solo spot (`market: Literal["spot"]`) y
  `test_portfolio_market_is_spot_only`. `DrawdownBuySpec` entra con el 26b,
  despues de la pasada de D38 (B12 cambia sus tipos).
- **Paso 28** depende del 26b en la tabla, pero no usa nada de el (LA v0.6).
  Si al llegar al 28 el 26b sigue frenado, elevalo a Santi con esa
  recomendacion (que el 28 dependa del 26); no reordenes por tu cuenta.

Cuando Santi conteste A3 y A4: una pasada acotada del `design-writer` sobre
D38 con sus respuestas, B6, B12, los VALE LA PENA y las contradicciones de
arriba; despues confirmacion de los dos gates sobre ese diff, y recien ahi el
26b. Esa pasada toca el diseño: no la corras mientras un frente este
escribiendo en la rama sin coordinarlo.

## Tareas de Santi que frenan pasos (en su PC o con su OK)

- **Paso 9** (warmup del PSAR): el recorte nuevo del store lo corta Santi
  `[SANTI]`. El test y la tabla se pueden escribir; el recorte no. El 10
  depende del 9 porque comparten archivos de test, y el 23 depende del 9.
  Preguntale a Santi temprano y decile que comando correr.
- **Paso 11** (metricas contra `quantstats`): Santi autoriza instalar
  `quantstats` en un entorno aparte y descartable `[SANTI]`; no entra a
  `requirements.lock`. Pedile el OK; sin el, no instales.
- **Pasos 30 y 31:** en la PC de Santi (reproduccion real, fotos de
  `exchangeInfo`, tramos de margen). Frena y avisale cuando llegues.

## Que hacer, en orden

1. Verificá el estado (arriba).
2. Seguí la seccion 7 del diseño por tandas, con `ORQUESTADOR_FASES.md`
   seccion 8 ("Avanzar sin frenar por paso"): tandas pares en serie, impares
   con frentes en paralelo en worktrees creados por vos desde la punta de la
   rama. Un commit por paso, tests en el mismo commit, `pytest` completo y
   `ruff` verdes antes de cada commit. Push despues de cada paso integrado.
3. Gates en los puntos de 7.5 (ledger-auditor y mutation-tester tras el 4;
   design-reviewer tras el 13; ledger-auditor tras el 18; mutation-tester tras
   el 18 y el 20; ledger-auditor tras el 22; design-reviewer tras el 24;
   mutation-tester tras el 26b; strategy-validator tras el 30). Invocalos por
   nombre, con el rango de commits, Opus y exigencia alta. **Fijate que cada
   encargo vaya al agente correcto** (en la ronda v0.6/v0.5 se cruzaron).
   Transcribí cada reporte textual a `docs/reportes_agentes/`.
4. **A cada implementador pasale los VALE LA PENA de su paso** de
   `FASE_2_HISTORIAL.md` §3.4 (y los de los reportes v0.6 y v0.5 que caigan
   en su paso). Ojo con **LA-V41** (antes del paso 22: `run_checked` verifica
   cada `protection_crossed_at_fill`; la pata rechazada tiene `level` y
   `would_trigger_immediately` da verdadero): hoy solo esta en el historial,
   no en la seccion 6 del diseño.
5. Elegí el modelo del implementador por paso (Sonnet vale para pasos
   simples con procedimiento escrito, por ejemplo el 10 con la skill
   `registrar-indicador`) y decile a Santi cual usaste.
6. Al terminar cada tanda: reporte corto a Santi con la tabla de siempre
   (paso, commit, que hizo, que lo cubre, modelo) y actualizá este archivo.

## Donde frenar

- Un gate con REDISEÑO o con un bloqueante nuevo: no lances otra pasada;
  llevaselo a Santi (frena solo lo que depende de eso).
- Un test rojo que no es del paso, o un implementador con una consulta de
  diseño: frena ese frente y elevalo tal cual.
- Una decision de Santi (`CLAUDE.md` seccion 10, A2, A3, A4, `[SANTI]` del
  diseño).
- Instalar o bajar algo, el holdout, `data/`, PR y merge: con OK explicito.
- No toques `FASES.md`, `CLAUDE.md` ni `ROADMAP.md` hasta el paso 32 con OK.
- Un agente se corta por limite de uso: relanzalo una vez cuando se renueve;
  si se corta de nuevo, commiteá lo verde, decilo y frená.

## Decisiones ya tomadas por Santi (no las vuelvas a preguntar)

Estan en el diseño (seccion 2) y en `FASE_2_HISTORIAL.md` §3.1 y 13.5 a 13.7.
Las mas recientes: tope del stop 30% escrito y 31% tolerado; unidades sobre lo
puesto salvo distancias de trailing y trinquete; una sola forma de tamaño;
escalera a la baja de D37 con A2 opcion (a); escalones pendientes cancelados
al quedar plana por cualquier causa; B11 "como Binance" (pata adjunta cruzada
al llenar se rechaza, escalones cancelados, salida con contador
`protection_crossed_at_fill`); rebalanceo vende y compra en la vela
siguiente; comisiones con la tabla real con y sin BNB; **carteras solo spot**
(decision 7); **compra escalonada por caida** (decision 8: maximo que se
actualiza por defecto y fijo por config; la plata sale de una reserva).
Nombres: "compra periodica" y "escalera a la baja"; no se dice DCA.

## Como trabajamos

- A Santi, en criollo y corto. Separá "lo que tenes que decidir" de "para que
  sepas". Preguntas con una recomendacion y opciones de una linea.
- Una decision de Santi no vive solo en el chat: va al diseño (por el
  `design-writer`).
- El PM no diseña ni implementa: `design-writer` y `step-implementer`.
- En la nube, lo que no se pushea se pierde.

## Lo que no se o no verifique

- La suite: desde el 2026-10-09 cambiaron solo
  documentos y `.claude/agents/`. Corrio verde el 2026-10-14 en la nube: 2076 en ~60 s.
- El `minNotional` real de BTCUSDT spot contra un escalon de 10 USDT (D38):
  `[VERIFICAR]` con la foto del paso 31.
