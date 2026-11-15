# Catálogo Oficial de Skills de Desarrollo — sr-aurum

Este documento compendia todas las skills operativas del repositorio `sr-aurum`. Cada skill es un conjunto de instrucciones estandarizadas y ejecutables diseñadas para automatizar tareas repetitivas, mantener la consistencia arquitectónica y garantizar el cumplimiento estricto de los invariantes de trading cuantitativo.

---

## 1. Mapa Rápido de Skills

| Skill | Tipo de Tarea | ¿Quién la usa? | Cuándo se usa | Ahorro Principal |
| :--- | :--- | :---: | :--- | :--- |
| [`skill-create-domain-type`](file:///.agents/skills/skill-create-domain-type/SKILL.md) | Dominio / Tipos | Chat 1 / Dev | Al crear un nuevo Value Object de negocio (ej. `FeeRate`, `OrderType`, `Side`). | Previene asimetrías de API y alucinaciones de constructores en las LLMs. |
| [`skill-create-sqlite-repo`](file:///.agents/skills/skill-create-sqlite-repo/SKILL.md) | Persistencia / SQL | Chat 1 / Dev | Al modelar el guardado/lectura de una nueva tabla o entidad en disco. | Automatiza DDL, transacciones atómicas `BEGIN IMMEDIATE` y streams con `iter.Seq2`. |
| [`skill-generate-test-candles`](file:///.agents/skills/skill-generate-test-candles/SKILL.md) | Testing / Fixtures | Chat 1 / Dev | Al escribir los tests `_test.go` antes de implementar lógica de series temporales. | Genera datasets sintéticos ultrarrápidos (< 5 KB) con trampas conocidas (gaps, tails). |
| [`skill-audit-zero-alloc`](file:///.agents/skills/skill-audit-zero-alloc/SKILL.md) | Rendimiento / GC | Chat 2 / CI | Al certificar algoritmos de alta frecuencia en el hot-path (`0 B/op`, `0 allocs/op`). | Elimina pausas del Garbage Collector de Go que degradan la latencia en trading. |
| [`skill-plan-atomic-tasks`](file:///.agents/skills/skill-plan-atomic-tasks/SKILL.md) | Planificación / Lean | Chat 1 / Dev | Al finalizar el diseño de una fase (`FASE_X_DISENO.md`) para armar `local_tasks.json`. | Reduce el setup de una fase completa de 2 días manuales a 30 minutos interactivos. |
| [`atomic`](file:///.agents/skills/atomic/SKILL.md) | Flujo / Workflow | Asistente | Flujo general Lean de 2 sesiones (Co-diseño + Ejecución Continua). | Máxima reutilización de prompt cache en nubes (Claude/Gemini). |
| [`atomic_local`](file:///.agents/skills/atomic_local/SKILL.md) | Flujo / Híbrido | Runner Local | Ejecución autónoma con LLMs locales (Qwen3-8B y Qwen3-30B MoE). | Costo de inferencia cero en hardware local con Régimen C (Reset & Inject). |
| [`skill-manage-rules`](file:///.agents/skills/skill-manage-rules/SKILL.md) | Reglas / LLM | Dev / Runner | Sincronización automática de reglas humanas (`.ai/rules/human`) a formato LLM (`.ai/rules/compiled`). | Mantiene reglas sincronizadas sin duplicación manual y permite registrar dependencias en modo Append-Only. |
| [`skill-go-docstrings`](file:///.agents/skills/skill-go-docstrings/SKILL.md) | Documentación / GoDoc | Dev / Pre-Commit | Al consolidar o editar archivos Go (`pkg/`, `internal/`) antes de commitear (`check_docstrings.py`). | Asegura docstrings GoDoc estilo V3 en español técnico en el 100% de símbolos exportados. |

---

## 2. Detalle y Guía de Uso por Skill

### 2.1. `skill-create-domain-type`
* **Definición en una frase:** *"Fábrica de Value Objects con simetría total de API y cero primitivos sueltos."*
* **Cuándo usarla:**
  * Cada vez que un nuevo concepto entre al dominio (ej. `Rate`, `FeeRate`, `VenueType`, `Symbol`, `OrderID`, `Leverage`).
* **Qué garantiza:**
  * Que el tipo tenga su constructor `New<Tipo>()` y su validador `.IsValid()`.
  * Que se actualice de inmediato [`docs_llms/mapeo_de_tipos.md`](file:///docs_llms/mapeo_de_tipos.md) para que ningún modelo local alucine su firma.

### 2.2. `skill-create-sqlite-repo`
* **Definición en una frase:** *"Generador de cajones de persistencia SQLite de alto rendimiento."*
* **Cuándo usarla:**
  * Cuando una entidad nueva deba persistir tras apagar la máquina (velas, eventos de funding, transacciones de órdenes, saldos).
* **Qué garantiza:**
  * Cero bloqueos de concurrencia en SQLite gracias al uso de transacciones preparadas inmediatas.
  * Consumo de RAM plano mediante cursores de lectura en streaming (`iter.Seq2` Go 1.23).
  * Base de datos estrictamente en memoria (`:memory:`) para la suite de tests (Invariante 10).

### 2.3. `skill-generate-test-candles`
* **Definición en una frase:** *"Generador de datos truchos con trampas controladas para tomar examen al código."*
* **Cuándo usarla:**
  * Al armar los tests unitarios (`_test.go`) de componentes como resampling, detectores de huecos o calculadores de indicadores.
* **Qué garantiza:**
  * Tests que corren en `0.00s` sin requerir descargas pesadas de Binance.
  * Cobertura exhaustiva de casos de borde: descarte de cabeza incompleta (*Head Drop*), cola en formación (*Open Tail Drop*), huecos de red y desborde numérico de volumen.

### 2.4. `skill-audit-zero-alloc`
* **Definición en una frase:** *"Auditor de latencia que vigila que el motor no genere basura para el recolector de memoria."*
* **Cuándo usarla:**
  * Al certificar funciones que corren millones de veces por segundo en el *hot-path* (ej. `ExtractCloses`, `ExtractHighs`, bucles de matching engine).
* **Qué garantiza:**
  * Cero alocaciones en el heap (`0 B/op`, `0 allocs/op`). El código reutiliza buffers y opera a máxima velocidad de CPU/L1 cache.

### 2.5. `skill-plan-atomic-tasks`
* **Definición en una frase:** *"Traductor de documentos de diseño a tareítas atómicas ejecutables por LLMs locales."*
* **Cuándo usarla:**
  * Una única vez al inicio de cada nueva fase del roadmap.
* **Qué garantiza:**
  * Tareas hiper-enfocadas en 1 solo archivo con skeletons exactos y tests en rojo.
  * Presupuesto de contexto < 16k tokens para que la GPU/CPU local responda en tiempos óptimos.
