---
llm_export:
  target: "tipos_dominio.json"
  tipo: "tabla"
  clave: "Tipo Go"
  valores:
    concepto: "Concepto"
    en_domain: "En package domain"
    fuera_domain: "Fuera (storage, sqlite, etc.)"
    base: "Base"
    constructores: "Constructor / Métodos"
    regla_uso: "Regla Crítica de Uso"
---

# MAPEO DE TIPOS CANÓNICOS (pkg/domain/types.go)
Invariante 13: Prohibido usar primitivos sueltos (string, float64, int64 no tipado). Usar siempre tipos fuertes de dominio.

Este documento formaliza la correspondencia de tipos fuertes del proyecto `sr-aurum`.

---

## 1. Tabla Canónica de Tipos

| Concepto | Tipo Go | En `package domain` | Fuera (`storage`, `sqlite`, etc.) | Base | Constructor / Métodos | Regla Crítica de Uso |
|:---|:---|:---|:---|:---|:---|:---|
| **Precio** | `Price` | `Price` (sin prefijo) | `domain.Price` (prefijado) | `type Price int64` (1e-8) | `NewPrice(f)`, `ParsePrice(s)`, `PriceFromRaw(r)`, `p.ToFloat()`, `p.Raw()`, `p.Mul(q)`, `p.QuantizeFloor(tick)`, `p.QuantizeCeil(tick)` | Entero int64 fijo 1e-8. SIN `.Add()`, `.Sub()` ni `.Neg()`: usar `+`, `-`, `-p` nativos. Prohibido float64 directo. |
| **Cantidad / Vol** | `Qty` | `Qty` (sin prefijo) | `domain.Qty` (prefijado) | `type Qty int64` (1e-8) | `NewQty(f)`, `ParseQty(s)`, `QtyFromRaw(r)`, `q.ToFloat()`, `q.Raw()`, `q.Add(b)`, `q.Sub(b)`, `q.QuantizeFloor(lot)` | Entero int64 fijo 1e-8. SIN `.Neg()`: usar `-q` nativo. `c.VolumeQty()` devuelve `Qty`. |
| **Funding / Ratio** | `Rate` | `Rate` (sin prefijo) | `domain.Rate` (prefijado) | `type Rate int64` (1e-8) | `NewRate(f)`, `ParseRate(s)`, `RateFromRaw(r)`, `r.ToFloat()`, `r.Raw()` | Entero int64 con signo escala 1e-8. SIN `.Neg()`/`.Add()`: usar `+`, `-`, `-r` nativos. |
| **Dinero / Balance** | `Amount` | `Amount` (sin prefijo) | `domain.Amount` (prefijado) | `type Amount int64` (1e-8) | `NewAmount(f)`, `ParseAmount(s)`, `AmountFromRaw(r)`, `a.ToFloat()`, `a.Raw()`, `a.Add(b)`, `a.Sub(b)`, `a.MulRate(f)` | Entero int64 fijo 1e-8. SIN `.Neg()`: para negar usar `-a` unario (`0 - a`). |
| **Dirección** | `Side` | `Side` (sin prefijo) | `domain.Side` (prefijado) | uint8 enum | Constantes: `SideLong`, `SideShort`. Métodos: `s.IsValid()`, `s.String()` | Constantes enum: `domain.SideLong` (1), `domain.SideShort` (2). |
| **Mercado** | `VenueType` | `VenueType` (sin prefijo) | `domain.VenueType` (prefijado) | string enum | Constantes: `VenueSpot` ("spot"), `VenuePerp` ("usdm_perp"). Constructor: `NewVenueType(s)` | `VenueSpot` y `VenuePerp` son CONSTANTES (NO funciones, NO llevan paréntesis). Solo existen 2 venues: "spot" y "usdm_perp". |
| **Instrumento** | `Symbol` | `Symbol` (sin prefijo) | `domain.Symbol` (prefijado) | string | `NewSymbol(s)`, `s.String()` (5..20 chars) | `NewSymbol` devuelve 2 valores obligatorios: `sym, err := domain.NewSymbol(s)`. Conversión directa: `domain.Symbol("BTCUSDT")`. |
| **Timestamp** | `Timestamp` | `Timestamp` (sin prefijo) | `domain.Timestamp` (prefijado) | int64 ms | `NewTimestamp(ms)`, `t.Raw()`, `t.Add(ms)`, `t.Sub(other)` | Grilla de `MinuteInMs` (60000ms). En structs es `domain.Timestamp`. |
| **Timeframe** | `Timeframe` | `Timeframe` (sin prefijo) | `domain.Timeframe` (prefijado) | string enum | Constantes: `TF1m`..`TF1d`. `tf.DurationMs()`, `tf.BucketStart(ts)`, `tf.IsLastMinute(ts)` | Constantes de string enum. Prohibido invocar `domain.TF1m()`. |
| **ID Orden** | `OrderID` | `OrderID` (sin prefijo) | `domain.OrderID` (prefijado) | struct opaco | `NewOrderID(s)`, `OrderIDFromInt(i)`, `id.String()` | Identificador seguro para auditoría de órdenes. |
| **Serie de Velas** | `CandleSeries` | `CandleSeries` (sin prefijo) | `domain.CandleSeries` (prefijado) | struct (SoA/AoS) | `NewCandleSeries(...)`, `.Len()`, `.IsEmpty()`, `.Timestamps()`, `.ClosesFloatInto(dst)`, `.Candles` | Struct de composición. PROHIBIDO len(cs) o range cs directo (usar cs.Len() o cs.Candles). |
| **Aritmética 128b** | `MulDiv` / `MulDivCeil` | `MulDiv`, `MulDivCeil` | `domain.MulDiv(a,b,d)`, `domain.MulDivCeil(a,b,d)` | func int64 | Constantes: `domain.Scale` (1e8), `domain.BpsScale` (10000), `domain.MinuteInMs` (60000) | Multiplicación y división de 128 bits sin overflow (`MulDiv` trunca; `MulDivCeil` redondea al techo). |

