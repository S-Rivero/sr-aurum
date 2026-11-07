package helpers

import (
	"encoding/json"
	"math"
	"os"
	"testing"
)

// nf es un float64 nullable: null en el JSON == NaN en Go.
type nf = *float64

type golden struct {
	EWM []struct {
		Name     string `json:"name"`
		Values   []nf   `json:"values"`
		Period   int    `json:"period"`
		Wilder   bool   `json:"wilder"`
		Expected []nf   `json:"expected"`
		Hard     bool   `json:"hard"`
	} `json:"ewm"`
	WilderSum []struct {
		Name     string `json:"name"`
		Values   []nf   `json:"values"`
		Period   int    `json:"period"`
		Expected []nf   `json:"expected"`
		Hard     bool   `json:"hard"`
	} `json:"wilder_sum"`
	TrueRange []struct {
		Name     string `json:"name"`
		High     []nf   `json:"high"`
		Low      []nf   `json:"low"`
		Close    []nf   `json:"close"`
		Expected []nf   `json:"expected"`
	} `json:"true_range"`
	Predicates []struct {
		Name      string  `json:"name"`
		Fn        string  `json:"fn"`
		Series    []nf    `json:"series"`
		Threshold float64 `json:"threshold"`
		Expected  []bool  `json:"expected"`
	} `json:"predicates"`
	Cross []struct {
		Name     string `json:"name"`
		Fn       string `json:"fn"`
		S1       []nf   `json:"s1"`
		S2       []nf   `json:"s2"`
		Scalar   nf     `json:"scalar"`
		Expected []bool `json:"expected"`
	} `json:"cross"`
}

func loadGolden(t *testing.T) *golden {
	t.Helper()
	raw, err := os.ReadFile("testdata/golden.json")
	if err != nil {
		t.Fatalf("no se pudo leer golden.json: %v", err)
	}
	var g golden
	if err := json.Unmarshal(raw, &g); err != nil {
		t.Fatalf("golden.json invalido: %v", err)
	}
	return &g
}

func toF(in []nf) []float64 {
	out := make([]float64, len(in))
	for i, p := range in {
		if p == nil {
			out[i] = math.NaN()
		} else {
			out[i] = *p
		}
	}
	return out
}

func eqF(t *testing.T, got []float64, want []nf) {
	t.Helper()
	if len(got) != len(want) {
		t.Fatalf("largo distinto: got %d, want %d", len(got), len(want))
	}
	for i, w := range want {
		g := got[i]
		if w == nil {
			if !math.IsNaN(g) {
				t.Fatalf("[%d] got %v, want NaN", i, g)
			}
			continue
		}
		if math.IsNaN(g) || math.Abs(g-*w) > 1e-9*math.Max(1, math.Abs(*w)) {
			t.Fatalf("[%d] got %v, want %v", i, g, *w)
		}
	}
}

func eqB(t *testing.T, got []bool, want []bool) {
	t.Helper()
	if len(got) != len(want) {
		t.Fatalf("largo distinto: got %d, want %d", len(got), len(want))
	}
	for i := range want {
		if got[i] != want[i] {
			t.Fatalf("[%d] got %v, want %v", i, got[i], want[i])
		}
	}
}
