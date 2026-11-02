---
name: skill-audit-zero-alloc
description: >-
  Auditor determinista de rendimiento y ausencia de alocaciones en el heap de Go (Zero-Alloc / Invariante 2).
  Ejecuta `go test -bench=. -benchmem` en paquetes críticos del hot-path (`pkg/domain`, `internal/storage`, `internal/engine`),
  parsea las métricas `B/op` y `allocs/op`, y detecta de inmediato cualquier creación de basura oculta que dispare el Garbage Collector.
---

# `skill-audit-zero-alloc` — Auditor de Cero Alocaciones en Hot-Path

> **Invariantes Relacionados:**
> - **Invariante 2 (Presupuesto de Memoria y Latencia):** Cero alocaciones dinámicas (`0 allocs/op`) en bucles de procesamiento masivo de datos y motores de ejecución.
> - **Layout Compacto de 48 Bytes:** La struct `Candle` debe mantenerse estrictamente en 48 bytes sin padding residual.

---

## 1. ¿Cuándo se utiliza esta Skill?
* **Momento:** Al terminar la implementación de algoritmos de alta frecuencia, extractores de vectores (`ExtractCloses`, `ExtractHighs`), resampling de velas, o el motor de calce.
* **Frecuencia:** Entre 8 y 12 veces por fase de arquitectura.
* **Diferencia entre Memory Leak y Allocations:**
  * **Memory Leak (Fuga):** Memoria que se pide y nunca se devuelve; la RAM crece indefinidamente hasta crashear.
  * **Allocation Overhead (Basura):** Memoria efímera creada en el *heap*. Aunque se libere, obliga al Garbage Collector (GC) de Go a pausar el programa durante microsegundos. En trading, esas pausas introducen latencia inaceptable.
* **Objetivo de la Skill:** Asegurar que las funciones del *hot-path* reutilicen memoria existente y tengan **0 alocaciones por operación (`0 B/op`, `0 allocs/op`)**.

---

## 2. Cómo Escribir y Ejecutar Benchmarks de Memoria

### A. Estructura de un Benchmark Zero-Alloc en Go
```go
func BenchmarkExtractClosesZeroAlloc(b *testing.B) {
    series := createSampleSeries(100_000) // 100k velas
    dest := make([]domain.Price, series.Len()) // buffer prealocado

    b.ResetTimer()
    b.ReportAllocs() // <-- Habilita métricas B/op y allocs/op

    for i := 0; i < b.N; i++ {
        series.ExtractClosesInto(dest) // Variante Zero-Alloc
    }
}
```

### B. Comando de Verificación por Consola
```powershell
go test -bench="Benchmark.*ZeroAlloc" -benchmem ./pkg/domain/...
```

### C. Salida Esperada (Aprobación Estricta):
```text
BenchmarkExtractClosesZeroAlloc-12    154020    7810 ns/op    0 B/op    0 allocs/op
PASS
```
Si aparece `> 0 allocs/op` o `> 0 B/op`, la skill **marca fallo de regresión**.

---

## 3. Patrones para Eliminar Alocaciones en Go

Si el benchmark arroja alocaciones ocultas, aplicar las siguientes correcciones:

1. **Reemplazar `append` por Buffer Prealocado:**
   - ❌ *Malo:* `res = append(res, val)` (fuerza crecimiento dinámico del slice en heap).
   - ✔️ *Bueno:* Pasar un slice de destino `dest []T` y asignar por índice `dest[i] = val`.
2. **Evitar Interfaces y `any` en Bucles Rápidos:**
   - Al castear una struct o un entero a `interface{}` o `any`, Go "empaqueta" (*boxing*) el valor en el heap. Usar siempre tipos concretos.
3. **Structs por Valor vs Punteros:**
   - La struct `Candle` tiene 48 bytes y se pasa por valor en registros de CPU sin escapar al heap. No usar `*Candle` en slices continuos.
