---
llm_export:
  target: "reglas_compilacion.md"
  tipo: "seccion"
  seccion: "## 2. Directivas de Ejecución para LLMs"
---

# PROTOCOLO DE COMPILACIÓN, RENDIMIENTO Y ESCAPE EN GO

Este documento formaliza las reglas universales de diseño, rendimiento y manejo de errores de compilación para los modelos de lenguaje (LLMs locales y nube) y el runner autónomo en el proyecto `sr-aurum`.

---

## 1. Fundamentos Arquitectónicos para Humanos

### Principio Físico del Dato
En trading cuantitativo y análisis técnico, las series de mercado (velas, ticks, eventos de funding, transacciones) ya están ordenadas cronológicamente de menor a mayor tanto en disco (SQLite con `ORDER BY open_time ASC`) como en RAM (`[]domain.Candle`).

### Prohibición de Mapas
Está terminantemente prohibido usar mapas (`map[K]V`) para agrupar o clasificar series temporales. En Go, los mapas iteran en orden pseudo-aleatorio por diseño del runtime, alocan cientos de punteros en el heap, fragmentan la memoria y destruyen el caché L1/L2 del CPU. Se debe utilizar siempre un único bucle `for` lineal $O(N)$.

---

## 2. Directivas de Ejecución para LLMs

* **PROCESAMIENTO_SERIES_LINEAL:** Las series temporales de velas ya vienen en orden cronológico ascendente. Prohibido usar `map[K]V` para agrupar o reordenar series temporales. Usá siempre un único bucle `for` continuo $O(N)$ acumulando en el bucket actual.
* **SQLITE_STREAM_ITER2:** En generadores `iter.Seq2[domain.Candle, error]` con SQLite, siempre colocar `defer rows.Close()` inmediatamente después de `QueryContext` para liberar el bloqueo de archivo en Windows. En `for rows.Next()`, escanear y emitir con `if !yield(candle, nil) { return }`. Si `rows.Err() != nil`, emitir `yield(domain.Candle{}, err)`. PROHIBIDO terminantemente emitir velas vacías o llamadas a `yield` antes o después del bucle `for` al terminar la iteración normal. En Go 1.23, el fin del stream se produce únicamente saliendo de la función con `return`.
* **RESAMPLE_HEAD_DROP:** En resampling D5, el descarte de cabeza incompleta se evalúa sobre la primera vela base: si `base[0].Timestamp != targetTF.BucketStart(base[0].Timestamp)`, todo el primer bucket acumulado está incompleto y debe ser descartado del slice final (`result = result[1:]`, `counts = counts[1:]`). Prohibido recortar solo una vela individual con `base = base[1:]`.
* **RESAMPLE_TAIL_DROP:** En resampling D5/Invariante 1, la cola en formación se evalúa sobre la última vela base (`lastBase := base[len(base)-1].Timestamp`): si `(lastBase + 60000) % targetTF.DurationMs() != 0`, el último bucket agrupado está incompleto y debe descartarse (`result = result[:len-1]`, `counts = counts[:len-1]`). Prohibido evaluar la condición de módulo sobre el timestamp del bucket agrupado (`result[len-1].Timestamp`), pues este siempre es múltiplo de la duración.
* **TIPADO_FUERTE:** Usá siempre los tipos fuertes de dominio (`Price`, `Qty`, `Symbol`, `VenueType`) en la lógica de negocio, cálculo de indicadores y firmas de funciones. Prohibido usar `float64` o `string` sin tipar.
* **OPERADORES_NATIVOS_DOMINIO:** `domain.Price`, `domain.Qty`, `domain.Amount` y `domain.Rate` son alias tipados sobre `int64` (`type Price int64`, etc.), NO structs opacos. NINGUNO implementa `.Neg()`: para negar usá el operador unario nativo `-x` (ej. `-marginToLock`, `-cashflow`). Además, `domain.Price` NO implementa `.Add()` ni `.Sub()`: usá `+` y `-` nativos entre precios (ej. `entryPrice + delta`, `entryPrice - delta`).
* **IMPORT_EXITS_VS_VENUE:** `UpdateMonotonicStop`, `ComputeInitialStopPrice`, `TargetPriceForStage`, `ResolvePartialCloseQty` y `ValidateDCALadder` viven en `sr-aurum/internal/engine/exits` (`exits.*`), NO en `venue`.
* **FRONTERA_STORAGE_DOMINIO:** En estructuras de almacenamiento físico (`domain.Candle` de 48 bytes planos y consultas `database/sql` / SQLite / migradores ETL), los campos numéricos OHLCV se leen, escriben y almacenan como `int64` planos por diseño de rendimiento (Zero-GC `noscan` y compatibilidad nativa con CGO). Prohibido asignar `Price` o `Qty` dentro de structs `Candle` o en `rows.Scan`. El tipado fuerte se activa al consumir la vela a través de sus métodos accesores (`c.OpenPrice()`, `c.ClosePrice()`, `c.VolumeQty()`) en la lógica de negocio.
* **STRINGS_TIPADOS_CAST:** `domain.VenueType` y `domain.Symbol` tienen constructores `NewVenueType(s)` y `NewSymbol(s)` que retornan `(T, error)` exclusivamente para validar inputs externos no confiables. Al deserializar desde SQLite, JSON interno o armar structs, está PROHIBIDO llamar a constructores de 2 valores dentro de struct literals (`multiple-value in single-value context`); usar siempre conversión de tipo directa: `domain.VenueType(vStr)` y `domain.Symbol(sStr)`.
* **ESCALA_1E8_INGESTA_VS_PIPELINE:** Los constructores `NewPrice(float64)` y `NewQty(float64)` se usan ÚNICAMENTE para ingesta de datos externos en float (multiplican por 1e8). Si un valor proviene de cálculos internos, acumuladores o métodos `.Raw()`, ya está en escala fija 1e-8: PROHIBIDO convertir a `float64` para pasarlo por `New<Type>()` (provoca escalamiento exponencial a 1e16). Usar siempre `PriceFromRaw(int64)` / `QtyFromRaw(int64)` o el cast directo `domain.Price(x)` / `domain.Qty(x)`.
* **SCOPE_PAQUETE:** Si estás editando un archivo dentro de `package domain`, usá los tipos directos (`Price`, `Symbol`) sin prefijo de paquete y nunca importes `sr-aurum/pkg/domain`. Si estás fuera, importá `"sr-aurum/pkg/domain"` y prefijá siempre.
* **STRUCTS_CONTENEDORES_NO_ITERABLES:** Los tipos contenedores de dominio (como `domain.CandleSeries`, y futuros `IndicatorSeries`, `OrderBook`, etc.) son structs de composición (`struct { ... Candles []Candle }`), **NO son slices ni colecciones iterables directamente**. En Go es un error fatal de compilación usar `len(s)` o `for ... range s` sobre un struct. Para medir su longitud o recorrer sus datos, usá siempre sus métodos accesores (`s.Len()`, `s.Timestamps()`, `s.IsEmpty()`) o accedé al slice interno explícito (`s.Candles`). Prohibido terminantemente `range s` o `len(s)` sobre el struct contenedor.
* **DOCSTRINGS_V3_OBLIGATORIOS:** Todo símbolo exportado (`type`, `func`, método o bloque `const`/`var`) en archivos Go de producción debe llevar inmediatamente encima (sin línea en blanco) un comentario GoDoc en español técnico que inicie con el nombre del símbolo (`// <Nombre> ...`). Validá siempre post-diff con `python .agents/skills/skill-go-docstrings/scripts/check_docstrings.py --changed`.
