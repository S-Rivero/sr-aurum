# strategy-validator sobre el PLAN del exploratorio, v0.4 (segunda pasada)

Transcripcion textual del reporte del agente (no tiene herramienta de
escritura). Fecha: 2026-10-06. Nota del PM: despues de lanzar esta revision
Santi saco el apalancamiento del exploratorio (pasa a la Fase 6); lo que el
reporte dice sobre la tabla de apalancamiento queda como antecedente.

---

**Veredicto: no aprobar como esta.** Los hallazgos de la v0.1 estan casi todos resueltos y el motor nuevo (corto, funding, dar vuelta) es causal. Quedan un REDISEÑO acotado (la regla de decision casi no puede decir GO) y dos bloqueantes (la definicion del exceso de timing y seis huecos del pre-registro). Los tres se arreglan con texto en este documento, antes del paso 0; no hace falta otra vuelta de diseño.

Revisado: `docs/research/EXPLORATORIO_DISENO.md` v0.4 en disco (527 lineas, sin commitear), contra la v0.1 de HEAD `8042532`, mi reporte anterior, la propuesta, `CLAUDE.md`, `ROADMAP.md`, `FASES.md` y `ORQUESTADOR_FASES.md` seccion 8.

No corri backtests ni `pytest`, y no lei precios ni tasas. Las cifras de simulacion salen de series sinteticas (caminatas aleatorias) y son ilustrativas: orden de magnitud, no medicion. Lo que digo del regimen de cada ventana es conocimiento publico aproximado, no leido del store.

---

## REDISEÑO: la regla de decision esta parada en el extremo opuesto al que pidio Santi

**Donde:** seccion 5 entera (S2, cerrada) y A9.

**Que asume:** que los criterios 1 a 6, exigidos todos juntos y en dos instrumentos, dejan pasar a una familia "que demuestre potencial".

**Por que no se sostiene.** Corri la regla de decision completa sobre series sinteticas: centro por mediana de vecindad, esquinas afuera, criterios 1, 2, 3, 4 y 6, y pase en dos instrumentos. La familia es de tendencia simplificada, en sus dos variantes.

| Mundo sintetico | Pasa la familia, grilla 3x3 (como H3) | Pasa la familia, con el eje del stop casi inerte (como H2) |
|---|---|---|
| Sin edge, sin deriva | 0% | 1% |
| Sin edge, con alza y baja en descubrimiento | 1% | 4% |
| Edge de tendencia real, Sharpe neto cerca de 0,6 | 3% | 12% |
| Edge de tendencia real, Sharpe neto cerca de 1,5 | 25% | 55% |

- **En criollo:** casi nunca pasa algo sin edge (bien), pero una familia con edge bueno tampoco pasa unas 9 de cada 10 veces. NO-GO es el resultado esperable haya o no haya edge.
- **Que la tumba.** Con el edge de Sharpe 0,6, por instrumento: criterio 1 pasa cerca de 58%, criterio 2 (meseta) 34%, criterio 3 55%, criterio 6 82%. Exigir todo junto, y en dos instrumentos, lo lleva a un digito.
- **El peor es el criterio 2.** El Calmar de una ventana de dos años es muy ruidoso, y "3 de 3 vecinas con al menos la mitad" falla aunque el edge sea real.
- **Parte de esto lo pedi yo en la v0.1** (mediana, esquinas afuera, exceso de timing en tres criterios). Cada cambio baja el falso pase; todos juntos dejaron la regla donde no sirve para "encontrar potencial".
- **Lo nuevo es el tamaño.** El plan ya dice que un NO-GO es "este test no lo encontro"; la simulacion dice que no es "edge modesto probablemente no pasa" sino "edge bueno casi nunca pasa".
- **A9 no cambia esto.** Las dos variantes suben el falso pase de 1% a 2%, que no es el problema.

**Limites de la simulacion:**
- La familia es EMA mas un filtro de fuerza que no es el ADX, sin stop y con fill al cierre de la señal.
- Son dos instrumentos con correlacion 0,85, y el edge esta plantado como deriva que cambia de signo cada 80 dias.
- Son 300 caminos por mundo, con error de 1 a 3 puntos.
- Las familias reales van a dar otros numeros; no espero que cambie el orden de magnitud.

**Que cambiar** (decision de Santi: los umbrales son suyos):

