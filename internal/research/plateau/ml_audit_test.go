package plateau

import (
	"fmt"
	"math"
	"testing"
)

func TestFitRidge_ConvergenceAndBetaOrdering(t *testing.T) {
	// y = 1.5 + 2.0*x0 - 1.0*x1 + 0.0*x2
	var X [][]float64
	var y []float64
	for i := -5; i <= 5; i++ {
		for j := -5; j <= 5; j++ {
			x0 := float64(i) / 5.0
			x1 := float64(j) / 5.0
			x2 := float64((i+j)%3) / 3.0
			X = append(X, []float64{x0, x1, x2})
			y = append(y, 1.5+2.0*x0-1.0*x1)
		}
	}

	w, err := FitRidge(X, y, 0.01)
	if err != nil {
		t.Fatalf("FitRidge falló: %v", err)
	}
	if math.Abs(w[0]-1.5) > 0.02 {
		t.Fatalf("intercept esperado ~1.5, obtenido %.6f", w[0])
	}
	if math.Abs(w[1]-2.0) > 0.02 {
		t.Fatalf("beta0 esperado ~2.0, obtenido %.6f", w[1])
	}
	if math.Abs(w[2]-(-1.0)) > 0.02 {
		t.Fatalf("beta1 esperado ~-1.0, obtenido %.6f", w[2])
	}
	if math.Abs(w[3]) > 0.02 {
		t.Fatalf("beta2 inerte esperado ~0.0, obtenido %.6f", w[3])
	}

	preds := PredictRidge(X, w)
	r2 := computeR2(y, preds)
	if r2 < 0.999 {
		t.Fatalf("R2 esperado > 0.999, obtenido %.6f", r2)
	}
}

func TestFitLogistic_SeparableBoundaryAndProbabilities(t *testing.T) {
	var X [][]float64
	var y []float64
	for i := -6; i <= 6; i++ {
		for j := -6; j <= 6; j++ {
			x0 := float64(i) / 3.0
			x1 := float64(j) / 3.0
			X = append(X, []float64{x0, x1})
			if x0+0.5*x1 > 0.2 {
				y = append(y, 1.0)
			} else {
				y = append(y, 0.0)
			}
		}
	}

	w, err := FitLogistic(X, y, 0.5, 0.3, 800)
	if err != nil {
		t.Fatalf("FitLogistic falló: %v", err)
	}
	probs := PredictLogistic(X, w)
	acc := computeBinaryAccuracyFromProbs(y, probs)
	if acc < 0.95 {
		t.Fatalf("Accuracy logística esperada >= 0.95, obtenida %.4f", acc)
	}
	if w[1] <= w[2] || w[2] <= 0 {
		t.Fatalf("pesos log-odds esperados w1 > w2 > 0, obtenidos w=%v", w)
	}
}

