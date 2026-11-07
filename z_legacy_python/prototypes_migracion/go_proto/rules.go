package main

import (
	"math"
)

// ApplyEWM replica `sr_aurum.rules._helpers._apply_ewm`:
// Sembrado con SMA de los primeros `period` valores validos (no NaN), salteando NaNs iniciales.
func ApplyEWM(values []float64, period int, wilder bool) []float64 {
	n := len(values)
	out := make([]float64, n)
	for i := range out {
		out[i] = math.NaN()
	}
	if period <= 0 || n < period {
		return out
	}

	// Buscar los primeros `period` valores validos (no NaN)
	validCount := 0
	seedAt := -1
	sum := 0.0
	for i, v := range values {
		if !math.IsNaN(v) {
			sum += v
			validCount++
			if validCount == period {
				seedAt = i
				break
			}
		}
	}
	if seedAt == -1 {
		return out
	}

	var alpha float64
	if wilder {
		alpha = 1.0 / float64(period)
	} else {
		alpha = 2.0 / float64(period+1)
	}

	prev := sum / float64(period)
	out[seedAt] = prev
	for i := seedAt + 1; i < n; i++ {
		v := values[i]
		if math.IsNaN(v) {
			out[i] = prev
			continue
		}
		prev = alpha*v + (1.0-alpha)*prev
		out[i] = prev
	}
	return out
}

// CalcEMA replica `sr_aurum.rules._ema._calc_ema`.
func CalcEMA(close []float64, period int) []float64 {
	return ApplyEWM(close, period, false)
}

// CalcRSI replica `sr_aurum.rules._rsi._calc_rsi` (Wilder + manejo exacto de avg_loss == 0 y serie plana).
func CalcRSI(close []float64, period int) []float64 {
	n := len(close)
	out := make([]float64, n)
	for i := range out {
		out[i] = math.NaN()
	}
	if n == 0 {
		return out
	}

	gain := make([]float64, n)
	loss := make([]float64, n)
	gain[0] = math.NaN()
	loss[0] = math.NaN()

	for i := 1; i < n; i++ {
		d := close[i] - close[i-1]
		if math.IsNaN(d) {
			gain[i] = math.NaN()
			loss[i] = math.NaN()
		} else if d > 0 {
			gain[i] = d
			loss[i] = 0.0
		} else if d < 0 {
			gain[i] = 0.0
			loss[i] = -d
		} else {
			gain[i] = 0.0
			loss[i] = 0.0
		}
	}

	avgGain := ApplyEWM(gain, period, true)
	avgLoss := ApplyEWM(loss, period, true)

	for i := 0; i < n; i++ {
		ag := avgGain[i]
		al := avgLoss[i]
		if math.IsNaN(ag) || math.IsNaN(al) {
			continue
		}
		if al > 0 {
			rs := ag / al
			out[i] = 100.0 - (100.0 / (1.0 + rs))
		} else if al == 0 && ag > 0 {
			out[i] = 100.0
		}
		// Serie plana (ag == 0 && al == 0): queda NaN a proposito.
	}
	return out
}

// CrossAbove replica `sr_aurum.rules._helpers.cross_above`:
// `(s1[i] > s2[i]) && !(s1[i-1] > s2[i-1])` (en IEEE 754, NaN > x es false).
func CrossAbove(s1, s2 []float64) []bool {
	n := len(s1)
	out := make([]bool, n)
	for i := 1; i < n; i++ {
		out[i] = (s1[i] > s2[i]) && !(s1[i-1] > s2[i-1])
	}
	return out
}

// IsBelow replica `sr_aurum.rules._helpers.is_below`.
func IsBelow(s []float64, threshold float64) []bool {
	out := make([]bool, len(s))
	for i, v := range s {
		out[i] = !math.IsNaN(v) && v < threshold
	}
	return out
}

// AlignToBase replica `sr_aurum.rules.rule_classes._align_to_base`:
// La vela superior etiquetada L cierra en L + tfDurMs y recien se ve en baseIndex >= L + tfDurMs (ffill).
func AlignToBase(series []bool, htfIndexMs []int64, baseIndexMs []int64, tfDurMs int64) []bool {
	out := make([]bool, len(baseIndexMs))
	if len(series) == 0 || len(baseIndexMs) == 0 {
		return out
	}
	j := -1
	for i, tBase := range baseIndexMs {
		for j+1 < len(htfIndexMs) && (htfIndexMs[j+1]+tfDurMs) <= tBase {
			j++
		}
		if j >= 0 {
			out[i] = series[j]
		}
	}
	return out
}

// Frame agrupa las series de un timeframe en memoria.
type Frame struct {
	IndexMs    []int64
	TfDurMs    int64
	Close      []float64
	Indicators map[string][]float64
}

// Rule es el nodo polimorfico del arbol de reglas (`sr_aurum.rules.rule_classes.Rule`).
type RuleNode interface {
	Evaluate(dfs map[string]*Frame, baseTF string) []bool
}

type AndRule struct {
	Children []RuleNode
}

func (r AndRule) Evaluate(dfs map[string]*Frame, baseTF string) []bool {
	n := len(dfs[baseTF].IndexMs)
	out := make([]bool, n)
	if len(r.Children) == 0 {
		return out
	}
	first := r.Children[0].Evaluate(dfs, baseTF)
	copy(out, first)
	for _, c := range r.Children[1:] {
		ev := c.Evaluate(dfs, baseTF)
		for i := range out {
			out[i] = out[i] && ev[i]
		}
	}
	return out
}

type OrRule struct {
	Children []RuleNode
}

func (r OrRule) Evaluate(dfs map[string]*Frame, baseTF string) []bool {
	n := len(dfs[baseTF].IndexMs)
	out := make([]bool, n)
	for _, c := range r.Children {
		ev := c.Evaluate(dfs, baseTF)
		for i := range out {
			out[i] = out[i] || ev[i]
		}
	}
	return out
}

type RsiOversoldRule struct {
	Timeframe string
	Col       string
	Threshold float64
}

func (r RsiOversoldRule) Evaluate(dfs map[string]*Frame, baseTF string) []bool {
	f := dfs[r.Timeframe]
	raw := IsBelow(f.Indicators[r.Col], r.Threshold)
	if r.Timeframe == baseTF {
		return raw
	}
	return AlignToBase(raw, f.IndexMs, dfs[baseTF].IndexMs, f.TfDurMs)
}

type EmaCrossUpRule struct {
	Timeframe string
	ColFast   string
	ColSlow   string
}

func (r EmaCrossUpRule) Evaluate(dfs map[string]*Frame, baseTF string) []bool {
	f := dfs[r.Timeframe]
	raw := CrossAbove(f.Indicators[r.ColFast], f.Indicators[r.ColSlow])
	if r.Timeframe == baseTF {
		return raw
	}
	return AlignToBase(raw, f.IndexMs, dfs[baseTF].IndexMs, f.TfDurMs)
}
