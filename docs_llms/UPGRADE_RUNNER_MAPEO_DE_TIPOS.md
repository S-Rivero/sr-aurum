# Upgrade del Motor de Ejecución Local (/atomic_local) y Mapeo de Tipos de Dominio Semántica

> **Fecha:** 1 de Noviembre de 2026  
> **Área:** Automatización de LLMs Locales / Inferencia Autónoma (`scripts/atomic_local_runner.py`)  
> **Objetivo:** Resolver de forma sistémica y automática la lentitud por prefill excesivo (TTFT), el agotamiento de ventana de contexto (`unexpected EOF`) y la inconsistencia de tipos de dominio en Go.

---

## 1. Contexto y Antecedentes

En el marco de la migración de `sr-aurum` a Go 1.23, la **Fase 1 (Datos de Mercado)** se ejecuta bajo el flujo híbrido `/atomic_local`:
1. **Etapa 1 (Nube):** Diseño arquitectónico, definición de interfaces inmutables, tests jueces estrictos (`*_test.go`) y skeletons iniciales.
2. **Etapa 2 (Local):** Ejecución autónoma en background mediante `scripts/atomic_local_runner.py` utilizando modelos locales en **Régimen C (Single-Turn Reset & Inject, $N^*=3$)**:
   - Tier `fast`: `Qwen3-8B-No-Think` para utilitarios y configuración.
   - Tier `heavy`: `Qwen3-Coder-30B-A3B MoE` (Q4_K_M con expertos en CPU y capas de atención descargadas a la GPU AMD Radeon RX 6600) para algoritmos matemáticos y base de datos.

Durante las primeras pruebas de ejecución local, dos tareas (`T3_domain_series` y `T1_domain_timeframe`) fueron completadas con éxito, pero surgieron tres cuellos de botella críticos que detuvieron las tareas de almacenamiento (`T5`, `T6`, `T7`).

---

## 2. El Diagnóstico Forense: ¿Qué Problemas Tuvimos?

### Problema 1: Infección de Tipos Primitivos (*Primitive Obsession*)
* **Síntoma:** En `T3_domain_series`, el modelo local generó `Venue string` y `Symbol string` en lugar de los tipos fuertes de dominio, y colisionó al intentar redeclarar `const scaleFloat` en `series.go`.
* **Causa Raíz:** 
  1. En Go, todos los archivos del paquete `package domain` comparten tipos y constantes sin importar nada.
  2. La tarea local corría "a ciegas": `types.go` no estaba en su contexto, por lo que el modelo desconocía la existencia de `VenueType`, `Symbol`, `Price`, `Qty` y `scaleFloat`.
  3. El skeleton de la Etapa 1 tenía tipos `string` primitivos, que el modelo copió obedientemente.

### Problema 2: El "Context Dumping" y el Colapso del TTFT (18,8 minutos por intento)
* **Síntoma:** Al correr `T7_sqlite_repo`, la consola reportó un tiempo hasta el primer token absurdo:  
  `TTFT = 1128112.8ms` (18,8 minutos de espera antes de que el modelo emitiera una sola palabra). La ejecución total de 3 tareas tardó 1,5 horas.
* **Causa Raíz:** 
  1. En el intento de darle contexto a la LLM, se inyectaron 6 archivos enteros en `context_files` (`conn.go`, `storage.go`, `candle.go`, `types.go`, `schema.py` y `candles.py` de 520 líneas).
  2. El prompt escaló a **49.165 caracteres (~12.300 tokens)** en un solo turno.
  3. En un modelo MoE de 30B en hardware local (CPU Ryzen 5600G + GPU RX 6600), la ingesta de tokens de atención (*prefill*) corre a ~11 tokens/segundo:
     $$\frac{12.300\text{ tokens}}{11\text{ tok/s}} \approx 1.118\text{ segundos} \approx \mathbf{18,6\text{ minutos}}$$
  4. Durante ese prefill de 18 minutos sin interacción del usuario, Windows activó la suspensión de pantallas. Al suspender pantallas, el subsistema WDDM de AMD baja los clocks de la GPU a modos de ultra-bajo consumo (throttling), ralentizando aún más la inferencia.

