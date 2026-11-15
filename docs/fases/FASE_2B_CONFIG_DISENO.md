# BLOQUE 2.B — CONFIGURACIÓN CENTRALIZADA, `active_config` Y PLANTILLAS DE ESTRATEGIAS (GO 1.23)
**Especificación de Co-Diseño y Plan de Ejecución por Bloques (Cierre de Fase 2)**

---

> **Estado del Documento:** Plan Aprobado y Auditado en Chat 1 (Listo para Ejecución en Chat 2 vía `/atomic continue`).  
> **Rama objetivo:** `go/fase-2-motor` (o rama dedicada desde `go/fase-2-motor`, nunca `main`).  
> **Invariantes Aplicables:** Invariante 1 (Sin Look-Ahead), Invariante 2 (Punto Fijo $10^{-8}$ sin `float64` en dinero/tasas + Zero-Alloc en hot-path), Invariante 3 (Aislamiento de `Ledger` por sleeve), Invariante 6 (Tracking Error Cero), Invariantes 9 y 10 (Cero secretos en Git), Invariante 11 (Single Source of Truth de rutas/config en `internal/config`), Invariante 12 (Server-Side Stop Loss obligatorio), Invariante 13 (Tipado centralizado en `pkg/domain`) y [`SEGURIDAD_Y_AUDITORIA.md`](../arquitectura/SEGURIDAD_Y_AUDITORIA.md).

---

## 1. Decisiones Congeladas en Co-Diseño (Chat 1)

| # | Decisión | Acuerdo Congelado | Justificación |
| :---: | :--- | :--- | :--- |
| **D1** | **Puntero `active_config` y precedencia** | `config/active_config.yaml` versionado con default seguro + override por `AURUM_ACTIVE_PROFILE` / `AURUM_CONFIG_DIR` y flags CLI (`--profile`, `--config-dir`). Precedencia estricta: `CLI > Env > config/active_config.yaml`. | Evita ensuciar el working tree de Git en corridas/sweeps y habilita reproducibilidad determinista. |
| **D2** | **Parseo estricto YAML $\to$ $10^{-8}$ y Frontera FPU** | Exigir strings entrecomillados obligatorios (`yaml.Node.Tag == "!!str"`, ej. `"0.05"`, `"1000.00"`) para precios, cantidades, montos, tasas y decimales, parseados por aritmética entera pura en `pkg/domain` sin pasar por `float64`. Dinero, fees, sizing y salidas viajan 100% en entero $10^{-8}$; **únicamente** al alimentar parámetros matemáticos de indicadores (`FeatureSpec.Mult/Step/MaxStep`) o constantes de reglas (`rules.NewConstOperand`) se invoca `.ToFloat()` sobre el tipo de dominio ya validado. | Elimina coerción implícita de floats binarios en YAML, garantiza exactitud bit a bit en $10^{-8}$ y respeta la frontera con TA-Lib (`pkg/indicators`). |
| **D3** | **Alcance de indicadores en Smoke Test** | Crear `config/strategies/shared/strat_00000001@v1.yaml` (`label: "smoke_ema_rsi"`) usando únicamente los 11 indicadores ya certificados en `pkg/indicators` (ej. `RSI`, `MACD_LINE`/`MACD_SIGNAL`, `EMA`, `PSAR`) + `CLOSE`/`HIGH`/`LOW`. Dejar `OBV` y `Volume` en `FeatureStore` fuera del Bloque 2.B; cualquier referencia a operadores/indicadores no portados (`obv_rising`, `OBV`) falla explícitamente en load/compile-time. | Acota el Bloque 2.B a configuración y cableado sin modificar ni re-certificar `pkg/indicators`. |
| **D4** | **Protocolo de IDs con Prefijo + Hexadecimal (`0-9a-f`)** | Toda entidad de configuración y base de datos se identifica con prefijo de categoría + 8 caracteres hexadecimales en minúsculas (`usr_`, `prof_`, `acct_`, `slv_`, `cred_`, `strat_`), ej. `config/profiles/usr_00000001/prof_00000001.yaml`. Los nombres legibles para humanos van en el campo opcional `label`. | No expone nombres propios en rutas ni logs, previene colisiones de tipo (anti-IDOR) e indexa en B-Tree/SQLite con longitud fija óptima. |
| **D5** | **Vigencia histórica y validación previa en `instruments.yaml`** | Resolver un único tramo vigente para la ventana `[Start, End)` de la corrida y **fallar en load-time** si el rango cruza un cambio de `tick_size`, `lot_size` o `min_notional`. Validar en load-time `min_qty`, `min_notional` y `max_leverage` sobre `ResolvedSleeve` sin modificar `venue.InstrumentSpec` ni meter chequeos en el hot-path (*in-run*). | Todo dato manejado *in-run* ingresa previamente validado, preservando `TradingLoop` e `InstrumentSpec` en `0 allocs/op`. |
| **D6** | **Tope de Stop Loss según Apalancamiento (Invariante 12)** | Exigir en load-time `fixed_stop_capital_pct > 0` (prohibido operar sin SL). Si `leverage > 1`, exigir `fixed_stop_capital_pct <= 0.30` (`exits.MaxFixedStopCapitalRate`); si `leverage == 1` (Spot o Perp 1x), permitir hasta `< 1.00` (`< 100%`). Ajustar `exits.ComputeInitialStopPrice` para que el tope del 30% solo aplique cuando `leverage > 1`, y rechazar excesos en load-time con error explícito en vez de truncar en silencio. | Cumple Invariante 12 sin limitar artificialmente estrategias Spot/1x ni ocultar errores de configuración en backtest. |