- **Opcion A, la que recomiendo: calibrar antes de la primera corrida.** No abre la puerta que cerro la seccion 8, porque una serie sintetica no dice nada de la real. Texto para un paso nuevo entre el 11 y el 12:
  > **11c. Calibracion sintetica.** Con el runner y el motor reales, sobre una base sintetica (ningun dato real), se corre la regla de decision completa de la seccion 5 en cuatro mundos: sin edge y sin deriva; sin edge con un tramo de alza y otro de baja en descubrimiento; y con un edge plantado de Sharpe neto cercano a 0,5 y a 1,0. Dos instrumentos con correlacion 0,85, familias de 4h (H2 y H3), al menos 100 caminos por mundo. Se reporta cuantas veces pasa cada variante y que criterio la tumba. No entra a `corridas.jsonl` ni al N. Con ese reporte Santi confirma o cambia los umbrales UNA vez, y el cambio se commitea antes del paso 12. Despues del paso 12 no se toca nada.
- **Opcion B: dejar los umbrales y escribirlo.** En "Que significa un NO-GO":
  > Lo esperable es NO-GO aunque haya edge (calibracion ilustrativa del validador: una familia con Sharpe neto 0,6 pasa entre 3% y 12% de las veces). Un NO-GO no descarta familias ni cambia el orden del roadmap. Lo que informa es un GO y la tabla de criterios por variante.
- **No recomiendo** aflojar umbrales a ojo ahora: seria adivinar.

---

## BLOQUEANTES

### B1. El exceso de timing tiene dos sesgos mecanicos, uno a favor del largo y otro en contra del corto

**Donde:** seccion 4 (fila "Exceso de timing"), 2.1 (`hold_log_return`, `timing_excess`), criterios 1, 3 y 5 y las chicas.

La formula `L_regla - e x L_serie` solo es neutra si el retorno de "tener la serie" se puede repartir vela a vela. Con precio solo, se puede. Con funding y con el corto, no.

**(a) El funding dentro de `L_serie`, a favor del largo.**
- `hold_log_return(open_first, close_last, funding)` es una sola posicion de toda la ventana: `log(X - F)`, con `F` cobrado sobre el nocional de cada momento contra la entrada.
- Si el precio sube mucho y despues baja, `F` crece con el precio y `L_serie` queda muy por debajo de lo que paga una regla que entra y sale.
- Sintetico, sin edge, solo largo con 40% del tiempo adentro al azar, alza y baja tipo 2020 a 2022:
  - con funding de 0,02% cada 8 h, el exceso medio da +0,36 en logaritmo, cuando deberia dar cero;
  - con 0,01%, da +0,19.
- **`X - F` queda en cero o negativo y el logaritmo no existe** en 96 de 300 caminos. En un mundo tipo chica (alza fuerte y baja) pasa en 224 de 300.
- En una ventana lateral, como la de verificacion, no hay diferencia.
- Consecuencia: regala el "exceso de timing positivo" del criterio 1 a "solo largo" en las ventanas de alza, y en las chicas puede romper o dar un pase por artefacto.

**(b) La convexidad del corto, en contra del corto.**
- Un corto sin edge no rinde `-L_serie`: rinde eso menos la varianza acumulada mientras esta vendido (lo mismo que hace decaer a un ETF inverso).
- Sintetico, entradas al azar:
  - cripto 4h con medio año en corto: el lado corto da -0,26 y sale positivo 28% de las veces en vez de 50%;
  - tipo SOL: -0,69 y 16%;
  - oro siempre adentro durante 32 años: -0,56 y 15%.
- Con un edge simetrico plantado, el criterio 3 lo pasa "largo y corto" 30% de las veces contra 43% de "solo largo". Con el arreglo de abajo, 43% y 43%.
- Consecuencia: "largo y corto" cae por volatilidad, no por timing, y eso inclina la regla del GO reducido de S4 hacia "solo spot".

**Cambio** (reemplaza la fila de la seccion 4):
> **Exceso de timing** = `L_regla - f_largo x L_comprada - f_corto x L_vendida`. `L_comprada = suma por vela de log(close_t / base_t - phi_t)` y `L_vendida = suma por vela de log(max(2 - close_t / base_t + phi_t, 0,1))`, con `base_t` = cierre de la vela anterior (en la primera, su apertura) y `phi_t` = suma de `tasa x apertura_t / base_t` de los eventos de funding de esa vela (cero sin funding). Es tener la serie comprada, o vendida, a 1x y re-basada en cada vela base; el piso 0,1 es el mismo stop de liquidacion del corto. `f_largo` y `f_corto`: velas en cada lado sobre velas de la ventana. Por lado: `L_largo - f_largo x L_comprada` y `L_corto - f_corto x L_vendida`. Sin funding, `L_comprada` es `log(ultimo cierre / primera apertura)`, igual que antes.

