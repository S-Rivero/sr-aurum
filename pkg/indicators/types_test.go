package indicators

import (
	"math"
	"testing"
)

func almostEqual(a, b, tol float64) bool {
	if math.IsNaN(a) && math.IsNaN(b) {
		return true
	}
	return math.Abs(a-b) <= tol
}

func TestIndicatorTypesAndBuffer(t *testing.T) {
	// 1. Serie vacía (n == 0) con nil y con buffer prealocado
	emptyNil := PrepareBuffer(nil, 0, 5)
	if len(emptyNil) != 0 {
		t.Fatalf("Esperado len 0 para n=0 con nil, obtenido %d", len(emptyNil))
	}

	prealloc := make([]float64, 0, 10)
	emptyPre := PrepareBuffer(prealloc, 0, 5)
	if len(emptyPre) != 0 || cap(emptyPre) != 10 {
		t.Fatalf("Esperado len=0, cap=10, obtenido len=%d, cap=%d", len(emptyPre), cap(emptyPre))
	}

	// 2. Reutilización Zero-Alloc cuando cap(dst) >= n (incluso si len(dst) == 0)
	buf := PrepareBuffer(prealloc, 6, 3)
	if len(buf) != 6 || cap(buf) != 10 {
		t.Fatalf("PrepareBuffer debe reutilizar capacidad: esperado len=6 cap=10, obtenido len=%d cap=%d", len(buf), cap(buf))
	}
	for i := 0; i < 3; i++ {
		if !math.IsNaN(buf[i]) {
			t.Fatalf("Índice %d (< offset 3) debe ser NaN, obtenido %v", i, buf[i])
		}
	}

	// 3. Offset mayor que n (ej. serie corta de 2 elementos con offset 5)
	shortBuf := PrepareBuffer(nil, 2, 5)
	if len(shortBuf) != 2 {
		t.Fatalf("Esperado len=2, obtenido %d", len(shortBuf))
	}
	if !math.IsNaN(shortBuf[0]) || !math.IsNaN(shortBuf[1]) {
		t.Fatal("Todos los elementos deben ser NaN cuando offset >= n")
	}

	// 4. Validación de IndicatorResult.Len, IsValidAt y ValueAt
	buf[3] = 100.5
	buf[4] = math.NaN()
	buf[5] = 200.25
	res := IndicatorResult{Values: buf, Offset: 3}

	if res.Len() != 6 {
		t.Fatalf("Esperado Len()=6, obtenido %d", res.Len())
	}
	if res.IsValidAt(-1) || res.IsValidAt(0) || res.IsValidAt(2) || res.IsValidAt(6) {
		t.Fatal("IsValidAt debe ser false fuera de rango o antes de Offset")
	}
	if !math.IsNaN(res.ValueAt(1)) || !math.IsNaN(res.ValueAt(99)) || !math.IsNaN(res.ValueAt(-1)) {
		t.Fatal("ValueAt debe retornar NaN en índices inválidos")
	}
	if !res.IsValidAt(3) || res.ValueAt(3) != 100.5 {
		t.Fatalf("Esperado valor válido 100.5 en idx=3, obtenido %v", res.ValueAt(3))
	}
	if res.IsValidAt(4) || !math.IsNaN(res.ValueAt(4)) {
		t.Fatal("Índice >= Offset pero con valor NaN debe reportar IsValidAt=false")
	}
	if !res.IsValidAt(5) || res.ValueAt(5) != 200.25 {
		t.Fatalf("Esperado valor válido 200.25 en idx=5, obtenido %v", res.ValueAt(5))
	}
}
