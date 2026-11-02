# MAPEO_DE_TIPOS (pkg/domain/types.go)
Invariante 13: Prohibido usar primitivos sueltos (string, float64, int64 no tipado). Usar siempre tipos fuertes de dominio.

## 1. Tabla Canónica de Tipos
| Concepto | Tipo Go | En `package domain` | Fuera (`storage`, `sqlite`, etc.) | Base | Constructor / Métodos |
|:---|:---|:---|:---|:---|:---|
| **Precio** | `Price` | `Price` | `domain.Price` | int64 (1e-8) | `NewPrice(f)`, `p.ToFloat()`, `p.Raw()` |
| **Cantidad / Vol** | `Qty` | `Qty` | `domain.Qty` | int64 (1e-8) | `NewQty(f)`, `q.ToFloat()`, `q.Raw()` |
| **Funding / Ratio** | `Rate` | `Rate` | `domain.Rate` | int64 (1e-8) | `NewRate(f)`, `r.ToFloat()`, `r.Raw()` |
| **Dinero / Balance** | `Amount` | `Amount` | `domain.Amount` | int64 (1e-8) | `NewAmount(f)`, `a.ToFloat()`, `a.Raw()` |
| **Mercado** | `VenueType` | `VenueType` | `domain.VenueType` | string enum | `NewVenueType(s)`, `VenueSpot` ("spot"), `VenuePerp` ("usdm_perp"), `.IsValid()` |
| **Instrumento** | `Symbol` | `Symbol` | `domain.Symbol` | string | `NewSymbol(s)`, `s.String()` (5..20 chars) |
| **Timestamp** | `Timestamp`/`int64` | `Timestamp`/`int64` | `domain.Timestamp`/`int64` | int64 ms | `NewTimestamp(ms)`, `ts.Raw()` (Unix UTC) |
| **Timeframe** | `Timeframe` | `Timeframe` | `domain.Timeframe` | string enum | `TF1m`..`TF1d`, `tf.DurationMs()`, `tf.BucketStart(ts)` |
| **ID Orden** | `OrderID` | `OrderID` | `domain.OrderID` | struct opaco | `NewOrderID(s)`, `id.String()` |

## 2. Nombres Canónicos de Campos en Structs y Constructores Compuestos
- **Candle:** `Timestamp int64` (en struct) / `open_time int64` (en DB), `Open`, `High`, `Low`, `Close Price`, `Volume Qty`
- **CandleSeries:** constructor canónico: `domain.NewCandleSeries(venue VenueType, symbol Symbol, tf Timeframe, candles []Candle)`
- **Gap:** `StartMs int64`, `EndMs int64`, `Missing int64`
- **KnownGap:** `Venue VenueType`, `Symbol Symbol`, `StartMs int64`, `EndMs int64`, `Reason string`
- **FundingEvent:** `Venue VenueType`, `Symbol Symbol`, `FundingTimeMs int64`, `Rate Rate`, `MarkPrice int64`, `HasMarkPrice bool`
- **QuarantinedCandle:** `Venue VenueType`, `Symbol Symbol`, `TsMs int64` (en struct) / `open_time int64` (en DB), `Dataset string`, `Filename string`, `RowNum int64`, `Reason string`, `RawRow string`, `QuarantinedAtMs int64`

## 3. Reglas de Scope y Compilación en Go
- **En `package domain` (`pkg/domain/*.go`):** Tipos van DIRECTOS sin prefijo (`Price`, `Qty`, `VenueType`, `Symbol`). Prohibido importar `sr-aurum/pkg/domain`. Prohibido redeclarar `scaleFloat`.
- **Fuera de domain (`storage`, `sqlite`, etc.):** Importar `"sr-aurum/pkg/domain"` y prefijar SIEMPRE (`domain.Price`, `domain.VenueType`, `domain.Symbol`, `domain.Candle`, `domain.Gap`).
