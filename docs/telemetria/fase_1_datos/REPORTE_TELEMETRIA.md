# Telemetría de Ejecución — Fase 1 (Datos y Mercado)

Este directorio almacena los registros crudos y procesados de telemetría de la Fase 1, comparando el desempeño, consumo de tokens y tiempos entre la nube (Etapa 1) y los modelos locales (Etapa 2 con `atomic_local_runner.py`).

---

## 1. Estado de Avance de las 7 Tareas

| ID Tarea | Tier | Archivo Objetivo | Estado | Intentos | Tiempo Local | Modelo Usado | Commit Git |
| :--- | :---: | :--- | :---: | :---: | :---: | :---: | :--- |
| **`T2_domain_candle`** | `fast` | `pkg/domain/candle.go` | ✅ **PASS** | $k=1$ | 26.47 s | Qwen3-8B | `c12935a` |
| **`T4_config_paths`** | `fast` | `internal/config/paths.go` | ✅ **PASS** | $k=1$ | 11.99 s | Qwen3-8B | `2730b3c` |
| **`T3_domain_series`** | `cascade` | `pkg/domain/series.go` | ✅ **PASS** | Resuelto | - | Qwen3-Coder-30B | `ef20916` |
| **`T1_domain_timeframe`**| `heavy` | `pkg/domain/timeframe.go` | ⏳ *Pendiente* | - | - | Qwen3-Coder-30B | - |
| **`T5_storage_gaps`** | `heavy` | `internal/storage/gaps.go` | ⏳ *Pendiente* | - | - | Qwen3-Coder-30B | - |
| **`T6_storage_resample`** | `heavy` | `internal/storage/resample.go` | ⏳ *Pendiente* | - | - | Qwen3-Coder-30B | - |
| **`T7_sqlite_repo`** | `heavy` | `internal/storage/sqlite/market_repo.go` | ⏳ *Pendiente* | - | - | Qwen3-Coder-30B | - |

**Progreso:** **3 de 7 tareas completadas y commiteadas (43%)**.

---

## 2. Diagnóstico del Primer Intento Local

1. **Éxitos rotundos en `fast` (Qwen3-8B):**
   - `T2_domain_candle`: aprobó en el primer intento ($k=1$) en apenas **26,47 segundos** con paridad en sus 8 validaciones OHLC y layout de 48 bytes.
   - `T4_config_paths`: aprobó en el primer intento ($k=1$) en apenas **11,99 segundos**.
2. **El "efecto dominó" que viste en consola:**
   - En `T3_domain_series`, el modelo local generó correctamente toda la implementación SoA y Zero-Alloc, pero al final del archivo agregó una línea redundante: `const scaleFloat = 100_000_000.0`.
   - Como `scaleFloat` ya existía en `types.go`, el compilador de Go reportó `scaleFloat redeclared in this block`.
   - Debido a que Go compila los paquetes de forma conjunta, ese único error de compilación en `series.go` hizo que las tareas siguientes (`T1` y `T5`) fallaran al intentar compilar el paquete.
   - **Corrección:** Eliminé esa línea duplicada, corrí `go test -v ./pkg/domain -run "TestCandleSeries"` (aprobó 100% en 0.16s) y quedó commiteada en Git (`ef20916`).

---

## 3. Próximo Paso (Completar las 4 Tareas Restantes)

El entorno ahora está 100% limpio y compila sin errores. Las 4 tareas pendientes (`T1`, `T5`, `T6`, `T7`) son las más algorítmicas y están asignadas al modelo **`heavy`** (`Qwen3-Coder-30B-A3B MoE`).

Para continuar:
```powershell
python scripts/atomic_local_runner.py --plan .ai/tasks/fase_1_datos/local_tasks.json --auto-commit
```
