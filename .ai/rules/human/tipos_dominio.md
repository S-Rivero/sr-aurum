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
---

# MAPEO DE TIPOS CANÓNICOS (pkg/domain/types.go)
Invariante 13: Prohibido usar primitivos sueltos (string, float64, int64 no tipado). Usar siempre tipos fuertes de dominio.

Este documento formaliza la correspondencia de tipos fuertes del proyecto `sr-aurum`.

---

## 1. Tabla Canónica de Tipos

| Concepto | Tipo Go | En `package domain` | Fuera (`storage`, `sqlite`, etc.) | Base | Constructor / Métodos |
|:---|:---|:---|:---|:---|:---|
| **Precio** | `Price` | `Price` (sin prefijo) | `domain.Price` (prefijado) | int64 (1e-8) | `NewPrice(f)`, `p.ToFloat()`, `p.Raw()` |
| **Cantidad / Vol** | `Qty` | `Qty` (sin prefijo) | `domain.Qty` (prefijado) | int64 (1e-8) | `NewQty(f)`, `q.ToFloat()`, `q.Raw()` |
| **Funding / Ratio** | `Rate` | `Rate` (sin prefijo) | `domain.Rate` (prefijado) | int64 (1e-8) | `NewRate(f)`, `r.ToFloat()`, `r.Raw()` |
| **Dinero / Balance** | `Amount` | `Amount` (sin prefijo) | `domain.Amount` (prefijado) | int64 (1e-8) | `NewAmount(f)`, `a.ToFloat()`, `a.Raw()` |
| **Mercado** | `VenueType` | `VenueType` (sin prefijo) | `domain.VenueType` (prefijado) | string enum | `NewVenueType(s)`, `VenueSpot` ("spot"), `VenuePerp` ("usdm_perp"), `.IsValid()` |
| **Instrumento** | `Symbol` | `Symbol` (sin prefijo) | `domain.Symbol` (prefijado) | string | `NewSymbol(s)`, `s.String()` (5..20 chars) |
| **Timestamp** | `Timestamp` | `int64` (sin prefijo) | `int64` (en DB: `open_time`) | int64 ms | `open_time` (Unix UTC ms) |
| **Timeframe** | `Timeframe` | `Timeframe` (sin prefijo) | `domain.Timeframe` (prefijado) | string enum | `TF1m`..`TF1d`, `tf.DurationMs()`, `tf.BucketStart(ts)` |
| **ID Orden** | `OrderID` | `OrderID` (sin prefijo) | `domain.OrderID` (prefijado) | struct opaco | `NewOrderID(s)`, `id.String()` |

---

## 2. Nombres Canónicos de Campos en Structs y DB
* **Candle:** `Timestamp int64` (en RAM) / `open_time int64` (en SQLite), `Open Price`, `High Price`, `Low Price`, `Close Price`, `Volume Qty`.
* **CandleSeries:** constructor canónico: `domain.NewCandleSeries(venue VenueType, symbol Symbol, tf Timeframe, candles []Candle)`.
* **Gap:** `StartMs int64`, `EndMs int64`, `Missing int64`.
* **FundingEvent:** `Venue VenueType`, `Symbol Symbol`, `FundingTimeMs int64`, `Rate Rate`, `MarkPrice int64`, `HasMarkPrice bool`.
* **QuarantinedCandle:** `Venue VenueType`, `Symbol Symbol`, `open_time int64`, `Dataset string`, `Filename string`, `RowNum int64`, `Reason string`, `RawRow string`, `QuarantinedAtMs int64`.

---

## 3. Reglas de Scope
* **En `package domain` (`pkg/domain/*.go`):** Tipos van directos sin prefijo (`Price`, `Qty`, `VenueType`, `Symbol`). Prohibido importar `sr-aurum/pkg/domain`. Prohibido redeclarar `scaleFloat`.
* **Fuera de domain (`storage`, `sqlite`, etc.):** Importar `"sr-aurum/pkg/domain"` y prefijar siempre (`domain.Price`, `domain.VenueType`, `domain.Symbol`, `domain.Candle`).
