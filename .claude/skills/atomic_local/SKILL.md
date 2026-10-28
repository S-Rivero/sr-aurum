---
name: atomic_local
description: >-
  Variante Híbrida Nube + LLM Local (atomic_llm_local): Co-diseño, Skeletons y Arnés de Tests en Nube (Chat 1)
  y ejecución autónoma en background por LLMs locales (Qwen3-8B / Qwen3-Coder-30B-A3B vía scripts/atomic_local_runner.py)
  con Régimen C (Single-Turn Reset & Inject, N*=3) y selección automática de modelo según exigencia.
---

# Flujo Híbrido Nube + LLM Local (`/atomic_local` — `atomic_llm_local`)

> **Convivencia con `/atomic` v6:**
> - `/atomic`: Flujo 100% en la nube (2 sesiones, 1 ejecutor en nube con Prompt Cache).
> - `/atomic_local`: **Co-Diseño + Tests en Nube (Etapa 1)** $\rightarrow$ **Escritura de Código y Bucle de Compilación 100% por LLMs Locales (Etapa 2)** mientras seguís usando la PC sin lag (`-t 5`, `GOMAXPROCS=5`, prioridad `BelowNormal`).

---

## 1. ¿Quién hace los Tests y cómo se eligen los Modelos Locales?

1. **Tests y Skeletons (Etapa 1 en Nube):** El agente de nube co-diseña con vos, crea los tests de validación (`*_test.go`, `*.test.js` o `golden.json` generado desde el código Python original) y las firmas públicas (*skeletons*). La LLM local solo modifica el archivo de implementación (`target_file`) hasta pasar el test.
2. **Selección Automática de Modelo (`tier` en `local_tasks.json`):**
   - `"fast"` $\rightarrow$ `Qwen3-8B-Q4_K_M.gguf` (`/no_think`, 100% GPU, ~31 tok/s) para rutinas Node.js/JS o baja complejidad.
   - `"heavy"` $\rightarrow$ `Qwen3-Coder-30B-A3B-Instruct-Q4_K_M.gguf` (MoE con `-ot "\.ffn_.*_exps\.=CPU"`, ~12.5 tok/s) para migraciones Python $\rightarrow$ Go, indicadores y algoritmos matemáticos.
   - `"cascade"` $\rightarrow$ Intenta `k=1` en `fast` y, si falla, escala automáticamente a `heavy` (`k=2..3`).
   - `"auto"` $\rightarrow$ Selecciona `heavy` si `target_file` termina en `.go` o `complexity == "high"`, y `fast` en caso contrario.

---

## 2. Ciclo Operativo en 2 Etapas

### Etapa 1 — Co-Diseño, Tests y Manifiesto (`/atomic_local <ruta_carpeta_plan>`)
1. Analiza los archivos fuente y acuerda decisiones con el usuario.
2. Escribe en disco el arnés de pruebas (`*_test.go` / `*.test.js` / `golden.json`).
3. Genera `<ruta_carpeta_plan>/local_tasks.json` con `project_config` y la lista `tasks`.
4. Entrega el comando para iniciar la ejecución local.

### Etapa 2 — Ejecución Autónoma (`/atomic_local continue <ruta_carpeta_plan>`)
1. Ejecuta `python scripts/atomic_local_runner.py --plan <ruta_carpeta_plan>/local_tasks.json --auto-commit`.
2. El runner levanta `llama-server.exe` por lote de modelo (sin hot-swapping), genera el código en disco y aplica **Régimen C (`Single-Turn Reset & Inject`, $N^* = 3$)** con temperatura dinámica (`0.2` error de compilación, `0.65` fallo de test).
3. Si alguna tarea termina en `CIRCUIT_BREAKER` tras 3 intentos, el agente de nube inspecciona `local_run_status.json` y resuelve puntualmente ese archivo.
