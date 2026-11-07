# Variante B: prompt con especificacion (mide al modelo cuando se lo guia bien)

Migra a Go el siguiente codigo Python (pandas/numpy). Reglas obligatorias:

1. `package helpers`. Solo stdlib (`math`). Sin `init()`, sin imports que no uses, sin `rand`.
2. Una `pd.Series` es un `[]float64`. NaN es `math.NaN()` (nunca 0 para "sin valor").
   Un slice recien creado con `make` esta en 0: inicializalo a NaN donde Python da NaN.
3. No mutes los slices de entrada. Devolve slices nuevos del mismo largo.
4. `pd.Series.ewm(adjust=False).mean()` NO siempre es `y[t]=a*x[t]+(1-a)*y[t-1]`:
   los NaN iniciales dan NaN y los NaN intermedios arrastran el valor previo con
   peso decayendo (`old_wt *= 1-alpha` por cada paso; en una observacion
   `avg=(old_wt*avg+alpha*x)/(old_wt+alpha)` y `old_wt=1`).
   `span=n` => alpha=2/(n+1); `com=n-1` => alpha=1/n.
5. En Go, comparar contra NaN da `false` (igual que numpy): no agregues chequeos extra.
6. Firmas exactas (exportadas):

```go
func ApplyEWM(series []float64, period int, wilder bool) []float64
func ApplyWilderSum(series []float64, period int) []float64
func CalculateTrueRange(high, low, close []float64) []float64
func IsBelow(series []float64, threshold float64) []bool
func IsAbove(series []float64, threshold float64) []bool
func TurnUp(series []float64, threshold float64) []bool
func TurnDown(series []float64, threshold float64) []bool
func CrossAbove(s1, s2 []float64) []bool
func CrossBelow(s1, s2 []float64) []bool
func CrossAboveScalar(s1 []float64, threshold float64) []bool
func CrossBelowScalar(s1 []float64, threshold float64) []bool
```

Para la tarea que te toque, implementa solo las funciones correspondientes.
Devolve solo codigo Go en un unico bloque.

```python
{{CONTENIDO DE tasks/<tarea>/source.py}}
```
