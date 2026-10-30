# DICCIONARIO DE TIPOS Y FORMATOS DE DOMINIO (GO 1.23)
**Referencia Rápida de Primitivas, Estructuras y Convenciones Numéricas de sr-aurum**

---

> **Ubicación del Código Fuente:** [`pkg/domain/types.go`](../../pkg/domain/types.go)  
> **Propósito:** Consulta directa de tipos, constructores, métodos permitidos y escalas para evitar tener que leer reportes extensos.

---

## 1. Escala Base de Punto Fijo (Fixed-Point)

| Constante | Valor | Significado |
| :--- | :---: | :--- |
| `domain.Scale` | `100_000_000` ($10^8$) | 1 unidad real = 100.000.000 unidades crudas (satoshis / octas). |
| `scaleFloat` | `100_000_000.0` | Factor divisor para conversión rápida a `float64`. |

---

## 2. Tipos Monetarios y Financieros

Todos los tipos numéricos monetarios son `int64` con tipado fuerte. No se pueden mezclar ni operar entre sí sin métodos explícitos.

| Tipo | Representa | Constructor desde `float64` | Constructor desde `int64` crudo | Extractor `float64` | Extractor `int64` |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `domain.Price` | Precio unitario de mercado | `NewPrice(100.50)` | `PriceFromRaw(10050000000)` | `p.ToFloat()` | `p.Raw()` |
| `domain.Qty` | Cantidad de activo / volumen | `NewQty(1.25)` | `QtyFromRaw(125000000)` | `q.ToFloat()` | `q.Raw()` |
| `domain.Amount` | Saldo, margen, fees, nocional | `NewAmount(5000.0)` | `AmountFromRaw(500000000000)` | `a.ToFloat()` | `a.Raw()` |
| `domain.Timestamp` | Tiempo Unix UTC en milisegundos | `NewTimestamp(ms)` | N/A | N/A | `t.Raw()` |

---

## 3. Operaciones Matemáticas Permitidas

Queda prohibido el uso de operadores aritméticos directos (`+`, `-`, `*`, `/`) entre tipos distintos.

### A. Cálculo de Nocional ($\text{Precio} \times \text{Cantidad}$)
```go
// Retorna Amount usando internamente registros de 128 bits (MulDiv) para evitar desborde
nocional := price.Mul(qty) 
```

### B. Aritmética de Cantidades (`Qty`)
```go
totalQty := qty1.Add(qty2)
restaQty := qty1.Sub(qty2)
```

### C. Aritmética de Dinero (`Amount`)
```go
nuevoSaldo := saldo.Add(deposito)
saldoFinal := saldo.Sub(retiro)

// Cálculo de comisión o tasa porcentual (ej. 0.04% taker = 0.0004)
fee := nocional.MulRate(0.0004)
```

### D. Aritmética de 128 Bits Libre de Heap
```go
// (a * b) / div exacto a nivel de hardware con registros CPU de 128 bits
resultado := domain.MulDiv(a, b, div)
```

---

## 4. Identificadores Opacos y Restringidos

Campos internos privados. No permiten operaciones matemáticas (`id + 1` no compila). Son seguros ante futuras migraciones de `int64` a `string` (UUID).

| Tipo | Constructor Cadena | Constructor Entero | Extractor String | Comparación |
| :--- | :--- | :--- | :--- | :--- |
| `domain.OrderID` | `NewOrderID("BINANCE_123")` | `OrderIDFromInt(1001)` | `o.String()` | `o1 == o2` por valor |
| `domain.TradeID` | `NewTradeID("TRD_999")` | `TradeIDFromInt(5002)` | `t.String()` | `t1 == t2` por valor |

---

## 5. Estructura de la Vela en Memoria (`Candle`)

Formato **AoS (Array of Structs)** de 48 bytes exactos sin padding interno:

```go
type Candle struct {
    Timestamp Timestamp // 8 bytes (Unix ms UTC)
    Open      Price     // 8 bytes (int64 en escala 1e-8)
    High      Price     // 8 bytes (int64 en escala 1e-8)
    Low       Price     // 8 bytes (int64 en escala 1e-8)
    Close     Price     // 8 bytes (int64 en escala 1e-8)
    Volume    Qty       // 8 bytes (int64 en escala 1e-8)
} // Total: exactamente 48 bytes -> entra perfecta en líneas de caché L1/L2
```

---

## 6. Salida de Indicadores Matemáticos (`Result`)

Contrato obligatorio para eliminar `math.NaN` en el pipeline matemático:

```go
type Result struct {
    Values []float64 // Serie de datos estrictamente numéricos y válidos
    Offset int       // Índice original del primer valor calculado (Warmup)
}

// Consulta segura para un índice absoluto de vela
val, ok := result.At(candleIndex)
```
