package indicators

// VolumeRatio calcula la razón volumen actual / SMA(volumen, period) para detectar picos de participación.
func VolumeRatio(volume []float64, period int) IndicatorResult {
	return VolumeRatioInto(nil, volume, period)
}

// VolumeRatioInto calcula volumen / SMA(volumen, period) in-place reutilizando dst sin alocaciones internas.
func VolumeRatioInto(dst, volume []float64, period int) IndicatorResult {
	res := SMAInto(dst, volume, period)
	for i := res.Offset; i < len(res.Values); i++ {
		avg := res.Values[i]
		if avg > 0.0 {
			res.Values[i] = volume[i] / avg
		} else {
			res.Values[i] = 0.0
		}
	}
	return res
}
