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

1. **Granularidad de 1 Archivo Objetivo:**
   - Cada tarea (`id: T1, T2...`) debe tener **un único archivo de destino** (`target_file`).
2. **Selección Óptima de Tier de Modelo:**
   - **`tier: "cascade"` (Qwen3-8B):** Para tareas de bajo riesgo algorítmico (mapeos de constantes, enums, resolución de rutas en disco, getters/setters, serialización).
   - **`tier: "heavy"` (Qwen3-Coder-30B MoE):** Para tareas complejas (aritmética de punto fijo, algoritmos de resampling, transacciones SQL, cursores de stream, reconciliación de órdenes).
3. **Inclusión de Skeleton Fiel:**
   - El campo `skeleton` debe contener la estructura exacta de funciones vacías, interfaces y tipos para que el modelo local sólo tenga que rellenar los cuerpos de las funciones.
4. **Comando de Test Específico (`test_cmd`):**
   - Siempre filtrar por nombre con `-run "TestNombreExacto"` para no correr toda la suite en cada iteración y ahorrar tiempo de testeo.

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
3. **Creación de Archivos `_test.go` de Aceptación:** Escribir los tests unitarios con aserciones rojas antes de invocar la ejecución local (TDD estricto).
4. **Generar Archivo `.ai/tasks/fase_X/local_tasks.json`:** Con los skeletons y specs detalladas.
5. **Handoff a Ejecución Local (Chat 2):** Informar al usuario el comando para lanzar el runner:
   ```powershell
   python .ai/runner/atomic_local_runner.py --plan .ai/tasks/fase_X/local_tasks.json --auto-commit
   ```