---

## 2. Protocolo de Identificadores, Árbol de Archivos y DAG

### 2.1 Protocolo Canónico de Identificadores Tipados
Ninguna ruta ni clave primaria utiliza nombres personales (`santi/`, `ana/`). Toda validación anti-*path traversal* aplica la expresión regular estricta correspondiente a cada entidad antes de tocar el filesystem:

| Entidad | Prefijo | Regex Estricta (ASCII) | Ejemplo Canónico | Ubicación / Uso |
| :--- | :---: | :--- | :--- | :--- |
| **Usuario (`user_id`)** | `usr_` | `^usr_[0-9a-f]{8}$` | `usr_00000001` | `config/profiles/usr_00000001/` y `config/strategies/users/usr_00000001/` |
| **Perfil (`profile_id`)** | `prof_` | `^prof_[0-9a-f]{8}$` | `prof_00000001` | `config/profiles/usr_00000001/prof_00000001.yaml` |
| **Referencia de Perfil** | `usr_/prof_` | `^usr_[0-9a-f]{8}/prof_[0-9a-f]{8}$` | `usr_00000001/prof_00000001` | Valor de `active_profile` en `active_config.yaml`, CLI y env |
| **Cuenta (`account_id`)** | `acct_` | `^acct_[0-9a-f]{8}$` | `acct_00000001` | Campo `account_id` dentro del perfil |
| **Sleeve (`sleeve_id`)** | `slv_` | `^slv_[0-9a-f]{8}$` | `slv_00000001` | Identifica cada `Ledger` y `TradingLoop` aislado dentro del perfil |
| **Credencial (`credential_ref`)** | `cred_` | `^cred_[0-9a-f]{8}$` | `cred_00000001` | Identificador lógico de credencial (nunca contiene API keys/secrets reales) |
| **Plantilla (`template_id@vN`)** | `strat_` | `^strat_[0-9a-f]{8}@v[1-9][0-9]*$` | `strat_00000001@v1` | Archivo `.yaml` en `strategies/shared/` o `strategies/users/<user_id>/` |
| **Referencia de Plantilla** | `shared/` o `users/` | `^(shared\|users/usr_[0-9a-f]{8})/strat_[0-9a-f]{8}@v[1-9][0-9]*$` | `shared/strat_00000001@v1` | Campo `template_ref` en cada sleeve del perfil |
| **Features y Parámetros** | — | `^[a-z][a-z0-9_]{1,62}$` | `ema_fast_4h`, `ema_fast` | Nombres internos de `features` y `params` (referenciados como `$ema_fast` en AST/constraints) |