### Problema 3: Techo Físico de Generación y Error `unexpected EOF` en T7
* **Síntoma:** En `T7_sqlite_repo`, la tarea falló con:  
  `syntax error: unexpected EOF, expected }` en la línea 275.
* **Causa Raíz:**
  1. El tier `heavy` de `llama-server` estaba configurado con `-c 16384` (16k de contexto total) y `max_tokens: 4096`.
  2. Con un prompt de 12.300 tokens:
     $$16.384 - 12.300 = \mathbf{4.084\text{ tokens libres para generar}}$$
  3. `market_repo.go` contenía 10 métodos extensos de base de datos SQLite + streaming `iter.Seq2` + migración. El modelo agotó los 4.084 tokens exactamente en la línea 275 y el servidor truncó la salida a la mitad.

---

## 3. La Solución Arquitectónica Implementada

Frente a la premisa de diseño: **"Fiabilidad absoluta ante todo, sin recortes que corrompan la lógica"**, implementamos cuatro soluciones estructurales en el motor:

### Solución 1: La "Mapeo de Tipos de Dominio" de Mapeo Semántico Universal
Para que la LLM nunca dude sobre qué estructura o tipo usar, el runner inyecta en cada tarea una tabla canónica de equivalencias basada en `pkg/domain/types.go`:

| Concepto de Negocio | Tipo Canónico Go | Sintaxis en `package domain` | Sintaxis Fuera (`storage`/`sqlite`) | Representación Interna | Constructor / Conversión |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Precio de Mercado** | `Price` | `Price` | `domain.Price` | `int64` (escala fija $10^{-8}$) | `NewPrice(f)`, `p.ToFloat()` |
| **Cantidad / Volumen** | `Qty` | `Qty` | `domain.Qty` | `int64` (escala fija $10^{-8}$) | `NewQty(f)`, `q.ToFloat()` |
| **Funding Rate / Ratio** | `Rate` | `Rate` | `domain.Rate` | `int64` (escala fija $10^{-8}$) | `NewRate(f)`, `r.ToFloat()` |
| **Dinero / Balance / PnL** | `Amount` | `Amount` | `domain.Amount` | `int64` (escala fija $10^{-8}$) | `NewAmount(f)`, `a.ToFloat()` |
| **Tipo de Mercado** | `VenueType` | `VenueType` | `domain.VenueType` | Enum (`VenueSpot`, `VenuePerp`) | `"spot"`, `"usdm_perp"` |
| **Instrumento / Ticker** | `Symbol` | `Symbol` | `domain.Symbol` | String tipado normalizado | `NewSymbol(s)`, `s.String()` |
| **Timestamp Unix UTC** | `int64` / `Timestamp` | `int64` / `Timestamp` | `int64` / `domain.Timestamp` | Entero en ms desde 1970 | `ts % stepMs == 0` |
| **Timeframe / Grilla** | `Timeframe` | `Timeframe` | `domain.Timeframe` | Enum cerrado (`TF1m`, `TF1h`, etc.) | `tf.DurationMs()` |

#### Regla de Alcance Dinámica (Sintaxis en Go):
El runner detecta automáticamente a qué paquete pertenece el archivo destino e instruye a la LLM:
* **Si el archivo está en `package domain`:** Usa los tipos directamente sin prefijo (`Price`, `Qty`, `Symbol`). Prohibido escribir `domain.Price` o importar el propio paquete.
* **Si el archivo está fuera (`storage`, `sqlite`):** Importa `"sr-aurum/pkg/domain"` y prefija siempre con `domain.` (`domain.Price`, `domain.Symbol`).

