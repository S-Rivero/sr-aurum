package plateau

import (
	"errors"
	"fmt"
	"math"
	"math/rand/v2"
	"sort"
	"strings"
)

// MLAuditConfig parametriza los hiperparámetros deterministas de los 4 algoritmos ML de auditoría de mesetas.
type MLAuditConfig struct {
	RidgeLambda     float64
	LogisticLambda  float64
	LogisticLR      float64
	LogisticSteps   int
	KNNNeighbors    int
	TreeMaxDepth    int
	TreeMinSamples  int
	TreeMinGain     float64
	CVFolds         int
	Seed            uint64
	CentroidWeightW [3]float64
}

// DefaultMLAuditConfig retorna los hiperparámetros canónicos calibrados contra ml_audit_familia_a.py.
func DefaultMLAuditConfig() MLAuditConfig {
	return MLAuditConfig{
		RidgeLambda:     5.0,
		LogisticLambda:  2.0,
		LogisticLR:      0.25,
		LogisticSteps:   600,
		KNNNeighbors:    9,
		TreeMaxDepth:    3,
		TreeMinSamples:  35,
		TreeMinGain:     0.005,
		CVFolds:         5,
		Seed:            42,
		CentroidWeightW: [3]float64{0.45, 0.35, 0.20},
	}
}

// MLAuditInput agrupa la matriz de features normalizables y los objetivos continuo (YReg) y binario (YCls) del sweep.
type MLAuditInput struct {
	IDs          []string
	FeatureNames []string
	X            [][]float64
	YReg         []float64
	YCls         []float64
}

// FeatureWeight asocia el nombre de un parámetro o pieza de estrategia con su coeficiente aprendido (Beta o Log-Odds).
type FeatureWeight struct {
	Name   string
	Weight float64
}

// RidgeModel almacena los pesos aprendidos por Regresión Lineal Ridge, los coeficientes Beta ordenados y el R² en CV.
type RidgeModel struct {
	Intercept float64
	Weights   []float64
	Betas     []FeatureWeight
	R2CV      float64
}

// LogisticModel almacena los pesos de Regresión Logística L2, los log-odds ordenados, probabilidades y Accuracy en CV.
type LogisticModel struct {
	Intercept     float64
	Weights       []float64
	LogOdds       []FeatureWeight
	Probabilities []float64
	AccuracyCV    float64
}

// KNNAuditResult almacena la densidad local de meseta calculada por K vecinos más cercanos (LOO en espacio Z-score).
type KNNAuditResult struct {
	K                 int
	NeighborScores    []float64
	NeighborPassRates []float64
	AccuracyLOO       float64
}

// DecisionTreeNode representa un nodo interno o una hoja del Árbol de Decisión CART (impureza Gini).
type DecisionTreeNode struct {
	IsLeaf       bool
	FeatureIndex int
	FeatureName  string
	Threshold    float64
	Count        int
	PosRate      float64
	Pred         int
	Left         *DecisionTreeNode
	Right        *DecisionTreeNode
}

// CentroidRankingRow combina score propio, promedio KNN de vecinos y probabilidad logística para ubicar el centroide real.
type CentroidRankingRow struct {
	Index         int
	ID            string
	Score         float64
	KNNScore      float64
	KNNPassRate   float64
	LogisticProb  float64
	CentroidScore float64
}

// MLAuditResult consolida la salida completa de los 4 algoritmos ML (Ridge, Logística, KNN y CART) y el ranking de centroides.
type MLAuditResult struct {
	Ridge          RidgeModel
	Logistic       LogisticModel
	KNN            KNNAuditResult
	Tree           *DecisionTreeNode
	TreeAccuracyCV float64
	TreeRules      []string
	Centroids      []CentroidRankingRow
	PositiveCount  int
	TotalCount     int
}