### 2.2 Árbol físico bajo `Paths.ConfigDir` (default `config/`)
```text
config/
├── active_config.yaml                              # Puntero por defecto: active_profile: "usr_00000001/prof_00000001"
├── system/                                         # Nivel 1: Catálogo de sistema / exchange (read-only operativo)
│   ├── instruments.yaml                            # Tramos históricos por (venue, symbol): tick_size, lot_size, min_qty, min_notional, trailing, brackets
│   ├── fee_tiers.yaml                              # Tarifas por tier/escenario (maker_fee_rate, taker_fee_rate, slippage_bps, fee_pay_factor_bps) + overrides
│   ├── known_gaps.yaml                             # Migrado desde z_legacy_python/config/data/known_gaps.yaml
│   └── universe.yaml                               # Migrado desde z_legacy_python/config/data/universe.yaml
├── strategies/                                     # Nivel 2: Plantillas inmutables de estrategia
│   ├── shared/
│   │   └── strat_00000001@v1.yaml                  # Plantilla parametrizable de smoke test (label: "smoke_ema_rsi")
│   └── users/
│       └── usr_00000001/
│           └── .gitkeep
└── profiles/                                       # Nivel 3: Perfiles de usuario / cuenta / sleeves
    └── usr_00000001/
        └── prof_00000001.yaml                      # Capital, sizing, leverage, credential_ref (solo ref lógica) y sleeves
```

### 2.3 Métodos Canónicos en `internal/config/paths.go`
Actualizar `internal/config/paths.go` y `paths_test.go`:
- `KnownGapsPath()` pasa a retornar `filepath.Join(p.ConfigDir, "system", "known_gaps.yaml")`.
- Agregar métodos deterministas en `Paths`:
  - `ActiveConfigPath() string` $\to$ `filepath.Join(p.ConfigDir, "active_config.yaml")`
  - `SystemDir() string` $\to$ `filepath.Join(p.ConfigDir, "system")`
  - `InstrumentsPath() string` $\to$ `filepath.Join(p.ConfigDir, "system", "instruments.yaml")`
  - `FeeTiersPath() string` $\to$ `filepath.Join(p.ConfigDir, "system", "fee_tiers.yaml")`
  - `UniversePath() string` $\to$ `filepath.Join(p.ConfigDir, "system", "universe.yaml")`
  - `StrategiesDir() string` $\to$ `filepath.Join(p.ConfigDir, "strategies")`
  - `ProfilesDir() string` $\to$ `filepath.Join(p.ConfigDir, "profiles")`

### 2.4 Flujo de Dependencias (DAG Estricto Anti-Ciclos)
```text
[ cmd/* ]  ──►  [ internal/runtime ] (Compilador AST + Assembler -> LoopConfig / TradingLoop)
                     │        │
                     ▼        ▼
       [ internal/config ]   [ internal/engine/{loop,rules,exits,venue,ledger,clock} ]
                     │        │
                     ▼        ▼
                [ pkg/indicators ]
                     │
                     ▼
                 [ pkg/domain ]
```
- `internal/config` **no importa** `internal/engine/*` ni `pkg/indicators`; solo depende de stdlib, `pkg/domain` y `gopkg.in/yaml.v3`.
- `internal/engine/*` **no importa** `internal/config`; todas sus firmas actuales (`LoopConfig`, `InstrumentSpec`, `TrailAndRatchetConfig`, `TradingLoop`) se mantienen intactas (con el único ajuste en `exits.ComputeInitialStopPrice` para el acuerdo D6).
- `internal/runtime` actúa como único punto de ensamblaje reutilizable por `cmd/*`, futuro `internal/sweeper` (Fase 3) y futuro live runner (Fase 6) (Invariante 6).

---

## 3. Esquemas YAML Canónicos (Nombres de Claves Unificados con Go)

Todo decodificador YAML debe instanciarse con `dec.KnownFields(true)`. Cualquier clave ajena al esquema falla en arranque.

### 3.1 `config/active_config.yaml`
```yaml
active_profile: "usr_00000001/prof_00000001"
```

