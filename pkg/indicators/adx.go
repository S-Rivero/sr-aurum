package indicators

import (
	"math"
)

func ADX(high, low, close []float64, period int) ADXResult {
	return ADXInto(nil, nil, nil, high, low, close, period)
}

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

	var smoothTR, smoothPDM, smoothMDM float64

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

	for i := period; i < n; i++ {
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

		smoothTR = smoothTR - smoothTR/float64(period) + tr
		smoothPDM = smoothPDM - smoothPDM/float64(period) + plusDM
		smoothMDM = smoothMDM - smoothMDM/float64(period) + minusDM

		if smoothTR == 0 {
			pdi[i] = 0
			mdi[i] = 0
		} else {
			pdi[i] = 100.0 * smoothPDM / smoothTR
			mdi[i] = 100.0 * smoothMDM / smoothTR
		}

		var dx float64
		if pdi[i]+mdi[i] == 0 {
			dx = 0
		} else {
			dx = 100.0 * math.Abs(pdi[i]-mdi[i]) / (pdi[i] + mdi[i])
		}

		if i >= adxOffset {
			if i == adxOffset {
				var sumDX float64
				for j := period; j <= i; j++ {
					sumDX += dx
				}
				adx[i] = sumDX / float64(period)
			} else {
				adx[i] = (adx[i-1]*float64(period-1) + dx) / float64(period)
			}
		}
	}

	return ADXResult{
		PlusDI:  IndicatorResult{Values: pdi, Offset: diOffset},
		MinusDI: IndicatorResult{Values: mdi, Offset: diOffset},
		ADX:     IndicatorResult{Values: adx, Offset: adxOffset},
	}
}
