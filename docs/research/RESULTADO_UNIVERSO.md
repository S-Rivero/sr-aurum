# Universo de instrumentos para un sistema de trading algorítmico en Binance (operable desde Argentina)
### Investigación al 22 de septiembre de 2026

## TL;DR
- **El universo operable recomendado son 8 instrumentos**: BTC, ETH, SOL (cripto majors, spot + perpetuo USDⓈ-M), BNB y XRP (spot + perp), DOGE (solo perp), más XAUUSDT y XAGUSDT (perpetuos de metales de Nest Exchange). Con una sleeve de USD 100, el nocional mínimo del perpetuo BTCUSDT —**100 USDT desde el 2-nov-2023**— es una restricción real: en BTC-perp apenas se abre una posición, mientras que en metales (mín. 5 USDT) y en ETH-perp (mín. 20 USDT) hay margen holgado.
- **Cambio estructural crítico (15-sep-2026)**: los perpetuos de commodities TradFi (XAUUSDT, XAGUSDT, XPTUSDT, XPDUSDT, COPPERUSDT, CLUSDT, BZUSDT y NATGASUSDT) pasaron de 24/7 a **24/5** a partir de las **15-sep-2026 21:00 UTC** (05:00 del 16-sep hora de Pekín). Dejan de operar el fin de semana (viernes 21:00 UTC a domingo 21:00 UTC). Esto **elimina las velas sintéticas de fin de semana hacia adelante**; solo existen en el histórico de enero–septiembre 2026.
- **El acceso de un residente argentino a los perpetuos TradFi de Nest Exchange queda NO VERIFICADO**: Argentina no está en la lista general de países prohibidos de Binance y Binance opera legalmente en el país (Binance Services Latinoamérica S.A. de C.V., PSAV inscripto bajo el N°76 el 11-sep-2024 ante la CNV), pero no hay documento oficial que confirme por nombre que Argentina esté habilitada para este producto regulado por la FSRA/ADGM.

---

## Key Findings

1. **Restricción regulatoria de metales.** Los TradFi Perpetual Contracts (XAUUSDT, XAGUSDT, y por extensión XPT, XPD, COPPER) los ofrece Nest Exchange Limited, entidad de Binance regulada por la FSRA del ADGM (Abu Dabi) como Recognised Investment Exchange. Un aviso oficial de la cuenta @binance (22-jul-2026) los declara "Not available to users in restricted jurisdictions, including: US, UK, EEA, Hong Kong, Singapore, and other jurisdictions on Binance's restricted list." Argentina no se menciona como restringida, pero tampoco se confirma como elegible. **[leído]** / **NO VERIFICADO** para el caso específico de Argentina.

2. **Novación al 5-ene-2026 (CONFIRMADO).** Desde el 5-ene-2026 08:00 UTC las cuentas fueron "novadas" a tres entidades ADGM: Nest Exchange Limited (matching / RIE), Nest Clearing and Custody Limited (custodia y contraparte central) y Nest Trading Limited (broker-dealer / OTC). Los términos de uso ADGM exigen consentir esa novación al seguir usando la plataforma. **[leído]**

3. **24/5 desde el 15-sep-2026.** Binance limitó los perpetuos de commodities TradFi a 24/5, eliminando además la pausa diaria de mantenimiento de 1h. Esto redefine por completo la pregunta de velas sintéticas de fin de semana. **[leído]**

4. **Cambio de intervalo de funding en metales (ruptura estructural).** XAU/XAG nacieron con funding cada 4h y cap ±0.375%; el 30-ene-2026 pasaron a 8h con cap reducido a **±0.05%** (el mismo cambio de frecuencia alcanzó a TSLAUSDT). **[leído]**

5. **Mínimos que sacan de alcance al perpetuo de BTC con USD 100.** El nocional mínimo del perpetuo BTCUSDT subió de 5.0 a **100.0 USDT** y el de ETHUSDT de 5.0 a **20.0 USDT**, efectivo el 2-nov-2023 10:00 UTC. En spot el filtro NOTIONAL mínimo es típicamente 5–10 USDT. **[leído]**