### 3.2 `config/system/instruments.yaml`
Unifica `venue` (`spot` | `usdm_perp`) y `lot_size` con los tipos de Go. Todos los montos/precios/cantidades/tasas van como strings entrecomillados (`!!str`):
```yaml
name: "instruments.yaml"
declares:
  - "especificaciones por instrumento y tramo de vigencia"
instruments:
  - venue: spot
    symbol: BTCUSDT
    base: BTC
    quote: USDT
    group: crypto
    tick_size: "0.01"
    lot_size: "0.00001"
    min_qty: "0.00001"
    min_notional: "5"
    trailing: {step: "0.0001", minimum: "0.0010", maximum: "0.2000"}
    valid_from: "2017-08-17T00:00:00Z"
    source: "manual:FASE_2_DISENO.md"

  - venue: usdm_perp
    symbol: BTCUSDT
    base: BTC
    quote: USDT
    group: crypto
    tick_size: "0.10"
    lot_size: "0.001"
    min_qty: "0.001"
    min_notional: "5"
    trailing: {step: "0.001", minimum: "0.001", maximum: "0.100"}
    valid_from: "2019-09-08T00:00:00Z"
    valid_to: "2023-11-01T00:00:00Z"
    source: "manual:ROADMAP.md"
    brackets_source: "manual:binance_leverage_tiers"
    brackets:
      - {notional_cap: "300000", mmr: "0.004", maint_amount: "0", max_leverage: 150}

  - venue: usdm_perp
    symbol: BTCUSDT
    base: BTC
    quote: USDT
    group: crypto
    tick_size: "0.10"
    lot_size: "0.001"
    min_qty: "0.001"
    min_notional: "100"
    trailing: {step: "0.001", minimum: "0.001", maximum: "0.100"}
    valid_from: "2023-11-01T00:00:00Z"
    source: "manual:FASE_2_DISENO.md"
    brackets_source: "manual:binance_leverage_tiers"
    brackets:
      - {notional_cap: "300000", mmr: "0.004", maint_amount: "0", max_leverage: 150}
```
*(Incluir el catálogo completo de pares de `z_legacy_python/config/venue/instruments.yaml` adaptado a estas claves).*

### 3.3 `config/system/fee_tiers.yaml`
Unifica `maker_fee_rate`, `taker_fee_rate` (`!!str` $\to$ `domain.Rate`), `slippage_bps` y `fee_pay_factor_bps` (`int64`):
```yaml
tiers:
  exploratorio:
    as_of: "2026-10-08"
    source: "config/research/exploratorio.yaml"
    venues:
      spot:      {maker_fee_rate: "0.0010", taker_fee_rate: "0.0010", slippage_bps: 5, fee_pay_factor_bps: 10000}
      usdm_perp: {maker_fee_rate: "0.0010", taker_fee_rate: "0.0010", slippage_bps: 5, fee_pay_factor_bps: 10000}
  sensibilidad:
    as_of: "2026-10-08"
    source: "config/research/exploratorio.yaml"
    venues:
      spot:      {maker_fee_rate: "0.0020", taker_fee_rate: "0.0020", slippage_bps: 10, fee_pay_factor_bps: 10000}
      usdm_perp: {maker_fee_rate: "0.0020", taker_fee_rate: "0.0020", slippage_bps: 10, fee_pay_factor_bps: 10000}
  reproduccion:
    as_of: "2026-10-14"
    source: "FASE_2_DISENO.md seccion 6.3"
    venues:
      spot:      {maker_fee_rate: "0.0015", taker_fee_rate: "0.0015", slippage_bps: 0, fee_pay_factor_bps: 10000}
      usdm_perp: {maker_fee_rate: "0.0015", taker_fee_rate: "0.0015", slippage_bps: 0, fee_pay_factor_bps: 10000}
  vip0_bnb:
    as_of: "2026-10-09"
    source: "VIP 0 con descuento BNB (25% Spot / 10% Perp)"
    venues:
      spot:      {maker_fee_rate: "0.0010", taker_fee_rate: "0.0010", slippage_bps: 5, fee_pay_factor_bps: 7500}
      usdm_perp: {maker_fee_rate: "0.0002", taker_fee_rate: "0.0005", slippage_bps: 5, fee_pay_factor_bps: 9000}
    overrides:
      - {venue: spot, symbol: PAXGUSDC, taker_fee_rate: "0.00095"}
  vip0_no_bnb:
    as_of: "2026-10-09"
    source: "VIP 0 sin descuento BNB"
    venues:
      spot:      {maker_fee_rate: "0.0010", taker_fee_rate: "0.0010", slippage_bps: 5, fee_pay_factor_bps: 10000}
      usdm_perp: {maker_fee_rate: "0.0002", taker_fee_rate: "0.0005", slippage_bps: 5, fee_pay_factor_bps: 10000}
    overrides:
      - {venue: spot, symbol: PAXGUSDC, taker_fee_rate: "0.00095"}
```

