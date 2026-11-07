---
name: skill-plan-atomic-tasks
description: >-
  Planificador y descompositor lean de documentos de diseño de fase (`docs/fases/FASE_X_DISENO.md`)
  en tareas atómicas estructuradas para el runner local autónomo (`.ai/runner/atomic_local_runner.py`).
  Genera el archivo `local_tasks.json`, los skeletons en Go y los tests de aceptación en rojo (`_test.go`).
---

# `skill-plan-atomic-tasks` — Descompositor Lean de Fases a Tareas Atómicas

> **Invariantes Relacionados:**
> - **Régimen C (Reset & Inject / Single-Turn):** Cada tarea debe ser 100% autocontenida y verificable por un solo comando determinista (`test_cmd`).
> - **Presupuesto de Contexto:** Cada tarea debe mantenerse por debajo de los 16.000 tokens de prompt para garantizar un TTFT (Time To First Token) inferior a 5 minutos en hardware híbrido CPU/GPU.

---

## 1. ¿Cuándo se utiliza esta Skill?
* **Momento:** En la sesión de Co-Diseño (Chat 1) con el usuario, inmediatamente después de acordar el documento de diseño de una nueva fase (`docs/fases/FASE_X_DISENO.md`).
* **Frecuencia:** Exactamente **1 vez por fase** (Fase 1 a Fase 6).
* **Problema que previene:** Evita pasarle tareas gigantes o ambiguas a los modelos LLM locales, lo cual provoca alucinaciones, agotamiento de contexto y circuitos quemados (*circuit breaker*).

---

## 2. Reglas de Descomposición en Tareas Atómicas

1. **Granularidad y Límite de Tamaño (Máximo 150-180 líneas de Go):**
   - Cada tarea (`id: T1, T2...`) debe tener **un único archivo de destino** (`target_file`).
   - Máximo 3 a 5 métodos o funciones por tarea.
   - **Separación Estricta de Responsabilidades:** Prohibido mezclar operaciones CRUD de tablas con rutinas de migración, carga masiva o ETL en una sola tarea. Si un componente tiene ambas cosas, debe dividirse obligatoriamente en dos tareas (`T_repo` y `T_migration`).
2. **Selección Óptima de Tier de Modelo:**
   - **`tier: "cascade"` (Qwen3-8B):** Para tareas de bajo riesgo algorítmico (mapeos de constantes, enums, resolución de rutas en disco, getters/setters, serialización).
   - **`tier: "heavy"` (Qwen3-Coder-30B MoE):** Para tareas complejas (aritmética de punto fijo, algoritmos de resampling, transacciones SQL, cursores de stream, reconciliación de órdenes).
3. **Modo `dual_sample` (Best-of-2: Strict vs Free):**
   - Para tareas críticas de infraestructura, algoritmos centrales o contratos matemáticos de alto impacto, añadir `"dual_sample": true`.
   - Genera dos soluciones independientes de forma competitiva:
     * **Candidato A (Strict):** $T=0.20$ (estancamiento $0.40$), Top-P $0.90$, Repetition penalty $1.05$.
     * **Candidato B (Free):** $T=0.60$ (estancamiento $0.80$), Top-P $0.95$, Repetition penalty $1.10$.
   - **Prefix Cache Hit:** Ambos candidatos comparten el mismo prefijo de paquete y tarea en el slot 0 de llama.cpp, por lo que el segundo candidato obtiene un hit del ~100% de KV Cache y arranque instantáneo.
   - **Cascada Dual:** Ambos corren en Fast (8B); si uno o ambos fallan en k=1, solo los candidatos fallidos escalan a Heavy (30B MoE).
   - Los candidatos se persisten en `.ai/candidates/<task_id>/` junto a `diff.patch` y `comparison.json`. Al finalizar la fase, se archivan en `.ai/tasks/<fase>/candidates/` con `--archive-candidates`.
4. **Inclusión de Skeleton Fiel con Cobertura Total de Stubs:**
   - Todo método, función o interfaz invocado por los archivos de test (`*_test.go`) **debe existir en el `skeleton`** con su firma exacta y retorno neutro (`nil`, `0`, `false`).
   - Jamás dejar métodos sin stub en el esqueleto: en Go, el paquete compila todos los tests juntos y la falta de un stub rompe la compilación de todas las tareas hermanas.
5. **Contratos SQL Simétricos (1:1 en SELECT e INSERT):**
   - En tareas de base de datos o migración, toda consulta `SELECT` debe listar explícitamente las columnas en correspondencia exacta 1:1 con las columnas de inserción (`INSERT`).
   - Prohibido dejar columnas implícitas o forzar a la LLM a hardcodear datos por omisión en el prompt.
6. **Regla de Descarte Explícito en Tuplas Auxiliares:**
   - Cuando una función invoque a otra que devuelve valores auxiliares (ej: conteos, índices) que no se persisten en el struct receptor, la `spec` debe indicar explícitamente su descarte: `candles, _, err := ResampleWithCounts(...)`.