6. **Redundancia de correlación.** BTC-ETH ~0.89, BTC-SOL hasta 0.99, ETH-SOL ~0.88. Tratar BTC/ETH/SOL como apuestas independientes duplica/triplica la exposición real. **[leído]**

---

## Details

### 1. Universo recomendado para operar

Todos los perpetuos son USDⓈ-M (margen en USDT). Los volúmenes y spreads de cripto perp que no llevan cifra puntual con fecha están marcados como NO VERIFICADOS: deben tomarse en vivo del endpoint `fapi/v1/ticker/24hr` en el momento de validar.

| Instrumento | Símbolo (spot / perp) | Sleeve | Volumen diario | Spread típico | Mín. cantidad | Nocional mínimo | ¿En alcance con USD 100? |
|---|---|---|---|---|---|---|---|
| Bitcoin | BTCUSDT / BTCUSDT | Ambos | Muy alto (líder) — [cifra puntual NO VERIFICADA] | ~1 bp [NO VERIFICADO] | 0.001 BTC (perp) | **100 USDT (perp)** / ~5 USDT (spot) | Perp: al límite. Spot: sí |
| Ethereum | ETHUSDT / ETHUSDT | Ambos | Muy alto [NO VERIFICADO] | ~1–2 bp [NO VERIFICADO] | 0.001 ETH | 20 USDT (perp) / ~5 USDT (spot) | Sí |
| Solana | SOLUSDT / SOLUSDT | Ambos | Alto [NO VERIFICADO] | ~2–3 bp [NO VERIFICADO] | — [NO VERIFICADO] | ~5–20 USDT (perp) [NO VERIFICADO] | Sí |
| BNB | BNBUSDT / BNBUSDT | Conservador | Alto [NO VERIFICADO] | ~2–3 bp [NO VERIFICADO] | — | ~5–20 USDT [NO VERIFICADO] | Sí |
| XRP | XRPUSDT / XRPUSDT | Ambos | Alto [NO VERIFICADO] | ~2–3 bp [NO VERIFICADO] | — | ~5–20 USDT [NO VERIFICADO] | Sí |
| Dogecoin | — / DOGEUSDT | Agresivo | Alto [NO VERIFICADO] | ~3–5 bp [NO VERIFICADO] | — | ~5–20 USDT [NO VERIFICADO] | Sí |
| Oro | — / XAUUSDT | Ambos | ~USD 643 M (Q1 2026, BitMEX/CryptoQuant) | por confirmar | 0.001 XAU | 5 USDT | Sí |
| Plata | — / XAGUSDT | Ambos | ~USD 1.31 Bn (Q1 2026, BitMEX/CryptoQuant) | por confirmar | 0.001 XAG | 5 USDT | Sí |

- **Elección spot vs. perp:** conforme al planteo del sistema, la determina el tiempo de tenencia. La ventaja de comisión del perp (~0.11 pp por ida y vuelta) se erosiona con el funding (~0.03%/día en cripto en régimen normal), de modo que **por encima de ~4 días de tenencia el spot gana** [deducido: cruce de los dos costos que aporta el propio prompt]. Para la sleeve conservadora (días a meses), spot en long. Para short cuando corresponda, perp.
- **XAUUSDT vs. PAXG:** se mantiene el descarte de PAXG. **No hallé evidencia** de que XAUUSDT haya perdido su ventaja de liquidez o su elegibilidad para la promoción de 0% maker frente a PAXG. **[NO VERIFICADO en contra → se mantiene la premisa del usuario].**