### 3.4 `config/system/known_gaps.yaml` y `config/system/universe.yaml`
- Copiados íntegramente desde `z_legacy_python/config/data/known_gaps.yaml` y `universe.yaml`.
- **Regla de carga para `known_gaps.yaml`:** cuando `symbol` (o `venue`) sea `null` o vacío en el YAML, el loader asigna `domain.Symbol("")` (o `domain.VenueType("")`) como comodín para `domain.KnownGap.Matches`. Solo invoca `domain.NewSymbol` / `domain.NewVenueType` cuando el valor no es vacío. Soporta fechas RFC3339 (`2018-10-19T06:00:00Z`) con sufijo `Z` obligatorio.

### 3.5 Plantilla de Estrategia: `config/strategies/shared/strat_00000001@v1.yaml`
```yaml
template_id: "strat_00000001"
version: 1
label: "smoke_ema_rsi"
description: "Plantilla de smoke test multi-timeframe con los indicadores certificados en pkg/indicators"
direction: "LONG" # "LONG" | "SHORT"

params:
  tf_fast:     {type: "timeframe", default: "1h"}
  tf_slow:     {type: "timeframe", default: "4h"}
  rsi_period:  {type: "int",       default: 14,     min: 2,      max: 100}
  rsi_os:      {type: "decimal",   default: "35.0", min: "5.0",  max: "50.0"}
  macd_fast:   {type: "int",       default: 12,     min: 2,      max: 100}
  macd_slow:   {type: "int",       default: 26,     min: 5,      max: 200}
  macd_signal: {type: "int",       default: 9,      min: 2,      max: 100}
  ema_fast:    {type: "int",       default: 9,      min: 2,      max: 100}
  ema_slow:    {type: "int",       default: 21,     min: 5,      max: 300}
  psar_step:   {type: "decimal",   default: "0.02", min: "0.001", max: "0.10"}
  psar_max:    {type: "decimal",   default: "0.20", min: "0.05",  max: "0.50"}
  sl_pct:      {type: "rate",      default: "0.05", min: "0.005", max: "0.30"}
  tp_pct:      {type: "rate",      default: "0.10", min: "0.005", max: "5.00"}

constraints:
  - {left: "$ema_fast",  op: "lt", right: "$ema_slow"}
  - {left: "$macd_fast", op: "lt", right: "$macd_slow"}
  - {left: "$psar_step", op: "lt", right: "$psar_max"}

features:
  - {id: "rsi_1h",         kind: "RSI",         timeframe: "$tf_fast", period: "$rsi_period"}
  - {id: "macd_line_1h",   kind: "MACD_LINE",   timeframe: "$tf_fast", fast_period: "$macd_fast", slow_period: "$macd_slow", sig_period: "$macd_signal"}
  - {id: "macd_sig_1h",    kind: "MACD_SIGNAL", timeframe: "$tf_fast", fast_period: "$macd_fast", slow_period: "$macd_slow", sig_period: "$macd_signal"}
  - {id: "ema_fast_4h",    kind: "EMA",         timeframe: "$tf_slow", period: "$ema_fast"}
  - {id: "ema_slow_4h",    kind: "EMA",         timeframe: "$tf_slow", period: "$ema_slow"}
  - {id: "close_4h",       kind: "CLOSE",       timeframe: "$tf_slow"}
  - {id: "psar_4h",        kind: "PSAR",        timeframe: "$tf_slow", step: "$psar_step", max_step: "$psar_max"}

entry_rule:
  op: "or"
  children:
    - op: "and"
      children:
        - {op: "lt",          left: "rsi_1h",       right: "$rsi_os"}
        - {op: "cross_above", left: "macd_line_1h", right: "macd_sig_1h"}
        - {op: "cross_above", left: "ema_fast_4h",  right: "ema_slow_4h"}
    - {op: "cross_above", left: "close_4h", right: "psar_4h"}

exit_rule:
  op: "or"
  children:
    - {op: "cross_below", left: "close_4h",    right: "psar_4h"}
    - {op: "cross_below", left: "ema_fast_4h", right: "ema_slow_4h"}

risk:
  fixed_stop_capital_pct: "$sl_pct"
  trailing_activation_roi: "0"
  trailing_distance_roi: "0"
  ratchet_steps: []
  tp_stages:
    - {target_capital_roi: "$tp_pct", reaction: "CLOSE_100_PCT", close_pct: "1.0", move_to_breakeven: false}
  dca_levels: []
```

