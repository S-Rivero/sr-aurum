---
name: atomic_local
description: >-
  Variante Híbrida Nube + LLM Local (atomic_llm_local): Co-diseño, Skeletons y Arnés de Tests en Nube (Chat 1)
  y ejecución autónoma en background por LLMs locales (Qwen3-8B / Qwen3-Coder-30B-A3B vía .ai/runner/atomic_local_runner.py)
  con Régimen C (Single-Turn Reset & Inject, N*=3) y selección automática de modelo según exigencia.
---

# Flujo Híbrido Nube + LLM Local (`/atomic_local` — `atomic_llm_local`)

> **Convivencia con `/atomic` v6:**
> - `/atomic`: Flujo 100% en la nube (2 sesiones, 1 ejecutor en nube con Prompt Cache).
> - `/atomic_local`: **Co-Diseño + Tests en Nube (Etapa 1)** $\rightarrow$ **Escritura de Código y Bucle de Compilación 100% por LLMs Locales (Etapa 2)** mientras seguís usando la PC sin lag (`-t 9`, `GOMAXPROCS=9`, prioridad `BelowNormal`).

---

## 1. ¿Quién hace los Tests y cómo se eligen los Modelos Locales?

### A. ¿Quién genera los Tests y Skeletons? (El Oráculo Inmutable)
Para que una LLM local pueda iterar sola en background sin "hacer trampa" (modificar el test para que pase), **los tests y las firmas públicas (Skeletons) los define el Agente de Nube en la Etapa 1**:
1. **En Migraciones (ej. Python $\rightarrow$ Go):**
   - El código Python original actúa como **Oráculo**.
   - En la Etapa 1, el agente de Antigravity/Claude crea el archivo `*_test.go` (y si aplica un script generador de `golden.json` corriendo el Python original) junto con el *skeleton* de tipos y firmas en Go.
2. **En Funcionalidades Nuevas (Node.js / Go):**
   - En la Etapa 1, el agente de Antigravity/Claude escribe el archivo de test (`*.test.js` o `*_test.go`) que valida el contrato acordado con vos.
   - La LLM local recibe el contrato y **solo tiene permiso para escribir el archivo de implementación (`target_file`)** hasta que el test dé verde.
3. **Inclusión Obligatoria de Casos Límite (Anti-Atajos):**
   - Todo test debe contemplar buffers reutilizables con capacidad pero longitud cero (`make([]T, 0, N)`), buffers `nil`, entradas vacías (`len=0`), colecciones de 1 elemento, límites exactos de tiempo/módulo y desbordes numéricos. Esto impide que la LLM use atajos ingenuos (como `if len(dst) == 0 { return dst }`) que pasan tests superficiales pero rompen contratos en producción.

### B. Selección e Invocación Automática del Modelo según Exigencia (`tier`)
El motor `.ai/runner/atomic_local_runner.py` levanta y gestiona automáticamente `llama-server.exe` agrupando las tareas por lote de modelo (para **no hacer hot-swap en VRAM**):

| `tier` en `local_tasks.json` | Modelo GGUF Invocado Automáticamente | Configuración Hardware (RX 6600 8GB + Ryzen 5600G) | Cuándo se asigna |
| :--- | :--- | :--- | :--- |
| **`"fast"`** (Exigencia Baja/Media) | `Qwen3-8B-Q4_K_M.gguf` (`/no_think`) | 100% GPU (`-ngl 99 -c 16384 --cache-reuse 256 -t 9`) a **~31 tok/s** | Utilitarios Node.js 22, formateadores, regex, componentes simples. |
| **`"heavy"`** (Exigencia Alta / Algoritmos) | `Qwen3-Coder-30B-A3B-Instruct-Q4_K_M.gguf` (MoE) | Híbrido GPU+RAM (`-ot "\.ffn_.*_exps\.=CPU" -ctk q8_0 -ctv q8_0 --cache-reuse 256 -t 9`) a **~12.5 tok/s** | Migración Python $\rightarrow$ Go, indicadores de trading, series temporales, lógica matemática compleja. |
| **`"cascade"`** (Adaptativo) | Prueba `k=1` en **`fast`** $\rightarrow$ si falla escala a **`heavy`** (`k=2..3`) | Combina ambos lotes sin recargas intermedias | Tareas de dificultad media donde se busca velocidad primero y potencia si falla. |
| **`"auto"`** (Por defecto) | Si `target_file` es `.go` o `complexity == "high"` usa **`heavy`**; sino **`fast`** | Automático | Selección heurística sin intervención manual. |

