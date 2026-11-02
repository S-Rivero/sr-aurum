---
llm_export:
  target: "reglas_compilacion.md"
  tipo: "seccion"
  seccion: "## 2. Directivas de Ejecución para LLMs"
---

# PROTOCOLO DE COMPILACIÓN, RENDIMIENTO Y ESCAPE EN GO

Este documento formaliza las reglas universales de diseño, rendimiento y manejo de errores de compilación para los modelos de lenguaje (LLMs locales y nube) y el runner autónomo en el proyecto `sr-aurum`.

---

## 1. Fundamentos Arquitectónicos para Humanos

### Principio Físico del Dato
En trading cuantitativo y análisis técnico, las series de mercado (velas, ticks, eventos de funding, transacciones) ya están ordenadas cronológicamente de menor a mayor tanto en disco (SQLite con `ORDER BY open_time ASC`) como en RAM (`[]domain.Candle`).

### Prohibición de Mapas
Está terminantemente prohibido usar mapas (`map[K]V`) para agrupar o clasificar series temporales. En Go, los mapas iteran en orden pseudo-aleatorio por diseño del runtime, alocan cientos de punteros en el heap, fragmentan la memoria y destruyen el caché L1/L2 del CPU. Se debe utilizar siempre un único bucle `for` lineal $O(N)$.

---

## 2. Directivas de Ejecución para LLMs

* **PROCESAMIENTO_SERIES_LINEAL:** Las series temporales de velas ya vienen en orden cronológico ascendente. Prohibido usar `map[K]V` para agrupar o reordenar series temporales. Usá siempre un único bucle `for` continuo $O(N)$ acumulando en el bucket actual.
* **ESCAPE_UNDEFINED:** Si un tipo o función `X` resulta en `undefined: X`, no insistas en escribirlo. Comentá la llamada que falla, dejá un comentario `// REPORT: X está undefined, simulando respuesta...`, declará una variable de ejemplo con el valor esperado y completá el resto del archivo para que compile y sea testeable.
* **ESCAPE_DECLARED_NOT_USED:** Si una variable `V` fue calculada pero no se usa en ese bloque, comentala o descartala explícitamente con `_ = V` dejando `// REPORT: variable V no usada, descartada.` para no romper la compilación.
* **ESCAPE_UNUSED_IMPORT:** Si Go indica `imported and not used: P`, eliminá inmediatamente `"P"` del bloque de `import (...)`.
* **TIPADO_FUERTE:** Usá siempre los tipos fuertes de dominio (`Price`, `Qty`, `Symbol`, `VenueType`). Prohibido usar `float64` o `string` sin tipar.
* **SCOPE_PAQUETE:** Si estás editando un archivo dentro de `package domain`, usá los tipos directos (`Price`, `Symbol`) sin prefijo de paquete y nunca importes `sr-aurum/pkg/domain`. Si estás fuera, importá `"sr-aurum/pkg/domain"` y prefijá siempre.