### 3.6 Perfil de Usuario: `config/profiles/usr_00000001/prof_00000001.yaml`
```yaml
user_id: "usr_00000001"
profile_id: "prof_00000001"
account_id: "acct_00000001"
label: "default_research_profile"
credential_ref: "cred_00000001"
fee_tier: "vip0_bnb"
sample_interval: "1h"
pessimistic_mode: false

sleeves:
  - sleeve_id: "slv_00000001"
    label: "smoke_btcusdt_spot"
    venue: "spot"
    symbol: "BTCUSDT"
    template_ref: "shared/strat_00000001@v1"
    initial_capital: "1000.00"
    leverage: 1
    sizing_mode: "PCT_AVAILABLE" # "PCT_AVAILABLE" | "FIXED_USDT"
    sizing_rate: "1.00"
    fixed_order_usdt: "0"
    param_overrides:
      ema_fast: 9
      ema_slow: 21
```

---

## 4. Contratos Clave y Casos Borde Obligatorios

1. **Parser Decimal Exacto (`pkg/domain/parse.go`) y Tope SL (`internal/engine/exits/exits_trail.go`)**:
   - `ParseFixedDecimal(s string, allowNegative bool) (int64, error)` + `ParsePrice`, `ParseQty`, `ParseAmount`, `ParseRate`.
   - **Casos borde obligatorios en tests (`parse_test.go`):**
     - Válidos: `"0"`, `"0.00000001"` (1 satoshi), `"100000.12345678"`, `"-0.0005"` (en `ParseRate` / `allowNegative=true`).
     - Rechazos obligatorios: más de 8 decimales (`"0.000000001"`), negativos cuando `allowNegative == false` (incluyendo `"-0"` y `"-0.00000000"`), puntos huérfanos (`".5"`, `"5."`, `"."`, `"-."`), signo `"+"` explícito (`"+10"`, `"+0.5"`), espacios en blanco laterales o internos (`" 10"`, `"10 "`, `""`), notación científica (`"1e-5"`), comas (`"1,05"`), `NaN`/`Inf`, y overflow de `int64` (incluyendo `math.MinInt64` `"-92233720368.54775808"`, de modo que el rango válido con signo sea `[-math.MaxInt64, math.MaxInt64]`).
   - En `internal/engine/exits/exits_trail.go`: ajustar `ComputeInitialStopPrice` para que el tope de seguridad `MaxFixedStopCapitalRate` (`30%`) se aplique cuando `leverage > 1`; cuando `leverage == 1` (Spot o Perp 1x), permitir hasta `< domain.Scale` (`100%`).