// FitRidge ajusta una Regresión Lineal con regularización L2 (sin penalizar el intercepto) mediante sistema normal exacto.
func FitRidge(X [][]float64, y []float64, lambda float64) ([]float64, error) {
	n := len(X)
	if n == 0 || len(y) != n {
		return nil, errors.New("FitRidge: dimensiones inválidas de X o y")
	}
	d := len(X[0])
	p := d + 1

	// Construir A = Xb^T Xb + reg y b = Xb^T y (columna 0 = intercepto sin penalización).
	A := make([][]float64, p)
	for i := range A {
		A[i] = make([]float64, p)
	}
	b := make([]float64, p)

	for r := 0; r < n; r++ {
		xr := X[r]
		if len(xr) != d {
			return nil, fmt.Errorf("FitRidge: fila %d tiene %d columnas, esperadas %d", r, len(xr), d)
		}
		yr := y[r]
		A[0][0] += 1.0
		b[0] += yr
		for j := 0; j < d; j++ {
			xj := xr[j]
			A[0][j+1] += xj
			A[j+1][0] += xj
			b[j+1] += xj * yr
			for k := j; k < d; k++ {
				A[j+1][k+1] += xj * xr[k]
			}
		}
	}
	// Simetrizar triángulo inferior y aplicar regularización L2 a pesos (excluyendo intercepto).
	for j := 1; j < p; j++ {
		A[j][j] += lambda
		for k := j + 1; k < p; k++ {
			A[k][j] = A[j][k]
		}
	}
	// Estabilización mínima en intercepto solo si la matriz fuera degenerada.
	if A[0][0] == 0 {
		A[0][0] = 1e-12
	}

	w, err := solveLinearSystem(A, b)
	if err != nil {
		return nil, fmt.Errorf("FitRidge: %w", err)
	}
	return w, nil
}

// PredictRidge evalúa un modelo Ridge (w[0] = intercepto, w[1:] = betas) sobre la matriz de entrada X.
func PredictRidge(X [][]float64, w []float64) []float64 {
	n := len(X)
	out := make([]float64, n)
	if n == 0 || len(w) == 0 {
		return out
	}
	for i, xr := range X {
		sum := w[0]
		limit := len(xr)
		if len(w)-1 < limit {
			limit = len(w) - 1
		}
		for j := 0; j < limit; j++ {
			sum += xr[j] * w[j+1]
		}
		out[i] = sum
	}
	return out
}

// FitLogistic ajusta una Regresión Logística binaria con penalización L2 (sin penalizar intercepto) por descenso de gradiente batch.
func FitLogistic(X [][]float64, y []float64, lambda, lr float64, steps int) ([]float64, error) {
	n := len(X)
	if n == 0 || len(y) != n {
		return nil, errors.New("FitLogistic: dimensiones inválidas de X o y")
	}
	d := len(X[0])
	if lr <= 0 {
		lr = 0.25
	}
	if steps <= 0 {
		steps = 600
	}

	w := make([]float64, d+1)
	grad := make([]float64, d+1)
	invN := 1.0 / float64(n)

	for step := 0; step < steps; step++ {
		for j := range grad {
			grad[j] = 0
		}
		for i := 0; i < n; i++ {
			xr := X[i]
			if len(xr) != d {
				return nil, fmt.Errorf("FitLogistic: fila %d tiene %d columnas, esperadas %d", i, len(xr), d)
			}
			z := w[0]
			for j := 0; j < d; j++ {
				z += xr[j] * w[j+1]
			}
			p := sigmoidClipped(z)
			diff := p - y[i]
			grad[0] += diff
			for j := 0; j < d; j++ {
				grad[j+1] += xr[j] * diff
			}
		}
		w[0] -= lr * (grad[0] * invN)
		for j := 1; j <= d; j++ {
			w[j] -= lr * (grad[j]*invN + (lambda*invN)*w[j])
		}
	}
	return w, nil
}

