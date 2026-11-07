package helpers

import "testing"

func TestT2TrueRange(t *testing.T) {
	g := loadGolden(t)
	for _, c := range g.TrueRange {
		c := c
		t.Run(c.Name, func(t *testing.T) {
			got := CalculateTrueRange(toF(c.High), toF(c.Low), toF(c.Close))
			eqF(t, got, c.Expected)
		})
	}
}