**Funding de perpetuos:**
- Cripto majors (BTC, ETH, SOL, BNB, XRP, DOGE): funding cada 8h por defecto (00:00, 08:00, 16:00 UTC), que **cambia a cada 1h** cuando la tasa toca el cap/floor (±0.3% para BTC, a mayo 2025). Desde el 2-ene-2026 20:00 UTC+8, un contrato con funding horario **vuelve a 4h en el período 17 si |tasa|≤0.025% por 16 períodos consecutivos**. En estrés el funding se dispara y la cadencia horaria multiplica el costo de carry. **[leído]**
- XAU/XAG: funding cada 8h desde el 30-ene-2026 (antes 4h), cap ±0.05%. **[leído]**
- **Ojo con "no siempre son 8h":** el intervalo por símbolo debe leerse en vivo con `GET /fapi/v1/fundingInfo` (devuelve `fundingIntervalHours`, `fundingRateCap/Floor` solo para los símbolos que tuvieron ajustes). **[leído]**

### 2. Historia disponible y profundidad recomendada

| Instrumento | Velas 1m spot desde | Velas 1m perp desde | Funding desde | Años recomendados | Rupturas estructurales |
|---|---|---|---|---|---|
| BTC | 2017-08-17 | 2019-09-08 | ~oct-2019 | 6–8 | Min. notional 5→100 USDT (2-nov-2023); cambios de intervalo de funding |
| ETH | ~2017 [NO VERIFICADO fecha exacta] | ~2019-09 [NO VERIFICADO] | ~2019 | 5–6 | Min. notional 5→20 USDT (2-nov-2023) |
| SOL | ~ago-2020 [NO VERIFICADO] | ~2020 [NO VERIFICADO] | ~2020 | 3–4 | — |
| BNB | ~2017 [NO VERIFICADO] | ~2020 [NO VERIFICADO] | ~2020 | 3–4 | — |
| XRP | ~2018 [NO VERIFICADO] | ~2020 [NO VERIFICADO] | ~2020 | 3–4 | — |
| DOGE | — | ~2020–2021 [NO VERIFICADO] | ~2020 | 2–3 | — |
| XAUUSDT | — (no hay spot) | 2026-01-05 | 2026-01-05 | <1 (no validar) | Funding 4h→8h y cap ±0.375%→±0.05% (30-ene-2026); 24/7→24/5 (15-sep-2026) |
| XAGUSDT | — (no hay spot) | 2026-01-07 | 2026-01-07 | <1 (no validar) | Igual que XAU |

- **Fuente de fechas ancla [leído]:** spot Binance disponible desde 2017-08-17 y futuros desde 2019-09-08 (Amberdata; corroborado por CoinAPI para BTC/USDT spot data_start 2017-08-17). Las demás fechas de listado son **NO VERIFICADAS**; confirmar recorriendo los prefijos mensuales en `data.binance.vision` (p. ej. `data/spot/monthly/klines/SOLUSDT/1m/` y `data/futures/um/monthly/klines/SOLUSDT/1m/`) — el primer archivo mensual marca el inicio real de la serie. Recordá que **spot y perpetuo son series distintas**: la serie de perp de un símbolo suele empezar meses o años después que la de spot. **[deducido de la estructura de data.binance.vision]**
- **Justificación de profundidad:** BTC soporta 6–8 años porque cubre múltiples regímenes (bull 2017/2020, bear 2018/2022, chop 2023–24). SOL/XRP/BNB/DOGE tienen historia más corta; 3 años captura un régimen alcista y uno bajista sin sobreajustar a los primeros días ilíquidos. **Los metales tienen menos de un año y dos rupturas estructurales de funding/horario: NO sirven para validar nada estadísticamente; úsense solo en producción con reglas de trend simples.** No usar el máximo disponible por default: en cripto los primeros meses de cada serie tienen microestructura (spreads, profundidad) muy distinta a la actual y contaminan la validación.

### 3. Estructura de correlación