- **En 2.1:** `passive_log_returns(opens, closes, funding_by_candle=None) -> tuple[float, float]` reemplaza a `hold_log_return`, y `timing_excess` recibe ese par.
- **Tests:** `test_timing_excess_of_random_entries_is_zero_mean` (sintetico, los dos lados, con funding), `test_passive_long_without_funding_is_plain_log_return` y `test_passive_short_is_floored`.
- **Verificado en sintetico:** con esta definicion, el exceso sin edge da entre -0,08 y +0,07 y sale positivo entre 46% y 54% de las veces, en los dos lados y con funding.

### B2. Huecos del pre-registro que quedan como libertad despues de mirar

1. **Criterio 5 de H1, segunda cuenta.**
   - Con las seis monedas como un voto, el maximo es 8 votos; "al menos 8 que cuenten" exige que no falte ninguna serie.
   - No dice que pasa si las monedas empatan 3 a 3.
   - Es el criterio que decide el GO reducido. Propuesta:
   > Primera cuenta: 60% o mas de las series que cuentan, con al menos 8. Segunda: las monedas que cuentan son un voto, positivo solo si mas de la mitad es positiva; 60% o mas de los votos, con al menos 5.
2. **Ventana de las chicas y cobertura de funding.** Escribir la regla ahora; las fechas del paso 10 son solo su resultado:
   > Ventana de cada chica: desde `max(since, primera vela, primer evento de funding)` mas el warmup del centro, hasta el corte. El `since` de 1.3 no se mueve despues del paso 3. Si lo nuevo trae huecos: `allow`, igual que en 1.5. El runner falla si dentro de una ventana sobre perpetuo hay mas de 8 h y 5 min sin evento de funding, y solo acepta una serie de funding vacia para las series de oro que el pre-registro lista. Cada corrida anota la cantidad de eventos aplicados.
   - Hoy un tramo sin funding corre en silencio con funding cero, que es optimista para el largo.
   - El relleno hacia atras es codigo nuevo y depende de [VERIFICAR 6].
3. **Con que valor se evaluan los criterios 1 y 6.**
   - Criterio 1: decir que el exceso de timing tambien es la mediana de la vecindad.
   - Criterio 6: decir que se mide en descubrimiento, sobre los trades del centro, con funding.
4. **Ejes inertes y la mediana.**
   - Hoy sus vecinas solo salen del criterio 2. Tambien tienen que salir de la mediana, para elegir el centro y para los criterios 1 y 3.
   - Si no, dos clones del centro arrastran la mediana al valor del centro, que es lo que la mediana venia a evitar.
5. **Trades `end`.** Escribir en 2.1:
   - `timing_excess`, `signed_exposure` y `leverage_limits` los incluyen (estan en el equity);
   - `trade_stats`, `trade_profile` y `breakeven_cost` no.
6. **Equity en cero.**
   - En las series de FRED (O=H=L=C) el stop de liquidacion del corto siempre llena con gap.
   - Henry Hub tuvo un dia de mas de +100% en 2021 (dato publico): la corrida "largo y corto" queda con equity cero o negativo.
   > Si un trade deja el equity en cero o menos, la corrida termina ahi, su exceso de timing cuenta como negativo, y se informa.

---

## Hallazgos de la v0.1, uno por uno

