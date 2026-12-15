# CAP-034 — Fase 3: Conclusiones, Auditoría Externa y Cierre de Fase

**Fase:** `Fase 3 (Cierre de Ingeniería + Definición de Plan v4 / Fase 4)`  
**Período documentado:** `Auditoría pre-v4 y cierre de backlog` (`commits 59e5489 .. d6398e7`)  
**Estado de ingeniería Fase 3:** **`COMPLETADA AL 100%` (20/20 paquetes PASS con `-race`, `0 allocs/op`, 70 archivos con GoDoc V3)**

---

## 1. Objetivo

Antes de pasar a Fase 4 (Conexión a Binance), someter el historial completo (`v2.2.1` + `v3`) y una propuesta inicial de `v4` (*Causal Feature Discovery*) a **5 auditorías cuantitativas externas independientes**, cerrar todos los ítems pendientes del backlog de ingeniería de Fase 3 y dejar una arquitectura clara y realista para **Fase 4 + Ciclo `v4`**.

---

## 2. Qué se construyó / experimentó

### 2.1 Meta-auditoría de 5 IAs externas (`temp/auditorias_ias/pre_v4/`)
* Se contrastaron respuestas independientes de **ChatGPT Web**, **Claude Opus Alto**, **Claude Sonnet Medium**, **Gemini Carbon Medium** y **Gemini Neon Alto** (`temp/reportes_html/auditoria_comparativa_5_ias_pre_v4.html`).
* También se evaluaron 6 estrategias cuantitativas clásicas (Stat-Arb, Carry Trade, Volatility Selling, Gamma Scalping, Merger Arb, Index/Basis Arb) filtrando cuáles son ejecutables en Binance Spot/Perp con cuenta chica.

### 2.2 Cierre completo del backlog técnico de Fase 3 (3 commits atómicos)
1. **`59e5489` — `risk_basis: "CAPITAL_ROI" | "PRICE_PCT"`:** normalización y escalado compile-time por apalancamiento en `schema.go`, `loader.go`, `compiler.go` y `grid.go`, preservando el tope duro del `30%` sobre margen en `leverage > 1` (Acuerdo D6) con `0` costo en runtime.
2. **`e5f6240` — Monte Carlo Block Bootstrap & Sequence-of-Returns Risk:** paquete `internal/research/montecarlo` (`bootstrap.go`, `bootstrap_test.go`) con 5.000 simulaciones deterministas por bloques, percentiles `P5/P25/P50/P75/P95`, curvas de *Fan Chart* y 3 escenarios adversos de secuencia (*Peores bloques primero*, *2 peores rachas al inicio*, *Orden invertido*).
3. **`d6398e7` — Dashboard Web Unificado nativo en Go (`cmd/sweep report`):** paquete `internal/research/report` (`dashboard.go`, `dashboard_test.go`) + subcomando `aurum-sweep report` leyendo `data/research.db` en modo read-only (retrocompatible con DBs previas), ejecutando ML Audit + Block Bootstrap y generando HTML interactivo con sensibilidad, heatmap 2D, *Fan Chart* y tabla filtrable.
4. **Explorador de Revisión Humana de Código:** generado `temp/reportes_html/revision_codigo_fase2_y_fase3.html` cubriendo los 63 archivos de producción y 65 de test (`25.561` LOC) para auditoría línea por línea de Fase 2 y Fase 3.

---

## 3. Resultados reales

