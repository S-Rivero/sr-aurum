package helpers

import "testing"

func TestT3ApplyEWM(t *testing.T) {
	g := loadGolden(t)
	for _, c := range g.EWM {
		c := c
		t.Run(c.Name, func(t *testing.T) {
			got := ApplyEWM(toF(c.Values), c.Period, c.Wilder)
			eqF(t, got, c.Expected)
		})
	}
}

func TestT3ApplyWilderSum(t *testing.T) {
	g := loadGolden(t)
	for _, c := range g.WilderSum {
		c := c
		t.Run(c.Name, func(t *testing.T) {
			got := ApplyWilderSum(toF(c.Values), c.Period)
			eqF(t, got, c.Expected)
		})
	}
}

// No muta la entrada (el original es funcional).
func TestT3NoMutation(t *testing.T) {
	in := []float64{1, 2, 3, 4, 5, 6, 7, 8}
	cp := append([]float64(nil), in...)
	_ = ApplyEWM(in, 3, false)
	_ = ApplyWilderSum(in, 3)
	for i := range in {
		if in[i] != cp[i] {
			t.Fatalf("la entrada fue mutada en [%d]", i)
		}
	}
}