### C. Modo `dual_sample` (Best-of-2: Strict vs Free en Cascada)
Para tareas críticas o de infraestructura con `"dual_sample": true` (o flag `--dual` en consola):
- **Strict:** $T=0.20 \to 0.40$, Top-P $0.90$, Repetition penalty $1.05$.
- **Free:** $T=0.60 \to 0.80$, Top-P $0.95$, Repetition penalty $1.10$.
- **Prefix Caching Hit:** Ambas variantes se ejecutan secuencialmente en el mismo slot 0 de llama.cpp; la variante Free reutiliza el 100% del prefijo del paquete y la tarea.
- **Cascada:** Ambos candidatos inician en Fast (8B). Solo los candidatos que fallen escalan a Heavy (30B MoE).
- **Persistencia y Diff:** Ambos candidatos se guardan en `.ai/candidates/<task_id>/` con `diff.patch` y `comparison.json`. Se archivan con `--archive-candidates <fase>`.

---

## 2. Ciclo Operativo en 2 Etapas

### Etapa 1 — Co-Diseño, Arnés de Tests y Manifiesto (`/atomic_local <ruta_carpeta_plan>`)

Cuando invocás `/atomic_local <ruta_carpeta_plan>` en Antigravity o Claude Code:
1. **Exploración y Co-Diseño Interactivo (`ask_question`):**
   - El agente lee los archivos fuente (ej. los módulos `.py` a migrar o los contratos del proyecto).
   - Para toda decisión clave de diseño (firmas públicas, granularidad de sampling, modelos de ejecución, tipos de retorno, casos límite), el agente debe utilizar la herramienta interactiva `ask_question` (modal de opciones estructuradas con `(Recommended)` primero) en lugar de consultas pasivas en texto.
   - Los acuerdos resultantes se registran directamente en el documento de fase (`docs/fases/FASE_X_DISENO.md`) y congelan los contratos para el runner.
2. **Creación del Arnés de Validación (Tests + Skeletons):**
   - Escribe los tests de validación (`*_test.go` / `*.test.js` / `golden.json`) que actuarán como juez determinista.
3. **Generación de `<ruta_carpeta_plan>/local_tasks.json`:**
   - Crea el manifiesto estructurado con las tareas para el runner local:
     ```json
     {
       "project_config": {
         "root_dir": ".",
         "protected_files": ["data/finanzas.db", ".env", "server/routes/analytics.js"],
         "global_invariants": [
           "Comentarios en inglés; mensajes de error en castellano rioplatense.",
           "Sin dependencias externas no estándar."
         ]
       },
       "tasks": [
         {
           "id": "T1_true_range",
           "tier": "heavy",
           "dual_sample": true,
           "target_file": "go_engine/indicators/true_range.go",
           "context_files": ["python_src/indicators/true_range.py"],
           "skeleton": "package indicators\n\nfunc TrueRange(high, low, close []float64) []float64 {\n\t// TODO\n}\n",
           "prefill": "package indicators\n\n",
           "spec": "Migrar el cálculo exacto de True Range desde Python a Go manejando NaNs iniciales en O(n) sin asignaciones extra.",
           "test_cmd": "go test -v ./go_engine/indicators -run TestTrueRange",
           "commit_msg": "feat(go-indicators): T1 migrar TrueRange a Go"
         }
       ]
     }
     ```
4. **Entrega de Comando de Ejecución:** Te entrega el comando listo para lanzar la Etapa 2 (ya sea desde el Orquestador o desde tu terminal).

---

### Etapa 2 — Ejecución Autónoma en Background (`/atomic_local continue <ruta_carpeta_plan>`)

Podés correrla de **dos maneras equivalentes**:

#### Modo A: Orquestado por Antigravity / Claude (`/atomic_local continue <ruta_carpeta_plan>`)
1. El agente de Antigravity lanza el runner en background con `run_command`:
   ```powershell
   python .ai/runner/atomic_local_runner.py --plan <ruta_carpeta_plan>/local_tasks.json --auto-commit
   ```
2. **Cero Polling y Cero Tokens de Código en Nube:** El proceso corre en local (escribiendo los archivos directo en disco y aplicando el protocolo **Régimen C: Single-Turn Reset & Inject** hasta $N^* = 3$ intentos). Antigravity espera la notificación de finalización del proceso.
3. **Revisión y Rescate Quirúrgico ($N^* = 3$):**
   - Si todas las tareas salen `✅ PASS`, el Orquestador te muestra el resumen final de tiempos y commits.
   - Si alguna tarea quedó en `❌ CIRCUIT_BREAKER` tras agotar los 3 intentos locales, el Orquestador lee `<ruta_carpeta_plan>/local_run_status.json`, inspecciona únicamente esa tarea fallida y, si requiere intervención arquitectónica o decisión humana, presenta el problema a Santi mediante `ask_question` con las opciones de corrección estructuradas.

#### Modo B: Ejecución Directa por Consola (0% Nube)
Si querés cerrar Antigravity y dejar a la máquina trabajando sola mientras hacés otra cosa, corrés directamente en PowerShell:
```powershell
python .ai/runner/atomic_local_runner.py --plan <ruta_carpeta_plan>/local_tasks.json --auto-commit
```
Al terminar, tenés todos los archivos creados, testeados, commiteados y el detalle en `<ruta_carpeta_plan>/local_run_status.json`.
