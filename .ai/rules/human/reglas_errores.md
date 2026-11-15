---
llm_export:
  target: "reglas_errores.json"
  tipo: "tabla"
  clave: "Patron"
  valores:
    nombre: "Nombre"
    procedimiento: "Procedimiento"
---

# CATÁLOGO DE PROCEDIMIENTOS ESTÁNDAR DE CORRECCIÓN (REGLAS REACTIVAS)

Este documento formaliza las reglas reactivas que el runner autónomo inyecta **únicamente cuando un intento falla ($k > 1$)**.
A diferencia de las reglas de diseño proactivas (que se entregan en $k=1$), estas directivas son recetas quirúrgicas de corrección frente a errores específicos de compilación o aserción de tests.

---

## 1. Tabla de Procedimientos de Error por Patrón

| Patron de Error | Nombre | Procedimiento Estandar de Correccion |
|:---|:---|:---|
| `undefined:` | UNDEFINED_SYMBOL | NO insistas en alucinar el símbolo X. Si es de la stdlib agrégalo a imports. Si es un tipo o método no implementado en dependencias, comentá la llamada que falla con `// REPORT: X undefined...`, declará una variable local de prueba tipada y completá el resto del archivo para que compile. |
| `declared and not used:` | DECLARED_NOT_USED | Descartá la variable huérfana en la línea siguiente con `_ = V // AUTO-FIX: variable no usada` o comentá su declaración para que el compilador de Go no rechace el archivo. |
| `imported and not used:` | UNUSED_IMPORT | Eliminá inmediatamente el paquete huérfano del bloque `import (...)`. |
| `Timestamp desordenado en stream` | ITER2_EXTRA_YIELD | En Go 1.23 `iter.Seq2`, la secuencia termina saliendo con `return`. PROHIBIDO emitir `yield(domain.Candle{}, nil)` o velas vacías fuera o al final del bucle `for rows.Next()`. Solo emitir `yield` dentro del bucle para velas reales leídas o si `rows.Err() != nil` con `yield(domain.Candle{}, err)`. |
| `The process cannot access the file` | WINDOWS_FILE_LOCK | SQLite bloqueó el archivo en Windows porque un cursor quedó abierto. Asegurá `defer rows.Close()` inmediatamente tras `QueryContext`, y si el yield devuelve `false` (`if !yield(...) { return }`), asegurá salir inmediatamente de la función para disparar el `defer`. |
| `cabeza incompleta no fue descartada` | PARTIAL_HEAD_FAIL | No recortes solo una vela con `base = base[1:]`. Descartá el primer bucket agrupado completo del resultado: `if len(result) > 0 && base[0].Timestamp != targetTF.BucketStart(base[0].Timestamp) { result = result[1:]; counts = counts[1:] }`. |
| `cola abierta no fue descartada` | OPEN_TAIL_FAIL | La condición de cola abierta se calcula sobre la última vela base (`lastBase := base[len(base)-1].Timestamp`): `if (lastBase + 60000) % durMs != 0 { result = result[:len(result)-1]; counts = counts[:len(counts)-1] }`. No evalúes el módulo sobre el timestamp del bucket agrupado. |
| `cannot call non-function` | VENUETYPE_CONST_NOT_FUNC | `domain.VenueSpot` y `domain.VenuePerp` son constantes tipadas de tipo `domain.VenueType`, NO son funciones. Escribí `venue == domain.VenueSpot` (sin paréntesis `()`). |
| `assignment mismatch: 1 variable but domain.NewSymbol returns 2` | SYMBOL_CONSTRUCTOR_2_RETURNS | El constructor `domain.NewSymbol(raw)` retorna dos valores `(Symbol, error)`. Si necesitás el símbolo en un contexto seguro, manejá el error `sym, err := domain.NewSymbol(...)` o usá conversión de tipo directa `domain.Symbol(raw)` si ya está validado. |
| `multiple-value .* in single-value context` | CONSTRUCTOR_MULTIPLE_VALUE_IN_STRUCT | `domain.NewVenueType` o `domain.NewSymbol` retornan 2 valores `(T, error)`. Dentro de struct literals (ej. `FundingEvent{Venue: ...}`) o argumentos de función, está prohibido llamar a constructores de 2 valores. Usar conversión de tipo directa: `domain.VenueType(vStr)` o `domain.Symbol(sStr)`. |
| `cannot use .* as int64 value in struct literal` | CANDLE_INT64_RAW_FIELDS | Los campos de `domain.Candle` (`Open`, `High`, `Low`, `Close`, `Volume`) son `int64` planos por diseño de 48 bytes y CGO. Asignar los valores como `int64` crudos directamente sin envolver en `domain.Price` ni `domain.Qty`. |
| `type int64 has no field or method Raw` | INT64_HAS_NO_RAW_METHOD | Los enteros primitivos `int64` no tienen método `.Raw()`. Solo los tipos de dominio `Price`, `Qty`, etc. tienen `.Raw()`. Si la variable ya es `int64` (como los campos de `Candle`), usala directamente sin `.Raw()`. |
| `cannot range over` | STRUCT_NOT_ITERABLE | La variable objetivo es un struct en Go (como `domain.CandleSeries`), NO un slice ni map. El runtime de Go prohíbe `range` sobre structs. Si necesitás iterar, hacelo sobre el slice interno explícito (ej. `s.Candles`) o utilizá los métodos extractores provistos (ej. `s.Timestamps()`). |
| `invalid argument: .* for built-in len` | STRUCT_NOT_LEN | La función built-in `len()` solo acepta slices, maps, strings, channels o arrays. La variable es un struct. Usá el método `.Len()` provisto por el tipo (si existe) o medí el slice interno (ej. `len(s.Candles)`). |
| `has no field or method Neg` | DOMAIN_NUMERIC_NO_NEG_METHOD | Los tipos `domain.Amount`, `domain.Price`, `domain.Qty` y `domain.Rate` son `int64` tipados y NO tienen método `.Neg()`. Reemplazá `x.Neg()` por negación unaria nativa `(-x)` o `0 - x`. |
| `type domain\.Price has no field or method Add` | PRICE_NO_ADD_METHOD | `domain.Price` es `type Price int64` y NO implementa `.Add()`. Reemplazá `p.Add(d)` por `(p + d)`. |
| `type domain\.Price has no field or method Sub` | PRICE_NO_SUB_METHOD | `domain.Price` es `type Price int64` y NO implementa `.Sub()`. Reemplazá `p.Sub(d)` por `(p - d)`. |
| `undefined: .*UpdateMonotonicStop` | EXITS_PACKAGE_QUALIFIER | `UpdateMonotonicStop` pertenece al paquete `sr-aurum/internal/engine/exits` (`exits.UpdateMonotonicStop`), NO a `venue`. Agregá `"sr-aurum/internal/engine/exits"` en los imports y llamá `exits.UpdateMonotonicStop(...)`. |
