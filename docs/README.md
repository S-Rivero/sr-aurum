# ÍNDICE GENERAL DE DOCUMENTACIÓN (SR-AURUM GO 1.23)

Bienvenido a la documentación del nuevo motor cuantitativo de **sr-aurum** en Go 1.23.

---

## ⚖️ Las Reglas Inquebrantables del Sistema
El documento constitucional que rige todo el código, pruebas y arquitectura:
- **[`INVARIANTES.md`](INVARIANTES.md):** Las 13 Invariantes Duras no negociables (contabilidad exacta, causalidad sin look-ahead, dinero en escala $10^{-8}$, servidor de Binance con Stop Loss en reposo, tipado centralizado en domain).

---

## 1. 📌 Referencias Rápidas (`referencias/`)
Fichas técnicas y contratos de consulta directa:
- **[`TIPOS_Y_FORMATOS.md`](referencias/TIPOS_Y_FORMATOS.md):** Diccionario de tipos de dominio (`Price`, `Qty`, `Amount`), escala $10^{-8}$, métodos seguros y layout de la vela (`Candle`).
- **[`TIPOS_DE_DATOS_ESTIMADOS.md`](referencias/TIPOS_DE_DATOS_ESTIMADOS.md):** Mapa panorámico de tipos de datos estimados para todas las capas del sistema.
- **[`SNIPPETS_DISENO.md`](referencias/SNIPPETS_DISENO.md):** Biblioteca de lógica conceptual y fragmentos explicados (`MulDiv` 128-bit, `Result`, `EMA`, etc.).

---

## 2. 🏛️ Arquitectura y Acuerdos (`arquitectura/`)
Estructura global, mapa de capas y acuerdos de pre-diseño:
- **[`PANORAMA_INICIAL_GO.md`](arquitectura/PANORAMA_INICIAL_GO.md):** Mapa del sistema en 6 capas desacopladas y hoja de ruta modular para el desarrollo en chats independientes.
- **[`DECISIONES_PRE_DISENO_0.md`](arquitectura/DECISIONES_PRE_DISENO_0.md):** Acuerdos normativos cerrados (Bloques 1 al 6: persistencia, testing, carpetas de IA, logging).
- **[`SEGURIDAD_Y_AUDITORIA.md`](arquitectura/SEGURIDAD_Y_AUDITORIA.md):** Guía normativa de auditoría de seguridad en red (Binance REST/WS), separación de secretos (`credential_ref`) y verificación de alcance multi-usuario.

---

## 3. 🔬 Análisis y Estudios Técnicos (`analisis_y_estudios/`)
Investigaciones profundas y fundamentos de bajo nivel:
- **[`REPORTE_ARQUITECTURA_MIGRACION_GO.md`](analisis_y_estudios/REPORTE_ARQUITECTURA_MIGRACION_GO.md):** Análisis de hardware (Caché L1/L2, líneas de 64 bytes) y evaluación detallada de **AoS vs SoA**.
- **[`ANALISIS_SISTEMICO_VENUE_LEDGER.md`](analisis_y_estudios/ANALISIS_SISTEMICO_VENUE_LEDGER.md):** Auditoría preventiva del ciclo de vida del trade, resolución intra-vela en 1m y prevención de desbordes en el Ledger.
- **[`VENUE_SIMULADO_4POINT_PATH.md`](analisis_y_estudios/VENUE_SIMULADO_4POINT_PATH.md):** Análisis de resolución intra-vela (4-Point Path), necesidad de campos en la vela y evaluación de memoria de 32 bytes vs 48 bytes.
- **[`PERSISTENCIA_SQLITE_GO.md`](analisis_y_estudios/PERSISTENCIA_SQLITE_GO.md):** Consulta técnica sobre drivers Pure Go (`modernc.org/sqlite`), doble pool y modo WAL.

---

## 4. 🚀 Fases de Construcción (`fases/`)
Documentos de diseño detallado y criterios de aceptación para cada fase:
- **[`INDICE_FASES.md`](fases/INDICE_FASES.md):** Hoja de ruta maestra de las 6 fases del sistema.
- **[`FASE_1_DATOS_DISENO.md`](fases/FASE_1_DATOS_DISENO.md):** Especificación técnica detallada de la Fase 1 (Dominio de vela de 48B, SQLite Read-Only con `mmap`, resampleo determinista y detección de huecos).
- *(Próximamente: `FASE_2_MOTOR_DISENO.md`, etc.)*