---

## 2. Distinción Vital: Constantes vs Constructores

### 1. CONSTANTES (NO son funciones, no llevan paréntesis):
* `domain.VenueSpot`: Constante de tipo `domain.VenueType` con valor string `"spot"`.
* `domain.VenuePerp`: Constante de tipo `domain.VenueType` con valor string `"usdm_perp"`.
* `domain.TF1m` .. `domain.TF1d`: Constantes de tipo `domain.Timeframe`.
* ❌ **PROHIBIDO:** `domain.VenueSpot("spot")` o `domain.VenueSpot()` -> Causa error fatal: `cannot call non-function domain.VenueSpot`.
* ✅ **CORRECTO:** `venue := domain.VenueSpot` o en queries `venue.String()`.

### 2. CONSTRUCTORES CON ERROR (Devuelven 2 valores obligatorios):
* `domain.NewSymbol(string) (domain.Symbol, error)`
* `domain.NewVenueType(string) (domain.VenueType, error)`
* `domain.ParseTimeframe(string) (domain.Timeframe, error)`
* `domain.ParseFixedDecimal(string, bool) (int64, error)` y `ParsePrice` / `ParseQty` / `ParseAmount` / `ParseRate` (aritmética entera pura $10^{-8}$ sin `float64`)
* ❌ **PROHIBIDO:** `sym := domain.NewSymbol("BTCUSDT")` o `venue := domain.NewVenueType("spot")` dentro de struct literals -> Causa error fatal: `multiple-value in single-value context` o `assignment mismatch`.
* ✅ **CORRECTO:** `sym, err := domain.NewSymbol("BTCUSDT"); if err != nil { ... }`
* ✅ **CORRECTO DIRECTO (si el string proviene de SQLite/DB o es canónico):** `sym := domain.Symbol(sStr)` y `venue := domain.VenueType(vStr)`.

---

## 3. Nombres Canónicos de Campos en Structs y DB
* **Candle:** `Timestamp int64` (en RAM) / `open_time int64` (en SQLite), `Open int64`, `High int64`, `Low int64`, `Close int64`, `Volume int64` (Layout plano de 48 bytes; provee métodos accesores `c.OpenPrice()`, `c.HighPrice()`, `c.LowPrice()`, `c.ClosePrice()`, `c.VolumeQty()`).
* **CandleSeries:** constructor canónico: `domain.NewCandleSeries(venue VenueType, symbol Symbol, tf Timeframe, candles []Candle)`.
* **Gap:** `StartMs int64`, `EndMs int64`, `Missing int64`.
* **FundingEvent:** `Venue VenueType`, `Symbol Symbol`, `FundingTimeMs int64`, `Rate Rate`, `MarkPrice int64`, `HasMarkPrice bool`.
* **QuarantinedCandle:** `Venue VenueType`, `Symbol Symbol`, `open_time int64`, `Dataset string`, `Filename string`, `RowNum int64`, `Reason string`, `RawRow string`, `QuarantinedAtMs int64`.

---

## 4. Reglas de Scope
* **En `package domain` (`pkg/domain/*.go`):** Tipos van directos sin prefijo (`Price`, `Qty`, `VenueType`, `Symbol`). Prohibido importar `sr-aurum/pkg/domain`. Prohibido redeclarar `scaleFloat`.
* **Fuera de domain (`storage`, `sqlite`, etc.):** Importar `"sr-aurum/pkg/domain"` y prefijar siempre (`domain.Price`, `domain.VenueType`, `domain.Symbol`, `domain.Candle`).
