package helpers

import "testing"

func TestT1Predicates(t *testing.T) {
	g := loadGolden(t)
	for _, c := range g.Predicates {
		c := c
		t.Run(c.Name, func(t *testing.T) {
			s := toF(c.Series)
			var got []bool
			switch c.Fn {
			case "is_below":
				got = IsBelow(s, c.Threshold)
			case "is_above":
				got = IsAbove(s, c.Threshold)
			case "turn_up":
				got = TurnUp(s, c.Threshold)
			case "turn_down":
				got = TurnDown(s, c.Threshold)
			default:
				t.Fatalf("fn desconocida %s", c.Fn)
			}
			eqB(t, got, c.Expected)
		})
	}
}

func TestT1Cross(t *testing.T) {
	g := loadGolden(t)
	for _, c := range g.Cross {
		c := c
		t.Run(c.Name, func(t *testing.T) {
			s1 := toF(c.S1)
			var got []bool
			switch {
			case c.Scalar != nil && c.Fn == "cross_above":
				got = CrossAboveScalar(s1, *c.Scalar)
			case c.Scalar != nil && c.Fn == "cross_below":
				got = CrossBelowScalar(s1, *c.Scalar)
			case c.Fn == "cross_above":
				got = CrossAbove(s1, toF(c.S2))
			case c.Fn == "cross_below":
				got = CrossBelow(s1, toF(c.S2))
			default:
				t.Fatalf("fn desconocida %s", c.Fn)
			}
			eqB(t, got, c.Expected)
		})
	}
}
