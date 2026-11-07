package main

import (
	"encoding/json"
	"math/rand"
	"os"
	"time"
)

type BenchReport struct {
	Language          string  `json:"language"`
	Candles1h         int     `json:"candles_1h"`
	Candles4h         int     `json:"candles_4h"`
	SignalsCount      int     `json:"signals_count"`
	LedgerEvents      int     `json:"ledger_events"`
	SignalsMs         float64 `json:"signals_ms"`
	LedgerMs          float64 `json:"ledger_ms"`
	TotalMs           float64 `json:"total_ms"`
	FinalCash         string  `json:"final_cash"`
	FirstEma21At20    float64 `json:"first_ema21_at_20"`
	FirstRsi14At14    float64 `json:"first_rsi14_at_14"`
}

func generateDataset(n1h int) (*Frame, *Frame) {
	rng := rand.New(rand.NewSource(1337))
	idx1h := make([]int64, n1h)
	close1h := make([]float64, n1h)

	n4h := n1h / 4
	idx4h := make([]int64, n4h)
	close4h := make([]float64, n4h)

	price := 30000.0
	for i := 0; i < n1h; i++ {
		// Generador deterministico simple (LCG) para compartir exactamente los mismos precios con Python si se desea
		step := float64((i*1103515245+12345)&0x7fffffff)/float64(0x7fffffff) - 0.4995
		_ = rng
		price = price * (1.0 + step*0.004)
		idx1h[i] = int64(i) * 3600_000
		close1h[i] = price
		if i%4 == 3 {
			j := i / 4
			idx4h[j] = int64(j) * 4 * 3600_000
			close4h[j] = price
		}
	}

	f1h := &Frame{
		IndexMs:    idx1h,
		TfDurMs:    3600_000,
		Close:      close1h,
		Indicators: make(map[string][]float64),
	}
	f4h := &Frame{
		IndexMs:    idx4h,
		TfDurMs:    4 * 3600_000,
		Close:      close4h,
		Indicators: make(map[string][]float64),
	}
	return f1h, f4h
}

func main() {
	const n1h = 100_000
	f1h, f4h := generateDataset(n1h)

	// 1. Benchmark del pipeline de indicadores + arbol de reglas MTF
	t0 := time.Now()
	f1h.Indicators["rsi_14"] = CalcRSI(f1h.Close, 14)
	f1h.Indicators["ema_21"] = CalcEMA(f1h.Close, 21)
	f4h.Indicators["ema_9"] = CalcEMA(f4h.Close, 9)
	f4h.Indicators["ema_21"] = CalcEMA(f4h.Close, 21)

	dfs := map[string]*Frame{"1h": f1h, "4h": f4h}
	tree := AndRule{
		Children: []RuleNode{
			RsiOversoldRule{Timeframe: "1h", Col: "rsi_14", Threshold: 45.0},
			EmaCrossUpRule{Timeframe: "4h", ColFast: "ema_9", ColSlow: "ema_21"},
		},
	}
	signals := tree.Evaluate(dfs, "1h")
	signalsElapsed := time.Since(t0)

	sigCount := 0
	for _, s := range signals {
		if s {
			sigCount++
		}
	}

	// 2. Benchmark del bucle contable (Ledger + Money exacto + chequeo de invariantes en cada evento)
	t1 := time.Now()
	ledger := NewLedger()
	if err := ledger.ApplyDeposit(FromScaled(100_000 * Scale)); err != nil {
		panic(err)
	}

	feeRate := FromScaled(100_000) // 0.001 (0.1%)
	one := FromScaled(Scale)

	for i := 0; i < n1h-1; i++ {
		// Usamos un disparo cada 20 velas o por senal para ejercitar miles de round-trips en el Ledger
		trigger := signals[i] || (i > 400 && i%25 == 0)
		if !ledger.Pos.IsOpen && trigger {
			notional := FromScaled(int64(f1h.Close[i+1]*100) * (Scale / 100))
			margin, err := Ratio(notional, FromScaled(10_000_000), one, RuleQuoteCent) // 10%
			if err != nil {
				panic(err)
			}
			fee, err := Ratio(notional, feeRate, one, RuleFeeUp)
			if err != nil {
				panic(err)
			}
			if ledger.Cash.Cmp(margin.Add(fee)) >= 0 {
				if err := ledger.ApplyOpen(1, one, notional, margin, fee); err != nil {
					panic(err)
				}
			}
		} else if ledger.Pos.IsOpen {
			if i%8 == 0 {
				// Evento de funding cada 8 horas
				if err := ledger.ApplyFunding(FromScaled(1_000)); err != nil {
					panic(err)
				}
			}
			if i%10 == 0 {
				exitNotional := FromScaled(int64(f1h.Close[i+1]*100) * (Scale / 100))
				fee, err := Ratio(exitNotional, feeRate, one, RuleFeeUp)
				if err != nil {
					panic(err)
				}
				if err := ledger.ApplyClose(exitNotional, fee); err != nil {
					panic(err)
				}
			}
		}
	}
	ledgerElapsed := time.Since(t1)

	rep := BenchReport{
		Language:       "Go 1.23",
		Candles1h:      n1h,
		Candles4h:      len(f4h.Close),
		SignalsCount:   sigCount,
		LedgerEvents:   ledger.Events,
		SignalsMs:      float64(signalsElapsed.Microseconds()) / 1000.0,
		LedgerMs:       float64(ledgerElapsed.Microseconds()) / 1000.0,
		TotalMs:        float64((signalsElapsed + ledgerElapsed).Microseconds()) / 1000.0,
		FinalCash:      ledger.Cash.String(),
		FirstEma21At20: f1h.Indicators["ema_21"][20],
		FirstRsi14At14: f1h.Indicators["rsi_14"][14],
	}

	enc := json.NewEncoder(os.Stdout)
	enc.SetIndent("", "  ")
	_ = enc.Encode(rep)
}