// PredictLogistic calcula P(y=1 | x) acotando el logit en [-30, 30] para estabilidad numérica (0 NaN, 0 Inf).
func PredictLogistic(X [][]float64, w []float64) []float64 {
	n := len(X)
	out := make([]float64, n)
	if n == 0 || len(w) == 0 {
		return out
	}
	for i, xr := range X {
		z := w[0]
		limit := len(xr)
		if len(w)-1 < limit {
			limit = len(w) - 1
		}
		for j := 0; j < limit; j++ {
			z += xr[j] * w[j+1]
		}
		out[i] = sigmoidClipped(z)
	}
	return out
}

// RunKNNAudit calcula la densidad de meseta LOO (excluyendo self) mediante K vecinos más cercanos en espacio estandarizado Z-score.
func RunKNNAudit(X [][]float64, yReg []float64, yCls []float64, k int) (KNNAuditResult, error) {
	n := len(X)
	if n == 0 || len(yReg) != n || len(yCls) != n {
		return KNNAuditResult{}, errors.New("RunKNNAudit: dimensiones inválidas")
	}
	d := len(X[0])
	if n == 1 {
		return KNNAuditResult{
			K:                 0,
			NeighborScores:    []float64{yReg[0]},
			NeighborPassRates: []float64{yCls[0]},
			AccuracyLOO:       1.0,
		}, nil
	}
	if k <= 0 {
		k = 9
	}
	if k >= n {
		k = n - 1
	}

	// Estandarización Z-score por columna para que features categóricas y numéricas pesen por igual.
	mu := make([]float64, d)
	sd := make([]float64, d)
	for i := 0; i < n; i++ {
		if len(X[i]) != d {
			return KNNAuditResult{}, fmt.Errorf("RunKNNAudit: fila %d tiene %d columnas, esperadas %d", i, len(X[i]), d)
		}
		for j := 0; j < d; j++ {
			mu[j] += X[i][j]
		}
	}
	invN := 1.0 / float64(n)
	for j := 0; j < d; j++ {
		mu[j] *= invN
	}
	for i := 0; i < n; i++ {
		for j := 0; j < d; j++ {
			diff := X[i][j] - mu[j]
			sd[j] += diff * diff
		}
	}
	for j := 0; j < d; j++ {
		sd[j] = math.Sqrt(sd[j]*invN) + 1e-9
	}

	Xs := make([][]float64, n)
	for i := 0; i < n; i++ {
		row := make([]float64, d)
		for j := 0; j < d; j++ {
			row[j] = (X[i][j] - mu[j]) / sd[j]
		}
		Xs[i] = row
	}

	type distPair struct {
		idx  int
		dist float64
	}
	dists := make([]distPair, n-1)
	knnReg := make([]float64, n)
	knnCls := make([]float64, n)
	correct := 0

	for i := 0; i < n; i++ {
		pos := 0
		xi := Xs[i]
		for j := 0; j < n; j++ {
			if j == i {
				continue
			}
			xj := Xs[j]
			var sq float64
			for c := 0; c < d; c++ {
				diff := xi[c] - xj[c]
				sq += diff * diff
			}
			dists[pos] = distPair{idx: j, dist: sq}
			pos++
		}
		sort.Slice(dists, func(a, b int) bool {
			if dists[a].dist != dists[b].dist {
				return dists[a].dist < dists[b].dist
			}
			return dists[a].idx < dists[b].idx
		})

		var sumReg, sumCls float64
		for t := 0; t < k; t++ {
			nbIdx := dists[t].idx
			sumReg += yReg[nbIdx]
			sumCls += yCls[nbIdx]
		}
		knnReg[i] = sumReg / float64(k)
		knnCls[i] = sumCls / float64(k)

		predPos := knnCls[i] >= 0.5
		actualPos := yCls[i] >= 0.5
		if predPos == actualPos {
			correct++
		}
	}

	return KNNAuditResult{
		K:                 k,
		NeighborScores:    knnReg,
		NeighborPassRates: knnCls,
		AccuracyLOO:       float64(correct) / float64(n),
	}, nil
}