func TestRunMLAudit_RejectsIsolatedFalsePeakAndFindsPlateauCentroid(t *testing.T) {
	// Grilla 10x10 de parámetros (x0, x1) en [0..9]:
	// - Meseta robusta en el cuadrante superior derecho (x0 >= 5 && x1 >= 5): score ~ 0.85, aprobada (yCls=1).
	// - Zona perdedora en el resto: score ~ 0.15, desaprobada (yCls=0).
	// - Pico aislado falso (overfitting) en (1, 1): score = 1.35, yCls = 1, pero todos sus vecinos son 0.15.
	var X [][]float64
	var yReg, yCls []float64
	var ids []string

	spikeIdx := -1
	for x0 := 0; x0 < 10; x0++ {
		for x1 := 0; x1 < 10; x1++ {
			idx := len(X)
			X = append(X, []float64{float64(x0) / 9.0, float64(x1) / 9.0})
			ids = append(ids, fmt.Sprintf("p_%d_%d", x0, x1))
			if x0 == 1 && x1 == 1 {
				spikeIdx = idx
				yReg = append(yReg, 1.35)
				yCls = append(yCls, 1.0)
			} else if x0 >= 5 && x1 >= 5 {
				// Suave cúpula centrada en (7,7) dentro de la meseta
				dist := math.Hypot(float64(x0-7), float64(x1-7))
				yReg = append(yReg, 0.90-0.02*dist)
				yCls = append(yCls, 1.0)
			} else {
				yReg = append(yReg, 0.15)
				yCls = append(yCls, 0.0)
			}
		}
	}

	in := MLAuditInput{
		IDs:          ids,
		FeatureNames: []string{"NUM:period", "NUM:atr_mult"},
		X:            X,
		YReg:         yReg,
		YCls:         yCls,
	}
	cfg := DefaultMLAuditConfig()
	cfg.KNNNeighbors = 8
	cfg.TreeMinSamples = 10

	res1, err := RunMLAudit(in, cfg)
	if err != nil {
		t.Fatalf("RunMLAudit falló: %v", err)
	}
	res2, err := RunMLAudit(in, cfg)
	if err != nil {
		t.Fatalf("segunda corrida de RunMLAudit falló: %v", err)
	}

	// 1. Determinismo exacto entre corridas.
	if res1.Ridge.R2CV != res2.Ridge.R2CV || res1.Logistic.AccuracyCV != res2.Logistic.AccuracyCV ||
		res1.KNN.AccuracyLOO != res2.KNN.AccuracyLOO || res1.TreeAccuracyCV != res2.TreeAccuracyCV {
		t.Fatalf("RunMLAudit no fue determinista entre corridas")
	}
	if res1.Centroids[0].ID != res2.Centroids[0].ID {
		t.Fatalf("centroide #1 no determinista: %s vs %s", res1.Centroids[0].ID, res2.Centroids[0].ID)
	}

	// 2. El centroide ganador NO debe ser el pico aislado falso (1,1), sino un punto interior de la meseta.
	top := res1.Centroids[0]
	if top.Index == spikeIdx {
		t.Fatalf("el pico aislado falso %s no debía ganar el ranking de centroides (score=%.3f, knn=%.3f)",
			top.ID, top.Score, top.KNNScore)
	}
	if top.KNNScore < 0.80 || top.KNNPassRate < 0.99 {
		t.Fatalf("centroide ganador %s debía tener vecinos sólidos en meseta: knnScore=%.3f knnPass=%.2f",
			top.ID, top.KNNScore, top.KNNPassRate)
	}
	// El pico aislado debe tener KNNScore bajo (~0.15) y KNNPassRate == 0.
	if res1.KNN.NeighborScores[spikeIdx] > 0.25 || res1.KNN.NeighborPassRates[spikeIdx] > 0.01 {
		t.Fatalf("pico falso debía ser desenmascarado por KNN: knnScore=%.3f knnPass=%.2f",
			res1.KNN.NeighborScores[spikeIdx], res1.KNN.NeighborPassRates[spikeIdx])
	}

	// 3. Calidad de los 4 algoritmos sobre la superficie no-lineal (cuadrante AND + outlier).
	// Ridge es lineal puro y captura la dirección creciente de ambos ejes (Betas positivos, R2CV > 0.20).
	if res1.Ridge.R2CV < 0.20 {
		t.Fatalf("Ridge R2CV demasiado bajo: %.3f", res1.Ridge.R2CV)
	}
	for _, bw := range res1.Ridge.Betas {
		if bw.Weight <= 0 {
			t.Fatalf("Ridge Beta esperado positivo para %s, obtenido %.4f", bw.Name, bw.Weight)
		}
	}
	if res1.Logistic.AccuracyCV < 0.75 {
		t.Fatalf("Logistic AccuracyCV demasiado baja: %.3f", res1.Logistic.AccuracyCV)
	}
	if top.LogisticProb <= res1.Logistic.Probabilities[0] {
		t.Fatalf("LogisticProb debía ser mayor en el centroide (%.3f) que en la esquina perdedora (0,0) (%.3f)",
			top.LogisticProb, res1.Logistic.Probabilities[0])
	}
	if res1.KNN.AccuracyLOO < 0.95 {
		t.Fatalf("KNN AccuracyLOO demasiado baja: %.3f", res1.KNN.AccuracyLOO)
	}
	if res1.TreeAccuracyCV < 0.95 {
		t.Fatalf("Tree AccuracyCV demasiado baja: %.3f", res1.TreeAccuracyCV)
	}
	if len(res1.TreeRules) < 3 {
		t.Fatalf("FormatTreeRules debía producir reglas legibles, obtenidas: %v", res1.TreeRules)
	}
}

func TestRunMLAudit_EdgeCasesPureClassAndConstantColumn(t *testing.T) {
	X := [][]float64{
		{1.0, 0.1},
		{1.0, 0.2},
		{1.0, 0.3},
		{1.0, 0.4},
	}
	yReg := []float64{0.5, 0.5, 0.5, 0.5}
	yCls := []float64{1.0, 1.0, 1.0, 1.0}

	res, err := RunMLAudit(MLAuditInput{
		FeatureNames: []string{"CONST", "VAR"},
		X:            X,
		YReg:         yReg,
		YCls:         yCls,
	}, DefaultMLAuditConfig())
	if err != nil {
		t.Fatalf("RunMLAudit falló en caso borde: %v", err)
	}
	if res.TotalCount != 4 || res.PositiveCount != 4 {
		t.Fatalf("conteos inesperados: total=%d pos=%d", res.TotalCount, res.PositiveCount)
	}
	if math.IsNaN(res.Ridge.R2CV) || math.IsNaN(res.Logistic.AccuracyCV) || math.IsNaN(res.KNN.AccuracyLOO) {
		t.Fatalf("caso borde produjo NaN: %+v", res)
	}
}
