# Benchmark de migracion Python -> Go (para Antigravity)

> **Leer esto primero.** Este archivo es para el agente (Antigravity) que va a
> evaluar como usar esta carpeta como benchmark de LLMs para codear.
> Origen: `src/sr_aurum/rules/_helpers.py` (primitivas de indicadores, backward-looking).
> Contexto: se comparan **9 LLMs** para elegir cual sirve para codear y en que contexto.
> Se probaron antes un 7B y un 14B local: ver "Hallazgos previos".

## Que hay

| Ruta | Para que |
|---|---|
| `tasks/t1_predicates_cross/source.py` | Facil: predicados, `turn_*`, `cross_*` (escalar o serie) |
| `tasks/t2_true_range/source.py` | Medio: true range con `shift`, NaN en la primera vela |
| `tasks/t3_smoothing/source.py` | Dificil: `_apply_ewm`, `_apply_wilder_sum` (siembra + NaN + semantica pandas) |
| `tasks/t4_full_module/source.py` | Integracion: el modulo entero de una vez (mide contexto/coherencia) |
| `prompts/variant_A_raw.md` | Prompt crudo (el modelo a pelo) |
| `prompts/variant_B_spec.md` | Prompt con spec: firmas, NaN, trampa de pandas |
| `harness/gen_golden.py` | Genera `golden.json` ejecutando el Python REAL (no esta escrito a mano) |
| `harness/golden.json` | ~160 casos con entrada y salida esperada (NaN = `null`) |
| `harness/t{1,2,3}_test.go`, `common_test.go` | Tests Go que cargan el golden |
| `harness/reference/solution.go` | Solucion correcta de referencia. **NO dársela a las LLM** |
| `score.ps1` | Puntua un `.go` y appendea a `results/results.jsonl` |
| `results/results.jsonl` | Un registro por (modelo, variante, tier, intento) |

## Que NO tiene que perder de vista

1. **Contaminacion:** nunca pasar `harness/` (en especial `reference/`) ni `golden.json` a una LLM. Solo `tasks/*/source.py` + un prompt.
2. **El score ya fuerza `package helpers`**, asi que el nombre de paquete no penaliza. Si importa para el proyecto real, evaluarlo aparte.
3. **Dos variantes de prompt por modelo (A y B).** La diferencia A→B mide cuanto depende el modelo de que lo guien. Un modelo bueno solo con A rinde mas en la practica que uno que necesita B.
4. **Repetir** cada (modelo, tarea, variante) al menos 3 veces (`-Attempt 1..3`): los LLM son estocasticos. Reportar mediana y minimo, no el mejor intento.
5. **Fijar la config:** temperatura (sugerido 0.2), mismo max_tokens, un solo intento "zero-shot" sin iterar. Anotar en `-Notes` cuantizacion (Q4/Q8), contexto y runtime si es local.
6. **Los casos `inner_nan` son la trampa:** un NaN en medio de la serie hace que pandas arrastre el valor previo con peso decayendo; la recursion ingenua falla. El score reporta `hard_pass/hard_total` aparte. Separa "entiende pandas a fondo" de "traduce sintaxis".
7. **Rareza de pandas excluida:** con `alpha == 0.5` exacto y NaN intermedios, pandas usa otros pesos (verificado empiricamente). No se le exige a la LLM: esos casos se omiten en `gen_golden.py`. Si el motor Go real tiene que ser bit-a-bit identico a pandas, hay que tratarlo aparte.
8. **Tier 4 es otra cosa que la suma de 1-3:** mide si el modelo sostiene coherencia y no inventa/omite funciones con mas contexto. Comparar tier 4 contra el promedio de 1-3 por modelo.
9. Un modelo que no compila saca 0 en ese tier: `compiled=false` es una senal propia (¿alucina APIs? ¿sintaxis tipo Python como `a[b:] = c`?).

## Como correrlo

```powershell
# 0) (una vez) regenerar los golden desde el Python real
python benchmark/go_migration/harness/gen_golden.py

# 1) darle a la LLM: prompts/variant_X.md con tasks/<tarea>/source.py pegado. Guardar su .go

# 2) puntuar
cd benchmark/go_migration
.\score.ps1 -Model "qwen2.5-coder-14b-q4" -Tier 3 -Solution .\mi.go -Variant B -Attempt 1 -Notes "ctx 8k, T=0.2"
.\score.ps1 -Model reference -Tier all -Solution .\harness\reference\solution.go   # sanity: debe dar 100%
```

Tiers 1-3 aislan su test file (un modelo que solo hizo una tarea no se rompe por la falta de otras). Tier 4 corre los 3 test files contra un solo `.go` con todo.

## Que tiene que hacer Antigravity con esto

1. Verificar que el harness funciona (la referencia debe dar 100% en tiers 1-4) antes de confiar en los numeros.
2. Leer `results/results.jsonl` y armar una tabla por modelo: compila, pass_rate por tier, `hard_pass`, delta A→B, variabilidad entre intentos.
3. Recomendar **en que contexto** sirve cada modelo, no solo un ranking: p. ej. "traduccion mecanica con spec" (t1, t2, B), "semantica pandas/numpy" (t3, A), "modulo entero" (t4).
4. Senalar limites del benchmark: una sola funcion fuente, solo numerico, sin concurrencia, sin I/O, sin tests propios, sin refactor. No extrapolar a "sirve para codear en general" sin otras pruebas (ver sugerencias).
5. Si la referencia o algun caso golden parece mal (p. ej. Python con comportamiento sorprendente), proponer corregir el harness, no el modelo.

## Hallazgos previos (7B y 14B, prompt crudo, sin spec)

Referencia para calibrar expectativas. Detalle en la conversacion.

- **7B:** no compila (`seeded[a:] = b`, `values[idx_slice]`), `calculateTrueRange` mal, cruces inventados, no implementa `applyWilderSum`.
- **14B:** compila casi, `true_range` y cruces bien estructurados, pero siembra de EMA con indices negativos (panic), `applyWilderSum` mal, `init()` con `rand` sin sentido, no soporta escalares en cruces.
- Fallan donde hay semantica implicita de pandas/numpy (siembra, NaN). Se espera que esos sean los casos que separen modelos.

## Sugerencias para ampliar (siguiente repo / fase)

- Una tarea con estado (`position.py`, `ledger/`) y otra con I/O/errores, para medir estructuras de datos, `error` y interfaces de Go.
- Pedir ademas los tests `_test.go` al modelo y medir si detectan bugs (mutar la referencia).
- Medir tiempo/tokens por intento, y costo si es API.
- Tarea de "edicion": darle la solucion de un modelo con 1 bug y pedirle corregirlo viendo el test fallido (mide iteracion, no solo zero-shot).
