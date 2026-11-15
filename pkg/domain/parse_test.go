package domain

import (
	"math"
	"testing"
)

func TestParseFixedDecimalValid(t *testing.T) {
	cases := []struct {
		name          string
		input         string
		allowNegative bool
		want          int64
	}{
		{name: "cero", input: "0", allowNegative: false, want: 0},
		{name: "cero con decimales", input: "0.00000000", allowNegative: false, want: 0},
		{name: "un satoshi", input: "0.00000001", allowNegative: false, want: 1},
		{name: "entero grande y 8 decimales", input: "100000.12345678", allowNegative: false, want: 10000012345678},
		{name: "negativo permitido", input: "-0.0005", allowNegative: true, want: -50_000},
		{name: "cero negativo con allowNegative", input: "-0", allowNegative: true, want: 0},
		{name: "max int64 positivo", input: "92233720368.54775807", allowNegative: false, want: math.MaxInt64},
		{name: "max int64 negativo simétrico", input: "-92233720368.54775807", allowNegative: true, want: -math.MaxInt64},
	}

	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			got, err := ParseFixedDecimal(tc.input, tc.allowNegative)
			if err != nil {
				t.Fatalf("ParseFixedDecimal(%q, %v) falló inesperadamente: %v", tc.input, tc.allowNegative, err)
			}
			if got != tc.want {
				t.Fatalf("ParseFixedDecimal(%q, %v) = %d, esperado %d", tc.input, tc.allowNegative, got, tc.want)
			}
		})
	}
}

func TestParseFixedDecimalRejectsInvalidInputs(t *testing.T) {
	cases := []struct {
		name          string
		input         string
		allowNegative bool
	}{
		{name: "vacio", input: "", allowNegative: false},
		{name: "espacio izquierda", input: " 10", allowNegative: false},
		{name: "espacio derecha", input: "10 ", allowNegative: false},
		{name: "espacio interno", input: "1 0", allowNegative: false},
		{name: "mas de 8 decimales", input: "0.000000001", allowNegative: false},
		{name: "negativo rechazado", input: "-0.0005", allowNegative: false},
		{name: "menos cero rechazado", input: "-0", allowNegative: false},
		{name: "menos cero decimal rechazado", input: "-0.00000000", allowNegative: false},
		{name: "solo punto", input: ".", allowNegative: false},
		{name: "menos punto", input: "-.", allowNegative: true},
		{name: "solo signo menos", input: "-", allowNegative: true},
		{name: "punto inicial sin entero", input: ".5", allowNegative: false},
		{name: "punto final sin decimales", input: "5.", allowNegative: false},
		{name: "doble punto", input: "1.2.3", allowNegative: false},
		{name: "signo mas entero", input: "+10", allowNegative: false},
		{name: "signo mas decimal", input: "+0.5", allowNegative: true},
		{name: "notacion cientifica minuscula", input: "1e-5", allowNegative: false},
		{name: "notacion cientifica mayuscula", input: "1E5", allowNegative: false},
		{name: "coma decimal", input: "1,05", allowNegative: false},
		{name: "NaN", input: "NaN", allowNegative: true},
		{name: "Inf", input: "Inf", allowNegative: true},
		{name: "overflow positivo por 1 satoshi", input: "92233720368.54775808", allowNegative: false},
		{name: "overflow math.MinInt64 rechazado", input: "-92233720368.54775808", allowNegative: true},
		{name: "overflow entero puro", input: "92233720369", allowNegative: false},
		{name: "overflow masivo", input: "99999999999999999999999", allowNegative: false},
	}

	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			if got, err := ParseFixedDecimal(tc.input, tc.allowNegative); err == nil {
				t.Fatalf("ParseFixedDecimal(%q, %v) debía fallar pero retornó %d", tc.input, tc.allowNegative, got)
			}
		})
	}
}

func TestTypedDecimalParsers(t *testing.T) {
	p, err := ParsePrice("65432.10")
	if err != nil || p != PriceFromRaw(65432_10000000) {
		t.Fatalf("ParsePrice inesperado: %v, err=%v", p, err)
	}
	if _, err := ParsePrice("-1.0"); err == nil {
		t.Fatal("ParsePrice debía rechazar negativos")
	}

	q, err := ParseQty("0.00001")
	if err != nil || q != QtyFromRaw(1000) {
		t.Fatalf("ParseQty inesperado: %v, err=%v", q, err)
	}
	if _, err := ParseQty("-0.00001"); err == nil {
		t.Fatal("ParseQty debía rechazar negativos")
	}

	a, err := ParseAmount("1000.00")
	if err != nil || a != AmountFromRaw(1000_00000000) {
		t.Fatalf("ParseAmount inesperado: %v, err=%v", a, err)
	}
	if _, err := ParseAmount("-100"); err == nil {
		t.Fatal("ParseAmount debía rechazar negativos")
	}

	r, err := ParseRate("-0.0005")
	if err != nil || r != RateFromRaw(-50_000) {
		t.Fatalf("ParseRate inesperado: %v, err=%v", r, err)
	}
}
