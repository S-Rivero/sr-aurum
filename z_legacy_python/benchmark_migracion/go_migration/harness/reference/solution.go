package helpers

import "math"

// SOLUCION DE REFERENCIA (humana/validada). NO se le entrega a las LLM.
// Sirve para comprobar que el harness da 100% con una solucion correcta.

func nan() float64 { return math.NaN() }

func nanSlice(n int) []float64 {
	out := make([]float64, n)
	for i := range out {
		out[i] = nan()
	}
	return out
}

// ewmAdjustFalse replica pandas ewm(adjust=False, ignore_na=False).mean().
// Con k pasos desde la ultima observacion (NaN en el medio), el peso del valor
// previo decae como (1-alpha)^k: avg = (w*avg + alpha*x)/(w + alpha). Sin NaN (k=1) es la recursion simple.
func ewmAdjustFalse(x []float64, alpha float64) []float64 {
	out := nanSlice(len(x))
	have := false
	avg := 0.0
	steps := 0
	for i, v := range x {
		if !have {
			if !math.IsNaN(v) {
				avg, have = v, true
				out[i] = avg
			}
			continue
		}
		steps++
		if !math.IsNaN(v) {
			w := math.Pow(1-alpha, float64(steps))
			avg = (w*avg + alpha*v) / (w + alpha)
			steps = 0
		}
		out[i] = avg
	}
	return out
}

func validIdx(x []float64) []int {
	var idx []int
	for i, v := range x {
		if !math.IsNaN(v) {
			idx = append(idx, i)
		}
	}
	return idx
}

func ApplyEWM(series []float64, period int, wilder bool) []float64 {
	n := len(series)
	valid := validIdx(series)
	seeded := nanSlice(n)
	if len(valid) >= period {
		seedAt := valid[period-1]
		sum := 0.0
		for _, i := range valid[:period] {
			sum += series[i]
		}
		seeded[seedAt] = sum / float64(period)
		copy(seeded[seedAt+1:], series[seedAt+1:])
	}
	alpha := 2.0 / float64(period+1)
	if wilder {
		alpha = 1.0 / float64(period)
	}
	return ewmAdjustFalse(seeded, alpha)
}

func ApplyWilderSum(series []float64, period int) []float64 {
	n := len(series)
	valid := validIdx(series)
	seeded := nanSlice(n)
	if len(valid) >= period {
		seedAt := valid[period-1]
		sum := 0.0
		for _, i := range valid[:period-1] {
			sum += series[i]
		}
		prior := sum / float64(period)
		seeded[seedAt] = prior + (series[seedAt]-prior)/float64(period)
		copy(seeded[seedAt+1:], series[seedAt+1:])
	}
	return ewmAdjustFalse(seeded, 1.0/float64(period))
}

func CalculateTrueRange(high, low, close []float64) []float64 {
	n := len(high)
	tr := nanSlice(n)
	for i := 1; i < n; i++ {
		tr[i] = math.Max(high[i]-low[i], math.Max(math.Abs(high[i]-close[i-1]), math.Abs(low[i]-close[i-1])))
	}
	return tr
}

func IsBelow(s []float64, thr float64) []bool {
	out := make([]bool, len(s))
	for i, v := range s {
		out[i] = v < thr
	}
	return out
}

func IsAbove(s []float64, thr float64) []bool {
	out := make([]bool, len(s))
	for i, v := range s {
		out[i] = v > thr
	}
	return out
}

func TurnUp(s []float64, thr float64) []bool {
	out := make([]bool, len(s))
	for i := 1; i < len(s); i++ {
		out[i] = s[i] < thr && s[i] > s[i-1]
	}
	return out
}

func TurnDown(s []float64, thr float64) []bool {
	out := make([]bool, len(s))
	for i := 1; i < len(s); i++ {
		out[i] = s[i] > thr && s[i] < s[i-1]
	}
	return out
}

func cross(a, b []float64, op func(x, y float64) bool) []bool {
	out := make([]bool, len(a))
	for i := 1; i < len(a); i++ {
		out[i] = op(a[i], b[i]) && !op(a[i-1], b[i-1])
	}
	return out
}

func gt(x, y float64) bool { return x > y }
func lt(x, y float64) bool { return x < y }

func broadcast(n int, v float64) []float64 {
	out := make([]float64, n)
	for i := range out {
		out[i] = v
	}
	return out
}

func CrossAbove(s1, s2 []float64) []bool { return cross(s1, s2, gt) }
func CrossBelow(s1, s2 []float64) []bool { return cross(s1, s2, lt) }
func CrossAboveScalar(s1 []float64, t float64) []bool {
	return cross(s1, broadcast(len(s1), t), gt)
}
func CrossBelowScalar(s1 []float64, t float64) []bool {
	return cross(s1, broadcast(len(s1), t), lt)
}
