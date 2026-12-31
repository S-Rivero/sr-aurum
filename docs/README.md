# ÍNDICE GENERAL DE DOCUMENTACIÓN (SR-AURUM GO 1.23)

Bienvenido a la documentación del motor cuantitativo **sr-aurum** en Go 1.23.

---

## ⚖️ Las Reglas Inquebrantables del Sistema
El documento constitucional que rige todo el código, pruebas y arquitectura:
- **[`INVARIANTES.md`](INVARIANTES.md):** Las 13 Invariantes Duras no negociables (contabilidad exacta, causalidad sin look-ahead, dinero en escala $10^{-8}$, servidor de Binance con Stop Loss en reposo, tipado centralizado en `pkg/domain`).

---

## 1. 🏛️ Arquitectura y Acuerdos (`arquitectura/`)
Estructura global, mapa de capas y acuerdos normativos:
- **[`PANORAMA_INICIAL_GO.md`](arquitectura/PANORAMA_INICIAL_GO.md):** Mapa del sistema en 6 capas desacopladas y hoja de ruta modular.
- **[`DECISIONES_PRE_DISENO_0.md`](arquitectura/DECISIONES_PRE_DISENO_0.md):** Acuerdos normativos cerrados (persistencia, testing, carpetas de IA, logging).
- **[`SEGURIDAD_Y_AUDITORIA.md`](arquitectura/SEGURIDAD_Y_AUDITORIA.md):** Guía normativa de seguridad en red (Binance REST/WS), separación de secretos (`credential_ref`) y alcance multi-usuario.

---

## 2. 🚀 Fases de Construcción (`fases/`)
Documentos de diseño detallado y criterios de aceptación para cada fase:
- **[`INDICE_FASES.md`](fases/INDICE_FASES.md):** Hoja de ruta maestra de las 6 fases del sistema.
- **[`FASE_1_DATOS_DISENO.md`](fases/FASE_1_DATOS_DISENO.md):** Fase 1 — Datos y Mercado (vela de 48B, SQLite Read-Only con `mmap`, resampleo determinista y detección de huecos).
- **[`FASE_2_BACKTEST_DISENO.md`](fases/FASE_2_BACKTEST_DISENO.md):** Fase 2 — Motor de Backtest Core (`SimVenue` 4-Point Path, `Ledger`, `TradingLoop`, indicadores y DSL).
- **[`FASE_2B_CONFIG_DISENO.md`](fases/FASE_2B_CONFIG_DISENO.md):** Bloque 2.B — Configuración Centralizada, `active_config`, perfiles y plantillas de estrategias.
- **[`FASE_3_RESEARCH_DISENO.md`](fases/FASE_3_RESEARCH_DISENO.md):** Fase 3 — Research y Optimización Masiva / Sweeper (grilla ordenada, WFO/Holdout, `FeatureCache` LRU, métricas `Acuerdo_C6_v3`, mesetas 8B y `data/research.db`).
  - Bitácora de decisiones y auditoría adversarial: [`fases/fase_3_auditoria/`](fases/fase_3_auditoria/).

---

## 3. 🔬 Análisis y Estudios Técnicos (`analisis_y_estudios/`)
Investigaciones profundas y fundamentos de bajo nivel:
- **[`REPORTE_ARQUITECTURA_MIGRACION_GO.md`](analisis_y_estudios/REPORTE_ARQUITECTURA_MIGRACION_GO.md):** Análisis de hardware (Caché L1/L2, líneas de 64 bytes) y evaluación de **AoS vs SoA**.
- **[`ANALISIS_CONSUMO_HARDWARE_Y_DATOS.md`](analisis_y_estudios/ANALISIS_CONSUMO_HARDWARE_Y_DATOS.md):** Auditoría de recursos, memoria y tráfico de datos en series de 5 años.
- **[`ANALISIS_SISTEMICO_VENUE_LEDGER.md`](analisis_y_estudios/ANALISIS_SISTEMICO_VENUE_LEDGER.md):** Auditoría preventiva del ciclo de vida del trade, resolución intra-vela en 1m y Ledger.
- **[`VENUE_SIMULADO_4POINT_PATH.md`](analisis_y_estudios/VENUE_SIMULADO_4POINT_PATH.md):** Resolución intra-vela (4-Point Path) y anatomía de la vela.
- **[`PERSISTENCIA_SQLITE_GO.md`](analisis_y_estudios/PERSISTENCIA_SQLITE_GO.md):** Drivers Pure Go (`modernc.org/sqlite`), doble pool y modo WAL.

---

## 4. 📓 Diario Científico, Guías y Referencias
Registro experimental, decisiones arquitectónicas y guías operativas:
- **[`journal/README.md`](journal/README.md):** Diario de investigación científica, capítulos (`CAP-032`..`CAP-034`), ADRs (`DEC-031`..`DEC-035`) y resultados negativos documentados ([`journal/EXPERIENCIAS_FALLIDAS.md`](journal/EXPERIENCIAS_FALLIDAS.md)).
- **[`Diccionario_Indicadores.md`](Diccionario_Indicadores.md):** Referencia técnica y fórmulas de los indicadores implementados en `pkg/indicators`.
- **[`ESTRATEGIA_USUARIO.md`](ESTRATEGIA_USUARIO.md):** Guía de diseño y parametrización de estrategias declarativas YAML.
- **[`assets/`](assets/):** Capturas reales de reportes HTML de backtesting, Monte Carlo y sweeps (`cmd/sweep report`) sobre datos históricos públicos de Binance (`BTCUSDT`).

---

## 5. 🛠️ Skills de Desarrollo (`skills/`)
- **[`CATALOGO_SKILLS.md`](skills/CATALOGO_SKILLS.md):** Catálogo oficial de skills operativas del repositorio.