| Par | Correlación 1 año (aprox.) | Correlación 3 años (aprox.) | ¿Redundante? |
|---|---|---|---|
| BTC-ETH | ~0.89 (CryptoTicker, 90 días a 20-sep-2026) | ~0.85 | Sí |
| BTC-SOL | 0.88–0.99 (DeFiLlama, pico 0.99) | ~0.80 | Sí |
| ETH-SOL | ~0.88 (DropsTab, feb-2026) | ~0.80 | Sí |
| BTC-oro | baja/variable [NO VERIFICADO con cifra] | baja | No |
| Cripto-plata | baja/variable [NO VERIFICADO con cifra] | baja | No |

- **Apuestas redundantes:** BTC, ETH y SOL son esencialmente el mismo trade beta-cripto. La correlación se aprieta justamente en el estrés (cuando más importa el sizing): en el flush de enero-2026 SOL amplificó ~1.4x el movimiento de BTC. Correr la misma señal en los tres NO diversifica; concentra apalancamiento oculto.
- **Diversificación real:** un cripto-major (BTC como representante) + oro + plata. Oro y plata correlacionan fuerte entre sí, así que aportan ~1.5 apuestas independientes, no 2. El subconjunto genuinamente diversificado es **{BTC, oro}**, extendible a **{BTC, oro, plata}** con conciencia de la redundancia metal-metal.

### 4. Set de validación cruzada (15–20 instrumentos, NO operar)

Datos diarios. Fuentes gratuitas y sus limitaciones:

| Instrumento | Fuente gratis | Desde | Particularidades |
|---|---|---|---|
| WTI (petróleo) | FRED `DCOILWTICO` | 1986 | **Precios negativos abr-2020** (romper supuestos de log-returns); feriados US |
| Brent | FRED `DCOILBRENTEU` | 1987 | Feriados US/UK |
| Cobre | FRED `PCOPPUSDM` (mensual, IMF) | 1992 | Mensual en FRED; para diario usar Stooq (HG.F) o Barchart |
| Oro | Stooq / Yahoo GC=F | — | Feriados COMEX |
| Plata | Stooq / Yahoo SI=F | — | Feriados COMEX |
| S&P 500 | Stooq `^SPX` | serie larga (índice) | Calendario NYSE; sin volumen fiable en índice |
| Nasdaq 100 | Stooq `^NDX` | — | Calendario NYSE |
| DAX | Stooq `^DAX` | — | Calendario Xetra |
| Nikkei 225 | Stooq `^NKX` | — | Calendario Japón |
| FTSE 100 | Stooq `^FTM` | — | Calendario LSE |
| US 10Y yield | FRED `DGS10` | 1962 | Es **rendimiento, no precio**; convertir o usar como señal de tasa; feriados |
| US 2Y yield | FRED `DGS2` | 1976 | Idem |
| EUR/USD | Stooq EURUSD | — | 24/5; gaps de fin de semana |
| USD/JPY | Stooq USDJPY | — | 24/5 |
| GBP/USD | Stooq GBPUSD | — | 24/5 |
| DXY (índice dólar) | Stooq | — | — |
| VIX | FRED `VIXCLS` / Stooq | 1990 | Nivel, no retorno; media-reversión fuerte |
| Gas natural | FRED `DHHNGSP` (Henry Hub) | 1997 | Alta estacionalidad; spikes |
| Platino | Stooq | — | Baja liquidez |

Limitaciones por fuente: **FRED** tiene muchas series de commodities en frecuencia mensual (no diaria) y las series de tasas son rendimientos, no precios; **Stooq** no tiene API oficial (descarga CSV vía web con CAPTCHA), cobertura de commodities vía Barchart y de cripto vía CoinAPI, y algunas series tienen gaps; **Yahoo Finance** cambió su API y hoy requiere librerías no oficiales que se rompen periódicamente. El principio de fondo se sostiene: **la misma regla con los mismos parámetros funcionando sobre 15–20 instrumentos que nunca vas a operar es mucha más evidencia de robustez estructural que la mejor regla optimizada sobre oro solo.**