// BuildDecisionTree entrena un Árbol de Decisión CART binario por impureza Gini con profundidad acotada (2-3 niveles).
func BuildDecisionTree(X [][]float64, y []float64, featNames []string, maxDepth, minSamples int, minGain float64) *DecisionTreeNode {
	if maxDepth <= 0 {
		maxDepth = 3
	}
	if minSamples <= 0 {
		minSamples = 1
	}
	if minGain <= 0 {
		minGain = 0.005
	}
	idx := make([]int, len(y))
	for i := range idx {
		idx[i] = i
	}
	return buildTreeRecursive(X, y, idx, featNames, 0, maxDepth, minSamples, minGain)
}

// PredictDecisionTree recorre el Árbol CART entrenado y devuelve la clase predicha (0 o 1) para el vector x.
func PredictDecisionTree(root *DecisionTreeNode, x []float64) int {
	node := root
	for node != nil && !node.IsLeaf {
		if node.FeatureIndex < 0 || node.FeatureIndex >= len(x) {
			break
		}
		if x[node.FeatureIndex] <= node.Threshold {
			node = node.Left
		} else {
			node = node.Right
		}
	}
	if node == nil {
		return 0
	}
	return node.Pred
}

// FormatTreeRules convierte el Árbol de Decisión CART en líneas de reglas legibles para auditoría humana de mesetas.
func FormatTreeRules(root *DecisionTreeNode) []string {
	if root == nil {
		return nil
	}
	return formatTreeRecursive(root, "", "RAÍZ")
}