| Hallazgo | Estado | Que falta |
|---|---|---|
| REDISEÑO plan B | Resuelto (A2, un solo corte) | Nada |
| B1 regimen | Resuelto en el diseño, mal definido | B1 de este reporte |
| B1 benchmarks antes del descubrimiento | Resuelto (paso 12) | Nada |
| B2.1 mediana | Resuelto | B2.3 y B2.4 de arriba |
| B2.2 bordes | Resuelto (la tabla cubre todos los casos, tambien al sacar un eje inerte) | Nada |
| B2.3 elegibilidad | Resuelto, con tercer estado | Nada |
| B2.4 reentrada | Resuelto (A8, M1, test en los dos lados) | Nada |
| B2.5 criterio 7 | Resuelto: eliminado | Nada |
| B2.6 validacion cruzada | A medias | B2.1 de arriba |
| B2.7 empate | Resuelto | Nada |
| B3 caja y letras | Resuelto por otra via (A7). Con tasa cero el Sharpe no depende de la escala; la incoherencia desaparece | Nada |
| Sellar primero; estatico en `backtest/`; motor sintetico | Resuelto | Nada |
| Fixtures post-corte | A medias | Ver "A DECLARAR" |
| SMA, DOGE afuera, verificar la vecindad | Resuelto | Nada |
| Ejes inertes | A medias: solo el caso exactamente igual | Ver "VALE LA PENA" |
| Registro, tests de centro y 50/50, truncamiento del motor | Resuelto | Nada |
| Ruptura logaritmica, DD contra el extremo | Resuelto, informativos | Nada |
| Conteo ciego de trades | No se tomo. **La razon se sostiene:** era mi propia alternativa | Si 1.4 estaba muy errada, van a aparecer "no medibles" |
| A DECLARAR, todo | Tomado (seccion 7, fila 3) | El arranque de ventana cambio: ver abajo |

---

## Lo nuevo, punto por punto

| # | Tema | Resultado |
|---|---|---|
| a | Corto y funding en el motor | Causal y sin optimismo de fondo. `trade_net`, la equity de M2 y la cuadratica del costo de ruptura son la misma cuenta (algebra, y 2.000 casos sinteticos). La "hora de un fill" no es look-ahead; su sesgo va a "A DECLARAR" |
| b | Exceso de timing con signo | No mide lo que dice: B1. Con `e` cerca de cero queda "retorno neto positivo", sin premio por regimen. En una caminata con deriva da cero en el largo, como debe |
| c | Dos variantes | El N cierra: 12 + 27 + 9 + 27 + 27 = 102 celdas; 12 + 81 + 18 + 54 + 54 = 219 corridas; por dos, 204 y 438. Centro y criterios por variante, sin mezcla. No encontre libertad para elegir despues, salvo commitear los centros antes de verificar |
| d | Todo en perpetuos | El gate 50/50 en spot contra la estrategia en perpetuo es conservador: el benchmark no paga funding. No decide un pase a favor. El oro con `usdm_perp` y funding vacio no cambia ningun numero |
| e | Mas historia de SOL y XRP | Falta la regla escrita (B2.2). Se puede mirar: conteos, primera y ultima vela, lista de huecos, cantidad de eventos de funding y cambios de intervalo. No se puede: precios, tasas, volatilidad, señales ni trades |
| f | Apalancamiento | Las cuentas cierran: tope `1 / (3 x mae)`, dos tercios del equity, liquidacion en `1 / mae`, 11% y 6,6%. La frase "el Calmar casi no cambia" es falsa |
| g | Sello en paralelo | No encontre ventana donde codigo de un frente lea datos posteriores al corte: S se integra primero, los worktrees no tienen `data/`, y el paso 3 va despues. Quedan los [VERIFICAR] hechos a mano |
| h | Contratos de 2.1 | Signos y unidades de `gross_pct`, `funding_pct`, `path.funding` y "en posicion" son coherentes entre si y con M2. Fallan `hold_log_return` (B1) y los `end` (B2.5) |

---

## VALE LA PENA (no frena)

- **Corte interno comun por familia.**
  - Hoy BTC corta en 2022-08-24 y ETH y PAXG en 2022-11-13 (H2). Unos 81 dias, el 20% de la verificacion de BTC, estan dentro del descubrimiento de ETH, con correlacion 0,85.
  - Pasa igual en H3, H4 y H5 (18% a 20%).
  - Propuesta: el corte mas temprano entre los instrumentos de busqueda. De paso ETH gana verificacion (de 0,88 a 1,1 años).
- **Centros commiteados antes de verificar.** Partir el paso 14 en 14a (centros de todas las familias y variantes, commit) y 14b (verificacion). La regla es deterministica, pero asi queda probado.
- **La regla trivial arranca afuera.**
  - Con M1, una condicion ya prendida al empezar no entra. En una ventana que empieza en plena suba, la media de 200 dias puede pasar meses sin entrar y el benchmark "destacado" queda casi plano.
  - Propuesta: correrla una sola vez sobre toda la historia pre-corte de BTC spot y recortar su equity a cada ventana.
- **Benchmark "solo el filtro" para H3 y H4.**
  - El exceso de timing no separa el filtro diario del gatillo: en una ventana con alza y baja, el filtro solo ya da exceso positivo.
  - Una corrida informativa por centro (`buy: sma_above(1d, P)`, `sell: sma_cross_down(1d, P)`), que no suma al N.
