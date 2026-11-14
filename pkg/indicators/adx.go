package indicators

import (
	"math"
)

// ADX calcula el Average Directional Index (+DI, -DI y ADX de Wilder) para una serie (high, low, close).
func ADX(high, low, close []float64, period int) ADXResult {
	return ADXInto(nil, nil, nil, high, low, close, period)
}

// ADXInto calcula +DI, -DI y ADX reutilizando los buffers dstPlusDI, dstMinusDI y dstADX sin alocaciones internas
// (diOffset = period, adxOffset = 2*period-1).
func ADXInto(dstPlusDI, dstMinusDI, dstADX, high, low, close []float64, period int) ADXResult {
	if period <= 0 || len(close) == 0 || len(high) != len(close) || len(low) != len(close) {
		return ADXResult{}
	}

	n := len(close)
	diOffset := period
	adxOffset := 2*period - 1

	pdi := PrepareBuffer(dstPlusDI, n, diOffset)
	mdi := PrepareBuffer(dstMinusDI, n, diOffset)
	adx := PrepareBuffer(dstADX, n, adxOffset)

	if n <= adxOffset {
		return ADXResult{
			PlusDI:  IndicatorResult{Values: pdi, Offset: diOffset},
			MinusDI: IndicatorResult{Values: mdi, Offset: diOffset},
			ADX:     IndicatorResult{Values: adx, Offset: adxOffset},
		}
	}

	pf := float64(period)
	var smoothTR, smoothPDM, smoothMDM float64

	// Semilla inicial de Wilder: suma de TR, +DM y -DM sobre barras [1..period]
	for i := 1; i <= period; i++ {
		upMove := high[i] - high[i-1]
		downMove := low[i-1] - low[i]
		var plusDM, minusDM float64
		if upMove > downMove && upMove > 0 {
			plusDM = upMove
		}
		if downMove > upMove && downMove > 0 {
			minusDM = downMove
		}
		tr := math.Max(high[i]-low[i], math.Max(math.Abs(high[i]-close[i-1]), math.Abs(low[i]-close[i-1])))
		smoothTR += tr
		smoothPDM += plusDM
		smoothMDM += minusDM
	}

	var sumDX float64

	for i := period; i < n; i++ {
		if i > period {
			upMove := high[i] - high[i-1]
			downMove := low[i-1] - low[i]
			var plusDM, minusDM float64
			if upMove > downMove && upMove > 0 {
				plusDM = upMove
			}
			if downMove > upMove && downMove > 0 {
				minusDM = downMove
			}
			tr := math.Max(high[i]-low[i], math.Max(math.Abs(high[i]-close[i-1]), math.Abs(low[i]-close[i-1])))

			smoothTR = smoothTR - smoothTR/pf + tr
			smoothPDM = smoothPDM - smoothPDM/pf + plusDM
			smoothMDM = smoothMDM - smoothMDM/pf + minusDM
		}

		if smoothTR == 0 {
			pdi[i] = 0
			mdi[i] = 0
		} else {
			pdi[i] = 100.0 * smoothPDM / smoothTR
			mdi[i] = 100.0 * smoothMDM / smoothTR
		}

		var dx float64
		diSum := pdi[i] + mdi[i]
		if diSum != 0 {
			dx = 100.0 * math.Abs(pdi[i]-mdi[i]) / diSum
		}

		if i < adxOffset {
			sumDX += dx
		} else if i == adxOffset {
			sumDX += dx
			adx[i] = sumDX / pf
		} else {
			adx[i] = (adx[i-1]*(pf-1.0) + dx) / pf
		}
	}

	return ADXResult{
		PlusDI:  IndicatorResult{Values: pdi, Offset: diOffset},
		MinusDI: IndicatorResult{Values: mdi, Offset: diOffset},
		ADX:     IndicatorResult{Values: adx, Offset: adxOffset},
	}
}