// RunMLAudit ejecuta de forma 100% determinista los 4 algoritmos ML (Ridge, Logística, KNN y CART) con K-fold CV y ranking de centroides.
func RunMLAudit(in MLAuditInput, cfg MLAuditConfig) (MLAuditResult, error) {
	n := len(in.X)
	if n == 0 || len(in.YReg) != n || len(in.YCls) != n {
		return MLAuditResult{}, errors.New("RunMLAudit: X, YReg e YCls deben tener la misma longitud no vacía")
	}
	d := len(in.X[0])
	if d == 0 {
		return MLAuditResult{}, errors.New("RunMLAudit: matriz X sin columnas de features")
	}

	featNames := make([]string, d)
	for j := 0; j < d; j++ {
		if j < len(in.FeatureNames) && in.FeatureNames[j] != "" {
			featNames[j] = in.FeatureNames[j]
		} else {
			featNames[j] = fmt.Sprintf("f_%d", j)
		}
	}
	ids := make([]string, n)
	for i := 0; i < n; i++ {
		if i < len(in.IDs) && in.IDs[i] != "" {
			ids[i] = in.IDs[i]
		} else {
			ids[i] = fmt.Sprintf("cell_%d", i)
		}
	}

	cfg = normalizeMLAuditConfig(cfg, n)

	posCount := 0
	for _, v := range in.YCls {
		if v >= 0.5 {
			posCount++
		}
	}

	// 1. Validación cruzada determinista K-Fold (Ridge, Logística y CART).
	var r2CV, accLogCV, accTreeCV float64
	if cfg.CVFolds >= 2 && n >= cfg.CVFolds*2 {
		folds := makeDeterministicFolds(n, cfg.CVFolds, cfg.Seed)
		ridgePreds := make([]float64, n)
		logProbs := make([]float64, n)
		treePreds := make([]int, n)

		for k := 0; k < cfg.CVFolds; k++ {
			valIdx := folds[k]
			trX := make([][]float64, 0, n-len(valIdx))
			trYReg := make([]float64, 0, n-len(valIdx))
			trYCls := make([]float64, 0, n-len(valIdx))
			for f := 0; f < cfg.CVFolds; f++ {
				if f == k {
					continue
				}
				for _, idx := range folds[f] {
					trX = append(trX, in.X[idx])
					trYReg = append(trYReg, in.YReg[idx])
					trYCls = append(trYCls, in.YCls[idx])
				}
			}
			valX := make([][]float64, len(valIdx))
			for i, idx := range valIdx {
				valX[i] = in.X[idx]
			}

			wR, err := FitRidge(trX, trYReg, cfg.RidgeLambda)
			if err != nil {
				return MLAuditResult{}, err
			}
			pR := PredictRidge(valX, wR)
			for i, idx := range valIdx {
				ridgePreds[idx] = pR[i]
			}

			wL, err := FitLogistic(trX, trYCls, cfg.LogisticLambda, cfg.LogisticLR, cfg.LogisticSteps)
			if err != nil {
				return MLAuditResult{}, err
			}
			pL := PredictLogistic(valX, wL)
			for i, idx := range valIdx {
				logProbs[idx] = pL[i]
			}

			trTree := BuildDecisionTree(trX, trYCls, featNames, cfg.TreeMaxDepth, cfg.TreeMinSamples, cfg.TreeMinGain)
			for i, idx := range valIdx {
				treePreds[idx] = PredictDecisionTree(trTree, valX[i])
			}
		}

		r2CV = computeR2(in.YReg, ridgePreds)
		accLogCV = computeBinaryAccuracyFromProbs(in.YCls, logProbs)
		accTreeCV = computeBinaryAccuracyFromInts(in.YCls, treePreds)
	}

	// 2. Ajuste completo de los 4 algoritmos para interpretación y ranking de centroides.
	wRidge, err := FitRidge(in.X, in.YReg, cfg.RidgeLambda)
	if err != nil {
		return MLAuditResult{}, err
	}
	wLog, err := FitLogistic(in.X, in.YCls, cfg.LogisticLambda, cfg.LogisticLR, cfg.LogisticSteps)
	if err != nil {
		return MLAuditResult{}, err
	}
	pLogFull := PredictLogistic(in.X, wLog)

	knnRes, err := RunKNNAudit(in.X, in.YReg, in.YCls, cfg.KNNNeighbors)
	if err != nil {
		return MLAuditResult{}, err
	}

	fullTree := BuildDecisionTree(in.X, in.YCls, featNames, cfg.TreeMaxDepth, cfg.TreeMinSamples, cfg.TreeMinGain)
	treeRules := FormatTreeRules(fullTree)

	// Si no hubo CV (dataset muy pequeño), reportar métricas in-sample finitas.
	if cfg.CVFolds < 2 || n < cfg.CVFolds*2 {
		r2CV = computeR2(in.YReg, PredictRidge(in.X, wRidge))
		accLogCV = computeBinaryAccuracyFromProbs(in.YCls, pLogFull)
		inSampleTree := make([]int, n)
		for i := 0; i < n; i++ {
			inSampleTree[i] = PredictDecisionTree(fullTree, in.X[i])
		}
		accTreeCV = computeBinaryAccuracyFromInts(in.YCls, inSampleTree)
	}

	betas := sortFeatureWeights(featNames, wRidge[1:])
	logOdds := sortFeatureWeights(featNames, wLog[1:])

	w0, w1, w2 := cfg.CentroidWeightW[0], cfg.CentroidWeightW[1], cfg.CentroidWeightW[2]
	centroids := make([]CentroidRankingRow, n)
	for i := 0; i < n; i++ {
		cScore := w0*in.YReg[i] + w1*knnRes.NeighborScores[i] + w2*pLogFull[i]
		centroids[i] = CentroidRankingRow{
			Index:         i,
			ID:            ids[i],
			Score:         in.YReg[i],
			KNNScore:      knnRes.NeighborScores[i],
			KNNPassRate:   knnRes.NeighborPassRates[i],
			LogisticProb:  pLogFull[i],
			CentroidScore: cScore,
		}
	}
	sort.Slice(centroids, func(a, b int) bool {
		if centroids[a].CentroidScore != centroids[b].CentroidScore {
			return centroids[a].CentroidScore > centroids[b].CentroidScore
		}
		return centroids[a].Index < centroids[b].Index
	})

	return MLAuditResult{
		Ridge: RidgeModel{
			Intercept: wRidge[0],
			Weights:   append([]float64(nil), wRidge[1:]...),
			Betas:     betas,
			R2CV:      r2CV,
		},
		Logistic: LogisticModel{
			Intercept:     wLog[0],
			Weights:       append([]float64(nil), wLog[1:]...),
			LogOdds:       logOdds,
			Probabilities: pLogFull,
			AccuracyCV:    accLogCV,
		},
		KNN:            knnRes,
		Tree:           fullTree,
		TreeAccuracyCV: accTreeCV,
		TreeRules:      treeRules,
		Centroids:      centroids,
		PositiveCount:  posCount,
		TotalCount:     n,
	}, nil
}