- **Eje casi inerte.**
  - En H2 sobre BTC y ETH el stop de 8% o 12% se toca pocas veces. Un solo trade distinto y el eje deja de ser "inerte", aunque regale dos vecinas.
  - Reportar, por eje e instrumento, que fraccion de trades comparten las vecinas. Si Santi quiere, tratarlo como inerte desde 90%.
- **Tope de apalancamiento fuera de muestra.** Aplicar el `mae` de descubrimiento a los trades de verificacion y decir si aguanto. Es la unica evidencia fuera de muestra del tope y no cuesta nada.
- **Texto de "Como leerla".**
  - Sintetico, con un edge de 0,6% por trade: el Calmar va de 0,90 a 1x a 0,74 a 2x, 0,41 a 3x y negativo a 5x.
  - Con un edge mayor el Calmar sube mientras el drawdown va a 79%.
  - Propuesta:
  > Apalancar no mejora el Calmar: el CAGR crece menos que el apalancamiento y pasa a caer, y el drawdown se acerca a 100%. Un Calmar que sube con drawdown de mas de 50% no es una mejora.
  - Sacar el Calmar apalancado de la tabla final de la seccion 7 y dejar el CAGR al DD objetivo.
- **Etiqueta "pasaria sin funding".** Si "solo largo" no pasa con funding pero cumple los mismos criterios sin funding, que el resultado lo nombre. Es el caso que le importa a S4.
- **[VERIFICAR] 2, 3 y 4.** Hacerlos despues de integrar el sello, con conteos acotados al corte (por ejemplo, cuantas filas tienen O=H=L=C por año), sin imprimir precios, y anotados.
- **Conflictos de entrada.** Son imposibles por construccion en las cinco familias (las condiciones de cada lado se excluyen). Que el runner trate `conflicts > 0` como anomalia.
- **Flanco en la vela del stop.** Sumar ese caso a `test_no_reentry_after_stop_until_new_signal`: entra, porque es una señal nueva.

---

## A DECLARAR

- **Funding en el borde.**
  - `t_in <= evento < t_out` le da el evento de la hora exacta a la posicion que abre. En el exchange lo paga la que estaba abierta en ese instante, o sea la que cierra.
  - Misma cantidad de eventos por trade, distinto evento.
  - Con tasa positiva favorece al corto que abre y perjudica al largo que abre, por un evento (tipicamente 1 bp contra 30 bps de ida y vuelta).
- **Stop fechado al cierre de la vela.**
  - Es exacto mientras el funding sea cada 8 h y la vela base sea de 1h o 4h.
  - SOL tiene 75 eventos pre-corte mas de los que dan tres por dia (1.260 contra 1.185): hubo un tramo con otro intervalo. No mire cual.
- **"Solo largo" en perpetuo.** Paga un funding que en spot no existe y puede dar NO-GO a una regla viable en spot.
- **Verificacion y chicas arrancan afuera.** Una regla lenta pierde la tendencia que ya venia.
- **Corto de oro en "largo y corto".** Un pase de H2 sostenido por PAXG incluye un corto que no era operable y no tiene funding.
- **Chicas.** La suma del exceso la domina SOL, por su volatilidad.
- **Un solo modo de fill.** El deslizamiento del stop esta dentro de los 5 bps.
- **Exposicion conocida que falta en `known_exposure`:**
  - `tests/fixtures/reference/btcusdt_1h/` (indicadores sobre BTC 1h de 2024-01 a 2024-03, y ahi va a entrar `sma.csv`);
  - `RESULTADO_PAXG.md` (medido hasta 2026-09);
  - los warmups de `REFERENCIA_INDICADORES.md` (peores casos de 2024 y 2025).
  - Son microestructura e indicadores, no retornos.
- **Explicar un hueco nuevo** con el criterio de la Fase 1 mira el salto de precio a traves del hueco: solo pre-corte y solo ese numero.

---

## NO TOCAR (revisado, esta bien)

