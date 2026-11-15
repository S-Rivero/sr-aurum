# Arquitectura e Invariantes de sr-aurum

> Lectura obligatoria al iniciar cualquier sesión de Co-Diseño (Chat 1) o Ejecución (Chat 2).
> Sistema de trading algorítmico, un operador, capital USD 1.000 a 3.000. Objetivo: maximizar CAGR sujeto a restricción de max drawdown.

---

## 1. Invariantes Duras de Dominio (Innegociables)

1. **Sin look-ahead (Invariante 1):** Toda vela para decidir está CERRADA. Ninguna lógica lee precios intra-vela ni velas futuras.
2. **Ningún `float` toca dinero (Invariante 2):** Todo importe, saldo y PnL usa tipos monetarios discretos con escala fija $10^{-8}$ (`pkg/domain/types.go`). `float64` está estrictamente reservado para indicadores y cálculo de osciladores.
3. **Invariante contable exacta (Invariante 3):** `capital_inicial + PnL_realizado - fees - funding == capital_actual`. Se asierta formalmente; nada de `max(0, ...)` que esconda fugas.
4. **Exchange es la fuente de verdad (Invariante 6):** Divergencia de reconciliación fuera de tolerancia = HALT. Idempotencia obligatoria por `clientOrderId` determinístico.
5. **Backtest y Live comparten motor:** `TradingLoop(clock, venue)` comparte idéntica lógica de decisión en ambos modos para asegurar gate de tracking error cero.
6. **Zero-Alloc en el Hot-Path (Invariante 2):** Resampleo y bucles de cálculo reutilizan buffers (`ResampleInto`, `ClosesFloatInto`) garantizando $0\text{ B/op}$ y $0\text{ allocs/op}$.
7. **Datos y secretos protegidos (Invariante 11):** PROHIBIDO tocar o commitear `data/*.db` (market.db, external.db), `.env` ni claves de API.

---

## 2. Invariantes de Stack y Entorno

- **Shell:** Windows PowerShell 5.1. PROHIBIDO usar `&&`; encadenar con `;` o `if ($?) { ... }`.
- **Go (1.23.4):**
  - Librería estándar (`math`, `sort`, `sync`, `iter`) y driver SQLite Pure Go (`modernc.org/sqlite`, `CGO_ENABLED=0`).
  - Value Objects tipados obligatorios en `pkg/domain/` con constructores simétricos (`NewPrice`, `NewQty`, `NewAmount`).
  - Pre-alocación obligatoria de slices de salida: `make([]T, 0, cap)` para evitar reasignaciones en bucles calientes.
  - Formato y análisis estático: `gofmt -w pkg internal cmd` y `go vet ./pkg/... ./internal/...` obligatorios antes de cada commit (el hook `pre-commit` también ejecuta `gofmt -w` y re-stagea automáticamente).
  - Testing: `go test -v ./pkg/... ./internal/...` y benchmarks con `go test -bench=. -benchmem ./pkg/... ./internal/...`.
- **Python (Legacy):** Confinado exclusivamente en `z_legacy_python/` como oráculo matemático y dataset de referencia histórica.
- **Idiomas:** Comentarios de código en inglés; mensajes de log/error, documentación y reportes en castellano rioplatense.
