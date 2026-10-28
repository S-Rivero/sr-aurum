# Arquitectura e Invariantes de sr-aurum

> Lectura obligatoria al iniciar cualquier sesión de Co-Diseño (Chat 1) o Ejecución (Chat 2).
> Sistema de trading algorítmico, un operador, capital USD 1.000 a 3.000. Objetivo: maximizar CAGR sujeto a restricción de max drawdown.

---

## 1. Invariantes Duras de Dominio (Innegociables)

1. **Sin look-ahead:** Toda vela para decidir está CERRADA. Guard: `tests/test_truncation_invariance.py` (`f(data[:t+1])[i] == f(data_completa)[i]`).
2. **Ningún `float` toca dinero:** Todo importe, saldo y PnL usa `Decimal` en Python o tipos monetarios discretos (`int64` / enteros fijos) en Go. Solo precios/series de indicadores usan `float64`.
3. **Invariante contable exacta:** `capital_inicial + PnL_realizado - fees - funding == capital_actual`. Se asierta formalmente; nada de `max(0, ...)` que esconda fugas.
4. **Exchange es la fuente de verdad:** Divergencia de reconciliación fuera de tolerancia = HALT. Idempotencia obligatoria por `clientOrderId` determinístico.
5. **Backtest y Live comparten motor:** `TradingLoop(clock, venue)` comparte idéntica lógica de decisión en ambos modos para asegurar gate de tracking error.
6. **Datos y secretos protegidos:** PROHIBIDO tocar o commitear `data/*.db` (market.db, external.db), `.env`, `config/research/holdout.yaml` o `config/research/exploratorio.yaml`.

---

## 2. Invariantes de Stack y Entorno

- **Shell:** Windows PowerShell 5.1. PROHIBIDO usar `&&`; encadenar con `;` o `if ($?) { ... }`.
- **Python (3.12+):**
  - Pruebas: `pytest -q` (focalizado) y `pytest -n auto --dist loadfile` (suite completa obligatoria antes de commitear).
  - Linter y formateo: `ruff check .` y `ruff format .`.
  - Plugins de reglas/indicadores se auto-registran en `src/sr_aurum/rules/` sin switches centrales.
- **Go (1.22+):**
  - Librería estándar (math, sort, sync) sin dependencias externas innecesarias.
  - Paridad numérica con Python/numpy/pandas (tolerancia 1e-9) incluyendo propagación estricta de `math.NaN()`.
  - Pre-alocación obligatoria de slices de salida: `make([]float64, n)` para evitar reasignaciones en bucles calientes ($O(n)$ tiempo, $O(1)$ allocs auxiliares).
  - Testing: `go test -v ./...` contra golden datasets deterministas (`golden.json`).
- **Idiomas:** Comentarios de código en inglés; mensajes de log/error y reportes en castellano rioplatense.