- **M1, M3 y M7.** Fill en la apertura siguiente, entrada solo en el flanco, dar vuelta en la misma apertura con dos costos, SL espejo, stop de liquidacion en +90% (conservador a 1x).
- **M8.** El nocional se valua a la apertura de la vela que contiene el evento, que ya se conoce a esa hora.
- **"En posicion".** Cada vela se cuenta una vez, tambien en un `flip`.
- **Ultima fila del camino.** Los extremos estan del lado conservador.
- **Los espejos existen en el codigo:** `ema_cross_down`, `macd_cross_down`, `rsi_overbought_reversal`, `rsi_oversold`, `bb_upper` (`>=` contra `<` en `bb_lower`, como declara el plan).
- **Lo que el plan dice del codigo de hoy es cierto:**
  - el schema solo tiene `long` y `short` y rechaza corto en spot;
  - el motor rechaza todo lo que no sea `long`;
  - `sync_funding` arranca del ultimo evento.
- **Ventanas de 1.3.** La aritmetica coincide con el store: BTC perp arranca el 2020-01-01, 8.214 velas de 4h pre-corte; ETH 6.750; cero minutos faltantes en los perpetuos.
- **Funding pre-corte.** BTC 4.445 eventos desde 2019-09-10, ETH 3.375, SOL 1.260, XRP 1.185, como dice 1.5. BTC y ETH dan justo tres por dia.
- **Costo de 15 bps en todo.** Dar vuelta paga dos lados; el costo va fuera del precio de fill.
- **Orden del sello, registro encadenado y negativa a correr con el arbol sucio.**
- **Los impresos del CLI del paso 3** (`sync`, `funding`, `gaps`) no muestran precios ni tasas. Lei `cli.py` y `gaps.py`.

---

## Decisiones pendientes de aprobacion final

| # | Sigo coincidiendo |
|---|---|
| S3 | Si |
| S4 | Si. Sumar que un NO-GO no cambia el roadmap (REDISEÑO, opcion B) |
| S7 | Si, las tres |
| S9 | Si, diciendo cuando PAXG sostiene un pase de "largo y corto" |
| S10 | Si |
| S11 | Si, con un matiz: corte interno comun por familia |
| S12 | Si; ahi van tambien las dos series pasivas de B1 |
| S13 | Si |
| S14 | Si |

---

## Que corri

**Consultas a `data/`** (solo lectura, `mode=ro`, solo metadatos; ningun precio ni tasa):

1. `market.db`: nombres de tablas y columnas.
2. `market.db`, tabla `funding`: por simbolo, conteo, primer y ultimo evento, y conteo anterior al corte.
3. `market.db`, tabla `candles`: por serie, primera y ultima vela y conteo anterior al corte.
4. `external.db`: solo nombres de tablas y columnas.

**Calculos sinteticos, sin datos de mercado:**

- Sesgo del exceso de timing con entradas al azar, con la definicion del plan y con la propuesta.
- `L_serie` con funding, como una sola posicion contra vela a vela.
- La regla de decision completa en mundos sin edge y con edge plantado.
- Consistencia de `trade_net`, M2 y la cuadratica.
- Calmar segun apalancamiento.

Los scripts quedaron en el scratchpad de la sesion, no en el repo.

**No corri:** `pytest`, `resolve` sobre los arboles, ni nada con precios reales. El codigo del plan no existe: revise un diseño.

**Confianza: MEDIA.** Lei completos el plan, el reporte anterior, el mandato, el motor, el schema, las reglas y los cargadores, y verifique algebra, aritmetica y metadatos. B1 es una cuenta y la doy por firme. El REDISEÑO sale de una simulacion simplificada de una sola familia: firme en el orden de magnitud, no en los porcentajes.

**Archivos leidos:** `docs/research/EXPLORATORIO_DISENO.md`, `docs/reportes_agentes/strategy-validator/REPORTE_VALIDACION_EXPLORATORIO_PLAN_v0.1.md`, `docs/research/PROPUESTA_EXPLORATORIO.md`, `docs/ROADMAP.md`, `docs/FASES.md`, `docs/ORQUESTADOR_FASES.md`, `src/sr_aurum/backtest/simple.py`, `src/sr_aurum/config/schema.py`, `src/sr_aurum/config/loader.py`, `src/sr_aurum/rules/_ema.py`, `_rsi.py`, `_bb.py`, `_helpers.py`, `src/sr_aurum/data/funding.py`, `resample.py`, `config/data/universe.yaml`, `external.yaml`, `tests/fixtures/reference/meta.json`. Por busqueda (no enteros): `src/sr_aurum/data/cli.py`, `src/sr_aurum/data/gaps.py`, `src/sr_aurum/rules/_macd.py` y `_adx.py`, `docs/research/RESULTADO_PAXG.md`, `docs/research/HUECOS.md`; de `tests/fixtures/binance/sources.json` y `warmup_sources.json`, solo las claves.
