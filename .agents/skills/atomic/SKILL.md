---
name: atomic
description: >-
  Flujo Lean de 2 Sesiones (v6 — Go 1.23): Co-Diseño interactivo en Chat 1 (con `ask_question`, Plan por Bloques Cohesivos y Handoff)
  y Ejecución Continua en Chat 2 (1 solo ejecutor con Prompt Cache caliente y validación determinista por consola).
---

# Flujo Lean de 2 Sesiones (`/atomic` v6 — Co-Diseño + Ejecución Continua por Bloques)

> **Principio Rector (Eficiencia de Caché y Cero Burocracia):**
> En lugar de lanzar decenas de micro-subagentes efímeros (que destruyen el *Prompt Cache* y multiplican por $\times 20$ el costo de *cold-start*), el trabajo se divide únicamente en **2 sesiones humanas limpias**:
> 1. **Chat 1 (Co-Diseño):** Exploración directa puntual, acuerdos con Santi vía `ask_question` y escritura de un único plan con **2 a 4 Bloques Cohesivos (`B1..Bn`)**.
> 2. **Chat 2 (Ejecución Continua):** **Un único agente ejecutor** implementa todos los bloques en secuencia, manteniendo los archivos en el *Prompt Cache* (80%+ descuento), validando cada bloque con `go test`, auditoría Zero-Alloc y docstrings V3, y realizando un commit por bloque.

---

## 1. Configuración Óptima de Modelos y Exigencia (*Thinking / Effort*)

| Etapa / Sesión | Agente que ejecuta | Modelo Recomendado | Nivel de Exigencia (*Effort*) | Justificación |
| :--- | :--- | :--- | :---: | :--- |
| **Etapa 1: Co-Diseño** (`/atomic <ruta_plan>` en Chat 1) | Agente Principal (directo con el usuario) | **Gemini Pro** o **Claude Opus / Sonnet** | **Alto (`High`)** | Define contratos de trading, invariantes duras (sin look-ahead, punto fijo $10^{-8}$, DAG sin ciclos, seguridad) y casos borde. |
| **Etapa 2: Ejecución Continua** (`/atomic continue <ruta_plan>` en Chat 2) | Agente Principal de Chat 2 *(o 1 único subagente `implementer` si se delega desde Chat 1)* | **Claude Sonnet** o **Gemini Pro** | **Medio (`Medium`)** | Con el plan ya cerrado, traduce especificaciones a Go 1.23 en secuencia, reutiliza el *Prompt Cache* y verifica por consola. |
| **Búsqueda Masiva Opcional** | Subagente nativo `research` (solo si se desconoce dónde vive una lógica en > 20 archivos) | **Gemini Flash** o **Claude Haiku** | **Bajo (`Low`)** | Evita ensuciar el contexto del Chat 1 con lecturas exploratorias descartables. |

---

## 2. Estructura de Memoria y Contratos (`sr-aurum`)

- `.MEMORY/architecture.md`: Resumen de invariantes y entorno (< 60 líneas). Lectura obligatoria al iniciar Chat 1 o Chat 2.
- `docs/INVARIANTES.md`: Contrato completo de las 13 invariantes duras (incluyendo DAG, tipado `pkg/domain`, cero secretos y Single Source of Truth).
- `docs/arquitectura/SEGURIDAD_Y_AUDITORIA.md`: Checklist obligatorio cuando el bloque toque configuración/perfiles/secretos (`credential_ref`), red con Binance o aislamiento multi-usuario.
- `.ai/rules/compiled/`: Reglas compiladas del proyecto (`dependencias.json`, `tipos_dominio.json`, `reglas_compilacion.md`, `reglas_errores.json`).
- `.MEMORY/active_tasks.md`: Índice ligero de planes activos y su estado (`DISEÑO`, `EN_PROGRESO`, `COMPLETADO`).
- `.MEMORY/templates.md`: Contiene únicamente **2 plantillas**:
  1. **Template U1:** Plan de Ejecución por Bloques + Prompt de Handoff (cierre de Chat 1).
  2. **Template U2:** Reporte Final de Cierre de Fase (cierre de Chat 2).