### 3.1 Consenso unánime (5/5) de la auditoría externa
| Eje evaluado | Consenso | Impacto en `sr-aurum` |
| :--- | :---: | :--- |
| Diagnóstico de `v3` | **5 / 5** | Error de benchmark en acciones (pedir `Calmar > B&H` con cash al `0%`) **Y** señal `DC25/DC10` + `MINI_SW_50` rota de fondo (`6/7` pierde vs `SMA200`). |
| Feature Discovery de 40 features + filtro `75%` + `Triple-Barrier` | **5 / 5 Rechazar** | Potencia estadística nula (`N_eff ≈ 60–125`, criptos correlacionadas `0.8`); exigir `75%` de semestres mata factores reales de `Sharpe 0.80`; `Triple-Barrier` corta la cola derecha. |
| Top-2 estrategias alcanzables en Binance | **5 / 5** | **#1 Carry/Funding Delta-Neutral** (4/5 #1; ChatGPT #2) y **#2 TSMOM lento multi-horizonte + Vol-Targeting + Buffer** (5/5 en podio). |
| Mean Reversion diaria clásica en altcoins | **5 / 5 Descartar** | Inviable con `30 bps` taker (salvo el nicho táctico *Event-Driven* de liquidaciones en `1h/4h`). |
| Validación futura | **5 / 5** | Todos los Holdouts históricos cripto y los 7 activos `v3` están consumidos → usar **`trials.db` + DSR**, **Calibración Nula** y **Shadow Live en Mainnet** (NO Testnet; 60d no prueban alpha). |

### 3.2 Validación técnica final de cierre de Fase 3
* `go vet ./cmd/... ./internal/... ./pkg/...`: **0** warnings.
* `go test -race -count=1 ./cmd/... ./internal/... ./pkg/...`: **20/20 paquetes PASS**.
* Benchmarks hot-path: `pkg/domain` (`0 B/op, 0 allocs/op`), `internal/engine/loop` (`0 allocs/op`), `internal/sweeper` (`11,695 runs/sec`).
* Docstrings V3 (`check_docstrings.py --all`): **70 archivos auditados, `0` símbolos exportados sin docstring**.
* Prueba real de `cmd/sweep report` sobre `data/research.db` (`swp_00000045`, 324 celdas): **OK**.

---

## 4. Hallazgos, Bugs y Autopsia

1. **Autocrítica metodológica incorporada:** descartamos las dos piezas débiles de la propuesta inicial de `v4` (`Triple-Barrier` y umbral `≥75%` de folds/activos) antes de escribir código, ahorrando un ciclo completo en falso.
2. **Detalles operativos de Binance críticos para cuenta chica (`$200–$500`):**
   * El endpoint REST `openInterestHist` solo expone `~30 días` (el historial largo `5m` desde `2021-12` se descarga de `data.binance.vision/metrics`).
   * Con `30 bps` taker ida y vuelta mueren estrategias de rotación media → Fase 4 debe implementar **Post-Only Chase (Maker `GTX`)**.
   * Dividir `$500` en demasiadas monedas con Vol-Targeting dispara rechazos **`-1013 MIN_NOTIONAL`**.
   * En Carry (`V4-A`), el **efecto Ethena (post-2024)** comprimió el yield: medir obligatoriamente **solo post-2022** contra tasa libre `4.5%`, evaluando **`COIN-M`** (sin precio de liquidación al alza).
3. **Bug retroactivo corregido en `cmd/sweep report`:** al probar contra una `data/research.db` creada antes del commit `46fc403`, falló por ausencia de la columna `exposure_pct`; corregido inspeccionando `PRAGMA table_info(sweep_cell_periods)` en modo read-only.

---

## 5. Decisiones derivadas y Enlaces

* [DEC-032 — Stops Adaptativos por ATR y `risk_basis`](../decisiones/DEC-032-stops_adaptativos_atr_y_risk_basis.md)
* [DEC-034 — Divorcio de TradFi y Foco 100% en Binance Cripto](../decisiones/DEC-034-divorcio_tradfi_y_foco_binance.md)
* [DEC-035 — Giro `v4`: Primas Estructurales, Vol-Targeting y DSR](../decisiones/DEC-035-giro_v4_primas_vol_target_y_dsr.md)
* **Puente limpio a Fase 4 (`go/fase-4-binance`):** implementar `BinanceVenue` (Testnet + Shadow Live Mainnet), *Post-Only Chase*, validación `MIN_NOTIONAL`/`LOT_SIZE`, WebSockets + recolector `Funding/OI/Basis`, `trials.db` (DSR), y luego ejecutar secuencialmente **`V4-A` (Carry) → `V4-B` (TSMOM + Vol-Target + Crowding) → `V4-C` (Liquidity Sweeps & Liquidation Reversal `1h/4h`)**.
