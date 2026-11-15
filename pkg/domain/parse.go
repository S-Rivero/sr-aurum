package domain

import (
	"fmt"
	"math"
	"strings"
)

// ParseFixedDecimal parsea una cadena decimal exacta a entero fijo 1e-8 mediante aritmética entera pura (sin float64).
// Rechaza espacios, signo '+', notación científica, puntos huérfanos, más de 8 decimales, overflow fuera de [-math.MaxInt64, math.MaxInt64] y negativos si allowNegative es false.
func ParseFixedDecimal(s string, allowNegative bool) (int64, error) {
	if s == "" {
		return 0, fmt.Errorf("decimal inválido '': cadena vacía")
	}

	neg := false
	work := s
	if work[0] == '-' {
		if !allowNegative {
			return 0, fmt.Errorf("decimal inválido '%s': no se permiten valores negativos", s)
		}
		neg = true
		work = work[1:]
		if work == "" {
			return 0, fmt.Errorf("decimal inválido '%s': faltan dígitos luego del signo '-'", s)
		}
	}

	intPart := work
	fracPart := ""
	if dot := strings.IndexByte(work, '.'); dot >= 0 {
		intPart = work[:dot]
		fracPart = work[dot+1:]
		if intPart == "" || fracPart == "" {
			return 0, fmt.Errorf("decimal inválido '%s': punto decimal sin parte entera o fraccionaria", s)
		}
		if strings.IndexByte(fracPart, '.') >= 0 {
			return 0, fmt.Errorf("decimal inválido '%s': múltiples puntos decimales", s)
		}
	}

	if len(fracPart) > 8 {
		return 0, fmt.Errorf("decimal inválido '%s': supera la precisión máxima de 8 decimales", s)
	}

	var intVal int64
	for i := 0; i < len(intPart); i++ {
		c := intPart[i]
		if c < '0' || c > '9' {
			return 0, fmt.Errorf("decimal inválido '%s': carácter no numérico '%c'", s, c)
		}
		d := int64(c - '0')
		if intVal > (math.MaxInt64-d)/10 {
			return 0, fmt.Errorf("decimal inválido '%s': desborde de int64 en parte entera", s)
		}
		intVal = intVal*10 + d
	}

	if intVal > math.MaxInt64/Scale {
		return 0, fmt.Errorf("decimal inválido '%s': desborde de int64 al escalar a 1e-8", s)
	}
	scaledInt := intVal * Scale

	var fracVal int64
	for i := 0; i < 8; i++ {
		fracVal *= 10
		if i < len(fracPart) {
			c := fracPart[i]
			if c < '0' || c > '9' {
				return 0, fmt.Errorf("decimal inválido '%s': carácter no numérico '%c' en decimales", s, c)
			}
			fracVal += int64(c - '0')
		}
	}

	if scaledInt > math.MaxInt64-fracVal {
		return 0, fmt.Errorf("decimal inválido '%s': desborde de rango válido [-math.MaxInt64, math.MaxInt64]", s)
	}

	raw := scaledInt + fracVal
	if neg {
		return -raw, nil
	}
	return raw, nil
}

// ParsePrice parsea una cadena decimal no negativa a Price en escala fija 1e-8 sin usar float64.
func ParsePrice(s string) (Price, error) {
	raw, err := ParseFixedDecimal(s, false)
	if err != nil {
		return 0, err
	}
	return PriceFromRaw(raw), nil
}

// ParseQty parsea una cadena decimal no negativa a Qty en escala fija 1e-8 sin usar float64.
func ParseQty(s string) (Qty, error) {
	raw, err := ParseFixedDecimal(s, false)
	if err != nil {
		return 0, err
	}
	return QtyFromRaw(raw), nil
}

// ParseAmount parsea una cadena decimal no negativa a Amount en escala fija 1e-8 sin usar float64.
func ParseAmount(s string) (Amount, error) {
	raw, err := ParseFixedDecimal(s, false)
	if err != nil {
		return 0, err
	}
	return AmountFromRaw(raw), nil
}

// ParseRate parsea una cadena decimal (con signo permitido) a Rate en escala fija 1e-8 sin usar float64.
func ParseRate(s string) (Rate, error) {
	raw, err := ParseFixedDecimal(s, true)
	if err != nil {
		return 0, err
	}
	return RateFromRaw(raw), nil
}