### 5. Velas sintéticas de fin de semana

**Este punto cambió radicalmente el 15-sep-2026.** Antes, los perpetuos de metales cotizaban 24/7 con índice congelado y mark price EWMA; desde entonces operan 24/5.

- **Ventana horaria (post 15-sep-2026):** los perpetuos de commodities TradFi (XAUUSDT, XAGUSDT, XPTUSDT, XPDUSDT, COPPERUSDT, CLUSDT, BZUSDT, NATGASUSDT) **NO operan de viernes 21:00 UTC a domingo 21:00 UTC**. No se generan velas nuevas en ese período. **[leído]**
- **Ventana histórica (5-ene a 15-sep-2026):** cotizaban 24/7. Cuando el subyacente estaba cerrado (aprox. viernes 21:00 UTC a domingo 21:00 UTC), **el índice se congelaba en el último valor** del subyacente y el **mark price se calculaba con EWMA** del precio del futuro, con **restricción de desviación de ±3%** para contratos de commodities. **[leído]**
- **Valor informativo de esas velas [leído — Binance Research vía CoinDesk, 11-abr-2026]:** los movimientos de fin de semana del perp de oro "predicen correctamente la dirección de la apertura del lunes en los futuros tradicionales el 89% de las veces", con correlación ≈0.80 (R²≈0.66) y un *median capture ratio* de 57%; el volumen de fin de semana promediaba ~38% del de días hábiles. Es decir: eran sintéticas pero **no ruido puro** — contenían señal direccional, aunque con captura parcial del movimiento.
- **Detección programática (para el histórico ene–sep 2026):** (a) timestamp dentro de la ventana viernes 21:00–domingo 21:00 UTC; (b) índice/precio constante entre velas consecutivas (el índice congelado produce OHLC casi planos o repetidos); (c) rango comprimido pegado a las bandas ±3%; (d) volumen anómalamente bajo (~38% del típico). Combinar (a)+(b) es lo más robusto. Hacia adelante, la detección es trivial: **no existirán velas** en la ventana de fin de semana → el hueco es un gap. **[deducido de la mecánica descrita]**
- **Recomendación:** dado el cambio a 24/5, la solución más limpia es **no generar señales en la ventana de fin de semana y tratar el hueco como un gap**, exactamente como en futuros clásicos, dimensionando más chico las posiciones que cruzan el cierre del viernes. Para el histórico ene–sep 2026, **filtrar o marcar** las velas sintéticas por timestamp antes de calcular indicadores, para que las EWMA/medias móviles no arrastren precios artificiales. No las uses para disparar entradas ni para medir volatilidad realizada.

---

## Recommendations

**Universo que elegiría (producción):**
1. **BTCUSDT** (spot + perp) — núcleo, ambos sleeves. Con la sleeve de USD 100, operar BTC **en spot** (mín. ~5 USDT) y reservar el perp solo cuando el nocional sea ≥100 USDT o para shorts.
2. **ETHUSDT** (spot + perp) — segundo cripto; perp con mín. 20 USDT, holgado para USD 100.
3. **XAUUSDT** y **XAGUSDT** (perp) — diversificación real fuera de cripto, mín. 5 USDT. **Condicionado a verificar acceso desde Argentina** (ver Caveats).
4. **SOLUSDT** (spot + perp) — opcional, aporta volatilidad para la sleeve agresiva, pero **contarlo como el mismo trade que BTC/ETH en el sizing**.

**Qué descartaría y por qué:**
- **Perpetuo BTCUSDT para la sleeve de USD 100**: nocional mínimo 100 USDT no deja margen de gestión de riesgo; usar spot.
- **Correr BTC + ETH + SOL como señales independientes**: redundante (corr. >0.85, hasta 0.99 en estrés). Elegir uno como representante beta-cripto por señal.
- **Metales para validación estadística**: <1 año e historia con dos rupturas; solo producción, con reglas de trend simples.
- **PAXG**: se mantiene descartado; sin evidencia de cambio en la ventaja de XAUUSDT.
- **Equities/ETF perps y FX perps de TradFi** (TSLA, AMZN, USDBRL, etc.): fuera de alcance por el mandato (no equities) y por historia mínima; además comparten la misma incógnita regulatoria de Nest Exchange.

