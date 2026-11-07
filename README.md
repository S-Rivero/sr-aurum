# sr-aurum

Motor de trading cuantitativo de alto rendimiento en **Go 1.23.4 (AMD64)**.  
Diseñado para operar con un único operador, supervisión mínima y capital de USD 1.000 a 3.000.

> **Objetivo formal:** Maximizar CAGR sujeto a una restricción de drawdown máximo.  
> El CAGR por sí solo no es una métrica optimizable (cualquier edge positivo aumenta su CAGR apalancándose hasta la ruina); la cota de Drawdown es la restricción que define matemáticamente la viabilidad del sistema.

---

## 🏛️ Estado del Proyecto y Roadmap

* **Fase 1 (Capa de Datos y Mercado):** ✅ **CERRADA Y VALIDADA**
  * Store de velas 1m de Binance en SQLite (`candles_1m`) con chave primaria compuesta (`venue, symbol, open_time`) en modo `WITHOUT ROWID`.
  * Driver SQLite en Go Puro (`modernc.org/sqlite`, `CGO_ENABLED=0`).
  * Estructura de vela plana `domain.Candle` de **48 bytes** (sin punteros, $0\text{ ns}$ de pausa de Garbage Collector).
  * Algoritmo de compresión multi-timeframe `ResampleInto` **Zero-Alloc** ($0\text{ B/op}$, $0\text{ allocs/op}$), comprimiendo 5 años de velas en ~12 ms con paridad bitwise con Binance oficial.
  * Aritmética de precisión fija monetaria ($10^{-8}$) con operaciones nativas de 128 bits sin desbordes.
  * Detector determinista de huecos temporales y cuarentena de anomalías.
* **Fase 2 (Motor de Backtest Core):** 🟡 **EN DISEÑO ACTIVO** (`go/fase-2-motor`)
  * SimVenue con microestructura realista (4-Point Path y auditoría pesimista).
  * Diario contable inmutable (*Ledger*) con reconciliación exacta al satoshi.
  * TradingLoop paso a paso sobre reloj histórico determinado.
* **Fases 3 a 6:** Ver hoja de ruta maestra en [`docs/fases/INDICE_FASES.md`](docs/fases/INDICE_FASES.md).

---

## ⚖️ Principios Rectores e Invariantes

Todo el código y las pruebas están regidos por las **13 Invariantes Duras** documentadas en [`docs/INVARIANTES.md`](docs/INVARIANTES.md):

1. **Sin Look-Ahead Bias (Invariante 1):** Toda decisión se toma exclusivamente sobre velas cerradas. Ninguna función de decisión o indicador conoce datos del futuro.
2. **Ningún `float` toca dinero (Invariante 2):** Todo importe, saldo, balance y PnL se computa en escala discreta de enteros fijos $10^{-8}$ (`pkg/domain/types.go`). El tipo `float64` está estrictamente reservado para representaciones visuales y series continuas de osciladores matemáticos.
3. **Invariante Contable Exacta (Invariante 3):** $\text{Capital Inicial} + \text{PnL Realizado} - \text{Fees} - \text{Funding} \equiv \text{Capital Actual}$ al satoshi.
4. **Hot-Path Zero-Alloc (Invariante 2):** Los métodos de cálculo dentro del bucle de backtest reutilizan buffers pre-alocados para garantizar $0\text{ allocs/op}$ y evitar pausas de Garbage Collector.
5. **Tipado Estricto de Dominio (Invariante 13):** Prohibido usar primitivos sueltos en el negocio. Todo dato está encapsulado en Value Objects tipados con constructores canónicos simétricos (`NewPrice`, `NewQty`, `NewAmount`).

---

## 🚀 Comandos de Desarrollo y Testing

### Requisitos
* **Go:** 1.23.4 o superior (Windows / Linux / macOS).

### Ejecución de Tests
```bash
# Correr todas las suites del dominio y almacenamiento
go test -v ./pkg/... ./internal/...

# Correr con detector de condiciones de carrera (Race Detector en Linux/CI)
go test -v -race ./pkg/... ./internal/...
```

### Auditoría de Rendimiento Zero-Alloc (Benchmarks)
```bash
# Validar ausencia de alocaciones en el heap en resampleo y hot-path
go test -bench=. -benchmem ./pkg/... ./internal/...
```

### Verificación de Formato y Calidad Estática
```bash
# Verificar código con gofmt
gofmt -l pkg internal cmd

# Análisis estático oficial
go vet ./pkg/... ./internal/...
```

---

## 📂 Estructura del Repositorio

```text
sr-aurum/
├── cmd/                        # Puntos de entrada ejecutables y herramientas CLI
│   └── migrate/                # Migrador de base de datos de mercado SQLite
├── pkg/
│   └── domain/                 # Value Objects de dominio puros (Candle, Types, Timeframe, Gap)
├── internal/
│   ├── config/                 # Manejo dinámico de rutas y variables de entorno
│   └── storage/                # Persistencia, Resampleo Zero-Alloc, Gaps y SQLite
│       └── sqlite/             # Repositorio MarketRepo, pooling y migraciones
├── .ai/                        # Ecosistema de desarrollo asistido con LLMs locales
│   ├── protocols/              # Protocolos de revisión humana y co-diseño
│   ├── rules/                  # Reglas del proyecto sincronizadas (humanas y compiladas)
│   ├── runner/                 # atomic_local_runner.py (ejecutor autónomo en background)
│   └── tasks/                  # Manifiestos de tareas estructuradas por fase
├── .agents/                    # Skills especializadas para pair-programming y auditoría
├── .github/workflows/          # Integración Continua en GitHub Actions (go-ci.yml)
├── docs/                       # Documentación técnica, estudios de hardware e invariantes
├── z_docs_python/              # Documentación técnica del prototipo histórico en Python
└── z_legacy_python/            # Prototipo exploratorio histórico (referencia y oráculo)
```
