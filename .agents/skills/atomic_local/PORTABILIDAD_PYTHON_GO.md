# Guía de Portabilidad: Cómo llevar `/atomic_local` a tu proyecto Python $\rightarrow$ Go

Este documento separa claramente qué componentes de `/atomic_local` son **100% Generalistas (Copiar y Pegar sin tocar nada)** y qué parámetros son **Específicos de cada Proyecto**.

---

## 1. Qué es 100% Generalista (Se copia tal cual al otro repositorio)

Los siguientes archivos están diseñados sin **ningún acoplamiento** a `App-Control-Financiero` (no tienen rutas ni reglas de SQLite/React cableadas en el código):

1. **`.ai/runner/atomic_local_runner.py` (El Motor Local):**
   - Gestiona `C:\llama.cpp-win\llama-server.exe` y los modelos en `C:\LLM_Models`.
   - Implementa los tiers `"fast"` (`Qwen3-8B-Q4_K_M`), `"heavy"` (`Qwen3-Coder-30B-A3B-Instruct-Q4_K_M`) y `"cascade"`.
   - Implementa el agrupamiento por lotes en VRAM (cero hot-swapping), prioridad `BelowNormal` (`0x00004000`), `-t 5` y `GOMAXPROCS=5`.
   - Implementa el bucle **Régimen C (`Single-Turn Reset & Inject`)** con $N^* = 3$ y temperaturas dinámicas (`0.2` / `0.65`).
2. **`.agents/skills/atomic_local/SKILL.md` y `.claude/skills/atomic_local/SKILL.md` (La Skill):**
   - Define el flujo de 2 etapas (`/atomic_local <ruta>` para armar tests/skeletons + `local_tasks.json`, y `/atomic_local continue` para correr el motor local).

### Cómo instalarlo en tu repositorio de Python/Go en 30 segundos (PowerShell):
```powershell
$Destino = "C:\Ruta\A\Tu\Proyecto-Python-Go"
New-Item -ItemType Directory -Force -Path "$Destino\scripts", "$Destino\.agents\skills\atomic_local", "$Destino\.claude\skills\atomic_local"
Copy-Item "scripts\atomic_local_runner.py" "$Destino\scripts\atomic_local_runner.py"
Copy-Item ".agents\skills\atomic_local\*" "$Destino\.agents\skills\atomic_local\"
Copy-Item ".claude\skills\atomic_local\*" "$Destino\.claude\skills\atomic_local\"
```

---

## 2. Qué es Específico de cada Proyecto (Se configura en `local_tasks.json`)

Toda la personalización de cada repositorio vive **únicamente** dentro del bloque `"project_config"` del archivo `local_tasks.json` de cada plan.

### Comparativa: `App-Control-Financiero` vs `Proyecto Migración Python -> Go`

| Parámetro en `local_tasks.json` | En `App-Control-Financiero` (Este repo) | En tu Proyecto `Python -> Go` |
| :--- | :--- | :--- |
| **`protected_files`** | `["data/finanzas.db", ".env", "server/routes/analytics.js"]` | `[".env", "golden_data/golden.json", "python_legacy/"]` (protege los `.py` originales y los golden tests) |
| **`global_invariants`** | - Usar `decimal.js` para cantidades<br>- `withTransaction` síncrono<br>- ESM con `.js` en imports | - Go 1.22+ estándar sin librerías externas<br>- Manejar `math.NaN()` explícitamente igual que `numpy`/`pandas`<br>- Pre-alocar slices `make([]float64, len(src))` (cero allocs innecesarias en bucles)<br>- Complejidad temporal $O(n)$ |
| **`tier` predominante** | `"fast"` o `"cascade"` para JS/React; `"heavy"` para cálculos | **`"heavy"`** (`Qwen3-Coder-30B-A3B`) por defecto para todos los archivos `.go` |
| **`prefill`** | `"export "` (en módulos ESM de Node.js) | `"package <nombre_paquete>\n\n"` (asegura que el modelo arranque directo escribiendo Go válido) |
| **`test_cmd`** | `node --test server/tests/mi_test.test.js` | `go test -v ./pkg/indicators -run TestNombreFuncion` |

---

## 3. Plantilla Lista para Usar en tu Proyecto `Python -> Go`

Cuando abras tu otro proyecto en Antigravity o Claude Code, simplemente escribí:

```text
/atomic_local docs/migracion_go/fase_1_indicadores
Quiero migrar los módulos de `python_src/...` al paquete Go `internal/indicators`.
1. Generá primero el arnés de tests en Go (`*_test.go`) y los datos esperados (`golden.json`) ejecutando el código Python original como oráculo.
2. Creá los skeletons de tipos/firmas y armá `local_tasks.json` con `tier: "heavy"` para que `Qwen3-Coder-30B-A3B` implemente cada archivo `.go` en background.
```

Y el `local_tasks.json` que te va a generar para ese proyecto tendrá esta forma limpia:

```json
{
  "project_config": {
    "root_dir": ".",
    "protected_files": [
      ".env",
      "internal/indicators/golden_test.go",
      "internal/indicators/testdata/golden.json"
    ],
    "global_invariants": [
      "Go 1.22+ idiomático, sin dependencias externas fuera de la librería estándar (math, sort, sync).",
      "Paridad numérica exacta (tolerancia 1e-9) con el código Python original incluyendo propagación de math.NaN().",
      "Pre-alocar slices de salida con make([]float64, n) para evitar reasignaciones de memoria."
    ]
  },
  "tasks": [
    {
      "id": "G1_wilder_smoothing",
      "tier": "heavy",
      "target_file": "internal/indicators/wilder.go",
      "context_files": [
        "python_legacy/indicators/wilder.py"
      ],
      "skeleton": "package indicators\n\n// WilderSmoothing calcula el suavizado de Wilder de periodo n.\nfunc WilderSmoothing(values []float64, period int) []float64 {\n\t// Implementar\n}\n",
      "prefill": "package indicators\n\n",
      "spec": "Traducir WilderSmoothing desde python_legacy/indicators/wilder.py. Si len(values) < period o period <= 0, retornar slice de NaNs del mismo largo.",
      "test_cmd": "go test -v ./internal/indicators -run TestWilderSmoothing",
      "commit_msg": "feat(indicators): migrar WilderSmoothing de Python a Go"
    }
  ]
}
```