**Pasos escalonados y umbrales:**
1. **Canario USD 100** en spot BTC/ETH durante 2–4 semanas, midiendo slippage real vs. modelo y confirmando que el piso de la sleeve agresiva (movimiento esperado ≥10× el costo ida y vuelta ≈0.8%) se respeta en la práctica.
2. **Verificar acceso a la pestaña [TradFi]** con cuenta de residencia argentina antes de asignar capital a metales. Si aparece activa y permite abrir posición → incorporar XAU/XAG. Si está bloqueada → **reemplazar metales por un segundo activo de baja correlación con cripto** (no hay buen sustituto dentro de Binance spot/perp cripto; considerar que en ese caso la diversificación real cae y hay que bajar el apalancamiento objetivo).
3. **Escalar a USD 1.000–3.000** solo si el drawdown observado ≤ el máximo de diseño durante el canario.
4. **Umbrales que cambian la decisión:** (a) si el nocional mínimo del perp BTC baja <50 USDT, reincorporarlo a la sleeve chica; (b) si el funding de un metal deja de ser 8h (leerlo con `fundingInfo`), recalibrar el costo de carry del modelo; (c) si Binance extiende el 24/5 a los cripto perps (hoy BTC/ETH siguen 24/7), rehacer el manejo de gaps.

---

## Caveats
- **Acceso argentino a los perpetuos TradFi (metales): NO VERIFICADO.** Argentina no figura en la lista general de países prohibidos de Binance (última actualización pública 27-feb-2024: Canadá, Países Bajos, EE.UU., Cuba, Corea del Norte, Irán, Siria, Crimea/zonas no controladas de Ucrania) y Binance opera legalmente en el país (PSAV CNV N°76, 11-sep-2024), pero **no hay fuente primaria que confirme por nombre que Argentina esté habilitada o excluida para este producto ADGM concreto**. El aviso oficial del producto excluye US/UK/EEA/Hong Kong/Singapur "y otras jurisdicciones en la lista restringida". Verificar iniciando sesión con residencia argentina o consultando soporte. El registro PSAV, además, "no implica licencia ni supervisión por parte de la CNV sobre la actividad realizada por el PSAV".
- **Onboarding específico de TradFi perps: NO VERIFICADO** un consentimiento separado, KYC adicional o test de idoneidad formal. Solo consta KYC estándar + aceptación de términos ADGM por novación + disclaimer de idoneidad.
- **Volúmenes y spreads de cripto perp: NO VERIFICADOS con cifra puntual y fecha**; tomarlos en vivo del API (`fapi/v1/ticker/24hr`) al validar. Los volúmenes de XAU (~USD 643 M) y XAG (~USD 1.31 Bn) son de Q1 2026 (BitMEX/CryptoQuant) y anteriores al paso a 24/5, que probablemente redujo el volumen agregado semanal.
- **Fechas exactas de listado de ETH/SOL/BNB/XRP/DOGE (spot y perp): NO VERIFICADAS**; confirmar en `data.binance.vision`.
- **Horario de verano/invierno:** el corte fijo a 21:00 UTC coincide con 17:00 ET en horario de verano (EDT); en invierno (EST) puede haber 1h de desfase respecto del cierre real del mercado tradicional. **NO VERIFICADO** cómo maneja Binance el DST en la ventana de no-trading.
- **Cifras de correlación** provienen de proveedores distintos (CryptoTicker, DeFiLlama, DropsTab) con ventanas y metodologías diferentes; úsense como orden de magnitud y recalcúlense con tu propia serie antes de fijar el sizing.