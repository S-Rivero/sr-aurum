package indicators

import talib "ta-lib.github.io/go"

// taCore calcula los indicadores con TA-Lib (https://github.com/TA-Lib/ta-lib). Se comparte entre goroutines:
// nunca se configura después de crearse. Cada función escribe en out[offset:], así que su Offset debe ser
// el lookback de TA-Lib; si TA-Lib rechaza los parámetros (p. ej. period 1), sigue el cálculo propio.
var taCore = talib.NewCore()
