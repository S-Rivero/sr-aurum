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
| **B1** | Core / Tipos / Esquemas | `internal/<pkg>/...` | `gofmt -w pkg internal cmd ; go vet ./pkg/... ./internal/... ; go test -count=1 ./internal/<pkg>/...` |
| **B2** | Integración / Pipeline | `internal/<pkg>/...` | `gofmt -w pkg internal cmd ; go vet ./pkg/... ./internal/... ; go test -count=1 ./pkg/... ./internal/...` |
| **B3** | Cierre, Benchmarks y Docstrings | `...` | `gofmt -w pkg internal cmd ; go vet ./pkg/... ./internal/... ; go test -count=1 ./pkg/... ./internal/... ; z_legacy_python\.venv\Scripts\python.exe .agents\skills\skill-go-docstrings\scripts\check_docstrings.py --all` |

---

### Copiar y Pegar en Chat 2 (Handoff Prompt):

```text
/atomic continue <ruta_documento_plan>
Seguí el plan de bloques B1..Bn definido en el documento.
1. Leé .MEMORY/architecture.md y docs/INVARIANTES.md (y docs/arquitectura/SEGURIDAD_Y_AUDITORIA.md si aplica) y respetá todas las invariantes duras de sr-aurum (sin look-ahead, punto fijo 1e-8 en dinero, DAG sin ciclos, Zero-Alloc, docstrings V3).
2. Regla PowerShell 5.1: nunca uses `&&`; encadená con `;`.
3. Ejecutá cada bloque en secuencia, validá por consola con su comando específico (go test / -benchmem / check_docstrings.py), y hacé 1 commit explícito por bloque (`feat(<scope>): Bi <descripción>`).
4. Al finalizar Bn, corré la suite Go completa y emití el Reporte Final (Template U2).
```
```

---

## Template U2: Reporte Final de Cierre de Fase

*Se emite al final de la sesión de Ejecución (Chat 2) una vez que todos los bloques pasaron con suite en verde.*

```markdown
# Reporte Final de Cierre — <Nombre de la Fase / Bloque>

- **Rama:** `<nombre_rama>`
- **Fecha:** `<YYYY-MM-DD>`
- **Estado General:** ✅ COMPLETADO

### 1. Bloques Ejecutados
- [x] **B1 (<Nombre>):** `<commit_hash>` — `<resumen_breve>`
- [x] **B2 (<Nombre>):** `<commit_hash>` — `<resumen_breve>`
- [x] **Bn (<Nombre>):** `<commit_hash>` — `<resumen_breve>`

### 2. Validación Determinista
- **Suite Go completa (`go test -count=1 ./pkg/... ./internal/...`):** `<N> paquetes PASS (0 failed)`
- **Hot-path Zero-Alloc (`-benchmem`, si aplica):** `0 allocs/op` ✅
- **Docstrings GoDoc V3 (`check_docstrings.py --changed`):** `0 símbolos exportados sin docstring V3` ✅
- **Seguridad / Integridad (`go mod verify` / cero secretos `.db`/`.env`):** ✅ LIMPIO

### 3. Archivos Afectados
- `internal/...`: `<descripción>`
- `pkg/...`: `<descripción>`

### 4. Próximos Pasos Recomendados
- `<Siguiente bloque o fase>`
```