- **Cero Burocracia Intermedia:** **PROHIBIDO** crear carpetas de micro-recibos o micro-tareas por archivo cuando se trabaja en `/atomic`. El plan de bloques vive directamente dentro del documento del plan o fase. *(Si luego decidís delegar tareas individuales a Qwen local, usá `/atomic_local` + `skill-plan-atomic-tasks`.)*

---

## 3. Ciclo Operativo en 2 Etapas

```mermaid
flowchart LR
    subgraph Chat1["Chat 1: Co-Diseño (Exigencia Alta)"]
        A1["1. Lee architecture.md + INVARIANTES.md + .ai/rules/compiled + 3-6 archivos clave"] --> A2["2. Co-diseña con Santi usando ask_question y fija casos borde"]
        A2 --> A3["3. Guarda Bloques B1..Bn en el doc del plan + Emite Handoff (Template U1)"]
    end
    subgraph Chat2["Chat 2: Ejecución Continua (Exigencia Media, 1 Agente)"]
        B1["1. Lee architecture.md + Plan aprobado"] --> B2["2. Ejecuta Bloque Bi -> go test / benchmem / docstrings -> Commit Bi"]
        B2 -->|Siguiente bloque| B2
        B2 -->|Último bloque Bn| B3["3. Suite Go completa + Template U2"]
    end
    Chat1 -. "Corte limpio de contexto" .-> Chat2
```

---

### Etapa 1 — Co-Diseño y Plan por Bloques (`/atomic <ruta_plan>` en Chat 1)

1. **Lectura Focalizada (Sin Scouts):**
   - Leer `.MEMORY/architecture.md`, `docs/INVARIANTES.md` y el documento de la fase en `<ruta_plan>` (si aplica por alcance de red, secretos, configs o multi-usuario, revisar también `docs/arquitectura/SEGURIDAD_Y_AUDITORIA.md`).
   - Inspeccionar directamente con `read_file` / búsqueda solo los **3 a 6 archivos de código** directamente involucrados.
2. **Co-Diseño Interactivo y Desambiguación (`ask_question`):**
   - Si hay decisiones abiertas, bifurcaciones arquitectónicas, contratos de YAML/CLI o trade-offs de rendimiento, **no hacer preguntas abiertas en texto plano**.
   - Invocar obligatoriamente la herramienta interactiva `ask_question` presentando las opciones estructuradas (la recomendada técnica primero con `(Recommended)`, y opciones alternativas claras con sus trade-offs).
   - Registrar y congelar los acuerdos resultantes en el documento de diseño antes de particionar en bloques.
3. **Blindaje Obligatorio de Casos Borde (Anti-Atajos):**
   - Todo bloque que defina contratos o tests debe cubrir explícitamente casos límite reales:
     - Slices/buffers reutilizables (`make([]T, 0, N)`), `nil`, colecciones vacías (`len == 0`) y de 1 elemento.
     - Fronteras temporales exactas (sin look-ahead / cierre de vela; Invariante 1).
     - Desbordes y redondeos exactos en punto fijo $10^{-8}$ (Invariante 2) sin `float64` en montos ni tasas.
     - Rechazo explícito en validación de entrada (ej. configs inválidas, campos desconocidos, *path traversal*, credenciales faltantes).
4. **Partición en Bloques Cohesivos (`B1..Bn`, máximo 2 a 4 bloques por fase):**
   - Agrupar por capas que compartan contexto para maximizar el *Prompt Cache*:
     - **Bloque 1 (Core / Tipos / Esquemas y Validador):** Contratos, structs, parser/validación + tests unitarios del bloque.
     - **Bloque 2 (Motor / Pipeline / Ensamblador):** Integración con capas existentes respetando el DAG sin ciclos + tests de integración/paridad (contra `z_legacy_python/` si hay oráculo legado).
     - **Bloque 3 (Cierre, Benchmarks y Suite Completa):** Suite completa (`go test -count=1 ./pkg/... ./internal/...`), benchmarks Zero-Alloc en hot-path si aplica, auditoría de docstrings V3 y actualización de `.MEMORY/active_tasks.md`.