func normalizeMLAuditConfig(cfg MLAuditConfig, n int) MLAuditConfig {
	def := DefaultMLAuditConfig()
	if cfg.RidgeLambda < 0 {
		cfg.RidgeLambda = def.RidgeLambda
	}
	if cfg.LogisticLambda < 0 {
		cfg.LogisticLambda = def.LogisticLambda
	}
	if cfg.LogisticLR <= 0 {
		cfg.LogisticLR = def.LogisticLR
	}
	if cfg.LogisticSteps <= 0 {
		cfg.LogisticSteps = def.LogisticSteps
	}
	if cfg.KNNNeighbors <= 0 {
		cfg.KNNNeighbors = def.KNNNeighbors
	}
	if cfg.TreeMaxDepth <= 0 {
		cfg.TreeMaxDepth = def.TreeMaxDepth
	}
	if cfg.TreeMinSamples <= 0 {
		cfg.TreeMinSamples = def.TreeMinSamples
		if cfg.TreeMinSamples > n/4 && n >= 8 {
			cfg.TreeMinSamples = n / 4
		}
		if cfg.TreeMinSamples < 1 {
			cfg.TreeMinSamples = 1
		}
	}
	if cfg.TreeMinGain <= 0 {
		cfg.TreeMinGain = def.TreeMinGain
	}
	if cfg.CVFolds <= 0 {
		cfg.CVFolds = def.CVFolds
	}
	if cfg.Seed == 0 {
		cfg.Seed = def.Seed
	}
	if cfg.CentroidWeightW[0] == 0 && cfg.CentroidWeightW[1] == 0 && cfg.CentroidWeightW[2] == 0 {
		cfg.CentroidWeightW = def.CentroidWeightW
	}
	return cfg
}

// solveLinearSystem resuelve A*x = b mediante eliminación Gaussiana con pivoteo parcial en O(p^3).
func solveLinearSystem(A [][]float64, b []float64) ([]float64, error) {
	p := len(b)
	M := make([][]float64, p)
	for i := 0; i < p; i++ {
		M[i] = make([]float64, p+1)
		copy(M[i], A[i])
		M[i][p] = b[i]
	}

	for col := 0; col < p; col++ {
		pivot := col
		maxAbs := math.Abs(M[col][col])
		for row := col + 1; row < p; row++ {
			if v := math.Abs(M[row][col]); v > maxAbs {
				maxAbs = v
				pivot = row
			}
		}
		if maxAbs < 1e-12 {
			// Estabilización de Tikhonov mínima ante singularidad exacta (columna constante).
			M[col][col] += 1e-9
			pivot = col
		}
		if pivot != col {
			M[col], M[pivot] = M[pivot], M[col]
		}

		diag := M[col][col]
		for row := col + 1; row < p; row++ {
			factor := M[row][col] / diag
			if factor == 0 {
				continue
			}
			M[row][col] = 0
			for k := col + 1; k <= p; k++ {
				M[row][k] -= factor * M[col][k]
			}
		}
	}

	x := make([]float64, p)
	for row := p - 1; row >= 0; row-- {
		sum := M[row][p]
		for k := row + 1; k < p; k++ {
			sum -= M[row][k] * x[k]
		}
		diag := M[row][row]
		if math.Abs(diag) < 1e-15 {
			x[row] = 0
		} else {
			x[row] = sum / diag
		}
		if math.IsNaN(x[row]) || math.IsInf(x[row], 0) {
			return nil, errors.New("sistema lineal produjo NaN/Inf")
		}
	}
	return x, nil
}

