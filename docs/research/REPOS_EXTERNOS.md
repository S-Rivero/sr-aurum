# Repos externos que pueden servir, por fase

Relevamiento del 2026-10-10, pedido por Santi. Unos 25 repos mirados. **Ninguno
reemplaza nada de sr-aurum**: tres aportan algo concreto y el resto sirve para
leer cuando llegue su fase.

**Para el orquestador o quien diseñe una fase:** leer la seccion de esa fase
antes de escribir el diseño. Cada fase de `docs/FASES.md` tiene un puntero aca
en "Decisiones a tomar en el diseño". Nada de esto esta decidido: lo que hay
que preguntarle a Santi esta al final.

## Como se usa un repo externo

- **Leer la idea si, copiar codigo no.** Varios son GPL, AGPL o LGPL, y
  `CLAUDE.md` (seccion 7) ya pide no portar codigo sin auditarlo.
- **Una dependencia nueva la aprueba Santi** y entra con su gate. Las unicas
  candidatas a dependencia de esta lista son `arch` (research) y el conector
  oficial de Binance (Fase 4).
- **Ningun motor ajeno.** Un segundo motor de backtest rompe la invariante 6
  (backtest y live comparten el codigo de decision).
- Los datos de estrellas, licencia y actividad son del 2026-10-10: revisarlos
  de nuevo antes de adoptar algo.

## Fase 2 — Motor de backtest

