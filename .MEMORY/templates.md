# Plantillas Oficiales de sr-aurum (`.MEMORY/templates.md`)

Contiene únicamente las 2 plantillas del flujo Lean v6 (`/atomic` y `/atomic_local`):
- **Template U1:** Plan de Ejecución por Bloques + Handoff Prompt (cierre de Chat 1).
- **Template U2:** Reporte Final de Cierre de Fase (cierre de Chat 2).

---

## Template U1: Plan de Ejecución por Bloques + Handoff Prompt

*Se emite al final de la sesión de Co-Diseño (Chat 1) una vez consensuado el diseño con Santi.*

```markdown
### Plan de Ejecución por Bloques Cohesivos

| Bloque | Nombre y Alcance | Archivos a Modificar / Crear | Comando de Validación |
| :--- | :--- | :--- | :--- |
| **B1** | Core / Modelos / Arnés | `src/...`, `tests/...` | `pytest tests/test_...py -q` (o `go test -v ./...`) |
| **B2** | Integración / Pipeline | `src/...` | `pytest tests/test_pipeline.py -q` |
| **B3** | Cierre y Suite Completa | `tests/...`, docs | `pytest -n auto --dist loadfile ; ruff check .` |

---

### Copiar y Pegar en Chat 2 (Handoff Prompt):

```text
/atomic continue <ruta_documento_plan>
Seguí el plan de bloques B1..Bn definido en el documento.
1. Leé .MEMORY/architecture.md y respetá las invariantes duras de sr-aurum (sin look-ahead, cero float en dinero, paridad numérica).
2. Ejecutá cada bloque en secuencia, validá por consola con su comando específico, y hacé 1 commit explícito por bloque (`feat(<scope>): Bi <descripción>`).
3. Al finalizar Bn, corré la suite completa y emití el Reporte Final (Template U2).
```
```

---

## Template U2: Reporte Final de Cierre de Fase

*Se emite al final de la sesión de Ejecución (Chat 2) una vez que todos los bloques pasaron con suite en verde.*

```markdown
# Reporte Final de Cierre — <Nombre de la Fase / Módulo>

- **Rama:** `<nombre_rama>`
- **Fecha:** `<YYYY-MM-DD>`
- **Estado General:** ✅ COMPLETADO

### 1. Bloques Ejecutados
- [x] **B1 (<Nombre>):** `<commit_hash>` — `<resumen_breve>`
- [x] **B2 (<Nombre>):** `<commit_hash>` — `<resumen_breve>`
- [x] **Bn (<Nombre>):** `<commit_hash>` — `<resumen_breve>`

### 2. Validación Determinista
- **Tests unitarios/integración:** `<X> PASSED (0 failed)`
- **Guard de truncamiento (Look-ahead):** ✅ VERDE (`test_truncation_invariance.py`)
- **Suite completa:** `pytest -n auto --dist loadfile` (o `go test -v ./...`) ✅ VERDE
- **Linter / Formato:** `ruff check .` y `ruff format --check .` ✅ LIMPIO

### 3. Archivos Afectados
- `src/...`: `<descripción>`
- `tests/...`: `<descripción>`

### 4. Próximos Pasos Recomendados
- `<Siguiente fase o integración>`
```