func sigmoidClipped(z float64) float64 {
	if z < -30.0 {
		z = -30.0
	} else if z > 30.0 {
		z = 30.0
	}
	return 1.0 / (1.0 + math.Exp(-z))
}

func giniImpurity(y []float64, indices []int) float64 {
	n := len(indices)
	if n == 0 {
		return 0
	}
	var sum float64
	for _, idx := range indices {
		sum += y[idx]
	}
	p := sum / float64(n)
	return 1.0 - p*p - (1.0-p)*(1.0-p)
}

func buildTreeRecursive(
	X [][]float64,
	y []float64,
	indices []int,
	featNames []string,
	depth, maxDepth, minSamples int,
	minGain float64,
) *DecisionTreeNode {
	n := len(indices)
	var posSum float64
	for _, idx := range indices {
		posSum += y[idx]
	}
	posRate := 0.0
	if n > 0 {
		posRate = posSum / float64(n)
	}
	pred := 0
	if posRate >= 0.5 {
		pred = 1
	}

	baseGini := giniImpurity(y, indices)
	if depth >= maxDepth || n < minSamples*2 || baseGini < 1e-6 || len(X) == 0 {
		return &DecisionTreeNode{
			IsLeaf:       true,
			FeatureIndex: -1,
			Count:        n,
			PosRate:      posRate,
			Pred:         pred,
		}
	}

	d := len(X[0])
	bestGain := 0.0
	bestFeat := -1
	bestThr := 0.0

	colVals := make([]float64, n)
	uniqVals := make([]float64, 0, n)

	for f := 0; f < d; f++ {
		for i, idx := range indices {
			colVals[i] = X[idx][f]
		}
		sort.Float64s(colVals)
		uniqVals = uniqVals[:0]
		for _, v := range colVals {
			if len(uniqVals) == 0 || v != uniqVals[len(uniqVals)-1] {
				uniqVals = append(uniqVals, v)
			}
		}
		if len(uniqVals) <= 1 {
			continue
		}

		for u := 0; u < len(uniqVals)-1; u++ {
			thr := 0.5 * (uniqVals[u] + uniqVals[u+1])
			leftCount, rightCount := 0, 0
			var leftPos, rightPos float64
			for _, idx := range indices {
				if X[idx][f] <= thr {
					leftCount++
					leftPos += y[idx]
				} else {
					rightCount++
					rightPos += y[idx]
				}
			}
			if leftCount < minSamples || rightCount < minSamples {
				continue
			}
			pL := leftPos / float64(leftCount)
			pR := rightPos / float64(rightCount)
			gL := 1.0 - pL*pL - (1.0-pL)*(1.0-pL)
			gR := 1.0 - pR*pR - (1.0-pR)*(1.0-pR)
			weightedGini := (float64(leftCount)*gL + float64(rightCount)*gR) / float64(n)
			gain := baseGini - weightedGini
			if gain > bestGain {
				bestGain = gain
				bestFeat = f
				bestThr = thr
			}
		}
	}

	if bestFeat < 0 || bestGain < minGain {
		return &DecisionTreeNode{
			IsLeaf:       true,
			FeatureIndex: -1,
			Count:        n,
			PosRate:      posRate,
			Pred:         pred,
		}
	}

	leftIdx := make([]int, 0, n)
	rightIdx := make([]int, 0, n)
	for _, idx := range indices {
		if X[idx][bestFeat] <= bestThr {
			leftIdx = append(leftIdx, idx)
		} else {
			rightIdx = append(rightIdx, idx)
		}
	}

	fname := fmt.Sprintf("f_%d", bestFeat)
	if bestFeat < len(featNames) && featNames[bestFeat] != "" {
		fname = featNames[bestFeat]
	}

	return &DecisionTreeNode{
		IsLeaf:       false,
		FeatureIndex: bestFeat,
		FeatureName:  fname,
		Threshold:    bestThr,
		Count:        n,
		PosRate:      posRate,
		Pred:         pred,
		Left:         buildTreeRecursive(X, y, leftIdx, featNames, depth+1, maxDepth, minSamples, minGain),
		Right:        buildTreeRecursive(X, y, rightIdx, featNames, depth+1, maxDepth, minSamples, minGain),
	}
}