| Repo | Que aporta | Como usarlo |
|---|---|---|
| [NautilusTrader](https://github.com/nautechsystems/nautilus_trader) (29,8 mil estrellas, LGPL-3.0, activo) | Misma idea que `TradingLoop(clock, venue)`: el backtest usa los mismos componentes que el vivo. Documenta como recorre una vela: apertura, maximo, minimo, cierre, con una opcion (`bar_adaptive_high_low_ordering`) que visita primero el extremo mas cercano a la apertura. Ese orden decide que llena primero cuando el stop y el take profit caen en la misma vela. Una orden mandada al cerrar la vela entra recien despues de procesar sus cuatro puntos. | Leer y comparar contra D7 (orden de los sucesos dentro de un instante) y D4.1 (fill pesimista) de `docs/fases/FASE_2_DISENO.md` **antes de aprobar el diseño**. No como dependencia. |
| [freqtrade](https://github.com/freqtrade/freqtrade) (55 mil, GPL-3.0, activo) | Su `recursive-analysis` calcula cada indicador con toda la historia y con N velas de arranque, y compara la ultima fila. Es el test que falta para la deuda del warmup del PSAR lento (`CLAUDE.md`, seccion 5: "ningun test lo detecta"). | Copiar la idea en un test propio, parametrizado por aceleracion. No el codigo. |

El `lookahead-analysis` de freqtrade no suma: solo revisa las señales que
llegaron a disparar. `tests/test_truncation_invariance.py` ya es mas fuerte.

De conocer los proyectos, sin revisarlo en este relevamiento: Nautilus guarda
precios y cantidades como enteros de punto fijo (sirve de antecedente para DM1,
la politica de cuantizacion), y tanto Nautilus como freqtrade modelan margen,
liquidacion y funding en backtest (antecedente para D8 y D12).

## Fase 3 — Research

| Repo | Que aporta | Como usarlo |
|---|---|---|
| [arch](https://github.com/bashtage/arch) (1,6 mil, licencia permisiva NCSA, activo) | Bootstrap para series de tiempo (`StationaryBootstrap`, `CircularBlockBootstrap`, `MovingBlockBootstrap`, `optimal_block_length`) y tests de comparacion multiple (`SPA`, `StepM`, `MCS`). Cubre el test con precios inventados (`PROPUESTA_EXPLORATORIO_2.md`, seccion 7) y la pregunta "probe N variantes y paso una, ¿es suerte?". | Candidata a dependencia real, solo del research. No toca dinero. |
| [pypbo](https://github.com/esvhd/pypbo) (142, AGPL-3.0, README viejo) | Probabilidad de sobreajuste del backtest, Sharpe deflactado, Sharpe probabilistico, largo minimo de historia. | Referencia para contrastar una implementacion propia (umbral del Deflated Sharpe, F6). No como dependencia. |
| [quantstats](https://github.com/ranaroussi/quantstats) (7,7 mil, Apache-2.0, activo) | Metricas de cartera ya hechas. | Referencia externa de `engine/metrics.py`, como TA-Lib lo fue para los indicadores. Una diferencia se entiende antes de corregir: puede ser convencion (dias calendario, anualizacion). |
| [pysystemtrade](https://github.com/pst-group/pysystemtrade) (3,5 mil, GPL-3.0, activo) | Sizing por volatilidad objetivo en cuentas chicas (Rob Carver). | Lectura para la decision abierta de como se formaliza el objetivo de cada sleeve. |

## Fase 4 — Conexion a Binance

| Repo | Que aporta | Como usarlo |
|---|---|---|
| [binance-connector-python](https://github.com/binance/binance-connector-python) (2,9 mil, MIT, activo) | Conector oficial. | Opcion a sumar a la decision "ccxt o cliente propio": menos superficie para auditar que ccxt. |
| [ccxt](https://github.com/ccxt/ccxt) (44 mil, MIT, activo) | API unificada de mas de cien exchanges. | La alternativa que ya estaba en `FASES.md`. Para un solo venue agranda lo que revisa el `security-reviewer`. |
| [hummingbot](https://github.com/hummingbot/hummingbot) (20 mil, Apache-2.0, activo) | Conectores maduros: id de orden del cliente, seguimiento de ordenes en vuelo, limitador de tasa. | Lectura de referencia para F2.2 y el limitador. |

`binance-futures-connector-python` no tiene cambios desde 2025-07: no usarlo
sin mirar si el conector principal ya cubre futuros. `python-binance` (7,2 mil,
MIT) no es oficial.

## Fase 5 — Ledger para operar

| Repo | Que aporta | Como usarlo |
|---|---|---|
| [beancount](https://github.com/beancount/beancount) (6 mil, GPL-2.0) | Partida doble en `Decimal` con aserciones de saldo y diario legible por una persona. | Lectura de referencia para el diario persistente y la conciliacion. |

## Tests

[mutmut](https://github.com/boxed/mutmut) (1,5 mil, BSD-3) hace de forma
mecanica lo que el agente `mutation-tester` hace a mano. Sin verificar: es
probable que en Windows pida WSL. Mirarlo solo si el agente se queda corto.

## Descartados

| Repo | Por que |
|---|---|
| vectorbt, backtesting.py, jesse, LEAN, qf-lib | Son otro motor: invariante 6. vectorbt ademas tiene licencia con restricciones. |
| mlfinlab | Sin cambios desde 2023. |
| lfest-rs | Simulador de perpetuos en Rust, 82 estrellas, AGPL. |
| tigerbeetle | Base contable para escala que este proyecto no tiene. |
| oos-lab | Una estrella. |
| [TradingAgents](https://github.com/TauricResearch/TradingAgents) (110 mil, Apache-2.0) | Agentes LLM que simulan una mesa de trading. Look-ahead de fabrica (el modelo ya conoce el pasado), no es deterministico (sin meseta ni comparacion backtest contra vivo), ejecuta solo contra un exchange simulado y no tiene Binance, perpetuos ni funding. |

## Que se verifico y que no

- **De la API de GitHub, 2026-10-10:** estrellas, licencia, ultimo push.
- **De la documentacion:** el recorrido de la vela en Nautilus, los nombres de
  clases de `arch`, el metodo de `recursive-analysis` y los limites de
  `lookahead-analysis` de freqtrade.
- **Sin verificar:** como Nautilus llena un stop cuando la vela abre mas alla
  del nivel (no salio en la documentacion consultada), el modelado de margen,
  liquidacion y funding de Nautilus y freqtrade, y mutmut en Windows.

## Pendiente de Santi

Preguntado el 2026-10-10, sin respuesta todavia:

1. ¿Se compara el recorrido de vela de Nautilus contra D7 y D4.1 antes de
   aprobar el diseño de la Fase 2? Recomendado: es lo unico con apuro.
2. ¿`arch` entra como dependencia candidata en la propuesta del exploratorio 2?
3. ¿El test de warmup del PSAR entra como paso de la Fase 2 o queda en la deuda?

## Fuentes

- [Nautilus: ejecucion sobre velas](https://nautilustrader.io/docs/latest/concepts/backtesting/bar-execution/)
- [Nautilus: backtesting](https://nautilustrader.io/docs/latest/concepts/backtesting/)
- [arch: referencia de la API](https://bashtage.github.io/arch/api.html)
- [freqtrade: recursive-analysis](https://www.freqtrade.io/en/stable/recursive-analysis/)
- [freqtrade: lookahead-analysis](https://www.freqtrade.io/en/stable/lookahead-analysis/)
