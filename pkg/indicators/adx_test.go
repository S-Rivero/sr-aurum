package indicators

import (
	"math"
	"testing"
)

func TestADX(t *testing.T) {
	// Tendencia alcista constante con period = 3:
	// Offset +DI / -DI = 3; Offset ADX = 2*3 - 1 = 5
	high := []float64{10, 12, 14, 16, 18, 20, 22, 24}
	low := []float64{8, 10, 12, 14, 16, 18, 20, 22}
	close := []float64{9, 11, 13, 15, 17, 19, 21, 23}

	res := ADX(high, low, close, 3)
	if res.PlusDI.Offset != 3 || res.MinusDI.Offset != 3 || res.ADX.Offset != 5 {
		t.Fatalf("Offsets ADX(3) esperados PlusDI=3 MinusDI=3 ADX=5, obtenidos %d, %d, %d",
			res.PlusDI.Offset, res.MinusDI.Offset, res.ADX.Offset)
	}
	if !math.IsNaN(res.PlusDI.Values[2]) || math.IsNaN(res.PlusDI.Values[3]) {
		t.Fatal("Alineación NaN en PlusDI incorrecta")
	}
	if !math.IsNaN(res.ADX.Values[4]) || math.IsNaN(res.ADX.Values[5]) {
		t.Fatal("Alineación NaN en ADX incorrecta")
	}
	// En suba pura (+DM = 2, -DM = 0 en cada barra), MinusDI = 0 y DX = 100 -> ADX = 100
	if !almostEqual(res.MinusDI.Values[3], 0.0, 1e-9) || !almostEqual(res.ADX.Values[5], 100.0, 1e-6) {
		t.Fatalf("En tendencia alcista pura MinusDI debe ser 0 y ADX 100, obtenido MinusDI=%v ADX=%v",
			res.MinusDI.Values[3], res.ADX.Values[5])
	}

	// Caso borde: mercado plano (TR=0, DM=0 -> sin división por cero, DI=0, ADX=0)
	flat := []float64{50, 50, 50, 50, 50, 50, 50}
	flatRes := ADX(flat, flat, flat, 3)
	if flatRes.PlusDI.Values[3] != 0.0 || flatRes.ADX.Values[5] != 0.0 {
		t.Fatalf("ADX en serie plana debe dar 0 sin NaN en >= Offset, obtenido %+v", flatRes)
	}

	// Reutilización de buffers y vacíos
	b1, b2, b3 := make([]float64, 0, 12), make([]float64, 0, 12), make([]float64, 0, 12)
	into := ADXInto(b1, b2, b3, high, low, close, 3)
	if cap(into.ADX.Values) != 12 || len(into.ADX.Values) != len(high) {
		t.Fatal("ADXInto debe reutilizar capacidad")
	}
	if len(ADX(nil, nil, nil, 3).ADX.Values) != 0 {
		t.Fatal("ADX sobre vacío debe retornar longitud 0")
	}

	// Serie no monotónica para validar que ADX[adxOffset] promedia DX[period..adxOffset] reales
	// y no repite el último DX ni doble-cuenta la barra i=period.
	oscH := []float64{10, 12, 11, 13, 12, 15, 14, 16, 15}
	oscL := []float64{8, 9, 8, 10, 9, 11, 10, 12, 11}
	oscC := []float64{9, 11, 9, 12, 10, 14, 11, 15, 13}
	const p = 3
	oscRes := ADX(oscH, oscL, oscC, p)

	// Referencia Wilder exacta
	refTR := make([]float64, len(oscC))
	refPDM := make([]float64, len(oscC))
	refMDM := make([]float64, len(oscC))
	for i := 1; i < len(oscC); i++ {
		up := oscH[i] - oscH[i-1]
		down := oscL[i-1] - oscL[i]
		if up > down && up > 0 {
			refPDM[i] = up
		}
		if down > up && down > 0 {
			refMDM[i] = down
		}
		refTR[i] = math.Max(oscH[i]-oscL[i], math.Max(math.Abs(oscH[i]-oscC[i-1]), math.Abs(oscL[i]-oscC[i-1])))
	}
	sTR, sPDM, sMDM := 0.0, 0.0, 0.0
	for i := 1; i <= p; i++ {
		sTR += refTR[i]
		sPDM += refPDM[i]
		sMDM += refMDM[i]
	}
	refDX := make([]float64, len(oscC))
	for i := p; i < len(oscC); i++ {
		if i > p {
			sTR = sTR - sTR/float64(p) + refTR[i]
			sPDM = sPDM - sPDM/float64(p) + refPDM[i]
			sMDM = sMDM - sMDM/float64(p) + refMDM[i]
		}
		pdiRef := 100.0 * sPDM / sTR
		mdiRef := 100.0 * sMDM / sTR
		refDX[i] = 100.0 * math.Abs(pdiRef-mdiRef) / (pdiRef + mdiRef)
		if !almostEqual(oscRes.PlusDI.Values[i], pdiRef, 1e-9) || !almostEqual(oscRes.MinusDI.Values[i], mdiRef, 1e-9) {
			t.Fatalf("+DI/-DI diverge en i=%d: got=(%v,%v) want=(%v,%v)",
				i, oscRes.PlusDI.Values[i], oscRes.MinusDI.Values[i], pdiRef, mdiRef)
		}
	}
	wantADX5 := (refDX[3] + refDX[4] + refDX[5]) / 3.0
	if !almostEqual(oscRes.ADX.Values[5], wantADX5, 1e-9) {
		t.Fatalf("ADX[5] semilla incorrecta: got=%v want=%v", oscRes.ADX.Values[5], wantADX5)
	}
	wantADX6 := (wantADX5*2.0 + refDX[6]) / 3.0
	if !almostEqual(oscRes.ADX.Values[6], wantADX6, 1e-9) {
		t.Fatalf("ADX[6] incorrecto: got=%v want=%v", oscRes.ADX.Values[6], wantADX6)
	}

	// Verificar 0 allocs en ADXInto con buffers prealocados
	bp, bm, ba := make([]float64, len(oscC)), make([]float64, len(oscC)), make([]float64, len(oscC))
	allocs := testing.AllocsPerRun(50, func() {
		_ = ADXInto(bp, bm, ba, oscH, oscL, oscC, p)
	})
	if allocs != 0 {
		t.Fatalf("ADXInto debe tener 0 allocs/op, obtenido %v", allocs)
	}
}