func formatTreeRecursive(node *DecisionTreeNode, indent, cond string) []string {
	pct := node.PosRate * 100.0
	if node.IsLeaf {
		tag := "DESCARTAR"
		if pct >= 45.0 {
			tag = "APROBADA"
		} else if pct >= 20.0 {
			tag = "MEDIA"
		}
		return []string{fmt.Sprintf("%s%s => P(Aprobar) = %5.1f%% (n=%4d) [%s]", indent, cond, pct, node.Count, tag)}
	}
	lines := []string{fmt.Sprintf("%s%s (n=%d, P=%.1f%%)", indent, cond, node.Count, pct)}
	fn := node.FeatureName
	var lLbl, rLbl string
	if strings.HasPrefix(fn, "ENT:") || strings.HasPrefix(fn, "FLT:") || strings.HasPrefix(fn, "EXT:") {
		lLbl = fmt.Sprintf("SI NO es %s", fn)
		rLbl = fmt.Sprintf("SI ES %s", fn)
	} else {
		lLbl = fmt.Sprintf("SI %s <= %.3f", fn, node.Threshold)
		rLbl = fmt.Sprintf("SI %s > %.3f", fn, node.Threshold)
	}
	lines = append(lines, formatTreeRecursive(node.Left, indent+"  ", lLbl)...)
	lines = append(lines, formatTreeRecursive(node.Right, indent+"  ", rLbl)...)
	return lines
}

func makeDeterministicFolds(n, k int, seed uint64) [][]int {
	rng := rand.New(rand.NewPCG(seed, seed^0x9e3779b97f4a7c15))
	perm := rng.Perm(n)
	folds := make([][]int, k)
	base := n / k
	rem := n % k
	offset := 0
	for f := 0; f < k; f++ {
		sz := base
		if f < rem {
			sz++
		}
		folds[f] = perm[offset : offset+sz]
		offset += sz
	}
	return folds
}

func computeR2(yTrue, yPred []float64) float64 {
	n := len(yTrue)
	if n == 0 || len(yPred) != n {
		return 0
	}
	var mean float64
	for _, v := range yTrue {
		mean += v
	}
	mean /= float64(n)
	var ssRes, ssTot float64
	for i := 0; i < n; i++ {
		dRes := yTrue[i] - yPred[i]
		dTot := yTrue[i] - mean
		ssRes += dRes * dRes
		ssTot += dTot * dTot
	}
	if ssTot <= 1e-12 {
		return 0
	}
	return 1.0 - ssRes/ssTot
}

func computeBinaryAccuracyFromProbs(yTrue, probs []float64) float64 {
	n := len(yTrue)
	if n == 0 || len(probs) != n {
		return 0
	}
	correct := 0
	for i := 0; i < n; i++ {
		if (probs[i] >= 0.5) == (yTrue[i] >= 0.5) {
			correct++
		}
	}
	return float64(correct) / float64(n)
}

func computeBinaryAccuracyFromInts(yTrue []float64, preds []int) float64 {
	n := len(yTrue)
	if n == 0 || len(preds) != n {
		return 0
	}
	correct := 0
	for i := 0; i < n; i++ {
		if (preds[i] == 1) == (yTrue[i] >= 0.5) {
			correct++
		}
	}
	return float64(correct) / float64(n)
}

func sortFeatureWeights(names []string, weights []float64) []FeatureWeight {
	out := make([]FeatureWeight, len(names))
	for i, name := range names {
		w := 0.0
		if i < len(weights) {
			w = weights[i]
		}
		out[i] = FeatureWeight{Name: name, Weight: w}
	}
	sort.Slice(out, func(a, b int) bool {
		if out[a].Weight != out[b].Weight {
			return out[a].Weight > out[b].Weight
		}
		return out[a].Name < out[b].Name
	})
	return out
}
