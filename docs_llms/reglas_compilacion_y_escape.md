# PROTOCOLO DE COMPILACIÓN, RENDIMIENTO Y ESCAPE EN GO (LLMs & RUNNER)

Este documento formaliza las reglas universales de diseño, rendimiento y manejo de errores de compilación para los modelos de lenguaje (LLMs locales y nube) y el runner autónomo en el proyecto `sr-aurum`.

---

## 1. Regla de Oro: Procesamiento Lineal de Series Temporales (Cero Mapas)

### Principio Físico del Dato
En trading cuantitativo y análisis técnico, las series de mercado (velas, ticks, eventos de funding, transacciones) **ya están ordenadas cronológicamente de menor a mayor** tanto en disco (SQLite con `ORDER BY open_time ASC`) como en RAM (`[]domain.Candle`).

### Prohibición
* **Está TERMINANTEMENTE PROHIBIDO usar mapas (`map[K]V`) para agrupar o clasificar series temporales.**
* En Go, los mapas iteran en orden pseudo-aleatorio por diseño del runtime, alocan cientos de punteros en el heap, fragmentan la memoria y destruyen el caché L1/L2 del CPU Ryzen.

### Patrón Canónico: Barrido Secuencial Lineal $O(N)$
Para comprimir o procesar velas continuas (ej. pasar de 1m a 1h o 1d), se utiliza **un único bucle `for` continuo** que acumula los valores en el bucket actual y emite la vela cuando el timestamp cruza la frontera:

```go
var result []domain.Candle
var counts []int

var currentBucket int64 = -1
var bucketCandles []domain.Candle

for _, c := range base {
    bStart := targetTF.BucketStart(c.Timestamp)
    if bStart != currentBucket {
        if len(bucketCandles) > 0 {
            // Emite la vela acumulada del bucket anterior
            candle := aggregate(currentBucket, bucketCandles)
            result = append(result, candle)
            counts = append(counts, len(bucketCandles))
        }
        currentBucket = bStart
        bucketCandles = bucketCandles[:0] // Reutiliza capacidad sin alocar en heap
    }
    bucketCandles = append(bucketCandles, c)
}

// Emitir el último bucket acumulado
if len(bucketCandles) > 0 {
    result = append(result, aggregate(currentBucket, bucketCandles))
    counts = append(counts, len(bucketCandles))
}
```

---

## 2. Protocolo de Escape y Reporte ante Errores de Compilación

Para evitar que una LLM entre en bucles de alucinación y queme minutos de inferencia reintentando símbolos inexistentes, se aplican las siguientes reglas:

### A. Ante Símbolo Inexistente (`undefined: X`)
* **Diagnóstico:** La LLM intentó usar una función o tipo auxiliar que no existe en el proyecto ni en la biblioteca estándar (ej. `domain.SortKeys`).
* **Acción Obligatoria:**
  1. **PROHIBIDO volver a escribir `X`** en los siguientes intentos.
  2. Comentar la línea o llamada que falla.
  3. Dejar un comentario de reporte explícito:
     ```go
     // REPORT: 'domain.SortKeys' está undefined en el proyecto. 
     // Se simula la respuesta para continuar la compilación del resto del archivo.
     ```
  4. Simular/Mockear una variable con el formato o tipo esperado para que el resto de la función continúe.
  5. Completar el 100% del archivo para que compile y permita a los desarrolladores humanos inspeccionar el código útil.

### B. Ante Variable Huérfana (`declared and not used: V`)
* **Diagnóstico:** Se declaró una variable intermedia con `:=` pero nunca se leyó su valor en las operaciones siguientes (ej. `durMs := targetTF.DurationMs()`).
* **Acción Obligatoria:**
  1. Comentar la variable o descartarla explícitamente con el identificador en blanco (`_ = V`).
  2. Dejar un comentario breve:
     ```go
     // REPORT: variable 'durMs' no usada en este bloque, comentada para compilar.
     // _ = durMs
     ```

### C. Ante Importación No Usada (`"X" imported and not used`)
* **Diagnóstico:** Se importó un paquete de la biblioteca estándar o del proyecto (ej. `"fmt"`, `"math"`) pero no se invocó ninguna función, tipo o constante del mismo en el cuerpo del archivo.
* **Acción Obligatoria:**
  1. Eliminar inmediatamente `"X"` del bloque de `import (...)`.
  2. En Go, un import no usado es un error fatal de compilación. Prohibido dejar paquetes sobrantes.

---

## 3. Detección Automática de Estancamiento en el Runner

En [`scripts/atomic_local_runner.py`](file:///c:/Users/santi/Documents/GitHub/sr-aurum/scripts/atomic_local_runner.py):
* Si el intento $k=2$ arroja **exactamente el mismo error de compilación que $k=1$**, el runner activa el **Stagnation Circuit Breaker**.
* **Comportamiento:** Aborta los reintentos inmediatamente sin ejecutar el intento $k=3$.
* **Objetivo:** Evitar el desperdicio de 10 a 15 minutos de procesamiento cuando el modelo no sabe resolver una dependencia faltante, devolviendo el control al desarrollador de inmediato.

---

## 4. Higiene de Prefills y Dependencias

1. **Prefill Mínimo:** Los campos `"prefill"` en los planes de tareas solo deben incluir la declaración de paquete (`package <nombre>\n\n`). Nunca forzar bloques `import (...)` prellenados para no provocar errores de `imported and not used`.
2. **Diccionario Oficial:** Toda importación debe ceñirse a [`docs_llms/diccionario_dependencias.md`](file:///c:/Users/santi/Documents/GitHub/sr-aurum/docs_llms/diccionario_dependencias.md).
