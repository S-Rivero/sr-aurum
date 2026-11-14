---
name: skill-go-docstrings
description: >-
  Estándar y validador determinista de docstrings Go estilo V3 para sr-aurum.
  Garantiza documentación GoDoc en español técnico sobre todo tipo, constante,
  función y método exportado, con verificación pre-commit y post-diff mediante
  check_docstrings.py.
---

# `skill-go-docstrings` — Estándar y Auditor de Docstrings Go (Estilo V3)

> **Propósito:** Asegurar que todo código Go de producción en `sr-aurum` mantenga docstrings claros y compatibles con `go doc` desde el momento de su creación o consolidación, evitando deuda de documentación al cerrar cada fase.

---

## 1. Cuándo se utiliza esta Skill

* **Pre-commit / Post-diff:** Después de generar, consolidar o editar archivos `.go` en `pkg/` o `internal/`, antes de commitear.
* **En tareas atómicas:** Como paso obligatorio de verificación junto con `go test` y `skill-audit-zero-alloc`.

---

## 2. Convención Oficial de Comentarios (Estilo V3)

### A. Qué se documenta (Obligatorio — validado por script)
Todo símbolo **exportado** en archivos `.go` de producción (excluyendo `*_test.go`):
1. **`type`** (`struct`, `interface`, alias tipados).
2. **`func`** y **métodos exportados** (incluyendo implementaciones exportadas como `Eval()`).
3. **Bloques `const (`** que declaren constantes exportadas (un comentario resumen sobre `const (`) o constantes exportadas sueltas.
4. **`var`** exportadas (si existen).

### B. Formato GoDoc obligatorio
1. **Idioma:** Español técnico, directo y conciso.
2. **Inicio exacto con el nombre del símbolo:**
   - Para `type`, `func`, `const` suelta: `// <NombreSimbolo> <descripción en 3.ª persona>...`
   - Para métodos `(r *Tipo) Metodo(...)`: `// <Metodo> <descripción>...` (nombre del método, sin el receptor).
   - Para bloques `const (...)`: `// <Descripción breve del grupo de constantes>.`
3. **Sin línea en blanco intermedia:** El comentario debe ir inmediatamente pegado arriba de la declaración para que `go doc` lo asocie.
4. **Extensión (1 a 3 líneas):**
   - Línea 1: qué hace o representa.
   - Líneas 2–3 (cuando aporta valor real): invariantes (`Invariante 1`, `Invariante 3`), escala (`1e-8`), `Offset` de warmup, complejidad ($O(N)$), `0 allocs` / reutilización de `dst`, o reglas de borde (`Regla Anti-Dust`, `4-Point Path`).

### C. Comentarios internos recomendados (no bloqueantes)
* Funciones privadas no triviales con reglas financieras o de concurrencia (ej. `syncTimeframeOHLC`, `resolveStopOrLiq`, `positionPnL`).
* Comentarios inline *"por qué"* en pasos críticos del algoritmo (ej. `// Paso 0:`, `// Fast-Path`, `// Regla Anti-Dust`, `// Re-anclaje periódico`).

### D. Ejemplos canónicos
```go
// RSIInto calcula el RSI de Wilder reutilizando el buffer dst sin alocaciones internas (Offset = period).
func RSIInto(dst []float64, src []float64, period int) IndicatorResult { ... }

// HistoricalClock mantiene sincronizados los índices de velas cerradas por timeframe evitando look-ahead (Invariante 1).
type HistoricalClock struct { ... }

// StageReaction define las 4 reacciones posibles al alcanzar un escalón de Take Profit parcial.
type StageReaction uint8

// Reacciones soportadas al alcanzar TargetCapitalROI en un escalón de TP.
const ( ... )
```

---

## 3. Verificación Determinista (Pre-Diff / Post-Diff / Pre-Commit)

Ejecutar el validador incluido en la skill:

```powershell
# Auditar únicamente archivos .go modificados o nuevos en git status (ideal pre-commit / post-diff)
python .agents/skills/skill-go-docstrings/scripts/check_docstrings.py --changed

# Auditar paquetes específicos
python .agents/skills/skill-go-docstrings/scripts/check_docstrings.py pkg/indicators internal/engine

# Auditar todo pkg/ e internal/
python .agents/skills/skill-go-docstrings/scripts/check_docstrings.py --all
```

* **Salida esperada (aprobación):** `OK: N archivo(s) auditado(s), 0 símbolos exportados sin docstring V3.` (`exit code 0`).
* **Si falla (`exit code 1`):** Lista `archivo:linea: [Simbolo] motivo` para corregir antes del commit.