5. **Persistencia y Handoff (Template U1):**
   - Guardar la tabla de bloques y criterios de aceptación en el documento del plan y registrar el plan como `EN_PROGRESO` en `.MEMORY/active_tasks.md`.
   - Emitir el **Template U1** con el bloque de texto listo para copiar y pegar en el **Chat 2**.

---

### Etapa 2 — Ejecución Continua con Validación Determinista (`/atomic continue [ruta_plan]` en Chat 2)

1. **Inicialización Única:**
   - Leer `.MEMORY/architecture.md`, `docs/INVARIANTES.md` y el plan aprobado en `<ruta_plan>`.
   - Verificar rama actual con `git status` (nunca trabajar directo sobre `main`).
   - Recordar regla de shell en **Windows PowerShell 5.1**: **PROHIBIDO usar `&&`**; encadenar comandos con `;` verificando `$LASTEXITCODE`.
2. **Bucle Continuo por Bloques (`B1..Bn`) en el Mismo Agente:**
   - Para cada bloque pendiente `Bi`:
     1. Leer los archivos del bloque y aplicar los cambios respetando las 13 invariantes, el DAG de paquetes, comentarios en inglés / docstrings GoDoc V3 y errores en castellano rioplatense.
     2. **Auditoría Determinista por Consola:**
        - Formato y análisis estático: `gofmt -w pkg internal cmd ; go vet ./pkg/... ./internal/...`
        - Tests del paquete / bloque: `go test -count=1 ./<paquete>/...`
        - Si toca hot-path (`pkg/indicators`, `internal/engine/loop`, `internal/storage/sqlite`): `go test -run=NONE -bench=Benchmark -benchmem ./<paquete>` (verificar `0 allocs/op`).
        - Docstrings V3 (`skill-go-docstrings`): `z_legacy_python\.venv\Scripts\python.exe .agents\skills\skill-go-docstrings\scripts\check_docstrings.py --changed` *(o `python` del PATH; también lo ejecuta `.git/hooks/pre-commit` junto con `gofmt -w` automático)*.
     3. **Circuit Breaker Local:** Si un test falla, corregir sobre el mismo contexto. Si tras **2 intentos de corrección** persiste un bloqueo no previsto en el plan o discrepancia contractual, **detenerse y consultar a Santi utilizando `ask_question`** exponiendo el error exacto y 2–3 alternativas de resolución estructuradas.
     4. **Commit del Bloque:** Una vez en verde, hacer `git add <archivos_explicitos>` y `git commit -m "feat(<scope>): Bi <descripción>"` (nunca commitear `.db`, `.env` ni secretos; Invariante 10).
3. **Cierre de Fase (`Bn`):**
   - Ejecutar la verificación oficial completa en raíz:
     - `go test -count=1 ./pkg/... ./internal/...` *(o `./...` si hay `cmd/` con tests)*
     - Si aplica al alcance del bloque: `go test -run=NONE -bench=Benchmark -benchmem ./pkg/indicators ./internal/engine/loop` y, si se agregaron dependencias o código de red, `go mod verify` (y `govulncheck ./...` si está instalado).
   - Marcar `COMPLETADO` en `.MEMORY/active_tasks.md`.
   - Entregar a Santi el **Template U2 (Reporte Final de Cierre)**.

---

## 4. Delegación Opcional en Background (Subagente `implementer`)

Si Santi pide explícitamente *"delegá la implementación de toda la fase desde acá"*, invocar **1 única instancia** del subagente `implementer` (`Model: 'pro'`) pasándole el plan completo para que ejecute todos los bloques `B1..Bn` en una sola corrida continua. **Nunca invocar un subagente por archivo.**