2. **Validación Estricta de Carga y Resolución (`internal/config`)**:
   - `KnownFields(true)` en todo decode YAML: cualquier clave desconocida o mezcla de niveles (`tick_size` en perfil, `initial_capital` o `credential_ref` en plantilla, `api_key`/`api_secret`/`secret` en cualquier YAML) falla en arranque.
   - **Exigencia de `yaml.Node` (`!!str`):** todo campo monetario, cantidad, tasa o decimal en `instruments.yaml`, `fee_tiers.yaml`, plantillas y perfiles debe venir con tag YAML `!!str` (entrecomillado). Si un número decimal o monto viene como `!!float` o `!!int` sin comillas donde se exige `!!str`, el loader retorna error explicando qué campo violó el contrato D2.
   - **Anti-*Path Traversal* y Protocolo de IDs:** validar cada ID contra las expresiones regulares de la Sección 2.1, aplicar `filepath.Clean` + `filepath.Abs` + `filepath.Rel` y verificar confinamiento estricto dentro de `Paths.ConfigDir`.
   - **Scope multi-usuario:** `LoadOptions{CallerUserID, ActiveProfileOverride, StartMs, EndMs}` verifica `profile.UserID == CallerUserID` (cuando `CallerUserID != ""`) y prohíbe que un usuario cargue plantillas privadas de `strategies/users/<otro_usuario>/`.
   - **Vigencia y Reglas de Catálogo en Load-Time (`instruments.yaml`):**
     - Validar continuidad sin solapes ni huecos entre `valid_from`..`valid_to` por `(venue, symbol)`.
     - Si la ventana `[StartMs, EndMs)` solicitada cruza un cambio de `tick_size`, `lot_size` o `min_notional`, retornar error explícito.
     - Guardar en `ResolvedSleeve` tanto el `InstrumentSpec` (o sus campos equivalentes listos para `venue.InstrumentSpec`) como `MinQty`, `MinNotional`, `MaxLeverage` y `MaintMarginRate`.
     - Validar en load-time: `leverage == 1` si `venue == spot`; `1 <= leverage <= MaxLeverage` si `venue == usdm_perp`; y que el nocional inicial estimado (`budget * leverage`) sea $\ge$ `MinNotional` y la cantidad inicial o `min_qty` sea válida.
   - **Trazabilidad inmutable determinista (Normalización CRLF $\to$ LF):**
     - Antes de calcular `TemplateSHA256`, normalizar los bytes leídos del archivo reemplazando `\r\n` por `\n` (`bytes.ReplaceAll`) para que el hash SHA-256 sea idéntico entre Windows y Linux.
     - `EffectiveParamsSHA256`: serializar en JSON canónico con claves ordenadas alfabéticamente los parámetros efectivos resueltos de la plantilla junto con el sizing, leverage y fee tier del sleeve, y calcular su SHA-256 en hex minúscula.
3. **Compilador de Estrategias y Ensamblador (`internal/runtime`)**:
   - Soporta parámetros tipados (`int`, `decimal`, `rate`, `timeframe`, `bool`) con defaults, validación `[min, max]` e inyección de `param_overrides` del perfil o en memoria (listo para Fase 3 Sweeper).
   - **Evaluación de `constraints`:** evaluar todas las restricciones declaradas en la plantilla (`lt`, `lte`, `gt`, `gte`) sobre los valores efectivos de los parámetros antes de compilar features. Además, para features `MACD_LINE`, `MACD_SIGNAL` y `MACD_HIST`, validar intrínsecamente `FastPeriod < SlowPeriod`.
   - **Compilación de `features` y `ActiveTFs`:**
     - Soportar los 21 `IndicatorKind` de `pkg/indicators` (`CLOSE`, `HIGH`, `LOW`, `SMA`, `WMA`, `EMA`, `RSI`, `MACD_LINE`, `MACD_SIGNAL`, `MACD_HIST`, `STOCH_K`, `STOCH_D`, `WILLR`, `ATR`, `BB_UPPER`, `BB_MIDDLE`, `BB_LOWER`, `PLUS_DI`, `MINUS_DI`, `ADX`, `PSAR`). Cualquier otro `kind` (ej. `OBV`) falla en compile-time.
     - Recolectar los `Timeframe` únicos de las features, ordenarlos determinísticamente de menor a mayor `DurationMs()` para construir `ActiveTFs`, y asignar a cada feature su `tfSlot` correspondiente a su posición en `ActiveTFs`.
   - **Compilación del Árbol AST (`entry_rule` y `exit_rule`):**
     - Operadores lógicos: `and`, `or` (requieren `children` no vacío), `not` (requiere exactamente 1 hijo o `child`).
     - Operadores de comparación: `gt`, `lt`, `cross_above`, `cross_below` (requieren `left` y `right`, donde cada operando puede ser un `feature_id`, un parámetro `$param` numérico o un literal decimal entrecomillado).
     - **Restricción de causalidad en cruces (Punto 7):** en `cross_above` y `cross_below`, si ambos operandos son features (series), exigir que tengan el **mismo `Timeframe`** (mismo `tfSlot`); si difieren, retornar error de compilación. En `gt` y `lt` se permiten series de distinto `Timeframe`.
   - **Validación de Riesgo y Salidas en Compile-Time (Invariante 12):**
     - Exigir `fixed_stop_capital_pct > 0`. Si `leverage > 1`, exigir `fixed_stop_capital_pct <= 0.30`; si `leverage == 1`, exigir `fixed_stop_capital_pct < 1.00`.
     - Validar `tp_stages` (`TargetCapitalROI > 0` y estrictamente crecientes, `ClosePct` en `(0, 1]`, `reaction` válida), `ratchet_steps` (`0 < LockCapitalROI < TriggerCapitalROI` y `TriggerCapitalROI` crecientes) y `dca_levels` (`WeightPct > 0`, `DropCapitalROI > 0`).
   - **Ensamblador (`assembler.go`) y Hot-Path Zero-Alloc:**
     - Recibe el `ResolvedSleeve` / `CompiledSleeve`, las velas multi-timeframe (o construye desde `FrameCache` / `candlesByTF map[domain.Timeframe][]domain.Candle` verificando que existan todas las series de `ActiveTFs`), ejecuta `FeatureStore.SetCandles` + `FeatureStore.ComputeBatch`, enlaza los `IndicatorResult` en los `rules.Operand` y retorna el `*loop.TradingLoop` listo para correr.
     - `TradingLoop.OnMinuteCandle` / `Run` construido desde `internal/runtime` debe medir **`0 B/op` y `0 allocs/op`**.