### Solución 2: Expansión Óptima de Ventana a 24k Tokens (`ctx: 24576`, `max_tokens: 6144`)
Se aumentó la ventana de contexto del servidor un 50% y se expandió el límite de salida a 6k tokens.

#### Análisis de Consumo de RAM en la Máquina Local (32 GB RAM):
Con el KV cache cuantizado en 8 bits (`-ctk q8_0 -ctv q8_0`), el costo por token es:
$$\text{Memoria por Token} = 2 \times 48\text{ capas} \times 8\text{ cabezas} \times 128\text{ dim} \times 1\text{ byte} = 98.304\text{ bytes} \approx \mathbf{96\text{ KB/token}}$$

* **KV Cache a 24k tokens (24.576):** $24.576 \times 96\text{ KB} = \mathbf{2,36\text{ GB}}$.
* **Pesos del Modelo (Q4_K_M):** $\sim 18,50\text{ GB}$.
* **Consumo Total del Proceso:** $\sim \mathbf{20,86\text{ GB}}$.
* **Margen en la PC:** En los 31,8 GB físicos, con Windows y apps usando ~7,5 GB, quedan **más de 3,4 GB libres de memoria física**, garantizando cero swapping al SSD.

### Solución 3: Purga Dinámica de Slots de Memoria entre Tareas
Para evitar arrastrar residuos de KV cache o fragmentación de memoria entre tareas consecutivas, se incorporó en `LocalLLMServer`:
```python
def purge_slot(self, slot_id: int = 0) -> bool:
    """Purga el KV cache de un slot específico en llama-server dinámicamente según el puerto activo."""
    url = f"{self.base_url}/slots/{slot_id}?action=erase"
    req = urllib.request.Request(url, data=b"{}", headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=5) as resp:
        return resp.status in (200, 204)
```
Antes de ejecutar cualquier tarea en `execute_single_task`, el runner invoca `server.purge_slot(0)` contra su puerto activo, iniciando cada intento sobre una pizarra 100% limpia.

---

## 4. Reorganización de Directorios

Siguiendo las directivas del proyecto:
* La carpeta `docs/telemetria` fue migrada íntegramente a `docs_llms/telemetria/` para centralizar todos los registros de consumo, métricas y telemetría de ejecución de modelos en una sola ubicación dedicada.
* Ningún cambio de esta iteración ha sido commiteado, permitiendo al usuario revisar el árbol de trabajo y actualizar las reglas de `.gitignore` a su conveniencia.

---

## 5. Estado Actual del Plan de Fase 1

| Tarea | Archivo | Estado | Commit / Resultado |
| :--- | :--- | :---: | :--- |
| `T2_domain_candle` | `pkg/domain/candle.go` | ✅ **PASSED** | `c12935a` (Struct 48B, Validate, CloseTime) |
| `T4_config_paths` | `internal/config/paths.go` | ✅ **PASSED** | `2730b3c` (Resolvedor dinámico Invariante 11) |
| `T3_domain_series` | `pkg/domain/series.go` | ✅ **PASSED** | `410e9c4` (CandleSeries, Zero-Alloc SoA, VenueType, Symbol) |
| `T1_domain_timeframe` | `pkg/domain/timeframe.go` | ✅ **PASSED** | `350e0b9` (Catálogo Timeframe, DurationMs, Buckets) |
| `T5_storage_gaps` | `internal/storage/gaps.go` | ⏸️ **Listo para re-ejecución** | Algoritmo 90% aprobado; requiere ajuste en strings de reporte |
| `T6_storage_resample` | `internal/storage/resample.go` | ⏸️ **Listo para re-ejecución** | Corregida resolución de scope de paquete y struct |
| `T7_sqlite_repo` | `internal/storage/sqlite/market_repo.go` | ⏸️ **Listo para re-ejecución** | Blindado con 6k tokens de salida para evitar corte por EOF |
