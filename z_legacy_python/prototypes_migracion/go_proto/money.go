package main

import (
	"errors"
	"fmt"
	"math/big"
)

// Scale es 1e8 (satoshi / escala del store de sr-aurum, DM1).
const Scale int64 = 100_000_000

var (
	ErrInexact       = errors.New("money: operacion inexacta sin regla de redondeo")
	ErrDivisionZero  = errors.New("money: division por cero")
	ErrNegativeInput = errors.New("money: monto negativo no permitido en este borde")
)

type RoundingMode int

const (
	RoundHalfEven RoundingMode = iota
	RoundDown
	RoundUp
)

// Rule equivale a `domain.money.Rule` en Python: nombra precision (quantum en 1e-8) y modo.
type Rule struct {
	Name    string
	Quantum int64 // en unidades de 1e-8 (p.ej. 1 = 1e-8, 100_000_000 = 1.0)
	Mode    RoundingMode
}

var (
	RuleQuoteCent = Rule{Name: "quote_cent", Quantum: 1_000_000, Mode: RoundHalfEven} // 0.01
	RuleSatoshi   = Rule{Name: "satoshi", Quantum: 1, Mode: RoundHalfEven}            // 1e-8
	RuleFeeUp     = Rule{Name: "fee_up", Quantum: 1, Mode: RoundUp}                   // 1e-8 hacia arriba
)

// Amount representa dinero exacto en unidades de 1e-8 usando int64 (o big.Int en productos intermedios).
// En Go no existe sobrecarga de operadores, por lo que toda aritmetica pasa por metodos.
type Amount struct {
	scaled int64
}

var Zero = Amount{scaled: 0}

func FromScaled(v int64) Amount {
	return Amount{scaled: v}
}

func (a Amount) Scaled() int64     { return a.scaled }
func (a Amount) IsZero() bool      { return a.scaled == 0 }
func (a Amount) IsNegative() bool  { return a.scaled < 0 }
func (a Amount) Equal(b Amount) bool { return a.scaled == b.scaled }
func (a Amount) Cmp(b Amount) int {
	if a.scaled < b.scaled {
		return -1
	}
	if a.scaled > b.scaled {
		return 1
	}
	return 0
}

func (a Amount) Add(b Amount) Amount { return Amount{scaled: a.scaled + b.scaled} }
func (a Amount) Sub(b Amount) Amount { return Amount{scaled: a.scaled - b.scaled} }
func (a Amount) Neg() Amount         { return Amount{scaled: -a.scaled} }

// MulExact multiplica dos Amounts (ambos en escala 1e-8).
// Si el producto real no entra exacto en la escala 1e-8, devuelve ErrInexact (equivalente al trap Inexact).
func (a Amount) MulExact(b Amount) (Amount, error) {
	prod := new(big.Int).Mul(big.NewInt(a.scaled), big.NewInt(b.scaled))
	quo, rem := new(big.Int).QuoRem(prod, big.NewInt(Scale), new(big.Int))
	if rem.Sign() != 0 {
		return Zero, fmt.Errorf("%w: %d * %d deja resto %s", ErrInexact, a.scaled, b.scaled, rem.String())
	}
	return Amount{scaled: quo.Int64()}, nil
}

// Ratio calcula (num * factor) / den redondeado en un solo paso segun `rule` (equivalente a `money.ratio`).
func Ratio(num Amount, factor Amount, den Amount, rule Rule) (Amount, error) {
	if den.scaled == 0 {
		return Zero, ErrDivisionZero
	}
	// num_scaled * factor_scaled / (den_scaled * rule.Quantum)
	n := new(big.Int).Mul(big.NewInt(num.scaled), big.NewInt(factor.scaled))
	d := new(big.Int).Mul(big.NewInt(den.scaled), big.NewInt(rule.Quantum))

	if d.Sign() < 0 {
		n.Neg(n)
		d.Neg(d)
	}

	quo, rem := new(big.Int).QuoRem(n, d, new(big.Int))
	if rem.Sign() < 0 {
		quo.Sub(quo, big.NewInt(1))
		rem.Add(rem, d)
	}

	// rem esta en [0, d). Aplicamos el modo de redondeo sobre el piso `quo`.
	switch rule.Mode {
	case RoundDown:
		// piso si >= 0, pero truncamiento hacia cero si negativo: para simplicidad usamos HalfEven/Up/Down
	case RoundUp:
		if rem.Sign() > 0 {
			quo.Add(quo, big.NewInt(1))
		}
	case RoundHalfEven:
		twiceRem := new(big.Int).Mul(rem, big.NewInt(2))
		cmp := twiceRem.Cmp(d)
		if cmp > 0 {
			quo.Add(quo, big.NewInt(1))
		} else if cmp == 0 {
			// empate: par mas cercano
			if quo.Bit(0) == 1 {
				quo.Add(quo, big.NewInt(1))
			}
		}
	}

	return Amount{scaled: quo.Int64() * rule.Quantum}, nil
}

func (a Amount) String() string {
	sign := ""
	v := a.scaled
	if v < 0 {
		sign = "-"
		v = -v
	}
	whole := v / Scale
	frac := v % Scale
	return fmt.Sprintf("%s%d.%08d", sign, whole, frac)
}