7. **Comando de Test Específico (`test_cmd`):**
   - Siempre filtrar por nombre con `-run "^TestNombreExacto"` para no correr toda la suite en cada iteración y ahorrar tiempo de testeo.
8. **Batería Obligatoria de Casos Límite y Anti-Atajos de LLMs (Boundary & Stress Testing):**
   - **Ley Fundamental:** *La LLM no implementa la intención humana; implementa el camino mínimo para que el test dé código 0.*
   - Todo arnés de test de aceptación (`*_test.go`) debe incluir aserciones explícitas para las siguientes 4 categorías de casos límite:
     1. **Buffers Reutilizables y Zero-Alloc (`*Into`):**
        * Buffer con `len == 0` y `cap >= N` (`make([]T, 0, N)`): debe rebanar hasta `dst[:N]` sin retornar vacío.
        * Buffer `nil`: debe alocar exactamente `N` elementos sin paniquear.
        * Buffer con capacidad insuficiente (`cap < N`): debe re-alocar.
        * Buffer con exceso de capacidad (`cap > N`): debe devolver `dst[:N]` respetando la capacidad original.
     2. **Límites de Colección y Vacíos:**
        * Series o listas de longitud 0 (`len == 0`) $\to$ retorno seguro neutro (`nil` o vacío, 0 errores, sin pánico).
        * Colecciones de 1 solo elemento $\to$ evaluar comportamiento de bucles y algoritmos de ventana.
     3. **Fronteras Temporales y Grillas:**
        * Timestamps exactamente en el límite del bucket ($t \pmod{\text{duration}} == 0$).
        * Timestamps $1\text{ ms}$ antes y $1\text{ ms}$ después del límite.
     4. **Límites Numéricos y Overflow:**
        * Acumulación de enteros cercanos a `math.MaxInt64`.
        * Valores en cero y negativos (tasas de funding, variaciones porcentuales).

---

## 3. Estructura Estándar del Archivo `local_tasks.json`

```json
{
  "project": "sr-aurum",
  "phase": "fase_X_nombre",
  "version": "1.0",
  "global_invariants": [
    "Invariante 1: No look-ahead...",
    "Invariante 2: Aritmética de punto fijo 1e-8...",
    "Invariante 13: Tipeado fuerte de dominio..."
  ],
  "tasks": [
    {
      "id": "T1_nombre_tarea",
      "tier": "cascade",
      "dual_sample": true,
      "target_file": "internal/modulo/archivo.go",
      "context_files": [
        "pkg/domain/types.go"
      ],
      "skeleton": "package modulo\n\nfunc MiFuncion() error {\n\treturn nil\n}\n",
      "prefill": "package modulo\n\n",
      "spec": "Descripción precisa y sin ambigüedades de lo que debe hacer la función.",
      "test_cmd": "go test -v ./internal/modulo -run \"TestMiFuncion\"",
      "commit_msg": "feat(modulo): T1 implementar MiFuncion determinista",
      "status": "PENDING"
    }
  ]
}
```

---

## 4. Protocolo de Ejecución Paso a Paso

1. **Lectura del Documento de Fase:** Analizar requisitos funcionales y contratos en `docs/fases/FASE_X_DISENO.md`.
2. **Diseño de Tareas (5 a 8 tareas por fase):** Armar la secuencia respetando el grafo de dependencias (Dominio $\rightarrow$ Almacenamiento $\rightarrow$ Lógica de Negocio).
3. **Creación de Archivos `_test.go` de Aceptación:** Escribir los tests unitarios con aserciones rojas antes de invocar la ejecución local (TDD estricto). Incluir obligatoriamente la batería de casos límite (Regla 8: buffers vacíos con capacidad, nil, len 0, 1 elemento, fronteras de timestamp y overflow) para evitar que la LLM tome atajos que pasen tests ingenuos.
4. **Generar Archivo `.ai/tasks/fase_X/local_tasks.json`:** Con los skeletons provistos de todos los stubs necesarios y specs detalladas sin ambigüedad.
5. **Certificación Obligatoria de Compilación Limpia (Dry-Run de Tests):**
   Antes de entregar el plan a ejecución, correr en consola:
   ```powershell
   go test -run ^$ ./pkg/... ./internal/...
   ```
   El plan **solo es válido** si el comando reporta `ok ... [no tests to run]` con código de salida `0`. Si salta cualquier error de tipo `undefined`, corregir los stubs en los esqueletos antes de invocar a las LLMs.
6. **Handoff a Ejecución Local (Chat 2):** Informar al usuario el comando para lanzar el runner:
   ```powershell
   python .ai/runner/atomic_local_runner.py --plan .ai/tasks/fase_X/local_tasks.json
   ```