---

## 5. Plan de Ejecución por Bloques Cohesivos (`B1..B3`)

| Bloque | Nombre y Alcance | Archivos a Modificar / Crear | Comando de Validación |
| :--- | :--- | :--- | :--- |
| **B1** | **Reglas, Parser Decimal, Tope SL 1x, Config YAML y Loader (`internal/config`)** | `.ai/rules/human/{dependencias.md,tipos_dominio.md}`, `.ai/rules/compiled/*` (vía `sync_rules.py`), `go.mod` (`gopkg.in/yaml.v3`), `pkg/domain/{parse.go,parse_test.go}`, `internal/engine/exits/{exits_trail.go,exits_trail_test.go}`, `config/{active_config.yaml,system/*,strategies/shared/strat_00000001@v1.yaml,profiles/usr_00000001/prof_00000001.yaml}`, `internal/config/{paths.go,paths_test.go,schema.go,loader.go,resolver.go,loader_test.go}` | `z_legacy_python\.venv\Scripts\python.exe .ai\runner\sync_rules.py ; go test -count=1 ./pkg/domain/... ./internal/engine/exits/... ./internal/config/... ; z_legacy_python\.venv\Scripts\python.exe .agents\skills\skill-go-docstrings\scripts\check_docstrings.py --changed` |
| **B2** | **Compilador AST y Ensamblador DAG (`internal/runtime`)** | `internal/runtime/{compiler.go,assembler.go,compiler_test.go,assembler_test.go}` (incluye test E2E YAML $\to$ `FeatureStore` $\to$ `TradingLoop` validando Invariantes 1, 3 y 12 + casos negativos de AST, constraints y cruces multi-TF) | `go test -count=1 ./internal/runtime/... ; z_legacy_python\.venv\Scripts\python.exe .agents\skills\skill-go-docstrings\scripts\check_docstrings.py --changed` |
| **B3** | **Benchmark Zero-Alloc, Docstrings V3 Global y Cierre de Fase 2** | `internal/runtime/benchmark_test.go`, `.MEMORY/active_tasks.md` | `go test -count=1 ./pkg/... ./internal/... ; go test -run=NONE -bench=Benchmark -benchmem ./internal/runtime ./internal/engine/loop ; go mod verify ; z_legacy_python\.venv\Scripts\python.exe .agents\skills\skill-go-docstrings\scripts\check_docstrings.py --all` |
