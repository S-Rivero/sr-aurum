# sr-aurum

Sistema de trading algoritmico. Un operador, supervision minima, capital de
USD 1.000 a 3.000.

**Objetivo formal:** maximizar CAGR sujeto a una restriccion de drawdown
maximo. El CAGR solo no es optimizable, porque cualquier estrategia con edge
positivo aumenta su CAGR subiendo leverage hasta reventar. El drawdown es la
restriccion que hace que el problema este bien planteado.

Estado: **Fase 1 cerrada**. Existe el stack de senales y la capa de datos:
store de velas 1m de Binance con checksum, huecos explicados, funding
historico, series externas, mediciones de PAXG, e indicadores verificados
contra TA-Lib. No hay ledger, ni conexion a exchange para operar, ni motor de
backtest completo. No opera.

---

## Arranque

```bash
python -m venv .venv
.\.venv\Scripts\Activate.ps1          # Windows
pip install -r requirements.lock
pip install -e ".[dev]"
pytest
```

Copiar `.env.example` a `.env` cuando haga falta conexion. Todavia no hace
falta.

---

## Que hay

Una estrategia se describe en un YAML versionado: ejes ortogonales
(`market` / `direction` / `entry` / `leverage`) y dos arboles de reglas,
uno de compra y uno de venta. No existe el concepto de "modo".

```yaml
buy:
  rule: and
  children:
    - rule: rsi_oversold
      params: {timeframe: "1h", rsi_period: 14, rsi_os: 35}
    - rule: ema_cross_up
      params: {timeframe: "4h", ema_fast: 9, ema_slow: 21}
```

El arbol se resuelve una sola vez. En esa pasada cada nodo se cambia por su
Singleton, se acumula que indicadores calcular (deduplicados) y cuanto warmup
hace falta por timeframe. Despues el hot path solo evalua.

```python
from sr_aurum.config import load_strategy
from sr_aurum.backtest import run_backtest

strategy = load_strategy("config/strategies/dev_smoke.yaml")
print(strategy.base_tf)        # 1h
print(strategy.warmup_reqs)    # {'1h': 315, '4h': 413}

result = run_backtest(strategy, {"1h": df_1h, "4h": df_4h})
```

Hay 10 indicadores y 26 reglas. Agregar uno es agregar un archivo: se
auto-registra, no hay switch central.

---

## Lo que de verdad importa acá

**El guard contra look-ahead.** Un indicador que solo mira el pasado cumple,
para todo `t` y todo `i <= t`:

```
f(data[:t+1])[i] == f(data_completa)[i]
```

Si algun valor del prefijo cambia al agregar velas posteriores, la funcion esta
leyendo el futuro. `tests/test_truncation_invariance.py` verifica esa propiedad
sobre cada indicador y cada regla, con hypothesis explorando `t`, e incluye
meta-tests que registran look-ahead a proposito para comprobar que el guard lo
detecta.

Existe porque el modo de falla dominante de este tipo de sistema no es un bug
que rompe: es un backtest que se ve bien y no se parece al live. El proyecto
anterior tenia una regla de divergencia RSI con un `rolling(center=True)` que
leia 5 velas al futuro, y sobrevivio un port entero sin que nadie la viera.
Esa regla no se porto.

---

## Estructura

```
config/strategies/   Config de estrategias en YAML. Fuente de verdad, versionada.
config/data/         Universo de velas, series externas y huecos explicados.
src/sr_aurum/
  rules/             Arbol de reglas + plugins de indicadores.
  pipeline/          Calculo de indicadores, plan de carga de velas.
  config/            Schema Pydantic + loader YAML.
  persistence/       SQLite: conexion y migraciones.
  backtest/          Semilla del SimulatedVenue.
  data/              Velas 1m, resampleo, huecos, funding, series externas.
                     CLI: python -m sr_aurum.data --help
tests/               1179 tests.
.claude/agents/      Gates de revision: estrategia, ledger, seguridad.
docs/PLAN_FASE_0.md  Auditoria del proyecto anterior y plan del port.
```

Config y estado no se mezclan: el YAML versionado es config, SQLite es estado
durable. Una estrategia en una tabla no es auditable; una posicion en un YAML
no es durable.

---

## Roadmap

```
1. Datos        Store de velas, gaps, funding historico, verificacion de
                indicadores contra referencia externa.
2. Venue        Port + CostModel por venue. Decimal desde el borde.
3. Ledger       Decimal, journal de eventos, invariante asertada, hypothesis.
4. TradingLoop  TradingLoop(clock, venue) + SimulatedVenue.
5. Live         WallClock + BinanceVenue. El canario arranca aca.
6. Research     Funding discreto, fills duales, meseta, walk-forward, holdout.
```

Backtest y live son el mismo `TradingLoop(clock, venue)`: backtest es
`HistoricalClock + SimulatedVenue(CostModel)`, live es `WallClock +
BinanceVenue`. Mismo ledger, mismo riesgo, misma decision. Si corrieran codigo
distinto, no habria contra que comparar el tracking error.

El canario de USD 100 corre en paralelo al research, no despues. Valida
plomeria, no economia: que las ordenes salen, que el ledger cierra, que la
reconciliacion da cero y que el sistema se recupera de un crash. Con ese
capital y los minimos de notional no hay muestra ni fills representativos.

---

## Desarrollo

```bash
pytest                    # 1179 tests
ruff check .
ruff format .
```

Tres subagentes actuan como gates de revision adversarial, definidos en
`.claude/agents/`. No escriben codigo: revisan.

| Agente | Corre en | Busca |
|---|---|---|
| `strategy-validator` | Antes de aceptar un backtest | Look-ahead, leakage, holdout tocado, seleccion por pico, funding mal devengado |
| `ledger-auditor` | Pre-merge del modulo contable | `float` colado, redondeo, fills parciales, fee en BNB vs quote, recuperacion tras crash |
| `security-reviewer` | Pre-merge de red, config o secretos | Secretos, logs que filtran, validacion de respuestas del exchange, superficie de ataque |

El desarrollo normal va en el flujo principal; los agentes solo revisan. Un
agente no puede garantizar que el ledger este bien; un invariante y un test si.

Las dependencias estan pineadas en `requirements.lock`. CI instala desde ahi:
una suite verde con otras versiones no prueba lo mismo.

---

## Seguridad

La API key va con **IP whitelist activa, permisos minimos y RETIROS
DESHABILITADOS**. Es el control mas importante del proyecto y es configuracion
en el panel de Binance, no codigo.

Nada de secretos ni bases de datos en git. El workflow de CI lo verifica en
cada corrida.
