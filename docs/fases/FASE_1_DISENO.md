# Fase 1 — Datos: diseño detallado

Generado a partir de `docs/FASES.md` (seccion Fase 1) con
`docs/PLANTILLA_DISENO_FASE.md`. Se aprueba antes de escribir codigo. Si al
implementar aparece algo que este documento no previo, se actualiza el
documento, no se improvisa en el codigo.

Este documento tiene que bastar solo: lo implementa alguien sin acceso a la
conversacion que lo produjo. Por eso cada decision no obvia lleva la
alternativa descartada, y la seccion 10 lista los lugares donde un
implementador se puede equivocar sin que un test lo note.

Convenciones del documento:

- `F1.x` refiere a los requerimientos de `docs/FASES.md`.
- **[VERIFICAR]** marca un hecho externo que no se pudo confirmar al diseñar
  (el entorno de diseño no tenia acceso a `data.binance.vision`, a la API de
  Binance ni a Stooq). El diseño esta hecho para ser robusto a las dos
  lecturas posibles de cada uno; la seccion 11 los junta.
- **[SANTI]** marca un paso que depende de una persona, no del codigo.

Estado de partida: Fase 0 cerrada, suite verde con 128 tests, rama
`Fase_1-Datos` sobre `main`.

---

## 1. RESUMEN

Al terminar la fase existe una base SQLite de mercado (`market.db`) con velas
de 1 minuto de Binance spot y perpetuos para el universo del roadmap, cargadas
desde los dumps oficiales con checksum verificado, con clave
`(venue, symbol, '1m', ts_ms)` y precios almacenados exactos como enteros;
todo timeframe superior se deriva por resampleo verificado contra el que
publica Binance. Existe el historico de funding de los perpetuos con los
timestamps reales de cada cobro, una base separada (`external.db`) con la
serie larga diaria del oro y 15 a 20 series diarias de instrumentos que no
se operan, y una funcion que enumera huecos y un reporte que los explica.
Los diez indicadores quedan verificados contra TA-Lib con fixtures
versionados, lo que cierra la deuda conocida de siembra de EWM, empate de DM
en el ADX y warmup del PSAR, y descubre y corrige una cuarta discrepancia (la
desviacion estandar de Bollinger). Queda medido el premio de PAXG contra el
oro spot, su spread efectivo, la comparacion USDT/USDC y su comportamiento de
fin de semana, en un informe en `docs/research/`. El sistema sigue sin operar
ni tocar dinero.

---

## 2. DECISIONES

Una por cada punto de "Decisiones a tomar en el diseño" de `FASES.md`
(D1 a D5), mas las que aparecieron al diseñar y no se pueden dejar al
implementador (D6 a D12).

### D1. Herramienta de referencia externa para indicadores (F1.10)

Opciones consideradas:

| Opcion | Por que no / por que si |
|---|---|
| **TA-Lib, corrido offline una vez para generar fixtures versionados** | **Elegida.** Es la referencia de facto de la industria, sus convenciones estan documentadas (siembra SMA de los EWM, Wilder en RSI/ATR/ADX, desviacion poblacional en Bollinger) y coinciden con TradingView en todo lo que este proyecto usa. Es una libreria C con instalacion pesada, por eso NO entra a `requirements.lock` ni a CI: la corre el generador una vez y lo que se versiona es el CSV de salida mas el script exacto que lo produjo. |
| pandas_ta | Descartada. Reimplementacion en Python con convenciones mezcladas (algunos indicadores siembran, otros no), mantenimiento irregular, y se rompe con los pines de numpy. No es referencia de nada: es otro port. |
| TradingView solo | Descartada como unica fuente. No tiene API: la unica forma es exportar a mano, no se puede regenerar. Queda como **verificacion puntual manual** (seccion 6, tabla de spot-checks) para los indicadores donde TA-Lib y TradingView podrian diferir. |
| Libreria `ta` (bukosabino) | Descartada. Pure Python, sin pretension de exactitud contra nada. |
| TA-Lib en CI como dependencia | Descartada. Obliga a compilar la libreria C en el runner y a cambiar el lock por un test que no cambia entre corridas. Los fixtures versionados prueban lo mismo. |

Que significa "coincide": se compara cada rol de cada `kind` contra la salida
de TA-Lib con `rtol=1e-9, atol=1e-9`, **desde el primer indice valido de la
referencia** (`first_valid` en el archivo de metadatos del fixture) y solo
donde la referencia es finita. Antes de ese indice cada implementacion hace lo
que quiere y no se compara. Los tres casos que no encajan en ese molde:

- **PSAR.** TA-Lib decide la direccion inicial con las dos primeras velas;
  el codigo actual asume alcista. La inicializacion es irrelevante despues del
  primer flip porque el SAR se reinicia ahi. Criterio: exacto (`rtol=1e-9`)
  **desde el primer flip comun en adelante**. Adoptar la inicializacion de
  TA-Lib es opcional; el criterio no depende de eso.
- **VWAP rolling.** No es un indicador estandar (ver deuda conocida en
  `CLAUDE.md`). No hay referencia externa. Se verifica contra un calculo
  naive independiente escrito en el test (suma de `tp*vol` sobre suma de
  `vol` con un loop, no con `rolling`), y el informe de la fase lo deja
  escrito como "sin referencia externa".
- **OBV.** TA-Lib arranca en `volume[0]`; el codigo actual arranca en 0
  porque `diff()` da NaN en la primera vela. Es un offset constante, y las
  reglas solo comparan diferencias. Se compara `obv - obv[first_valid]`
  contra lo mismo de la referencia, y se documenta.

**Discrepancia esperada mas alla de la deuda conocida:** `_calc_bb` usa
`rolling().std()` de pandas, que es muestral (`ddof=1`). TA-Lib y TradingView
usan desviacion poblacional (`ddof=0`). Va a fallar la referencia y hay que
corregirlo a `ddof=0` (gana la referencia, `CLAUDE.md` seccion 4).

**Decisiones del paso 11 (Santi, 2026-09-30).** Al generar la referencia
aparecieron cuatro cosas que este diseño no preveia:

- **MACD: la referencia es `talib.EMA(close, fast) - talib.EMA(close, slow)`
  y la señal `talib.EMA(linea, signal)`, no `talib.MACD`.** `talib.MACD`
  siembra la EMA rapida con la SMA de `close[slow-fast .. slow-1]` para
  alinearla con la lenta; es una particularidad de TA-Lib. Las EMA separadas
  son la definicion estandar y la de TradingView. Las dos convergen pasado el
  warmup; solo difieren al principio.
- **Warmup: se agrandan los multiplicadores** para que `test_warmup_is_sufficient`
  pase con la tolerancia del diseño (Wilder de 7n a ~10n, EMA de 4n a ~5-6n;
  el numero exacto lo fija el test). Se prefirio a aflojar la tolerancia: el
  costo es historia al inicio del backtest, no tiempo de ejecucion, y una
  tolerancia floja deja que backtest y live vean numeros distintos
  (invariante 6). Los osciladores con signo (MACD) llevan ademas un `atol`,
  porque una tolerancia relativa cerca de cero no significa nada.
  **Re-medido en el paso 17** con el store real (10 series, 1h/4h/1d, todos
  los inicios) y margen minimo 1,2x sobre el peor caso: EMA 5n -> 6n, MACD
  6x -> 7x(slow + signal), PSAR 306 -> 330; RSI, ATR, ADX y SRSI sin cambio, y
  el SRSI pasa a llevar el mismo `atol` que el MACD
  (`docs/research/REFERENCIA_INDICADORES.md`, "Warmup medido con el store real
  (paso 17)"). **Margen subido a 1,5x** (Santi, 2026-10-02), misma medicion:
  EMA 8n, MACD 9x, RSI 19n, ATR 18n, ADX 23n, PSAR 413; SRSI sin cambio (300).
- **ADX:** TA-Lib siembra el suavizado de DM y TR con la **suma** de las
  primeras `period - 1` velas (convencion de Wilder), no con una SMA. La
  siembra del paso 12 no alcanza para el ADX; se agranda el paso 13.
- **PSAR:** en la vela del flip, TA-Lib acota el SAR con los extremos de esa
  vela y de la anterior; `_calc_psar` no. Ningun paso lo cubria; se agranda el
  paso 15.

### D2. Fuente concreta de la serie larga de oro (F1.8)

| Opcion | Por que no / por que si |
|---|---|
| **Stooq, simbolo `XAUUSD`, diario, descarga manual del CSV** | **Elegida.** Es oro spot (lo que dice el roadmap: "oro spot diario"), diario, gratis, y es la misma fuente que usa el set de validacion cruzada para indices y metales, asi que hay un solo parser. No tiene API y la descarga web tiene CAPTCHA: el archivo lo baja una persona y lo deja en `data/external/raw/stooq/xauusd_d.csv`; la ingesta si es automatica. **[VERIFICAR]** desde que fecha arranca la serie; si arranca despues de 2000 se complementa con la opcion 3. |
| FRED, serie LBMA (`GOLDAMGBD228NLBM`) | Descartada. FRED la discontinuo en 2022 por licencia de ICE Benchmark; no hay datos recientes. |
| Yahoo, `GC=F` (COMEX continuo) | Descartada como principal: es un futuro continuo con artefactos de rollover en el precio; ademas la API cambia y las librerias no oficiales se rompen. Queda como **cruce de control** opcional, ingerido por el mismo parser generico CSV si Santi lo baja. |
| Nasdaq Data Link (`LBMA/GOLD`) | Descartada. Requiere cuenta y el dataset LBMA paso a ser restringido. |
| LBMA directo | Descartada. La redistribucion esta restringida y no hay descarga historica programatica. |

**[SANTI]** Descargar el CSV de Stooq y dejarlo en la ruta indicada. El
archivo NO se versiona (licencia y tamaño; ademas `data/` esta en
`.gitignore`). Solo se versiona un fixture de 30 filas para el test del
parser.

**Verificado en el paso 9 con el archivo real** (resuelve el [VERIFICAR] de
la opcion elegida). `xauusd_d.csv` tiene 15.341 filas con cabecera
`Date,Open,High,Low,Close`, **sin `Volume`**, y tres tramos:

| Tramo | Frecuencia | Filas |
|---|---|---|
| 1793-03-01 a 1967-12-01 | trimestral | 700 |
| 1967-12-01 a 1969-05-30 | mensual | 17 |
| 1969-06-02 a 2026-09-25 | diaria habil | 14.624 |

En el tramo diario el salto mas largo es de 6 dias (Navidad de 2003), no hay
filas en fin de semana, el OHLC es coherente y hay a lo sumo 3 decimales. La
serie arranca mucho antes de 2000: no hace falta complementarla con `GC=F`
(queda como control opcional).

Decisiones:

- **Una serie, una frecuencia.** Se guarda solo lo diario, desde
  `daily_since: 1969-06-02` (declarado en `external.yaml`). Las **717 filas
  previas se descartan** y se cuentan: `external_meta.rows_discarded = 717`,
  y el reporte de `sync_external` lo dice. Alternativa descartada: guardarlas
  aparte con su frecuencia. Necesitaba mas esquema para dos frecuencias
  distintas que nadie consume; la Fase 6 trabaja con retornos diarios, y el
  CSV crudo sigue en `data/external/raw` como origen.
- **Sin volumen.** `external_daily` no tiene columna de volumen; si un
  archivo trae `Volume`, se ignora. No existe un 0 inventado.
- **Regimen de Bretton Woods.** Hasta el 15-08-1971 el oro tuvo precio
  oficial fijo: el tramo 1969-06-02 a 1971-08-15 es otro regimen. **No se
  corta ahora**; que ventana usar lo decide el research en la Fase 6.

### D3. Una base o varias, y como se particiona

| Opcion | Por que no / por que si |
|---|---|
| **Dos archivos: `market.db` (Binance: velas 1m, funding, log de ingesta) y `external.db` (series diarias externas)** | **Elegida.** Distinta fuente, distinta cadencia, distinto ciclo de vida y distinta licencia. Una maquina de research puede llevar `external.db` (unos 30 MB) sin arrastrar los 2 a 3 GB de velas. El estado (ledger, ordenes) va en un tercer archivo cuando exista (restriccion dura 3: velas y estado no comparten archivo). |
| Un archivo por `(venue, symbol)` | Descartada. Cualquier consulta cruzada (PAXG contra oro, BTC spot contra perp) necesita `ATTACH`, y un sweep que corre varios simbolos abre N conexiones. La ventaja real (borrar un simbolo = borrar un archivo) se resuelve con un `DELETE` por clave, que sobre la PK clusterizada es barato. |
| Todo en un archivo | Descartada por lo dicho arriba: mezcla ciclos de vida y licencias. |
| Particion por tabla por timeframe | No aplica: solo se almacena `1m` (F1.4) y el DDL lo fuerza con un `CHECK`. |

Dentro de `market.db` no hay particion: una tabla `candles` con PK compuesta
`(venue, symbol, timeframe, ts_ms)` y `WITHOUT ROWID`, asi la PK es el indice
clusterizado y toda lectura por serie y rango es un barrido secuencial.

### D4. Como se cachea el resampleo dentro de una corrida de sweep

| Opcion | Por que no / por que si |
|---|---|
| **Objeto explicito `FrameCache` en memoria, uno por corrida, que resamplea cada timeframe una sola vez y entrega copias superficiales** | **Elegida.** El roadmap ya lo dice: el costo es despreciable porque se hace una vez por corrida, no por combinacion. Un objeto que se pasa por parametro no es un global de proceso, asi que la Fase 6 lo puede paralelizar (un `FrameCache` por worker). Entrega `df.copy(deep=False)`: con copy-on-write de pandas 3 es gratis y evita que `populate_indicators`, que agrega columnas al DataFrame que recibe, contamine el frame cacheado de la combinacion siguiente. |
| Cache en disco de los timeframes resampleados (SQLite o Parquet) | Descartada. Contradice el espiritu de F1.4 (una sola fuente de verdad) y crea el problema de invalidacion: un hueco corregido en 1m deja el 1h viejo en disco. |
| Recalcular por combinacion de parametros | Descartada. Un sweep de 10.000 combinaciones sobre 4 años de 1m resamplea 4 millones de filas 10.000 veces por cada timeframe. |
| Cache a nivel modulo (`functools.lru_cache` sobre una funcion global) | Descartada. Es un global de proceso, invisible, y rompe la paralelizacion de F6 ("sin globals de proceso"). |

### D5. Que se hace con un hueco: rechazar, acortar o marcar (F1.6)

Elegido: **las tres, en capas distintas, y ninguna rellena.**

1. **El store guarda lo que existe.** Nunca inserta una vela inventada, ni
   por interpolacion ni por repeticion del cierre anterior. No existe una
   funcion de relleno en el paquete.
2. **`gaps.find_gaps` enumera** los intervalos faltantes de una serie para un
   rango y un paso. Es una funcion pura sobre timestamps.
3. **El cargador rechaza por defecto.** `load_frames(..., on_gap="raise")`
   lanza `GapError` con la lista de huecos si el rango pedido tiene alguno.
   Quien quiera **acortar** el rango lo hace con la lista en la mano y vuelve
   a pedir; la decision de donde arrancar es del research, no del store.
4. **`on_gap="allow"` marca.** Devuelve los frames con las filas ausentes
   (no filas NaN) y la lista de huecos adjunta en `FrameCache.gaps`; el
   resampleo agrega la columna `n_base` con cuantas velas base formaron cada
   vela superior, asi un bucket incompleto es visible.
5. **`config/data/known_gaps.yaml` explica.** Los huecos conocidos (mantenimientos
   de Binance, listado, minutos sin operaciones en series iliquidas) se
   declaran con rango y motivo. El reporte de huecos los separa en
   "explicados" y "no explicados"; el criterio de aceptacion de la fase es
   que la segunda lista este vacia o cada entrada tenga un ticket.
6. **Cuarentena de velas imposibles (2026-10-02, decision de Santi).** El
   `sync` real del paso 17 se corto en 6 series porque Binance publica
   algunas velas con valores imposibles (un `close_time` 13 s despues del
   `open_time` en BTCUSDT 2019-06; uno anterior al `open_time` en ETH y PAXG
   2020-12; SOL y XRP en la caida de spot del 2023-03-24; un
   `taker_buy_volume` mayor que el `volume` en XRPUSDT perp 2023-11), y una
   sola fila invalida fallaba el archivo entero: todo lo posterior quedaba
   como un hueco gigante. Ahora:
   - La fila **no entra a `candles`** y **no se corrige** (ni cierre, ni
     volumen): queda en `candle_quarantine` (migracion 2, seccion 4.1) con
     venue, simbolo, minuto, archivo, fila, motivo y la fila cruda. El minuto
     queda como hueco de una vela.
   - El resto del archivo y de la serie se ingiere normal; el archivo queda
     en `ingest_log` con su checksum. La cuarentena se escribe en la misma
     transaccion que esa fila de `ingest_log`: re-correr no la duplica.
   - **Solo valores, nunca estructura.** Entra en cuarentena una fila con
     las 12 columnas, todos los numeros parseables y el `open_time` en la
     grilla y en rango, cuyos valores son imposibles: `close_time` que no es
     `open_time + 59.999 ms`, OHLC incoherente, volumen o conteo negativo,
     `taker_buy_volume > volume` (lo que ya rechazaban `parse_klines` y
     `validate_candle`; no se agrego ninguna regla). Columnas, parseo,
     decimales, grilla, rango, o `open_time` y `close_time` en unidades
     distintas siguen fallando el archivo entero.
   - **Tope: `MAX_QUARANTINE_PER_FILE = 10` por archivo.** Mas que eso es un
     archivo roto (columnas corridas, otro intervalo, otra unidad), no velas
     sueltas, y falla entero. En la corrida real cada archivo roto tenia una
     sola fila; un mensual tiene hasta 44.640 (10 es el 0,02%), y una falla
     sistematica rompe todas (un diario de 1h: 24 filas).
   - **Otro intervalo es estructura (2026-10-02, revision de seguridad A1).**
     Un `close_time - open_time` de exactamente k minutos menos un tick con
     k > 1 (1h, 4h, 1d, 1w...) falla el archivo desde la primera fila, y un
     archivo con 0 velas validas y alguna en cuarentena tambien falla entero:
     un dump de 1d (una fila) no puede quedar ingerido con 0 velas.
   - **Mismo minuto, una fila valida y una imposible en el mismo archivo:**
     la valida entra y la otra queda en cuarentena. El minuto no es hueco
     (Binance publico una vela valida para el) y la fila rota queda
     registrada sin tapar ni ser tapada.
   - **Explicacion sin YAML.** Un hueco hecho solo de minutos en cuarentena
     queda explicado en el reporte con el archivo y la fila
     (`gaps.quarantine_known_gaps`); el YAML tiene precedencia. Un hueco que
     se extiende mas alla (una caida con un minuto roto al borde) sigue sin
     explicar y va a `known_gaps.yaml`. El reporte de huecos lista todas las
     velas en cuarentena con su motivo, y `sync` cuenta las nuevas por serie
     y el total de la tabla.

Alternativa descartada: rellenar con el cierre anterior y volumen cero
"porque Binance hace lo mismo". No es cierto en general (ver seccion 11 sobre
minutos sin trades) y aunque lo fuera, una vela inventada es indistinguible
de una real en el store. Si alguna vez hace falta un relleno, es una
operacion explicita en la Fase 4 sobre el frame en memoria, marcada, nunca
en el store.

### D6. Representacion numerica en el store (no listada en FASES.md; decide la exactitud)

Elegido: **`INTEGER` en unidades de `1e-8`** para precios, volumenes y
tasas de funding (`SCALE = 10**8`). Un precio de `98123.45000000` se guarda
como `9812345000000`.

Por que: Binance publica todos los numeros como texto decimal con hasta 8
decimales. Almacenarlos como `REAL` los aproxima en binario; volver a
`Decimal` desde un `float` es exactamente el modo de falla que la invariante
2 de `CLAUDE.md` prohibe (un implementador hace `Decimal(0.1)` y obtiene 55
digitos de basura). Con enteros:

- La conversion a `Decimal` para la Fase 4 (el `SimulatedVenue` llena a
  precios de vela) es exacta: `Decimal(n) / SCALE`.
- La conversion a `float64` para pandas es una division vectorizada en una
  sola funcion (`read_candles`), que es el borde permitido.
- Las sumas del resampleo (volumen, volumen en quote, trades) son exactas, y
  el test F1.5 puede exigir igualdad, no tolerancia.
- El rango entra en int64 con margen: precio de BTC `1e5 * 1e8 = 1e13`;
  volumen de DOGE por minuto `5e7 * 1e8 = 5e15`; limite `9.2e18`.

Alternativas descartadas: `REAL` (inexacto, y las sumas del resampleo
dejan de ser comparables por igualdad); `TEXT` (exacto pero el doble de
espacio y sin aritmetica en SQL); `Decimal` con `quantize` (es la decision
abierta de la Fase 3 para el ledger y no se resuelve aca: el store no decide
como cuantiza el ledger, solo no le pierde digitos).

Regla de parseo: se lee el texto con `Decimal`, se multiplica por `SCALE`, y
si el resultado no es entero **se rechaza el archivo** con un error que
nombra fila y columna. Excepcion documentada: `quote_volume` y
`taker_buy_quote_volume` son informativos (no los usa el venue) y se
redondean a 8 decimales con `ROUND_HALF_EVEN` si vienen con mas
**[VERIFICAR]** si eso ocurre en los dumps.

Para lectura humana en `sqlite3` se crea una vista `candles_h` que divide por
`1e8` y muestra `ts_utc`. Es una vista, no una tabla; no se lee desde codigo.

### D7. Origen del funding: API, no dumps (F1.7)

Elegido: **`GET /fapi/v1/fundingRate`** paginado por `startTime`/`endTime`
con `limit=1000` (sin autenticacion, peso 1), mas **`GET /fapi/v1/fundingInfo`**
para el intervalo vigente por simbolo. F1.7 lo pide literalmente asi
("los timestamps reales que devuelve la API"), el volumen es minimo (tres
eventos por dia durante ocho años son 8.760 filas, nueve llamadas) y no hay
rate limit que cuidar.

Alternativa descartada: los dumps `fundingRate` de Data Vision
**[VERIFICAR]** su existencia y columnas. Tendrian la ventaja de traer el
intervalo por evento, pero suman un parser mas para nueve llamadas, y F1.3
("dumps, no API") habla de velas, no de funding.

El intervalo historico **no se asume ni se guarda como constante**: se deriva
de la diferencia entre `fundingTime` consecutivos (`funding.intervals`) y el
vigente se guarda en `funding_info` con la fecha en que se leyo.

### D8. Cliente HTTP: `urllib.request` de la biblioteca estandar

La Fase 2 decide ccxt o httpx. Esta fase baja archivos estaticos y llama a un
endpoint publico sin firma: `urllib` alcanza, respeta `HTTPS_PROXY`, y no
agrega dependencias al lock. El acceso a la red se inyecta como un callable
(`Fetcher = Callable[[str], bytes | None]`) para que ningun test toque la
red. Cuando la Fase 2 elija cliente, reemplazar el fetcher es un cambio en
un archivo.

### D9. Punto de entrada: `python -m sr_aurum.data <subcomando>`

Un `cli.py` chico con `argparse`. Subcomandos: `sync`, `funding`, `gaps`,
`external`, `paxg-aggtrades`, `paxg-report`. Nada de logica adentro: parsea argumentos, abre
conexiones, llama a la funcion del modulo, imprime el reporte que la funcion
devuelve como texto. Regla del design-reviewer: una funcion que calcula no
imprime.

### D10. Los zips crudos se conservan en disco

`data/raw/binance/<venue>/<symbol>/<dataset>/<archivo>.zip`. Son la entrada
cruda; conservarlos permite re-ingerir sin volver a bajar (un cambio de
esquema, un bug de parseo). Cuestan del orden de 1,3 GB para el universo
completo. Estan bajo `data/`, que `.gitignore` excluye.

### D11. El paquete se llama `sr_aurum.data` y hay que corregir `.gitignore`

`FASES.md` nombra los modulos `data/...`. Pero `.gitignore` tiene la linea
`data/` sin anclar, que ignora **cualquier** directorio llamado `data`,
incluido `src/sr_aurum/data/`. Se verifico con `git check-ignore`: hoy un
`git add` del paquete no agregaria nada y no avisaria. Correccion: anclar la
regla a la raiz (`/data/`). Es el primer commit de la fase. Se mantiene el
nombre `data` de `FASES.md`; renombrar el modulo para esquivar un
`.gitignore` mal escrito seria arreglar el sintoma.

### D12. Un solo catalogo de timeframes, compartido con `pipeline`

`pipeline/warmup.py` tiene hoy `_TF_GRANULARITY_ORDER`. El resampleo
necesita el mismo catalogo con la duracion en milisegundos y la frecuencia de
pandas de cada timeframe. Dos tablas iguales en dos modulos se desincronizan;
el catalogo vive en `data/timeframes.py` y `pipeline/warmup.py` lo importa.
La restriccion dura 2 (el store no importa `config` ni `rules`) no se toca:
la dependencia va de `pipeline` hacia `data`, no al reves.

Los timeframes `3d`, `1w` y `1M` quedan en el catalogo (el arbol de reglas los
acepta) pero **el resampleo los rechaza** con `UnsupportedTimeframe`: sus
anclas de calendario (semana desde el lunes 00:00 UTC, mes desde el dia 1,
`3d` desde una epoca que Binance no documenta) no se verificaron contra un
dump (F1.5). Se habilitan cuando exista el fixture que los verifique.

---

## 3. MODULOS Y CONTRATOS

Todo bajo `src/sr_aurum/data/`. Ningun modulo de este paquete importa
`sr_aurum.config` ni `sr_aurum.rules` (restriccion dura 2). Ningun modulo
imprime: devuelven datos o texto.

Tipos comunes: `venue` es `Literal["spot", "usdm_perp"]`, los mismos
literales que `config/schema.py` usa en `Market`, pero declarados aca de
nuevo a proposito (importar `config` esta prohibido). `ts_ms` es `int`,
milisegundos UTC, etiqueta de **apertura** de la vela (convencion de Binance,
la misma que asume `_align_to_base`).

### `data/__init__.py`

Reexporta lo publico: `open_market_db`, `open_external_db`, `Candle`,
`insert_candles`, `read_candles`, `iter_candles`, `find_gaps`, `Gap`,
`GapError`, `FrameCache`, `load_frames`, `TIMEFRAMES`. **No** reexporta la
funcion `resample`: tendria el mismo nombre que el submodulo
`sr_aurum.data.resample` y lo taparia (`import sr_aurum.data.resample as m`
devolveria la funcion). Se importa desde el modulo.

### `data/timeframes.py`

```python
@dataclass(frozen=True, slots=True)
class Timeframe:
    name: str            # "1m", "1h", "1M"
    ms: int | None       # duracion fija; None para "1M"
    pandas_freq: str | None   # "1min", "1h", "24h"...; None para 3d, 1w, 1M (no se resamplean)

TIMEFRAMES: dict[str, Timeframe]   # insertado en orden de granularidad
TIMEFRAME_ORDER: list[str]         # ["1m", "3m", ..., "1M"], el de warmup.py hoy
BASE_TF: Final = "1m"

def timeframe_ms(name: str) -> int   # KeyError con lista de validos; ValueError para 1M
def floor_to_bucket(ms: int, timeframes: Iterable[str]) -> int   # inicio del bucket del tf mas grueso (min 1m)
def get_timeframe(name: str) -> Timeframe   # la unica busqueda en el catalogo; KeyError con la lista de validos

BASE_STEP_MS: Final   # timeframe_ms(BASE_TF), 60_000
DAY_MS: Final         # timeframe_ms("1d")
def day_ms(d: date) -> int         # medianoche UTC del dia, sin conversion de zona
def ms_date(ms: int) -> date       # el dia calendario UTC
def fmt_ms(ms: int | None) -> str  # "YYYY-MM-DD HH:MM" UTC, "-" si None
```

Frecuencias de pandas: los timeframes de duracion fija se expresan en
unidades fijas (`"24h"` para `1d`, `"72h"` para `3d`), nunca en `D`: para
pandas `D` es dia calendario y no respeta `origin="epoch"` (lo avisa con un
`RuntimeWarning`; `test_resample_emits_no_warning` falla si vuelve).

**`pandas_freq` es `None` para los tres de calendario, y no hay un campo
`resample_ok` aparte** (hallazgo 7 del design-reviewer: con un booleano
separado, prenderlo para `1w` activaba una frecuencia `"W-MON"` nunca
verificada, con un `origin="epoch"` que para semanas tampoco sirve).
`resample` rechaza con `UnsupportedTimeframe` cuando `pandas_freq is None`.
Habilitar uno exige escribir su frecuencia verificada contra un dump:

- `3d`: seria `"72h"`.
- `1w`: **no** se mapea a `"168h"` con `origin="epoch"`: el 1970-01-01 fue
  jueves y Binance ancla las semanas los lunes. Seria `"168h"` con origin en
  un lunes (1970-01-05 UTC), y el resampleo tendria que aceptar ese origin.
- `1M`: sin equivalente de duracion fija.

### `data/schema.py`

```python
MARKET_SCHEMA_VERSION: Final = 2     # 2: cuarentena de velas (2026-10-02)
EXTERNAL_SCHEMA_VERSION: Final = 1
MARKET_MIGRATIONS: list[Migration]      # [(1, DDL_MARKET_V1), (2, DDL_MARKET_V2)]
EXTERNAL_MIGRATIONS: list[Migration]    # [(1, DDL_EXTERNAL_V1)]

def open_market_db(path: str | Path, *, read_only: bool = False) -> sqlite3.Connection
def open_external_db(path: str | Path, *, read_only: bool = False) -> sqlite3.Connection
```

Usan `persistence.connect` y `persistence.migrate` tal como estan. En modo
`read_only` no migran: si la version es menor a la esperada lanzan
`SchemaOutdated`.

### `data/candles.py`

```python
SCALE: Final = 10**8

@dataclass(frozen=True, slots=True)
class Candle:
    ts_ms: int
    open: int; high: int; low: int; close: int      # unidades 1e-8
    volume: int; quote_volume: int; trades: int
    taker_buy_volume: int; taker_buy_quote_volume: int

class CandleInvalid(ValueError): ...    # nombra campo y valor
class CandleConflict(RuntimeError): ... # misma clave, distinto contenido

def to_scaled(text: str, *, field: str, allow_rounding: bool = False) -> int
def validate_candle(c: Candle) -> None  # grilla de 1m, rango de fechas, OHLC coherente, no negativos

@dataclass(frozen=True, slots=True)
class InsertReport:
    inserted: int
    skipped_identical: int

@dataclass(frozen=True, slots=True)
class RowConflict:
    key: int; stored: tuple | None; new: tuple

def insert_new_rows(conn, insert_sql: str, select_sql: str, scope: tuple,
                    rows: Sequence[tuple]) -> tuple[int, RowConflict | None]
def insert_candles(conn, venue: str, symbol: str, candles: Sequence[Candle],
                   *, batch_size: int = 50_000) -> InsertReport
def read_candles(conn, venue: str, symbol: str, start_ms: int, end_ms: int) -> pd.DataFrame
def iter_candles(conn, venue: str, symbol: str, start_ms: int, end_ms: int) -> Iterator[Candle]

class CandleValueInvalid(CandleInvalid): ...   # valores imposibles: cuarentena, no falla del archivo
@dataclass(frozen=True, slots=True)
class QuarantinedRow:
    filename: str; row: int; ts_ms: int; reason: str; raw: str
def insert_quarantine(conn, venue, symbol, dataset, rows, *, now_ms: int) -> None  # en la transaccion de quien llama
def read_quarantine(conn, venue: str, symbol: str) -> list[QuarantinedRow]
def count_quarantined(conn) -> int
def series_bounds(conn, venue: str, symbol: str) -> tuple[int, int] | None
```

- `insert_new_rows` es **la unica copia** del algoritmo "insertar sin pisar
  y verificar conflicto" (hallazgo 5 del design-reviewer): `executemany` con
  `ON CONFLICT DO NOTHING`, delta de `total_changes`, relectura del rango
  `[min, max + 1)` y comparacion fila por fila. Corre dentro de la
  transaccion de quien llama y devuelve `(filas nuevas, primer conflicto)`.
  `insert_candles`, `insert_funding` e `insert_daily` la usan y conservan
  cada una su `BEGIN/commit/rollback`, su excepcion y su mensaje.
- `insert_candles` (F1.2): `executemany` con `INSERT ... ON CONFLICT DO NOTHING`,
  **una transaccion por lote** de `batch_size`; si un lote falla se hace
  rollback de ese lote entero y se relanza. Si `changes()` es menor que el
  tamaño del lote, corre una consulta de comparacion sobre el rango del lote
  y lanza `CandleConflict` con la primera clave que difiere. Nunca `REPLACE`.
  `insert_candles` maneja sus propias transacciones: si la conexion ya tiene
  una abierta, falla. No ofrece un punto de enganche para escribir otra cosa
  en la transaccion del ultimo lote (ver `sync_symbol`: la atomicidad
  archivo/log sale de la idempotencia, no de compartir transaccion).
- `read_candles` devuelve `DatetimeIndex` UTC etiquetado por apertura,
  columnas `open, high, low, close, volume, quote_volume, trades,
  taker_buy_volume, taker_buy_quote_volume`. Precios y volumenes en `float64`
  (division por `SCALE`); `trades` es un conteo sin escalar y va en `int64`,
  sin dividir, para que las sumas del resampleo sigan exactas. Es **el
  unico** lugar del paquete donde un precio se vuelve `float`. Ese `float` es
  el correctamente redondeado (`float(Decimal(text))`) mientras el entero
  escalado sea `<= 2**53` (~9e15); por encima, la conversion int64 -> float64
  redondea antes de dividir y la cota es 1 ulp. Exactitud completa solo por
  `iter_candles`.
- Sin `count_candles` ni `delete_series` (hallazgo 11 del design-reviewer):
  no tenian llamadores en `src/`. `delete_series` era destructiva y sin
  subcomando; se agrega cuando exista el caso. `count_candles` quedo como
  helper de `tests/test_data_candles.py`.
- `iter_candles` devuelve enteros. Es el camino para quien necesite
  `Decimal` (Fase 4).
- Rangos: `start_ms` inclusivo, `end_ms` exclusivo, siempre.

### `data/download.py`

```python
Fetcher = Callable[[str], bytes | None]      # None en 404; excepcion en otro error
def urlopen_fetcher(url: str, *, timeout: float = 60.0) -> bytes | None

VENUE_PATH: Final = {"spot": "spot", "usdm_perp": "futures/um"}   # catalogo, no dispatch

@dataclass(frozen=True, slots=True)
class DumpRef:
    venue: str
    symbol: str
    dataset: Literal["klines", "aggTrades"]
    interval: str | None          # klines: solo BASE_TF (1m); aggTrades: None
    period: str                   # "2024-03" o "2024-03-15"
    kind: Literal["monthly", "daily"]
    @property
    def filename(self) -> str
    @property
    def url(self) -> str
    @property
    def checksum_url(self) -> str

class FetchError(RuntimeError): ...        # red o HTTP != 404, despues de los reintentos
class ChecksumMismatch(RuntimeError): ...
class DumpFormatError(ValueError): ...

@dataclass(frozen=True, slots=True)
class FetchedDump:
    path: Path
    sha256: str
    checksum_verified: bool

def plan_dumps(venue, symbol, since: date, until: date) -> list[DumpRef]   # siempre klines de 1m
def dump_path(ref: DumpRef, raw_dir: Path) -> Path   # raw_dir/binance/<venue>/<symbol>/<dataset>/<archivo>
def fetch_dump(ref: DumpRef, raw_dir: Path, *, http: Fetcher) -> FetchedDump | None   # None: zip en 404
def parse_klines(zip_path: Path) -> ParsedKlines     # candles + quarantined (D5 punto 6)
def parse_agg_trades(zip_path: Path) -> pd.DataFrame     # para paxg.py, no entra al store

@dataclass(frozen=True, slots=True)
class SyncReport:
    venue: str; symbol: str
    fetched: int; skipped_cached: int; missing_404: list[str]
    inserted: int; skipped_identical: int
    first_ts_ms: int | None; last_ts_ms: int | None
    unverified: list[str]; reverified: list[str]   # B1 del security-reviewer v0.1
    quarantined: list[QuarantinedRow]              # filas puestas en cuarentena en esta corrida

@dataclass(frozen=True, slots=True)
class SeriesFailure:          # la usan los tres sync_* (hallazgo 10 del design-reviewer)
    where: str; symbol: str; error_type: str; message: str   # where: venue o fuente externa

@dataclass(frozen=True, slots=True)
class UniverseSyncResult:
    reports: list[SyncReport]
    failures: list[SeriesFailure]

def utc_today(clock: Callable[[], datetime]) -> date     # el dia UTC; rechaza un reloj sin zona
def sync_symbol(conn, *, venue: str, symbol: str, since: date, until: date | None,
                raw_dir: Path, http: Fetcher, today: date) -> SyncReport
def sync_universe(conn, universe: list[UniverseEntry], *, raw_dir: Path,
                  http: Fetcher, today: date) -> UniverseSyncResult
```

- **`today` es siempre UTC.** El CLI lo calcula con
  `utc_today(lambda: datetime.now(timezone.utc))`; `sync_symbol` y
  `plan_dumps` lo reciben por parametro, nunca leen un reloj. A las 23:30 de
  Buenos Aires ya es el dia siguiente en UTC y el diario de "hoy local" ya
  cerro.
- `SyncReport.fetched` cuenta archivos procesados en la corrida;
  `skipped_cached`, archivos ya presentes en `ingest_log`; `first_ts_ms` y
  `last_ts_ms` son los limites de la serie almacenada al terminar.
- `sync_universe`: una serie que falla con un error **de datos o de red de
  esa serie** (`ChecksumMismatch`, `DumpFormatError`, `CandleConflict`,
  `FetchError`, exactamente esos) no emite `SyncReport` y queda en
  `failures`; el resto del universo sigue. Nunca `except Exception`:
  cualquier otra excepcion (un bug, disco lleno, base bloqueada) se propaga
  y corta la corrida, porque seguir la esconderia. El CLI devuelve 1 si
  `failures` no esta vacia.

- `urlopen_fetcher`: reintenta hasta 4 veces (2, 4, 8, 16 s) solo ante error
  de red o 5xx; otro 4xx falla de inmediato con `FetchError`; 404 devuelve
  `None`. Solo acepta `https://` y los hosts de `ALLOWED_HOSTS`
  (`data.binance.vision`, `fapi.binance.com`, `fred.stlouisfed.org`); una
  redireccion es `FetchError` (opener sin seguimiento: `urllib` reenviaria
  los headers al host nuevo), y la URL final tiene que ser la pedida. Los
  mensajes de error no llevan query string (`redact_urls`). Es solo para GET
  idempotentes: la capa de ordenes de la Fase 2 no lo reusa (invariante 5).
  A1, A2 y A3 del security-reviewer v0.1. `urlopen`, `sleep` y `monotonic`
  son atributos del modulo para que los tests los reemplacen; la firma no
  cambia.
  - **URL (A13 del security-reviewer v0.2).** Prefijo literal `https://` en
    minusculas y toda la URL en ASCII imprimible sin espacios: `urlsplit`
    pasa el esquema a minusculas (y "HTTPS://" escapaba de la redaccion), y
    un espacio corta la redaccion. `redact_urls` ignora mayusculas como red
    de seguridad. `http.client.InvalidURL` es determinista: `FetchError` sin
    reintento y sin encadenar su mensaje, que trae el selector con el query.
  - **Lectura (A14, A16).** El cuerpo se lee con `read1` en bloques de
    1 MiB hasta EOF o `MAX_RESPONSE_BYTES + 1`: sin `Content-Length`,
    `read(MAX + 1)` reservaba 1 GiB. `MAX_DOWNLOAD_SECONDS` (1 hora,
    contando reintentos) es el tope total por descarga, mirado en cada
    bloque: el `timeout` es por operacion de socket y un servidor que gotea
    la mantenia viva sin limite. Pasarlo es `FetchError` sin reintento.
    `read1` hace a lo sumo una lectura del socket por bloque; `read(n)`
    esperaria hasta juntar `n` bytes y el deadline no se miraria. El cuerpo
    se acumula en un `bytearray`: una lista de bloques chicos multiplicaba
    la memoria ~60x (A19 del security-reviewer v0.3). El deadline es uno
    por llamada, no por intento, y se mira tambien antes de cada apertura y
    antes de cada espera de reintento (si la espera lo pasaria, corta ahi).
  - **Lo que el deadline NO cubre (A20 del security-reviewer v0.3).** Solo
    se mira entre operaciones; no interrumpe una operacion en curso. Quedan
    fuera el handshake TLS, la status line, los headers y los trailers de
    una respuesta chunked (`http.client` los consume dentro de un solo
    `read1`, sin tope). Cada lectura de socket sigue acotada por `timeout`,
    pero un servidor hostil de la allowlist con TLS valido puede gotear ahi
    sin limite. El tope duro va afuera, sobre el proceso: en la Fase 5, el
    cron o la unidad de systemd del VPS que corre la sincronizacion lo
    lanza con `timeout` (cron) o `RuntimeMaxSec=` (systemd).
- `plan_dumps` no recibe intervalo y `DumpRef` rechaza klines de otro
  intervalo que 1m (hallazgo 8 del design-reviewer): el store guarda solo 1m
  y `parse_klines` rechaza el resto, asi que pedir 1h bajaba zips que no se
  pueden ingerir.
- `plan_dumps`: mensual para cada mes completo dentro de `[since, until)`;
  diarios para los dias de un mes parcial: el del final (con
  `until = today`, hasta `today - 1`; el diario de hoy no existe: solo velas
  cerradas, restriccion dura 1) y el del principio si `since` no es dia 1.
- `fetch_dump` (F1.3) devuelve `FetchedDump(path, sha256, checksum_verified)`,
  o `None` si el zip da 404. Reglas:
  - **Nunca se escribe un zip sin verificar.** Se baja a memoria, se compara
    el SHA-256 con el `.CHECKSUM` publicado y recien entonces se escribe con
    un temporal en la misma carpeta y `os.replace` (no `os.rename`: en
    Windows falla si el destino existe). Si difiere, `ChecksumMismatch` y no
    queda archivo.
  - Se verifica tambien que el nombre dentro del `.CHECKSUM`
    (`"<sha256>  <nombre>"`) sea el del zip.
  - **Unica excepcion: sin `.CHECKSUM` publicado se guarda marcado.** Si el
    `.CHECKSUM` da 404, el zip se guarda y se devuelve con
    `checksum_verified=False`, que `sync_symbol` registra en `ingest_log`.
    **Solo un 404** habilita eso: un error de red o 5xx al pedir el
    `.CHECKSUM` reintenta (en el fetcher) y despues falla; nunca degrada a no
    verificado.
  - Cache: el `.CHECKSUM` verificado se guarda al lado del zip. Zip y
    `.CHECKSUM` en disco que coinciden: no va a la red. Zip en disco sin
    `.CHECKSUM` al lado **no cuenta como verificado**: se vuelve a pedir el
    `.CHECKSUM`, y solo con 404 se usa el zip con `checksum_verified=False`.
    Zip en disco que no coincide con su `.CHECKSUM`: se borra y se baja de
    nuevo.
  - **Zip sin verificar integro (A6 del security-reviewer v0.1).** Sin
    `.CHECKSUM`, el zip tiene que abrir, tener un solo CSV (o copias
    identicas, ver B3) y pasar el CRC
    (`testzip`) antes de escribirse; uno roto en disco se borra y se baja de
    nuevo. Si un zip sin verificar no parsea en `sync_symbol`, se borra. Un
    zip ilegible es `DumpFormatError` (error de serie), no `BadZipFile`.
  - **Topes de tamaño (A5).** `MAX_RESPONSE_BYTES` (1 GiB) sobre
    `Content-Length` y sobre lo leido; `MAX_CSV_BYTES` por dataset (klines
    64 MiB, aggTrades 2 GiB) sobre lo descomprimido. El porque de cada
    numero esta junto a la constante en `download.py`.
    `ZipInfo.file_size` es solo un rechazo temprano: lo declara el zip y
    puede mentir, y `ZipFile.read` descomprime todo antes de recortar al
    largo declarado (B2 del security-reviewer v0.2). El tope que acota la
    memoria es la lectura: `zf.open(...).read(cap + 1)`, que con deflate pasa
    el largo como `max_length` a zlib (con stored no hay descompresion), y
    `DumpFormatError` si se leyo mas que `cap`. Un `file_size` que miente
    hacia abajo corta la lectura y falla el CRC.
    **Solo deflate o stored (B3 del security-reviewer v0.3).** En `zipfile`
    solo la rama deflate respeta el `n` de `read(n)`; bzip2 y lzma
    descomprimen el bloque entero antes de recortar (medido: ~1 GiB de pico
    con un CSV de 512 MiB y `file_size` falso). `_csv_member` rechaza
    cualquier otro `compress_type` con `DumpFormatError` antes de abrir el
    miembro, asi que cubre `_read_rows` y `testzip`. Los dumps reales de
    `data/raw/` son todos deflate.
    **Copias identicas (A23, paso 17).** Metodo, cifrado (A24) y tope se miran
    en todas las entradas; se acepta un solo CSV o varias copias del CSV
    esperado con el mismo nombre base, `file_size` y CRC (caso real:
    `PAXGUSDT-aggTrades-2021-12.zip`, verificado, con una copia bajo
    `fsx-data/...`), y se lee la primera; directorios y archivos ajenos fallan.
- `parse_klines`: detecta cabecera (primer campo no numerico), detecta unidad
  de timestamp por magnitud (`> 10**14` es microsegundos; spot desde
  2025-01-01, confirmado en la documentacion de Binance) y convierte a ms
  **solo si el valor es multiplo exacto de 1000**; si no, `DumpFormatError`.
  Antes de descartar `close_time` verifica que `close_time - open_time` sea
  el de una vela de 1m (`59_999` ms o `59_999_999` µs): un dump de 1h tiene
  sus timestamps en la grilla de 1m y ni `validate_candle` ni el `CHECK` lo
  ven. Descarta `close_time` e `ignore`. Devuelve `ParsedKlines(candles,
  quarantined)`: las velas validadas y las filas con valores imposibles
  (`QuarantinedRow`: archivo, fila, minuto, motivo, fila cruda; D5 punto 6).
  Un error de estructura sale como `DumpFormatError` con archivo, fila y
  columna, igual que mas de `MAX_QUARANTINE_PER_FILE` filas en cuarentena.
  `validate_candle` distingue las dos clases: `CandleValueInvalid` (subclase
  de `CandleInvalid`) es valor; cualquier otro `CandleInvalid`, estructura.
- `parse_agg_trades` devuelve precio y cantidad como enteros escalados
  (unidades 1e-8), igual que el store; quien necesite `float` divide en su
  borde. Acepta 7 columnas (futuros) u 8 (spot, con `is_best_match`).
  El tiempo sale en `ts_us` (µs enteros exactos): desde 2025-01 spot trae
  `transact_time` en µs con precision sub-milisegundo, y un dump en ms se
  multiplica por 1000; `effective_spread` agrupa por hora UTC sobre `ts_us`
  y ordena por `(ts_us, agg_trade_id)`. Unidades mezcladas en un archivo,
  tiempo fuera de rango o `agg_trade_id` que no crece: `DumpFormatError`.
- `sync_symbol` planifica `[since, min(until, today))`. Para cada ref del
  plan: si el archivo esta en `ingest_log` (por `venue, symbol, dataset,
  filename`), **se saltea sin mirar el disco ni la red**: los dumps son
  inmutables, y asi borrar `data/raw` no obliga a re-descargar lo ya
  ingerido. Si no, fetch, parse, `insert_candles`, y despues de
  todos los lotes registra en `ingest_log` **en su propia transaccion**. Una
  fila en `ingest_log` significa "archivo completo". La atomicidad
  archivo/log sale de la idempotencia de `insert_candles`: si el proceso cae
  entre los lotes y el log, el archivo no figura como ingerido, la proxima
  corrida lo re-ingiere con todo `skipped_identical` y escribe el log. Un
  archivo sin filas tambien se registra (`rows = 0`). Un 404 anterior al
  primer archivo existente (en esta corrida o ya en `ingest_log`) es normal:
  la serie no estaba listada, y no dispara pedidos diarios. Un 404 mensual
  posterior se reintenta con los 28 a 31 diarios de ese mes; si ninguno
  existe, el mes queda en `missing_404`; si faltan algunos, quedan esos
  diarios. Un 404 diario posterior al listado queda en `missing_404`. Todo
  aparece como hueco en el reporte. Un `CandleConflict` se relanza con el
  nombre del archivo, que `insert_candles` no conoce. Las filas en
  cuarentena de un archivo se escriben en la misma transaccion que su fila de
  `ingest_log` (D5 punto 6), y `rows` cuenta solo las velas validas.
- **Archivos sin verificar (B1 del security-reviewer v0.1).** Un archivo
  ingerido con `checksum_verified = 0` es la unica excepcion a "en
  `ingest_log` se saltea sin red": en cada corrida se vuelve a pedir su
  `.CHECKSUM`. Si sigue en 404, queda en `SyncReport.unverified` y el CLI lo
  imprime (`sin verificar: <archivo>`). Si aparecio, se compara con el
  `sha256` de `ingest_log` (el del zip ingerido) y con el zip conservado en
  disco (D10) si esta; si coinciden, se guarda el `.CHECKSUM` al lado del zip,
  se actualiza `checksum_verified = 1` y queda en `reverified`; si no,
  `ChecksumMismatch` (falla de la serie). Nunca se re-ingieren velas. Cada
  `sync` imprime ademas el total de `checksum_verified = 0` de `ingest_log`.

### `data/gaps.py`

```python
@dataclass(frozen=True, slots=True)
class Gap:
    start_ms: int      # primera vela faltante
    end_ms: int        # exclusivo: primera vela presente despues del hueco (o fin del rango)
    missing: int       # velas faltantes = (end_ms - start_ms) // step_ms

class GapError(ValueError):
    gaps: list[Gap]

def find_gaps(ts_ms: np.ndarray, step_ms: int, *, start_ms: int | None = None,
              end_ms: int | None = None) -> list[Gap]
def gaps_for_series(conn, venue: str, symbol: str, start_ms: int, end_ms: int) -> list[Gap]

@dataclass(frozen=True, slots=True)
class KnownGap:
    venue: str | None; symbol: str | None     # None = comodin
    start_ms: int; end_ms: int; reason: str

def classify(gaps: list[Gap], known: list[KnownGap], *, venue: str, symbol: str
             ) -> tuple[list[tuple[Gap, KnownGap]], list[Gap]]
@dataclass(frozen=True, slots=True)
class SeriesGaps:
    entry: UniverseEntry
    first_ms: int | None               # primera vela almacenada; None = sin datos
    end_ms: int                        # fin del rango revisado (exclusivo)
    explained: list[tuple[Gap, KnownGap]]
    unexplained: list[Gap]
    quarantined: list[QuarantinedRow]  # de la serie, de todas las corridas
    n_gaps: int; n_missing: int        # propiedades

def quarantine_known_gaps(rows: list[QuarantinedRow], *, venue: str, symbol: str) -> list[KnownGap]
def summarize_gaps(conn, universe: list[UniverseEntry], known: list[KnownGap], *, today: date) -> list[SeriesGaps]
def render_gap_report(summary: list[SeriesGaps]) -> str   # markdown, pura
```

- `find_gaps` es pura sobre un array ordenado de timestamps. Un timestamp
  fuera de grilla, duplicado, desordenado o fuera de `[start_ms, end_ms)`
  lanza `ValueError`: no es un hueco, es corrupcion. Sin rango, revisa entre
  el primer y el ultimo timestamp. Con rango, revisa los puntos de la grilla
  (`k * step_ms`) dentro de `[start_ms, end_ms)`, aunque los bordes no caigan
  en la grilla; un rango mas ancho que los datos produce huecos al principio
  o al final.
- `classify`: un hueco esta explicado si esta **contenido** en un
  `KnownGap` que aplique a su venue y simbolo. Solapamiento parcial no
  explica. `Gap` no sabe de que serie es (es una funcion pura sobre
  timestamps): la serie la dice quien clasifica, con `venue` y `symbol`.
- **Calculo y formato separados** (hallazgo 6 del design-reviewer):
  `summarize_gaps` consulta y clasifica; `render_gap_report` solo formatea.
  Los tests del calculo verifican estructura, no texto, y un gate posterior
  puede preguntar si hay huecos sin explicar sin parsear markdown. Que codigo
  de salida corresponde a huecos sin explicar no se decidio.
- `summarize_gaps`, rango revisado por serie: desde la **primera vela
  almacenada** (no desde `since`: los meses previos al listado, como en
  PAXG, no son hueco) hasta `until`, o hasta la medianoche UTC de `today` si
  no hay `until`. `today` es un parametro, no un reloj interno, igual que en
  `sync_symbol`. La cola faltante (por ejemplo, el diario de ayer todavia no
  publicado) es un hueco normal, sin tolerancia especial.
- `render_gap_report` muestra por serie, como linea informativa, la primera vela
  almacenada al lado del `since` declarado. No cuenta como hueco ni necesita
  `known_gap`, pero tiene que verse: si los primeros meses reales se
  perdieron, "desde la primera vela" los esconde.
- `render_gap_report`, orden de secciones: series sin datos (ninguna vela
  almacenada; por ejemplo `PAXGUSDC` si el par no existe), huecos sin
  explicar, huecos explicados con su motivo, velas en cuarentena (minuto,
  archivo, fila, motivo), tabla de series.
- Cuarentena (D5 punto 6): `summarize_gaps` clasifica contra `known` y
  despues contra `quarantine_known_gaps` (tramos de minutos consecutivos en
  cuarentena). Un hueco contenido en un tramo queda explicado con el motivo
  `en cuarentena: <archivo> fila <n>`.

### `data/resample.py`

```python
class UnsupportedTimeframe(ValueError): ...

def resample(df_base: pd.DataFrame, tf: str) -> pd.DataFrame
```

- Entrada: el frame de `read_candles` (o cualquier OHLCV con `DatetimeIndex`
  UTC etiquetado por apertura y paso `1m`). Salida: mismas columnas mas
  `n_base` (cuantas velas base formaron el bucket). Agregacion:
  `open=first, high=max, low=min, close=last, volume/quote_volume/trades/
  taker_*=sum`, con `closed="left", label="left", origin="epoch"`. Una
  columna sin agregacion conocida (por ejemplo, un indicador) es error. La
  agregacion no cambia el dtype: con enteros escalados las sumas son exactas
  (asi compara el test F1.5); con el frame `float` de `read_candles` son
  sumas `float`, suficientes para indicadores.
- Buckets sin ninguna vela base **no existen** en la salida (no filas NaN).
- **Cola en formacion, siempre descartada:** si la ultima vela base no es el
  ultimo minuto de su bucket, ese bucket se descarta. No hay parametro para
  pedirla (el `drop_open_tail=False` original se saco por el hallazgo 1 del
  design-reviewer: era un interruptor que apagaba la invariante 1). Es la vela superior "en formacion"
  respecto de los datos disponibles; entregarla es el error de Aurum en otra
  forma. Si el ultimo minuto falta por un hueco real, el bucket se pierde:
  conservador a proposito. La alineacion MTF no depende de esto: alinea por
  hora de cierre (ver `rule_classes.py` en "Codigo existente que se toca").
- **Bucket inicial parcial, siempre descartado:** si la primera vela base no
  es el primer minuto de su bucket, a ese bucket le falta el principio (su
  apertura no es la de Binance) y se descarta. Decidido por el timestamp de
  la primera vela base, no por `n_base`. Backtest y live cargan ventanas
  distintas; entregarlo haria que alimenten a los indicadores con una
  primera vela distinta.
- `tf == "1m"` devuelve una copia superficial con `n_base = 1`.

```python
class FrameCache:
    def __init__(self, base: pd.DataFrame, *, gaps: list[Gap] = ()) -> None
    gaps: list[Gap]
    def get(self, tf: str) -> pd.DataFrame       # copia superficial; resamplea una vez por tf
    def frames(self, timeframes: Iterable[str]) -> dict[str, pd.DataFrame]   # lo que espera populate_indicators
    @property
    def base_range(self) -> tuple[int, int]

def load_frames(conn, venue: str, symbol: str, timeframes: Iterable[str],
                start_ms: int, end_ms: int, *, on_gap: Literal["raise", "allow"] = "raise") -> FrameCache
```

- `FrameCache.base_range` es `[primera, ultima + 1m)` de las velas base
  cargadas. Hoy solo lo usan los tests; **queda hasta la Fase 4**, donde el
  cargador del `TradingLoop` lo va a necesitar (hallazgo 11: si al diseñar
  la Fase 4 no se usa, se saca). `load_frames` resamplea los timeframes pedidos al construir el
  cache: un timeframe invalido falla ahi, no en el hot path.
- **`load_frames` alinea `start_ms` hacia abajo** con
  `timeframes.floor_to_bucket(start_ms, timeframes)`: al inicio de un bucket
  del timeframe mas grueso pedido. Asi el primer bucket superior no se
  descarta por parcial. Los huecos se buscan en el rango alineado, que es el
  que se lee. Los timeframes se validan antes de alinear, para que uno no
  soportado falle como `UnsupportedTimeframe` y no como hueco (hallazgo 2
  del design-reviewer).
- **Para la Fase 4:** el cargador de live del `TradingLoop` **importa
  `floor_to_bucket`**, no reescribe la regla. Si backtest y live alinearan
  el inicio cada uno a su manera, su warmup diferiria en una vela superior,
  y el guard de truncamiento no lo ve porque trabaja sobre una sola base.

### `data/funding.py`

```python
@dataclass(frozen=True, slots=True)
class FundingEvent:
    funding_time_ms: int
    rate: int                  # unidades 1e-8 (0.0001 -> 10_000)
    mark_price: int | None     # unidades 1e-8

@dataclass(frozen=True, slots=True)
class FundingInfo:
    symbol: str; interval_hours: int; rate_cap: int | None; rate_floor: int | None

class FundingResponseError(ValueError): ...   # campo faltante, tipo raro, simbolo ajeno, no monotono
class FundingConflict(RuntimeError): ...      # mismo evento, distinto contenido

def parse_funding_page(payload: bytes | None, *, symbol: str) -> list[FundingEvent]
def parse_funding_info(payload: bytes | None) -> list[FundingInfo]
def funding_rate_url(symbol: str, start_ms: int, end_ms: int) -> str
def fetch_funding_history(symbol: str, start_ms: int, end_ms: int, *, http: Fetcher) -> list[FundingEvent]
def fetch_funding_info(*, http: Fetcher) -> list[FundingInfo]
def insert_funding(conn, venue: str, symbol: str, events: Sequence[FundingEvent]) -> InsertReport
def insert_funding_info(conn, venue: str, infos: Sequence[FundingInfo], fetched_at_ms: int) -> int
def read_funding(conn, venue: str, symbol: str, start_ms: int, end_ms: int) -> pd.DataFrame
def intervals(conn, venue: str, symbol: str) -> pd.DataFrame   # por evento: horas desde el anterior
def interval_changes(conn, venue: str, symbol: str) -> pd.DataFrame  # tramos (desde, hasta, horas)
def sync_funding(conn, symbol: str, *, since_ms: int, http: Fetcher, now_ms: int) -> InsertReport

@dataclass(frozen=True, slots=True)
class FundingSyncReport:
    symbol: str; inserted: int; skipped_identical: int

@dataclass(frozen=True, slots=True)
class FundingSyncResult:
    reports: list[FundingSyncReport]
    infos_stored: int                  # filas de funding_info (solo simbolos del universo con ajustes)
    failures: list[SeriesFailure]

def select_perps(universe: list[UniverseEntry], symbols: Collection[str] | None = None) -> list[UniverseEntry]
def sync_funding_universe(conn, perps: list[UniverseEntry], *, http: Fetcher, now_ms: int) -> FundingSyncResult
```

- `fetch_funding_history` pagina con `limit=1000` avanzando `startTime` al
  ultimo `fundingTime + 1`, **nunca al mismo valor**: la API trata
  `startTime` como inclusivo y repetirlo devolveria de nuevo el ultimo
  evento. Se detiene cuando una pagina trae menos de 1000 o supera `end_ms`.
  Timestamps no crecientes dentro de una pagina o entre paginas:
  `FundingResponseError`.
- Regla F2.7 adelantada: un campo faltante o no parseable falla; nunca un
  `.get(..., 0)` sobre `fundingRate`.
- `parse_funding_page` recibe el `symbol` pedido: una respuesta con otro
  `symbol` es error. `symbol`, `fundingTime` (entero) y `fundingRate` son
  obligatorios: vacio, ausente, `null` o no numerico lanza
  `FundingResponseError`. `markPrice` puede faltar o venir como `""` en datos
  viejos: **solo en ese campo** eso se guarda como `NULL`; un `markPrice`
  presente y no numerico sigue siendo error. Los decimales tienen que venir
  como texto JSON (asi los manda Binance): un numero JSON se rechaza como
  tipo raro, en vez de aceptarlo en silencio, y nunca pasa por `float`.
- `fundingInfo` solo devuelve los simbolos con ajustes. Un simbolo ausente
  no es error y **no se inventa una fila** en `funding_info`: su intervalo
  se lee de `intervals`. Un `fundingIntervalHours` fuera de {1, 2, 4, 8} o no
  entero es error.
- `insert_funding`: una transaccion, `ON CONFLICT DO NOTHING`, y
  `FundingConflict` si un evento repetido difiere (rollback). Nunca REPLACE.
- `read_funding` devuelve `rate` (int64) y `mark_price` (Int64 nullable) en
  enteros escalados, con indice UTC por el `fundingTime` real: el funding es
  dinero y la Fase 4 lo aplica con `Decimal`.
- `intervals`: el primer evento de una serie no tiene intervalo previo y
  queda en `NaN`; no se asumen 8 horas. `interval_changes` agrupa tramos de
  intervalo constante, redondeando a la hora entera (los `fundingTime` reales
  traen milisegundos de mas).

### `data/external.py`

```python
@dataclass(frozen=True, slots=True)
class DailyBar:
    date_ms: int                       # medianoche UTC del dia
    open: int | None; high: int | None; low: int | None
    close: int                         # unidades 1e-8; puede ser negativo (WTI abril 2020)

@dataclass(frozen=True, slots=True)
class DailySelection:
    bars: list[DailyBar]
    rows_discarded: int                # filas previas a daily_since

class ExternalFrequencyError(ValueError): ...   # salto mayor a max_gap_days en la parte diaria
class ExternalConflict(RuntimeError): ...       # mismo dia, otro valor (revision de FRED)

def parse_stooq_csv(text: str, *, name: str = "stooq") -> list[DailyBar]   # Date,Open,High,Low,Close[,Volume]
def parse_fred_csv(text: str, *, series_id: str) -> list[DailyBar]         # observation_date,<ID>; "." o "" = sin dato
def select_daily(bars, *, series: str, daily_since: date | None, max_gap_days: int = 10) -> DailySelection
def fred_url(series_id: str) -> str                  # fredgraph.csv?id=...
def fetch_fred(series_id: str, *, http: Fetcher) -> tuple[list[DailyBar], str]   # (barras, sha256 de la respuesta)
def insert_daily(conn, bars: Sequence[DailyBar], *, meta: ExternalSeries, file_sha256: str | None,
                 fetched_at_ms: int, rows_discarded: int) -> InsertReport
def read_daily(conn, source: str, symbol: str, start_ms: int, end_ms: int) -> pd.DataFrame
def local_path(meta: ExternalSeries, raw_dir: Path) -> Path   # raw_dir/<source>/<symbol en minusculas>_d.csv

@dataclass(frozen=True, slots=True)
class ExternalSyncResult:
    reports: list[ExternalReport]      # insertadas, identicas, descartadas, primera y ultima fecha
    pending: list[str]                 # archivos manuales que faltan en raw_dir [SANTI]
    failures: list[SeriesFailure]

def sync_external(conn, manifest: list[ExternalSeries], *, raw_dir: Path, http: Fetcher,
                  now_ms: int) -> ExternalSyncResult
```

- Fuentes en Fase 1: `stooq` (archivo local en
  `raw_dir/stooq/<symbol en minusculas>_d.csv`, el nombre con que baja
  Stooq, descargado a mano), `fred` (red), `csv` (cualquier archivo con
  columnas `date,open,high,low,close`, en `raw_dir/csv/`, para el cruce de
  control de oro; lo lee el mismo parser, que acepta la cabecera en
  mayusculas o minusculas). Un `source` desconocido en el manifiesto falla
  en la validacion del manifiesto, no aca. Para `external`, `raw_dir` es
  `data/external/raw` (D2), no el `data/raw` de las velas.
- **Una serie, una frecuencia.** Los parsers devuelven todas las filas;
  `select_daily` descarta (y cuenta) lo anterior a `daily_since` y, desde
  ahi, cualquier salto de mas de `max_gap_days` dias corridos (10 por
  defecto, configurable por serie) es `ExternalFrequencyError` nombrando la
  serie y las dos fechas. Sin `daily_since`, la serie entera tiene que ser
  diaria: una serie de FRED que resulte mensual falla ruidoso en vez de
  entrar. `rows_discarded` y `daily_since` quedan en `external_meta`.
- Stooq: `Volume` se acepta y se ignora (no hay columna donde guardarlo). Una
  fila vacia es un dia sin dato y no existe en la salida. Cierre sin
  apertura, maximo ni minimo: los tres en `NULL`; solo algunos: error.
- `insert_daily`: barras y metadatos en una transaccion; `ON CONFLICT DO
  NOTHING`; un dia ya guardado con otro valor lanza `ExternalConflict` con la
  serie, la fecha, el valor guardado y el nuevo, y hace rollback (tambien de
  la meta). El reemplazo explicito queda para cuando aparezca una revision
  real (seccion 8).
- **Disponibilidad (agregado despues del paso 10, observacion 1 del
  mutation-tester):** el dato fechado `d` esta disponible recien en
  `d + publication_lag_days`, a las 00:00 UTC. `date_ms` sigue siendo la
  fecha de la fuente; la disponibilidad se aplica al leer y al ingerir:
  - `read_daily` indexa por disponibilidad (`available_at`) y aplica
    `[start_ms, end_ms)` sobre ella, **siempre, sin opcion de apagarlo**:
    leer por fecha de la fuente seria look-ahead (el cierre del dia `d` no se
    conoce a las 00:00 de `d`, y una serie semanal se publica dias despues).
    La fecha de la fuente queda en la columna `date`, para auditar;
    `attrs["publication_lag_days"]` lleva el lag. Guard:
    `test_read_is_truncation_invariant` (property).
  - `available_bars(bars, *, lag_days, now_ms)` descarta al ingerir las
    barras con `fecha + lag > now` y las cuenta en
    `ExternalReport.rows_not_yet_available`. Caso tipico: un CSV de Stooq
    bajado con la sesion abierta trae la barra de hoy a medias; si entrara,
    su valor no seria el cierre y la descarga siguiente chocaria con
    `ExternalConflict`.
- `read_daily` devuelve enteros escalados (`open/high/low` Int64 nullable,
  `close` int64) y `df.attrs["kind"]` con el `kind` de la serie.
- `sync_external` aisla por serie exactamente `DumpFormatError`,
  `ExternalFrequencyError`, `ExternalConflict` y `FetchError`, como
  `sync_universe`; cualquier otra excepcion corta la corrida.

### `data/manifest.py`

Modelos Pydantic con `extra="forbid"` para los tres YAML de `config/data/`:

```python
class UniverseEntry(BaseModel):   venue, symbol, since: date, until: date | None = None, note: str = ""
class KnownGapEntry(BaseModel):   venue: str | None, symbol: str | None, start: datetime, end: datetime, reason: str
class ExternalSeries(BaseModel):  source: Literal["stooq","fred","csv"], symbol, name, kind: Literal["price","yield","level"], role: Literal["gold_validation","crossval","control"]

def load_universe(path) -> list[UniverseEntry]
def load_known_gaps(path) -> list[KnownGapEntry]
def load_external(path) -> list[ExternalSeries]
```

Rechazos: entrada duplicada, `since >= until`, `start >= end`, venue fuera
del catalogo, menos de 15 series con `role: crossval` (F1.9 lo pide como
minimo: el manifiesto lo asegura, no el codigo que lo consume).

`KnownGapEntry`:

- `start` y `end` tienen que ser UTC explicita (sufijo `Z` en el YAML). Se
  rechaza una fecha sin zona o con offset distinto de cero. PyYAML lee
  `2024-03-15 00:00:00` como `datetime` sin zona; interpretarla como hora
  local de la maquina corre el rango tres horas (mismo error que el punto 12
  de la seccion 10).
- `end` es exclusivo, como en `Gap`. `reason` no puede estar vacio.
- `to_known_gap() -> KnownGap` convierte a milisegundos. `manifest` importa
  `gaps` para eso; `gaps` importa `UniverseEntry` solo para tipado.

`known_gaps.yaml` tiene la forma `gaps: [...]`; un archivo con solo
comentarios es una lista vacia.

`ExternalSeries` (paso 9) suma `daily_since: date | None = None`,
`max_gap_days: int = 10` (positivo), `publication_lag_days: int = 1` (al
menos 1: con 0 hay look-ahead; valores por serie en la seccion 11) y
`note: str = ""`. El `symbol` se usa en
un nombre de archivo (Stooq) y en una URL (FRED): tiene que matchear
`[A-Za-z0-9^._-]{1,32}` y no contener `..`. `external.yaml` tiene la forma
`series: [...]`.

### `data/paxg.py` (F1.11, F1.12)

Funciones puras sobre frames; el CLI arma el informe.

```python
def premium_vs_gold(paxg_daily: pd.DataFrame, gold_daily: pd.DataFrame) -> pd.DataFrame
    # por dia: paxg_close, gold_close, premium_pct; solo dias con ambos
def pair_comparison(usdt_1m: pd.DataFrame, usdc_1m: pd.DataFrame) -> pd.DataFrame
    # por dia: quote_volume, trades, minutos con volumen cero, para cada par
def effective_spread(agg_trades: pd.DataFrame) -> pd.DataFrame
    # por hora: spread efectivo estimado desde la alternancia comprador/vendedor (isBuyerMaker)
def weekend_profile(paxg_1m: pd.DataFrame, gold_daily: pd.DataFrame) -> pd.DataFrame
    # por fin de semana: retorno PAXG vie 21:00 UTC -> dom 22:00 UTC, retorno oro vie close -> lun open,
    # volatilidad realizada y volumen del fin de semana contra la semana
def paxg_report(market_conn, external_conn, *, raw_dir: Path) -> str   # markdown
```

**F1.11 no se puede cumplir como esta escrito** en la parte de "spread":
los dumps de klines no traen spread, y Data Vision no publica `bookTicker`
para spot (si para futuros) **[VERIFICAR]**. Correccion propuesta: spread
**efectivo** estimado desde los dumps `aggTrades` de PAXGUSDT (precio de los
trades donde el comprador es maker contra los que no, en ventanas de una
hora), que es lo que un taker paga de verdad, mas, opcional y fuera del
codigo del sistema, una semana de muestreo en vivo de `bookTicker` que Santi
puede correr con un script de una pantalla. El informe declara cual de los
dos metodos produjo cada numero.

Los zips que lee el informe (A8 del security-reviewer v0.1): solo los que
tienen nombre de dump de aggTrades de PAXGUSDT
(`PAXGUSDT-aggTrades-AAAA-MM[-DD].zip`); el resto se lista como ignorado. El
informe dice cuantos tienen al lado un `.CHECKSUM` que coincide y nombra los
que no (sin `.CHECKSUM` o que no coincide), sin dejarlos afuera.
Un zip de `--raw` que no se puede leer (`DumpFormatError`, incluido un CSV que
no es UTF-8) hace que `paxg-report` imprima `FALLA: <mensaje redactado>` y
salga con 1 sin escribir el informe, igual que el solapamiento; un `.CHECKSUM`
que no es UTF-8 cuenta como "no coincide" (paso 17: antes era un traceback).

**Memoria (A15 del security-reviewer v0.2).** `paxg-aggtrades` y
`paxg-report` pueden ocupar **varios GB de memoria** con un mes pico de
aggTrades: el tope de 2 GiB de CSV no es el pico, porque se suman los bytes,
el texto decodificado y la lista de filas de `csv.reader` antes del
DataFrame. Por eso **se corren en la maquina de Santi, no en el VPS del bot**
(que en la Fase 5 comparte maquina con el bot, y un OOM kill no elige
proceso). Si alguna vez hiciera falta correrlos en el VPS, primero se parsea
en streaming.

### `data/cli.py` y `data/__main__.py`

```python
def main(argv: Sequence[str] | None = None, *, http: Fetcher = urlopen_fetcher,
         clock: Callable[[], datetime] = <ahora UTC>, out: TextIO | None = None) -> int
```

`http`, `clock` y `out` se inyectan para que ningun test toque la red ni el
reloj. Cada subcomando registra su funcion con `set_defaults(handler=...)`:
no hay dispatch por el nombre del subcomando. Los argumentos tienen valores
por defecto relativos a la raiz del repo, asi que `python -m sr_aurum.data
sync` alcanza.

Subcomandos y que llaman (entre corchetes, los valores por defecto):

| Subcomando | Llama a | Escribe |
|---|---|---|
| `sync [--universe config/data/universe.yaml] [--known config/data/known_gaps.yaml] [--db data/market.db] [--raw data/raw] [--out ...]` | `sync_universe`, y al final `summarize_gaps` + `render_gap_report` | tabla `candles`, `ingest_log`; una linea por serie, fallas, reporte de huecos y tamaño de la base |
| `funding [--universe ...] [--db data/market.db] [--symbols BTCUSDT,...]` | `sync_funding_universe` (simbolos y `since` de las entradas `usdm_perp` del universo; `--symbols` filtra), `interval_changes` | `funding`, `funding_info`; tramos de intervalo por simbolo |
| `gaps [--universe ...] [--known ...] [--db data/market.db] [--out docs/research/HUECOS.md]` | `summarize_gaps` + `render_gap_report`, con la base en solo lectura y sin red | markdown |
| `external [--manifest config/data/external.yaml] [--db data/external.db] [--raw data/external/raw]` | `sync_external` | `external_daily`, `external_meta`; reportes, pendientes manuales y fallas |
| `paxg-report --market-db ... --external-db ... --out docs/research/RESULTADO_PAXG.md` | `paxg_report` | markdown. **Se agrega en el paso 16**, con `paxg.py` |
| `paxg-aggtrades --since AAAA-MM-DD [--until ...] [--raw data/raw]` | `download.fetch_agg_trades` (`plan_agg_trades` + `fetch_dump`) | zips mensuales de `aggTrades` de PAXGUSDT spot y su `.CHECKSUM` en el layout de D10; nada en las bases ni en `ingest_log` (no hay ingesta). Solo meses completos: un diario y el mensual del mismo mes se superponen y `paxg-report` falla ante eso. **Agregado al cerrar el paso 16** |

`external` usa `--raw data/external/raw`, no el `data/raw` de las velas: ahi
esta el CSV bajado a mano de Stooq (D2).

Codigos de salida: 0 si todo se sincronizo; 1 si alguna serie fallo (las
fallas por serie de `UniverseSyncResult`, `FundingSyncResult` y
`ExternalSyncResult`); 2 por argumentos invalidos (`argparse`, o `--symbols`
fuera de los perpetuos del universo). Un archivo manual pendiente de
`external` no es falla: se lista y el codigo es 0. Un error inesperado se
propaga con su traceback.

### Codigo existente que se toca

| Archivo | Cambio | Por que |
|---|---|---|
| `.gitignore` | `data/` pasa a `/data/` | D11. Sin esto el paquete no entra a git. |
| `src/sr_aurum/pipeline/warmup.py` | `_TF_GRANULARITY_ORDER` se reemplaza por `from sr_aurum.data.timeframes import TIMEFRAME_ORDER`. API publica (`get_base_tf`, `calculate_candles`) intacta. | D12. |
| `src/sr_aurum/rules/rule_classes.py` | `_align_to_base(series, base_index, timeframe)` alinea por hora de cierre: la vela superior `L` se usa en la base `t` si `L + dur <= t`, con la duracion de `data.timeframes`. Error explicito para `1M` (el de `timeframe_ms`: "no tiene duracion fija"; hallazgo 3 del design-reviewer). Reemplaza `shift(1)` por fila. Sobre frames sin huecos da lo mismo; con buckets superiores faltantes cambia, y es la correccion (`shift(1)` tomaba la fila previa existente, una vela de mas atras). | Invariante 6 (seccion 8, punto 4): con `drop_open_tail`, `shift(1)` hacia que live viera una vela superior mas atrasado que el backtest. |
| `src/sr_aurum/rules/_helpers.py` | `_apply_ewm` siembra con la SMA de los primeros `period` valores (estandar y Wilder). `_calculate_true_range` devuelve NaN en la primera vela (sin cierre previo), como TA-Lib. | F1.10, deuda 1. |
| `src/sr_aurum/rules/_adx.py` | Empate exacto de DM anula los dos. Se elimina la dependencia del orden de las dos asignaciones. Suavizado de DM y TR sembrado con la suma de las primeras `period - 1` velas, como TA-Lib (decisiones del paso 11). | F1.10, deuda 2. |
| `src/sr_aurum/rules/_bb.py` | `rolling().std(ddof=0)`. | Discrepancia nueva (D1). |
| `src/sr_aurum/rules/_{ema,macd,rsi,atr,srsi,adx}.py` | `_warmup_*` con multiplicadores mas grandes, fijados por `test_warmup_is_sufficient` (paso 11). Paso 17: re-medidos con el store real, EMA 6n y MACD 7x (1,2x sobre el peor caso), fijados con recortes reales en `tests/fixtures/binance/warmup-*.csv`. Margen 1,5x (Santi, 2026-10-02): EMA 8n, MACD 9x, RSI 19n, ATR 18n, ADX 23n, SRSI sin cambio. | Invariante 6 (decisiones del paso 11). |
| `src/sr_aurum/rules/_psar.py` | `_warmup_psar` devuelve el numero medido, con la referencia a la medicion en el docstring (paso 15: 2 x 153 = 306; paso 17, con el store real: ceil(1,2 x 275) = 330; margen 1,5x, 2026-10-02: ceil(1,5 x 275) = 413). En la vela del flip, el SAR se acota con los extremos de esa vela y la anterior (decisiones del paso 11). Inicializacion: opcional alinear con TA-Lib. | F1.10, deuda 3. |
| `tests/fixtures/indicators/*.csv` | Regenerados **despues** de que cada correccion pase la referencia, un kind por commit, con el cambio anotado en el mensaje. | `CLAUDE.md` seccion 4. |
| `tests/conftest.py` | Rutas de los fixtures nuevos (`reference/`, `binance/`, `external/`). `INDICATOR_SPECS` y `PARAM_POOL` no cambian. | |
| `tests/test_indicator_parity.py` | Docstring: la cadena de evidencia ahora termina en TA-Lib. La logica no cambia. | |
| `tests/test_config_yaml.py` | El `300` del warmup del PSAR pasa al numero medido. | |
| `tests/test_truncation_invariance.py` | `_T_MIN` sube si el warmup maximo del pool supera 250. | |
| `tests/test_warmup.py` | Sin cambios de logica; verifica que el orden importado siga poniendo `1m` antes que `1M`. | |
| `CLAUDE.md` | Seccion 0 (que existe), 2 (estructura), 5 (deuda: se cierra), 6 (Fase 1 hecha). Ultimo paso. | Plantilla, paso 5. |
| `docs/fases/README.md` | Ya no esta vacio. | |

`backtest/simple.py` no se toca. Sus tests no dependen de los numeros de
los indicadores.

---

## 4. DATOS

### 4.1 `market.db`

```sql
-- migracion 1
CREATE TABLE candles (
    venue                   TEXT    NOT NULL CHECK (venue IN ('spot', 'usdm_perp')),
    symbol                  TEXT    NOT NULL CHECK (symbol = upper(symbol) AND length(symbol) BETWEEN 5 AND 20),
    timeframe               TEXT    NOT NULL CHECK (timeframe = '1m'),          -- F1.4 en el esquema
    ts_ms                   INTEGER NOT NULL CHECK (ts_ms % 60000 = 0             -- grilla de 1m
                                                    AND ts_ms >= 1500000000000     -- 2017-07-14: antes no existia Binance
                                                    AND ts_ms <  4102444800000),   -- 2100-01-01: un valor en microsegundos cae aca
    open                    INTEGER NOT NULL,   -- unidades 1e-8 (D6)
    high                    INTEGER NOT NULL,
    low                     INTEGER NOT NULL,
    close                   INTEGER NOT NULL,
    volume                  INTEGER NOT NULL CHECK (volume >= 0),
    quote_volume            INTEGER NOT NULL CHECK (quote_volume >= 0),
    trades                  INTEGER NOT NULL CHECK (trades >= 0),
    taker_buy_volume        INTEGER NOT NULL CHECK (taker_buy_volume >= 0 AND taker_buy_volume <= volume),
    taker_buy_quote_volume  INTEGER NOT NULL CHECK (taker_buy_quote_volume >= 0),
    CHECK (low > 0 AND high >= low AND high >= open AND high >= close AND low <= open AND low <= close),
    PRIMARY KEY (venue, symbol, timeframe, ts_ms)
) WITHOUT ROWID;

CREATE VIEW candles_h AS
SELECT venue, symbol, timeframe, ts_ms,
       datetime(ts_ms / 1000, 'unixepoch') AS ts_utc,
       open / 1e8 AS open, high / 1e8 AS high, low / 1e8 AS low, close / 1e8 AS close,
       volume / 1e8 AS volume, quote_volume / 1e8 AS quote_volume, trades
FROM candles;

CREATE TABLE ingest_log (
    id                 INTEGER PRIMARY KEY,
    venue              TEXT    NOT NULL,
    symbol             TEXT    NOT NULL,
    dataset            TEXT    NOT NULL,          -- 'klines-1m', 'aggTrades'
    filename           TEXT    NOT NULL,
    sha256             TEXT    NOT NULL,
    checksum_verified  INTEGER NOT NULL CHECK (checksum_verified IN (0, 1)),
    rows               INTEGER NOT NULL,
    first_ts_ms        INTEGER,
    last_ts_ms         INTEGER,
    ingested_at_ms     INTEGER NOT NULL,
    UNIQUE (venue, symbol, dataset, filename)
);

CREATE TABLE funding (
    venue            TEXT    NOT NULL CHECK (venue = 'usdm_perp'),   -- spot no paga funding
    symbol           TEXT    NOT NULL,
    funding_time_ms  INTEGER NOT NULL CHECK (funding_time_ms >= 1500000000000 AND funding_time_ms < 4102444800000),
    rate             INTEGER NOT NULL,            -- unidades 1e-8, con signo
    mark_price       INTEGER,                     -- unidades 1e-8; NULL si la API no lo trae
    PRIMARY KEY (venue, symbol, funding_time_ms)
) WITHOUT ROWID;

CREATE TABLE funding_info (
    venue           TEXT    NOT NULL CHECK (venue = 'usdm_perp'),
    symbol          TEXT    NOT NULL,
    fetched_at_ms   INTEGER NOT NULL,
    interval_hours  INTEGER NOT NULL CHECK (interval_hours IN (1, 2, 4, 8)),
    rate_cap        INTEGER,                      -- unidades 1e-8
    rate_floor      INTEGER,
    PRIMARY KEY (venue, symbol, fetched_at_ms)
) WITHOUT ROWID;

-- migracion 2 (2026-10-02, decision de Santi): cuarentena (D5, punto 6)
CREATE TABLE candle_quarantine (
    venue              TEXT    NOT NULL CHECK (venue IN ('spot', 'usdm_perp')),
    symbol             TEXT    NOT NULL CHECK (symbol = upper(symbol) AND length(symbol) BETWEEN 5 AND 20),
    timeframe          TEXT    NOT NULL CHECK (timeframe = '1m'),
    ts_ms              INTEGER NOT NULL CHECK (ts_ms % 60000 = 0             -- open_time, ya en ms
                                               AND ts_ms >= 1500000000000
                                               AND ts_ms <  4102444800000),
    dataset            TEXT    NOT NULL,          -- 'klines-1m', como en ingest_log
    filename           TEXT    NOT NULL,
    row_num            INTEGER NOT NULL CHECK (row_num >= 1),    -- fila de datos, 1 = primera despues de la cabecera
    reason             TEXT    NOT NULL CHECK (length(reason) > 0),
    raw_row            TEXT    NOT NULL CHECK (length(raw_row) > 0),  -- la fila del CSV unida por comas
    quarantined_at_ms  INTEGER NOT NULL,
    PRIMARY KEY (venue, symbol, dataset, filename, row_num)
) WITHOUT ROWID;
CREATE INDEX candle_quarantine_by_series ON candle_quarantine (venue, symbol, timeframe, ts_ms);
```

**`candle_quarantine`.** La clave es la fila del archivo, no el minuto: el
mensual y un diario pueden traer el mismo minuto roto y se registran los dos.
Se escribe en la misma transaccion que la fila de `ingest_log` del archivo:
hay cuarentena de un archivo si y solo si el archivo figura como ingerido, y
por eso el `INSERT` no lleva `ON CONFLICT` (un duplicado es un bug, no un
reintento). `raw_row` es la fila unida por comas; los dumps de Binance no
llevan comillas, asi que es la linea original.

**Indices.** Solo las claves primarias. Toda consulta del proyecto es
"una serie, un rango": prefijo `(venue, symbol, timeframe)` mas rango de
`ts_ms`, que sobre una tabla `WITHOUT ROWID` es un barrido contiguo del
B-tree. Un indice secundario sobre `ts_ms` solo serviria para "todas las
series en este minuto", consulta que nadie hace, y duplicaria el tamaño. Si
la Fase 4 la necesita, es una migracion de una linea. La excepcion es
`candle_quarantine_by_series` (migracion 2): la clave de la cuarentena es la
fila del archivo, y el reporte de huecos pregunta por serie y minuto.

**Por que los `CHECK`.** No son decorativos: el de `ts_ms` es el que
convierte un dump en microsegundos mal parseado en un error ruidoso en vez de
velas del año 57.000; el de `timeframe` es F1.4 hecho esquema; el de OHLC
atrapa un corrimiento de columnas. `validate_candle` chequea lo mismo en
Python antes del `executemany` para dar un mensaje con fila y archivo; el
`CHECK` es la red de abajo.

**`funding_time_ms` no lleva `CHECK` de grilla.** Es lo que la API
devuelve, con sus milisegundos reales (a veces `...000`, a veces no
**[VERIFICAR]**). Forzar una grilla seria "asumir tres por dia" en otra
forma (F1.7).

### 4.2 `external.db`

```sql
-- migracion 1
CREATE TABLE external_daily (
    source   TEXT    NOT NULL CHECK (source IN ('stooq', 'fred', 'csv')),
    symbol   TEXT    NOT NULL,
    date_ms  INTEGER NOT NULL CHECK (date_ms % 86400000 = 0),   -- medianoche UTC
    open     INTEGER,               -- unidades 1e-8; NULL si la fuente solo da cierre (FRED)
    high     INTEGER,
    low      INTEGER,
    close    INTEGER NOT NULL,      -- puede ser negativo: WTI, 20-abr-2020
    CHECK ((open IS NULL AND high IS NULL AND low IS NULL)
        OR (open IS NOT NULL AND high IS NOT NULL AND low IS NOT NULL
            AND high >= low AND high >= open AND high >= close AND low <= open AND low <= close)),
    PRIMARY KEY (source, symbol, date_ms)
) WITHOUT ROWID;

CREATE TABLE external_meta (
    source         TEXT NOT NULL,
    symbol         TEXT NOT NULL,
    name           TEXT NOT NULL,
    kind           TEXT NOT NULL CHECK (kind IN ('price', 'yield', 'level')),
    role           TEXT NOT NULL CHECK (role IN ('gold_validation', 'crossval', 'control')),
    file_sha256    TEXT,
    fetched_at_ms  INTEGER NOT NULL,
    daily_since    TEXT,              -- ISO; desde cuando la serie es diaria (paso 9)
    rows_discarded INTEGER NOT NULL CHECK (rows_discarded >= 0),   -- filas previas descartadas (paso 9)
    publication_lag_days INTEGER NOT NULL CHECK (publication_lag_days >= 1),  -- d disponible en d + lag
    PRIMARY KEY (source, symbol)
);
```

**El `CHECK` de OHLC lleva `IS NOT NULL` explicitos en la segunda rama.** En
SQLite un `CHECK` que evalua a `NULL` cuenta como aprobado: sin ellos, una
fila con `open` nulo y `high`/`low` presentes pasa, porque `high >= open` da
`NULL`. Lo encontro `test_partial_ohlc_is_rejected` al implementar el paso 2.
En `candles` no aplica: todas las columnas son `NOT NULL`.

`kind` existe porque el research de la Fase 6 no puede tratar un
rendimiento (`DGS10`) o un nivel (`VIXCLS`) como un precio sin decirlo:
log-retornos sobre un rendimiento no significan nada, y sobre WTI en abril
de 2020 explotan. El store no interpreta `kind`; lo guarda para que quien lea
la serie no pueda ignorarlo.

### 4.3 Migraciones

`MARKET_MIGRATIONS = [(1, DDL_MARKET_V1), (2, DDL_MARKET_V2)]`, `EXTERNAL_MIGRATIONS = [(1, DDL_EXTERNAL_V1)]`,
aplicadas con `persistence.migrate` (una transaccion por migracion, ya
testeado). No hay migracion 0 a 1 "desde Aurum": la base de Aurum no se
importa (`CLAUDE.md` seccion 7, ultimo punto).

**Atomicidad (2026-10-02, revision de seguridad A2):** cada migracion y su
`PRAGMA user_version = N` corren en una sola transaccion con `BEGIN`
explicito (antes `executescript` corria en autocommit y una falla a mitad
dejaba objetos creados con la version sin avanzar, trabando el reintento);
`test_a_migration_that_fails_halfway_leaves_nothing_behind` lo cubre.

**Las migraciones 1 son editables solo hasta el primer sync real.** En el
paso 9 se edito la migracion 1 de `external.db` (dos columnas en
`external_meta`) porque todavia no existia ninguna base real. **A partir del
primer `sync`, `funding` o `external` real (paso 17), cualquier cambio de
esquema va en una migracion nueva** (`(2, DDL_..._V2)`), nunca editando una
que ya corrio: una base creada con la version vieja no la volveria a aplicar
y quedaria con otro esquema bajo el mismo `user_version`.

**Migracion 2 de `market.db` (2026-10-02, decision de Santi): cuarentena de
velas.** Es la primera que se agrega sobre una base real. Crea
`candle_quarantine` y su indice (DDL en 4.1) y no toca ninguna tabla de la
migracion 1: `test_migration_2_applies_over_a_v1_base_with_data_without_touching_it`
crea una base con la migracion 1 y datos, la abre con el codigo nuevo y
compara las tablas fila por fila. Consecuencia operativa: `gaps` y
`paxg-report` abren en solo lectura y sobre una base en version 1 lanzan
`SchemaOutdated`; el primer `sync` (o `funding`) con el codigo nuevo la migra.

### 4.4 Estimacion de tamaño

Filas por serie-año de 1m: `365.25 * 1440 = 525.960`.

| Serie | Años (roadmap) | Filas |
|---|---|---|
| BTCUSDT spot / perp | 8 / 7 | 7,9 M |
| ETHUSDT spot / perp | 6 / 6 | 6,3 M |
| SOLUSDT spot / perp | 4 / 4 | 4,2 M |
| XRPUSDT spot / perp | 4 / 4 | 4,2 M |
| DOGEUSDT perp | 3 | 1,6 M |
| PAXGUSDT spot | todo lo listado, ~4 **[VERIFICAR]** | 2,1 M |
| PAXGUSDC spot | si existe, ~1 **[VERIFICAR]** | 0,5 M |
| **Total** | **~55 serie-años** | **~27 M** |

Bytes por fila: `ts_ms` 6, nueve enteros de 5 a 7 bytes (~54), tres textos
de clave (~20), cabecera de registro (~4): ~85 bytes. Con el llenado tipico
del B-tree, **~2,5 GB** para `candles`. `funding`: 8 años por 1.095
eventos por 5 simbolos, despreciable. `ingest_log`: ~700 filas. WAL
transitorio: hasta el tamaño de un lote. Zips crudos en `data/raw`: ~2 MB por
mes de 1m, **~1,3 GB**. `external.db`: 19 series por ~60 años por 260 dias
habiles, ~300 mil filas, **~30 MB**.

Memoria al cargar una serie entera en pandas: 4,2 M filas por 9 columnas
`float64` = ~300 MB por serie de 8 años; un `FrameCache` con 1h y 4h agrega
menos del 2%. Un sweep carga una serie por vez.

Velocidad esperada de `insert_candles` con lotes de 50.000: del orden de
300 a 500 mil filas por segundo en SQLite con WAL y `synchronous=NORMAL`;
un año de 1m son uno o dos segundos. La descarga domina: 660 archivos
mensuales de 1 a 3 MB.

### 4.5 Estructuras en memoria

Las de la seccion 3: `Candle`, `Gap`, `KnownGap`, `DumpRef`, `SyncReport`,
`FundingEvent`, `FundingInfo`, `DailyBar`, `InsertReport`, y los modelos
del manifiesto. Todas `frozen=True, slots=True`.

### 4.6 Archivos de configuracion versionados

`config/data/universe.yaml` (F1 criterio de aceptacion 1, escalas del roadmap):

```yaml
# Que series se mantienen. No implica que se operen (ROADMAP, Universo).
# since: a partir de la tabla de profundidad del roadmap, contando desde 2026-09.
series:
  - {venue: spot,      symbol: BTCUSDT,  since: 2018-09-01}
  - {venue: usdm_perp, symbol: BTCUSDT,  since: 2019-09-08}
  - {venue: spot,      symbol: ETHUSDT,  since: 2020-09-01}
  - {venue: usdm_perp, symbol: ETHUSDT,  since: 2020-09-01}
  - {venue: spot,      symbol: SOLUSDT,  since: 2022-09-01}
  - {venue: usdm_perp, symbol: SOLUSDT,  since: 2022-09-01}
  - {venue: spot,      symbol: XRPUSDT,  since: 2022-09-01}
  - {venue: usdm_perp, symbol: XRPUSDT,  since: 2022-09-01}
  - {venue: usdm_perp, symbol: DOGEUSDT, since: 2023-09-01}
  - {venue: spot,      symbol: PAXGUSDT, since: 2019-01-01, note: "serie corta: se toma entera; 404 previos al listado son normales"}
  - {venue: spot,      symbol: PAXGUSDC, since: 2019-01-01, note: "F1.11; si el par no existe, todos los meses dan 404 y el reporte lo dice"}
```

`config/data/known_gaps.yaml`: arranca vacio salvo comentarios; se llena con
lo que el reporte de huecos encuentre y se explique.

`config/data/external.yaml` (F1.8, F1.9), propuesta inicial de 18 series de
validacion cruzada tomada de `docs/research/RESULTADO_UNIVERSO.md` seccion 4:

| source | symbol | kind | role |
|---|---|---|---|
| stooq | XAUUSD | price | gold_validation |
| csv | GC_F | price | control (opcional) |
| fred | DCOILWTICO, DCOILBRENTEU, DHHNGSP | price | crossval |
| fred | DGS10, DGS2 | yield | crossval |
| fred | VIXCLS | level | crossval |
| fred | DEXUSEU, DEXJPUS, DEXUSUK, DTWEXBGS, DEXCAUS, DEXSZUS | price | crossval |
| fred | NIKKEI225, NASDAQCOM | price | crossval |
| stooq | ^DAX, ^FTM | price | crossval |
| stooq | XAGUSD | price | crossval |

Son 17 con `role: crossval` (eran 18). **`^SPX` se saco** despues del paso
10: Stooq lo renombro a `^USLC` y no esta confirmado que sea el mismo
indice; las acciones de EE.UU. las cubre `NASDAQCOM`. Con 17 se sigue
cumpliendo el minimo de 15 de F1.9. **2026-10-01 (Santi):** salen el cobre
(`HG.F`) y el platino (`PL.F`), que Stooq no ofrece para descargar (CSV vacio),
y entran `DEXCAUS` (CAD) y `DEXSZUS` (CHF) de FRED, H.10, lag 14: siguen siendo
17. **[SANTI]** confirmar o cambiar la lista; es
config, cambiarla no toca codigo. **[VERIFICAR]** que cada `id` de FRED sea
diario (varias series de commodities de FRED son mensuales, y `SP500` solo
cubre diez años; por eso el S&P sale de Stooq).

---

## 5. FLUJO

### 5.1 Sincronizar una serie de velas (F1.1, F1.2, F1.3, F1.4)

1. `cli.main(["sync", ...])` carga `manifest.load_universe`, abre
   `schema.open_market_db` (aplica la migracion 1 si la base es nueva) y
   calcula `today = utc_today(lambda: datetime.now(timezone.utc))`: el dia
   UTC, nunca el local.
2. `download.sync_universe` itera entradas; por cada una,
   `download.sync_symbol`.
3. `download.plan_dumps(venue, symbol, since, min(until, today), interval="1m")`
   devuelve la lista de `DumpRef`: mensuales para los meses completos,
   diarios para los meses parciales, nunca el dia de hoy.
4. Por cada `ref`: consulta `ingest_log` por `(venue, symbol, 'klines-1m',
   filename)`. Si existe, salta (`skipped_cached`) sin mirar el disco ni la
   red.
5. `download.fetch_dump(ref, raw_dir, http=urlopen_fetcher)` devuelve
   `FetchedDump` verificado contra el `.CHECKSUM` (reglas en la seccion 3),
   o `None` si el zip da 404.
6. `download.parse_klines(zip_path)`: abre el CSV dentro del zip, detecta
   cabecera, detecta unidad de timestamp, construye `Candle` con
   `candles.to_scaled` por columna, `candles.validate_candle` por fila. Una
   fila con estructura valida y valores imposibles va a `quarantined`, no a
   las velas (D5 punto 6); mas de `MAX_QUARANTINE_PER_FILE` falla el archivo.
7. `candles.insert_candles(conn, venue, symbol, velas, batch_size=50_000)`:
   por lote, `BEGIN`, `executemany(INSERT ... ON CONFLICT DO NOTHING)`,
   `changes()`, comparacion si hubo conflictos, `COMMIT`.
8. Despues de todos los lotes, en su propia transaccion, `INSERT INTO
   ingest_log` y, en la misma, `candles.insert_quarantine` con las filas en
   cuarentena del archivo: la fila del log significa "archivo completo". Si
   el proceso cae entre 7 y 8, la proxima corrida re-ingiere el archivo
   (todo `skipped_identical`, `inserted = 0`) y escribe el log y la
   cuarentena, una sola vez.
9. `sync_symbol` devuelve `SyncReport`; `sync_universe` devuelve
   `UniverseSyncResult` (reportes y fallas por serie); `cli` imprime una
   linea por serie (con las velas puestas en cuarentena en la corrida, una
   por linea con archivo, fila, minuto y motivo), el total de
   `candle_quarantine` y las fallas aparte.
10. Al final, `cli` corre `gaps.summarize_gaps` y `gaps.render_gap_report` sobre el universo y lo imprime
    (o lo escribe con `--out`), asi ningun `sync` termina sin decir que
    falta.

Caminos de error:

- **Checksum distinto** (paso 5): `ChecksumMismatch`, el zip no se escribe,
  el simbolo se aborta y queda en `UniverseSyncResult.failures` (con
  `error_type` y `message` separados), el resto del universo sigue; el
  `SyncReport` no se emite para ese simbolo y `cli` devuelve `1`. Nunca se
  ingiere un archivo no verificado cuando el `.CHECKSUM` existe. Lo mismo
  para `DumpFormatError`, `CandleConflict` y `FetchError`; cualquier otra
  excepcion corta la corrida.
- **Vela con valores imposibles** (paso 6, 2026-10-02): no es un error de la
  serie. Va a `candle_quarantine`, el archivo se ingiere y la serie sigue.
  Los archivos que fallaron por esto antes del cambio no estan en
  `ingest_log` y su zip verificado esta en `data/raw`: el `sync` siguiente
  los toma del disco, sin red, y continua la serie
  (`test_rerun_after_the_real_cut_resumes_from_the_failed_file`).
- **Corte a mitad de simbolo**: los archivos anteriores al que fallo quedan
  en `candles` y en `ingest_log`; la corrida siguiente solo pide los que
  faltan.
- **Timestamp en microsegundos no detectado** (paso 6): si por alguna razon
  la deteccion por magnitud fallara, `validate_candle` rechaza por rango de
  fecha y, si tambien fallara, el `CHECK` de `ts_ms` rechaza el lote entero
  y el rollback deja la base como estaba.
- **Vela con misma clave y distinto contenido** (paso 7): `CandleConflict`
  con la clave, los dos contenidos y el nombre del archivo. No se pisa. Los
  dumps son inmutables: una diferencia es un bug de parseo o un archivo
  corrupto, y hay que mirarlo.
- **404 de un mes intermedio** (paso 5): se reintenta con los diarios de ese
  mes; los que sigan en 404 quedan en `missing_404` y se ven como hueco en el
  paso 10.
- **Error de red** (paso 5): `urlopen_fetcher` reintenta hasta 4 veces con
  espera exponencial (2, 4, 8, 16 s) solo ante errores de red o `5xx`;
  ante `4xx` distinto de 404 falla de inmediato.

### 5.2 Cargar frames para research o backtest (F1.4, F1.5, F1.6)

1. `resample.load_frames(conn, "spot", "BTCUSDT", ["1h", "4h"], start_ms, end_ms)`.
2. `candles.read_candles` lee el rango de 1m y devuelve `float64`.
3. `gaps.find_gaps(index_ms, 60_000, start_ms=start_ms, end_ms=end_ms)`.
4. Con `on_gap="raise"` y lista no vacia: `GapError(gaps)`. Camino de
   error principal de esta ruta: el research recibe la lista, decide un
   `start_ms` nuevo y vuelve a llamar. Con `"allow"`: sigue.
5. `FrameCache(base, gaps=gaps)`; `cache.frames(["1h", "4h"])` llama a
   `resample.resample(base, tf)` una vez por tf y devuelve copias
   superficiales.
6. El consumidor pasa ese dict a `pipeline.populate_indicators` y a
   `evaluate_tree` como hoy; las columnas de indicadores se agregan a la
   copia, no al cache.

### 5.3 Sincronizar funding (F1.7)

1. `cli.main(["funding", ...])` carga el universo, elige los perpetuos con
   `funding.select_perps(universe, symbols)` (la unica copia de la regla,
   hallazgo 9 del design-reviewer; un simbolo fuera de los perpetuos del
   universo es error de argumentos, antes de abrir la base) y llama a
   `funding.sync_funding_universe(conn, perps, ...)`: por cada entrada, `sync_funding(conn,
   symbol, since_ms=<since de la entrada>, http=..., now_ms=...)`. Aisla por
   simbolo exactamente `FundingResponseError`, `FundingConflict` y
   `FetchError`, como `sync_universe`; cualquier otra excepcion corta la
   corrida. La orquestacion vive en el modulo, no en el CLI (D9).
2. `series_bounds`-equivalente sobre `funding`: ultimo `funding_time_ms`
   almacenado; `start = ultimo + 1` o `since_ms`.
3. `funding.fetch_funding_history` pagina con `startTime = ultimo fundingTime + 1`:
   `parse_funding_page(payload, symbol=...)` valida cada objeto (`symbol`
   igual al pedido, `fundingTime` entero y `fundingRate` obligatorios;
   `markPrice` ausente o `""` es `NULL`), convierte con `to_scaled`.
4. `funding.insert_funding` (mismo patron de conflicto que velas, una
   transaccion).
5. `funding.fetch_funding_info` y `insert_funding_info` con `now_ms`: una
   fila por simbolo que la API lista. Los ausentes no tienen fila.
6. `cli` imprime `funding.interval_changes` para el simbolo: los tramos de
   8h, 4h y 1h que la propia serie muestra. El primer evento no abre tramo:
   no tiene intervalo previo.

Camino de error: la API devuelve un `fundingRate` vacio, ausente, `null`, no
numerico o como numero JSON, o un `fundingTime` no creciente (dentro de la
pagina o respecto de la anterior): `FundingResponseError`, nada se inserta
de esa corrida. Un `symbol` distinto al pedido en la respuesta: el mismo
error. Un evento ya almacenado con otro contenido: `FundingConflict`.

### 5.4 Verificar un indicador contra la referencia (F1.10)

1. `tests/fixtures/reference/generate.py` (script versionado, no test)
   corre **una vez, en una maquina con TA-Lib** sobre
   `tests/fixtures/indicators/ohlcv.csv` y sobre
   `tests/fixtures/binance/BTCUSDT-1h-slice.csv` (2.000 velas reales),
   escribe `reference/<kind>.csv` por rol y `reference/meta.json` con
   `talib.__version__`, la llamada exacta, y `first_valid` por rol.
2. `tests/test_indicator_reference.py::test_matches_external_reference[kind]`
   calcula con `INDICATOR_CALC_CATALOG[kind]` y compara desde `first_valid`.
3. Si falla: se corrige el `_calc_*` o el helper (nunca el fixture de
   referencia), se corre la suite, y **recien entonces** se regenera el
   fixture de paridad de ese kind con `tests/fixtures/indicators/generate.py`
   (existe implicitamente hoy como el CSV; hay que dejar el script versionado).
4. El commit dice que numero cambio y por que.

Camino de error: el generador de referencia llamo a TA-Lib con parametros
que no corresponden al spec (por ejemplo `STOCHRSI` con `fastk_period`
confundido con `timeperiod`). El test "verificaria" contra basura. Mitigacion
en la seccion 6: tabla de spot-checks manuales contra TradingView, tres
valores por indicador, escritos en `docs/research/REFERENCIA_INDICADORES.md`.

### 5.5 Ingerir una serie externa (F1.8, F1.9)

1. `cli.main(["external", ...])`, `manifest.load_external`.
2. Para `source: stooq` o `csv`: lee `raw_dir/<source>/<symbol en minusculas>_d.csv`
   (con `raw_dir = data/external/raw`); si no existe, lo reporta en
   `pending` **[SANTI]** y sigue con las demas. Para `fred`:
   `fetch_fred(series_id, http)`.
3. `parse_*` produce `DailyBar`; los dias sin dato (`.` o vacio en FRED,
   fila vacia en Stooq) **no existen** en la salida (D5 aplica tambien aca:
   no NaN).
4. `select_daily` descarta y cuenta lo anterior a `daily_since` y verifica
   que no haya saltos de mas de `max_gap_days` dias.
5. `available_bars` descarta y cuenta lo que todavia no esta disponible
   (`fecha + publication_lag_days > now`).
6. `insert_daily` en una transaccion, con `external_meta` (hash, fecha,
   `daily_since`, `rows_discarded`, `publication_lag_days`).
7. `sync_external` devuelve `ExternalSyncResult` (reportes, pendientes y
   fallas por serie); el CLI devuelve 1 si hay fallas.

Camino de error: un CSV de Stooq con columnas en otro idioma o con separador
`;`: `DumpFormatError` nombrando la cabecera encontrada; nada se inserta.

---

## 6. TESTS

Archivos nuevos: `tests/test_data_candles.py`, `tests/test_data_download.py`,
`tests/test_data_gaps.py`, `tests/test_data_resample.py`,
`tests/test_data_funding.py`, `tests/test_data_external.py`,
`tests/test_data_manifest.py`, `tests/test_data_paxg.py`,
`tests/test_data_cli.py`, `tests/test_indicator_reference.py`,
`tests/test_warmup_sufficiency.py`.

**Ningun test toca la red.** Todo lo que baja algo recibe un `Fetcher` falso
que sirve bytes desde `tests/fixtures/binance/` o falla a proposito.

**H** marca property tests con `hypothesis`, con la razon.

| Test | Propiedad que protege | Falla real que atrapa |
|---|---|---|
| **candles** | | |
| `test_scaled_roundtrip_is_exact` **H** (strings decimales con signo, 0 a 8 decimales, parte entera hasta 1e12) | Camino exacto: `Decimal(to_scaled(text)) / SCALE` reproduce el texto digito a digito (D6). Es el camino de `iter_candles` | Perdida de precision por pasar por `float` en el parseo |
| `test_float_border_is_correctly_rounded` **H** (mismos strings, parte entera acotada por int64 a 9e10, a traves de `insert_candles` y `read_candles`) | Borde a pandas: el `float` de `read_candles` es `float(Decimal(text))` si el entero escalado es `<= 2**53`; por encima, a 1 ulp. Un `float64` no puede reproducir 21 digitos: la propiedad digito a digito es solo del camino exacto | Division hecha en otro orden o conversion intermedia que agrega un segundo redondeo |
| `test_more_than_eight_decimals_is_rejected` | Un dato que no entra en `1e-8` no se trunca en silencio | Cambio de precision en Binance que un redondeo escondería |
| `test_microsecond_timestamp_is_rejected_by_validate_and_by_check` | Un `ts_ms` fuera de rango falla en Python y en SQL, los dos | El cambio a microsegundos de spot 2025 (documentado) mal parseado |
| `test_off_grid_timestamp_is_rejected` | `ts_ms % 60000 == 0` | Un dump de otro intervalo cargado como 1m |
| `test_only_base_timeframe_is_storable` | El `CHECK` de F1.4 | Alguien guarda 1h "para acelerar" |
| `test_insert_is_batched_in_one_transaction_per_batch` (fila invalida en la posicion k de un lote: cero filas de ese lote quedan, los lotes previos si) | F1.2 | Insercion fila a fila o sin transaccion, que fue lo que infló la base de Aurum |
| `test_reinsert_identical_is_skipped` | Idempotencia: `skipped_identical == n`, `inserted == 0` | Un `sync` repetido duplica o falla |
| `test_reingest_after_crash_is_idempotent` (caida a mitad de archivo y despues de todos los lotes) | La idempotencia que sostiene la atomicidad archivo/log | Re-ingesta tras una caida que falla o duplica |
| `test_reinsert_different_raises_conflict` | Nunca `REPLACE`; misma clave con distinto contenido es error | Un archivo corrupto pisa datos buenos |
| `test_read_range_is_half_open` | `[start, end)` en toda lectura | Off-by-one que duplica la ultima vela al concatenar rangos |
| `test_read_returns_float_utc_open_labeled_index` | El borde a pandas es uno y esta bien etiquetado | Indice naive o etiquetado por cierre, que corre todas las senales una vela |
| `test_iter_candles_returns_ints` | El camino para `Decimal` existe y no pasa por `float` | Fase 4 convierte desde el frame `float` |
| `test_ohlc_incoherent_is_rejected` | `high >= max(open, close)`, etc. | Corrimiento de columnas en un dump |
| **download** | | |
| `test_dump_url_layout` (spot y um, mensual y diario, klines y aggTrades) | Las URL coinciden con el layout documentado | Un typo en la ruta que solo se ve como 404 |
| `test_plan_covers_complete_months_and_daily_tail` | `plan_dumps` no pide el diario de hoy ni el mensual del mes en curso | Se ingiere un mes incompleto como si fuera entero |
| `test_checksum_mismatch_deletes_file_and_raises` | F1.3 | Un zip cortado por la red se ingiere a medias |
| `test_parse_with_and_without_header` | Deteccion de cabecera | Archivos viejos sin cabecera cargan la primera vela; nuevos con cabecera revientan o la saltan mal |
| `test_parse_microseconds_spot_2025` (fixture sintetico con ts en µs) | Deteccion por magnitud y division exacta | Velas del año 57.000 |
| `test_parse_rejects_non_multiple_of_1000_microseconds` | No se redondea un timestamp | Un dump raro que no es ni ms ni µs |
| `test_404_before_listing_is_tolerated_and_after_is_reported` | Un 404 antes del primer archivo es normal; despues es hueco | Serie que arranca meses despues de `since` no aborta; un mes perdido no pasa desapercibido |
| `test_monthly_404_falls_back_to_daily` | Meses que Data Vision solo tiene en diarios | Un mes entero faltante por una convencion de publicacion |
| `test_sync_is_idempotent_via_ingest_log` (fetcher que cuenta llamadas: la segunda corrida hace cero) | Cache de ingesta | Re-descarga completa en cada corrida |
| `test_crash_between_batches_and_log_recovers` (el log falla despues de los lotes; la corrida siguiente da `inserted == 0`, `skipped_identical == n` y escribe el log) | Una fila en `ingest_log` significa "archivo completo"; la atomicidad sale de la idempotencia | Un archivo marcado como ingerido sin sus velas, o un archivo re-ingerido que falla por conflicto consigo mismo |
| `test_sync_never_calls_network_for_cached_valid_zip` | `raw_dir` como cache | Idem |
| `test_fetcher_retries_only_on_network_errors` | Reintento acotado y solo donde corresponde | Reintentos infinitos ante un 403 |
| `test_network_error_on_checksum_never_degrades` (error de red en el `.CHECKSUM`, 200 en el zip: falla y no deja archivo) | Solo un 404 del `.CHECKSUM` habilita `checksum_verified=False` | Un corte de red convierte un archivo verificable en uno sin verificar |
| `test_cached_zip_without_checksum_asks_again`, `test_checksum_naming_another_file_is_rejected`, `test_corrupt_cached_zip_is_downloaded_again`, `test_missing_checksum_ingests_marked_unverified` | Reglas de cache y de verificacion de `fetch_dump` | Zip en disco tomado como verificado sin serlo |
| `test_fetcher_requires_https_also_after_redirects` | https en la URL pedida y en la final | Una redireccion a http sirve el zip en claro |
| `test_parse_rejects_other_interval` | `close_time - open_time` de 1m | Un dump de 1h cargado como 1m pasa la grilla |
| `test_daily_then_monthly_same_month_is_consistent` | El mensual que reemplaza a los diarios es identico | Diferencias entre diarios y mensual escondidas |
| **gaps** | | |
| `test_find_gaps_partition` **H** (grilla aleatoria, subconjunto aleatorio removido: `presentes ∪ huecos == grilla`, huecos disjuntos, ordenados, `missing` correcto). Property porque el espacio de patrones de huecos (al inicio, al final, adyacentes, de una vela) es exactamente donde un test de ejemplo se olvida uno | F1.6 | Hueco al principio o al final del rango no reportado |
| `test_find_gaps_duplicate_or_off_grid_raises` | Corrupcion no es hueco | Un timestamp duplicado se cuenta como "sin hueco" |
| `test_no_fill_function_exists` (inspecciona el paquete: ninguna funcion publica con `fill`, `interpolate` o `ffill` en el nombre; y `resample` no produce filas para buckets vacios) | F1.6, ultima frase | Alguien agrega un relleno "provisorio" |
| `test_classify_requires_containment` | Solapamiento parcial no explica | Un hueco de tres dias "explicado" por un mantenimiento de dos horas |
| `test_render_orders_sections_and_shows_since_next_to_first_candle` (y los tests de `summarize_gaps` por estructura) | El reporte sirve para el criterio de aceptacion | Reporte que esconde lo importante al final |
| **cuarentena** (`tests/test_data_quarantine.py`, 2026-10-02) | | |
| `test_real_anomaly_is_quarantined_and_the_rest_of_the_file_is_ingested` (las 6 fallas del paso 17, en su archivo y su fila) | D5 punto 6: la fila no entra a `candles`, queda en `candle_quarantine` con archivo, fila, motivo y fila cruda; el archivo queda en `ingest_log` con su checksum | Un minuto roto corta la serie entera, o entra corregido |
| `test_rerun_after_the_real_cut_resumes_from_the_failed_file` | Una base cortada por el codigo viejo se retoma desde el archivo que fallo, tomando el zip del disco | La base real queda trabada en esos 6 archivos |
| `test_up_to_the_cap_is_quarantine_and_one_more_fails_the_whole_file`, `test_a_file_over_the_cap_is_a_series_failure_and_writes_nothing` | Tope `MAX_QUARANTINE_PER_FILE` | Un archivo roto entero entra "con algunas velas en cuarentena" |
| `test_a_structural_error_still_fails_the_whole_file` (columnas, parseo, decimales, grilla, rango, unidades) | Solo valores van a cuarentena | Columnas corridas escondidas como velas sueltas |
| `test_quarantine_is_idempotent_across_runs`, `test_crash_between_candles_and_log_does_not_duplicate_the_quarantine`, `test_a_failed_quarantine_write_rolls_back_the_ingest_log_row` | Cuarentena y `ingest_log` en una transaccion | Cuarentena duplicada, o un archivo "ingerido" sin su cuarentena |
| `test_same_minute_valid_and_quarantined_in_one_file` | La valida entra, la rota queda registrada | Una fila rota tapa a la valida o al reves |
| `test_a_gap_made_only_of_quarantined_minutes_is_explained_without_yaml`, `test_a_gap_wider_than_the_quarantine_stays_unexplained`, `test_gap_report_lists_quarantined_candles`, `test_cli_sync_prints_the_quarantine` | El reporte distingue el hueco por cuarentena | Un minuto en cuarentena invisible, o una caida entera "explicada" por un minuto roto |
| `test_migration_2_applies_over_a_v1_base_with_data_without_touching_it` (en `test_data_schema.py`) | La migracion 2 no toca lo que habia | Migrar la base real cambia o pierde velas |
| **resample** | | |
| `test_resample_matches_binance_1h_4h_1d` (fixture: 1m real de BTCUSDT spot del 2024-03-14 01:00 al 2024-03-16 01:00, 2880 velas sin huecos, y los dumps 1h, 4h y 1d del mismo tramo, recortados por `tests/fixtures/binance/make_resample_fixture.py` con checksum verificado; igualdad **exacta** en enteros de todas las columnas; afirma las etiquetas: 4h pierde el bucket 00:00 del 14 y `1d` compara solo el 15) | **F1.5** y descarte del bucket inicial parcial | `closed`/`label` invertidos, sumas de volumen en float, bucket parcial entregado |
| `test_partial_head_bucket_is_dropped` / `test_edges_are_decided_by_timestamp_not_n_base` | Los dos bordes se deciden por timestamp | Bucket inicial sin su apertura real; cola con muchas velas tomada como cerrada |
| `test_evaluate_tree_on_truncated_frames_matches_full` **H** (t aleatorio; `dev_smoke` y una variante con base 15m; evaluar sobre `FrameCache(base[:t+1])` es igual en todo el prefijo a evaluar sobre la historia completa). Se verifico que falla con la alineacion por `shift(1)` | Invariante 6: backtest y live ven lo mismo en la alineacion MTF | La vela superior en formacion descartada que dejaba a live una vela mas atras |
| `test_alignment_ignores_the_forming_bucket`, `test_alignment_equals_previous_semantics_without_gaps`, `test_alignment_with_missing_bucket_uses_the_last_closed_one` (en `test_rules_tree.py`) | `_align_to_base` por hora de cierre | Volver a `shift(1)` por fila |
| `test_resample_is_prefix_invariant` **H** (t aleatorio: `resample(base[:t])` es prefijo de `resample(base)`; property porque el look-ahead del resampleo depende de donde cae t dentro del bucket) | Invariante 1 de `CLAUDE.md` aplicada al resampleo | Un `label="right"` o un bucket abierto entregado como cerrado |
| `test_open_tail_bucket_is_dropped` | Restriccion dura 1 | La vela de 4h "en formacion" evaluada como cerrada |
| `test_partial_bucket_after_gap_has_n_base_lt_expected` | El hueco se ve | Un 1h formado por 12 minutos que parece normal |
| `test_empty_bucket_does_not_exist` | No NaN | Filas NaN que un `ffill` posterior convierte en precio |
| `test_calendar_timeframes_are_rejected` (3d, 1w, 1M) | D12 | Semana anclada al domingo |
| `test_frame_cache_returns_independent_frames` (agregar columna a `get("1h")` no aparece en el siguiente `get("1h")`) | D4 | Contaminacion de columnas entre combinaciones de un sweep |
| `test_frame_cache_resamples_once_per_tf` (contador sobre `resample`) | D4 | Cache que no cachea |
| `test_load_frames_raises_on_gap_by_default` / `test_allow_returns_gaps` | D5 | Rango con hueco entra al backtest sin aviso |
| **funding** | | |
| `test_parse_page_missing_field_fails_loud` (sin `fundingRate`, sin `fundingTime`, `fundingRate: ""`) | F2.7 adelantada; F1.7 | Un cero contable por `.get(..., 0)` |
| `test_pagination_advances_and_stops` (fetcher que sirve 3 paginas de 1000, 1000, 17) | Paginacion completa | Historial truncado a 1000 eventos |
| `test_non_monotonic_timestamps_rejected` | Orden temporal | Paginas solapadas duplicando eventos |
| `test_intervals_are_derived_not_assumed` (fixture con tramos de 8h, 4h y 1h) | F1.7 | "Tres por dia" cableado |
| `test_spot_funding_is_rejected_by_schema` | Spot no paga funding | Un evento de funding aplicado a una posicion spot |
| `test_rate_sign_and_scale_roundtrip` **H** (tasas con signo, 8 decimales) | Exactitud | Tasa negativa perdida o escalada mal |
| **external** | | |
| `test_stooq_parse_fixture` / `test_fred_parse_dot_means_absent` | Filas ausentes, no NaN | Feriado convertido en precio cero |
| `test_read_is_truncation_invariant` **H** (dias, lag y `t` aleatorios: `read_daily(0, t)` es prefijo de la lectura completa, ninguna fila disponible en `t` o despues, `available_at == date + lag`) | Invariante 1 sobre las series externas | El cierre de `d` visible desde las 00:00 de `d`; una serie semanal leida por su fecha |
| `test_bar_is_invisible_until_date_plus_lag`, `test_read_is_half_open_on_availability`, `test_read_index_is_availability_and_date_is_the_source_date` | Semantica de disponibilidad de `read_daily` | Lag aplicado al reves o no aplicado |
| `test_session_in_progress_is_not_ingested_and_is_counted`, `test_available_bars_boundary`, `test_weekly_series_with_lag_14_keeps_the_last_two_weeks_out` | Lo no disponible no entra al store y se cuenta | La sesion en curso de Stooq guardada como cierre |
| `test_negative_close_is_allowed` | WTI 2020 | Un `CHECK (close > 0)` que rompe la ingesta del set de validacion |
| `test_kind_is_persisted` | `kind` viaja con la serie | Research hace log-retornos sobre `DGS10` |
| `test_unknown_source_rejected_by_manifest` | Validacion en el borde | Typo `stoq` ignorado |
| **manifest** | | |
| `test_universe_rejects_duplicates_and_inverted_ranges` | Config valida | Dos entradas del mismo par con `since` distintos |
| `test_external_requires_at_least_15_crossval` | F1.9 | Un set de 6 instrumentos "por ahora" |
| `test_shipped_yamls_load` | Los YAML versionados son validos | Un commit que deja `universe.yaml` roto |
| **paxg** | | |
| `test_premium_uses_only_common_days` | Sin alinear con `ffill` | Premio calculado contra el oro del viernes durante todo el fin de semana |
| `test_weekend_window_is_utc_fri_21_to_sun_22` | Ventana fija en UTC | Ventana corrida por DST local |
| `test_effective_spread_from_synthetic_trades` (trades sinteticos con spread conocido) | La estimacion recupera el spread | Formula con el signo de `isBuyerMaker` al reves |
| **cli** | | |
| `test_cli_sync_smoke` (tmp db, fetcher falso con 2 meses; termina con `gaps` impreso y codigo 0) | Cableado de punta a punta | Subcomando que abre la base pero no migra |
| `test_cli_exit_code_on_checksum_failure` | Fallar ruidoso hacia el shell | Un cron que "termina bien" con datos incompletos |
| `test_cli_external_ingests_and_lists_pending`, `test_cli_external_exit_code_on_series_failure`, `test_default_raw_dirs` | `external` lee de `data/external/raw`, lista lo pendiente con codigo 0 y devuelve 1 si una serie falla | El CSV de Stooq buscado en `data/raw` y reportado como pendiente para siempre |
| `test_cli_funding_prints_intervals`, `test_cli_funding_rejects_symbols_outside_the_universe` | Cableado de `funding` y validacion de `--symbols` (codigo 2) | Un simbolo mal escrito que no sincroniza nada y termina en 0 |
| `test_cli_gaps_does_not_touch_the_network`, `test_module_entry_point_runs`, `test_subcommand_is_required` | `gaps` solo lee; `python -m sr_aurum.data` esta cableado | `__main__` roto que solo se ve al correrlo a mano |
| **referencia externa (F1.10)** | | |
| `test_every_registered_kind_has_a_reference_fixture` | Un kind nuevo sin referencia no pasa | El mismo agujero que `test_every_registered_kind_has_a_fixture` tapa para paridad |
| `test_reference_meta_pins_talib_version_and_call` | Reproducibilidad del fixture | Fixture regenerado con otra version y otra llamada sin que se note |
| `test_matches_external_reference[kind, rol]` sobre OHLCV sintetico **y** sobre el tramo real de BTC | La matematica coincide con TA-Lib desde `first_valid` | Siembra, empate de DM, `ddof`, y cualquier cosa que no se sospecho |
| `test_psar_matches_after_first_flip` | Criterio del PSAR (D1) | SAR con clamp a las dos velas previas mal aplicado |
| `test_vwap_matches_naive_loop` | Unico control del VWAP rolling | `rolling().sum()` con ventana corrida |
| `test_obv_matches_up_to_offset` | OBV salvo constante | Signo del OBV invertido |
| `test_reference_is_not_vacuous` (por rol, mas de 50 puntos comparados) | Un `first_valid` mal puesto que deja cero puntos | Test verde que no compara nada |
| `test_bb_uses_population_std` | La correccion nueva no se revierte | Alguien "arregla" el `ddof` de vuelta |
| **suficiencia de warmup** (nuevo guard generico) | | |
| `test_warmup_is_sufficient[kind]` **H** (inicio `s` aleatorio; para `t >= s + warmup(spec)`, `calc(data[s:])[t]` coincide con `calc(data)[t]` con `rtol=1e-4`; property porque la convergencia depende de donde arranca la serie respecto de los flips y las rachas, no de un punto) | La contracara de la invariancia por truncamiento: el valor evaluado no depende de cuantas velas de historia se cargaron antes del warmup. Es lo que hace que `calculate_candles` signifique algo | Un warmup corto que hace que backtest y live, que cargan historias distintas, disparen distinto (rompe la invariante 6 sin que nadie lo vea) |
| `test_psar_warmup_is_measured` (sobre el tramo real de BTC: el maximo de velas entre flips consecutivos es menor que `_warmup_psar`) | F1.10, deuda 3 | El 300 de Aurum, o un numero nuevo sin medir |

**Spot-checks manuales contra TradingView** (no son tests; van en
`docs/research/REFERENCIA_INDICADORES.md`): para EMA(21), RSI(14),
MACD(12,26,9), ADX(14), BB(20,2), ATR(14), Williams %R(14), Stoch RSI(14,14,3,3),
tres velas de BTCUSDT 1h con fecha, valor de TradingView, valor de TA-Lib,
valor de sr-aurum. Cierra el camino de error de 5.4. **[SANTI]** los valores
de TradingView se leen a mano.

### Tests existentes que hay que adaptar

| Test | Adaptacion |
|---|---|
| `test_config_yaml.py::test_smoke_yaml_loads_and_resolves` | El `300` del PSAR pasa al warmup medido. |
| `test_indicator_parity.py` | Fixtures regenerados por kind a medida que cada correccion pasa la referencia. La logica del test no cambia; el docstring si. |
| `test_truncation_invariance.py::_T_MIN` | Sube si algun warmup del pool supera 250 (el del PSAR medido puede). Si sube mucho, el OHLCV sintetico de 500 velas queda corto y hay que regenerarlo a 1.000 (y con el, todos los fixtures de paridad y referencia). Decidirlo al medir. |
| `test_warmup.py` | Sin cambio de asserts. Si `_TF_GRANULARITY_ORDER` deja de existir, nada lo importaba desde tests. |
| `test_persistence.py` | Sin cambios; `schema.py` lo reutiliza. |
| `test_backtest.py::test_full_stack_from_yaml` | Sin cambios: no fija numeros. Se puede sumar un assert de que `run_backtest` acepta `FrameCache.frames(...)` sin conversion. |

---

## 7. PASOS DE CONSTRUCCION

Un paso, un commit, suite verde al final de cada uno. Tamaño: **S** menos de
150 lineas, **M** hasta 400, **L** mas.

| # | Commit | Contenido | Tamaño |
|---|---|---|---|
| 1 | `chore: ancla data/ en .gitignore y catalogo de timeframes` | D11, `data/timeframes.py`, `pipeline/warmup.py` importa el catalogo. Test: `test_warmup` sigue verde y un test nuevo de que `git check-ignore` no ignora el paquete (corre `git` en subprocess si esta disponible, se salta si no). | S |
| 2 | `data: esquema de market.db y external.db` | `schema.py`, DDL, `open_*_db`, tests de migracion y de cada `CHECK` (microsegundos, timeframe, OHLC, spot en funding). | M |
| 3 | `data: alta y consulta de velas con enteros exactos` | `candles.py`, property test de roundtrip, lotes, conflicto, rangos semiabiertos, `iter_candles`. | M |
| 4 | `data: deteccion y clasificacion de huecos` | `gaps.py`, `manifest.py` (`KnownGapEntry`, `load_known_gaps` y el modelo `UniverseEntry`, que necesita `gap_report`), `config/data/known_gaps.yaml` vacio con comentarios, property test de particion, reporte. | M |
| 5 | `data: resampleo desde 1m y FrameCache` | `resample.py`, fixtures `tests/fixtures/binance/` (1m de 2 dias + 1h + 4h + 1d), test F1.5 exacto, property de prefijo, cola abierta, cache. | L |
| 6 | `data: descarga desde Data Vision con checksum` | `download.py` sin `sync_*`: `DumpRef`, `plan_dumps`, `fetch_dump`, `parse_klines`, `parse_agg_trades`, fetcher con reintentos. Fixtures: zips minimos generados en el test (con y sin cabecera, ms y µs, checksum bueno y malo). | L |
| 7 | `data: sincronizacion de series con log de ingesta` | `sync_symbol`, `sync_universe`, `load_universe` (el modelo `UniverseEntry` ya existe desde el paso 4), `config/data/universe.yaml`, tests de idempotencia, 404 y `test_crash_between_batches_and_log_recovers`. | M |
| 8 | `data: historico de funding con timestamps reales` | `funding.py`, fixtures JSON de tres paginas y de `fundingInfo`, tests de paginacion, intervalos derivados, campos faltantes. | M |
| 9 | `data: series externas (oro largo y set de validacion cruzada)` | `external.py`, `ExternalSeries`, `config/data/external.yaml`, fixtures de 30 filas de Stooq y FRED. | M |
| 10 | `data: CLI` | `cli.py`, `__main__.py`, smoke tests con fetcher falso. | S |
| 11 | `tests: referencia externa TA-Lib con discrepancias marcadas` | `tests/fixtures/reference/` (CSV + `meta.json` + `generate.py`), `tests/fixtures/binance/BTCUSDT-1h-reference.csv` (no `-slice`: ese nombre ya lo usa el fixture de 49 velas del paso 5), `test_indicator_reference.py`, `test_warmup_sufficiency.py`. Cada `(kind, rol)` que hoy falla lleva `pytest.mark.xfail(strict=True, reason="F1.10: <deuda>")`. **Strict**: cuando la correccion llegue, el xfail falla y obliga a sacarlo. La suite queda verde y la deuda queda escrita como tests. **Agregado (decisiones del paso 11, D1):** los `_warmup_*` de los EWM suben sus multiplicadores en el mismo commit, porque es el test de suficiencia el que los exige; `test_warmup`, `test_config_yaml` y `_T_MIN` se adaptan si hace falta. MACD contra EMA separadas. | L |
| 12 | `rules: siembra SMA de los EWM (EMA, MACD, RSI, ATR, SRSI)` | `_apply_ewm`, `_calculate_true_range`; se sacan los xfail de esos kinds; se regeneran sus fixtures de paridad; `_T_MIN` si hace falta. Mensaje del commit: que cambio y cuanto (max abs diff por kind entre fixture viejo y nuevo). | M |
| 13 | `rules: ADX como TA-Lib (siembra de Wilder y empate de DM)` | `_adx.py`: el suavizado de DM y TR se siembra con la suma de las primeras `period - 1` velas, como TA-Lib; el empate exacto de DM anula los dos. Test dedicado con un empate construido a mano (los datasets de referencia no tienen ninguno). xfail fuera, fixture de paridad de `adx` regenerado. | M |
| 14 | `rules: desviacion poblacional en Bollinger` | `_bb.py` `ddof=0`, xfail fuera, fixture regenerado. | S |
| 15 | `rules: PSAR medido y acotado en el flip` | En la vela del flip, el SAR se acota con los extremos de esa vela y la anterior, como TA-Lib (hallazgo del paso 11); xfail de `psar.psar` sobre el tramo real fuera. Medicion sobre la serie real (`docs/research/REFERENCIA_INDICADORES.md`, seccion PSAR, con la distribucion de rachas entre flips por timeframe), `_warmup_psar` con el numero, `test_config_yaml` adaptado, `test_psar_warmup_is_measured`, y si se alinea la inicializacion con TA-Lib, fixture regenerado. | M |
| 16 | `data: mediciones de PAXG` | `paxg.py`, tests sobre frames sinteticos, subcomando `paxg-report`. | M |
| 17 | `docs: corrida real del universo, huecos explicados, informe PAXG y referencia` | Corrida de `sync`, `funding`, `external` en la maquina de Santi **[SANTI]**; `config/data/known_gaps.yaml` con lo encontrado; `docs/research/HUECOS.md`, `docs/research/RESULTADO_PAXG.md`, `docs/research/REFERENCIA_INDICADORES.md` con los spot-checks. Sin codigo. | M |
| 18 | `docs: CLAUDE.md al cierre de la Fase 1` | Secciones 0, 2, 5 y 6. `docs/fases/README.md`. | S |

Orden que no se puede cambiar: 11 antes de 12 a 15 (la referencia existe
antes de tocar un indicador, y los fixtures de paridad se regeneran despues
de que la referencia pase, nunca antes). 5 antes de 7 (el `sync` termina con
el reporte de huecos, que necesita `find_gaps`). 1 antes que todo.

Gates: `design-reviewer` despues del paso 10 sobre la estructura del paquete
(lo que pide `FASES.md`), y `security-reviewer` sobre el diff de
`download.py`, `funding.py` y `external.py` antes del merge (regla de
`CLAUDE.md` seccion 9: red). Ambos antes del paso 17.

---

## 8. RIESGOS

| Riesgo | Como se detecta | Que se hace |
|---|---|---|
| **El cargador de la Fase 4 pierde la primera vela superior** porque el resampleo descarta el bucket inicial parcial, o backtest y live alinean el inicio distinto. | Warmup una vela corto o distinto entre los dos; `test_warmup_is_sufficient` lo ve solo si el warmup esta justo. | Una sola regla: `timeframes.floor_to_bucket`, que `load_frames` ya aplica y que el cargador de live tiene que importar (seccion 3, `load_frames`). |
| **Los dumps de spot desde 2025-01 vienen en microsegundos** (confirmado en la documentacion). | `parse_klines` por magnitud; `validate_candle` por rango; `CHECK` de `ts_ms`. Tres capas. | Convertir solo si es multiplo exacto de 1000; si no, rechazar el archivo. |
| Archivos con y sin cabecera mezclados en la misma serie. | Test 6 y deteccion por primer campo. | Nada mas: es el caso normal. |
| Un mes que Data Vision publica tarde o nunca como mensual. | `missing_404` y reporte de huecos. | Fallback a diarios; si no, `known_gaps.yaml` con motivo. |
| **Minutos sin trades en series iliquidas (PAXG temprano) que aparecen como huecos.** **[VERIFICAR]** si Binance emite velas de volumen cero o las omite. | El reporte de huecos de PAXG va a tener cientos de huecos de un minuto si las omite. | Se explican por rango en `known_gaps.yaml` con motivo `sin operaciones`; el resampleo los absorbe (`n_base < 60`); **no se rellenan**. Si la Fase 4 necesita una grilla completa para PAXG, es una decision explicita de esa fase. |
| El generador de referencia llama a TA-Lib con los parametros equivocados y el test "verifica" contra basura. | Spot-checks manuales contra TradingView (seccion 6). | La tabla de spot-checks se hace antes de sacar el primer `xfail`. |
| **Regenerar el fixture de paridad antes de que la referencia pase**: el nuevo fixture congela el numero equivocado y las dos suites quedan verdes. | Solo por orden de commits; ningun test lo ve. | Regla escrita en el paso 12: primero verde contra referencia, despues regenerar. Mensaje del commit con la diferencia maxima por kind. |
| La siembra SMA cambia el timing de todas las señales del smoke test. | Ningun test fija numeros del backtest semilla. | Esperado. Se anota en el commit. No hay estrategia validada que se invalide (no se hizo research). |
| El warmup del PSAR medido es grande (miles de velas en tendencias largas de 1d). | La medicion lo muestra. | Se toma el maximo observado mas margen y se documenta que un flip anterior al inicio de la carga no se puede reproducir: el guard de suficiencia pasa a exigir exactitud solo despues del primer flip dentro del warmup. |
| Stooq cambia el formato del CSV o Santi baja otro. | `parse_stooq_csv` falla por cabecera. | Nombrar la cabecera esperada en el error. |
| FRED revisa valores historicos (pasa con series economicas). | `insert_daily` lanza `ExternalConflict` en el re-sync, con la serie, la fecha, el valor guardado y el nuevo; nada se escribe de esa serie. | **Pendiente, a diseñar cuando aparezca una revision real** (decidido en el paso 9; en la primera corrida no hay contra que chocar). La idea: un reemplazo **explicito** (`--replace-external`), por serie, que deje el hash viejo y el nuevo auditables, lo que pide una columna mas en `external_meta` o una tabla de historial. Nunca automatico, y nunca en `candles`. |
| **Look-ahead por las series externas:** el cierre del dia `d` fechado a las 00:00 de `d`, o una serie semanal leida por su fecha y no por su publicacion. | `test_read_is_truncation_invariant` sobre `read_daily`. | `read_daily` indexa por `fecha + publication_lag_days`, siempre; la ingesta descarta lo que todavia no esta disponible. Los lags no se midieron (seccion 11): antes de cruzar una serie externa con cripto por timestamp, medirlo con ALFRED. |
| Una barra de la sesion en curso entra al store desde un CSV bajado con el mercado abierto. | `available_bars` (`fecha + lag > now`). | Se descarta y se cuenta; entra en la corrida siguiente, ya cerrada. |
| Un tramo de otra frecuencia (trimestral, mensual) entra como si fuera diario. | `select_daily`: sin `daily_since`, cualquier salto de mas de `max_gap_days` es error. | Declarar `daily_since` en `external.yaml`; lo anterior se descarta y queda contado en `external_meta.rows_discarded`. |
| El tramo 1969-06-02 a 1971-08-15 del oro es otro regimen (Bretton Woods, precio oficial fijo). | Visible en la serie: volatilidad casi nula. | No se corta en el store; la ventana la decide el research en la Fase 6 (D2). |
| PAXG 24/7 contra oro 24/5: el premio del fin de semana se mide contra un oro que no cotiza. | `premium_vs_gold` solo usa dias comunes; `weekend_profile` compara ventanas, no puntos. | Ya esta en el diseño; el informe lo dice. |
| DST en la ventana de fin de semana del oro (cierre 21:00 o 22:00 UTC segun la epoca). | Test de ventana fija UTC. | Ventana fija generosa (vie 21:00 a dom 22:00 UTC); el informe la declara. |
| Disco: 2,5 GB de base mas 1,3 GB de zips mas WAL. | `sync` reporta el tamaño al final. | Nada; esta dentro de lo esperado para el VPS y la maquina de research. |
| `PAXGUSDC` no existe. | Todos los meses en 404. | El reporte lo dice y F1.11 se cierra con "no comparable". |

### Que invariante de `CLAUDE.md` podria romper esta fase sin que los tests lo noten

1. **Invariante 1, sin look-ahead, via resampleo.** El guard de truncamiento
   existente cubre `_calc_*` y las reglas sobre un frame dado, no la
   construccion del frame. Un resampleo con `label="right"` o que entregue el
   bucket en formacion es look-ahead de una vela entera y ningun test de la
   Fase 0 lo ve. Por eso `test_resample_is_prefix_invariant` y
   `test_open_tail_bucket_is_dropped` son obligatorios y van en el mismo
   commit que `resample.py`.
2. **Invariante 1 via funding.** `funding_time_ms` es cuando se cobro. Si la
   Fase 4 aplica el evento en la vela cuya apertura es anterior al cobro,
   usa informacion futura. El store no puede impedirlo; deja el timestamp
   real y este documento lo advierte para el diseño de la Fase 4.
3. **Invariante 2, `float` y dinero.** Esta fase no toca dinero, pero produce
   los precios con los que la Fase 4 va a llenar ordenes. Si la Fase 4 toma
   el precio del frame `float` en vez de `iter_candles`, la invariante se
   rompe en silencio. Mitigacion parcial: `iter_candles` existe y esta
   testeado; la Fase 4 debe usarlo. Se anota en `CLAUDE.md` en el paso 18.
4. **Invariante 6, backtest y live comparten codigo.** Un warmup
   insuficiente hace que el mismo codigo de decision de resultados distintos
   segun cuanta historia se cargo. `test_warmup_is_sufficient` es la
   respuesta; hasta este diseño no existia nada que lo verificara.
   **Segunda via, encontrada al implementar el paso 5: la alineacion MTF.**
   `_align_to_base` (Fase 0) evitaba el look-ahead con `shift(1)` por fila,
   lo que supone que la vela superior en formacion esta en el frame. El
   resampleo la descarta (`drop_open_tail`), y en live la vela evaluada
   siempre cae en un bucket en formacion: live veia una vela superior mas
   atrasado que el backtest, siempre. Se corrigio alineando por hora de
   cierre (la vela `L` se usa en la base `t` si `L + dur <= t`), que no
   depende de que el bucket en formacion este. Guard:
   `test_evaluate_tree_on_truncated_frames_matches_full` (evaluar en `t`
   sobre frames resampleados de `base[:t+1]` es igual que sobre los frames
   completos).
5. **Invariante 10, nada de `.db` en git.** El CI ya lo verifica. El riesgo
   nuevo es al reves: `.gitignore` ignorando el paquete de codigo (D11). Se
   arregla en el paso 1 y el test lo cubre donde `git` esta disponible.

---

## 9. FUERA DE ALCANCE

| Que | A que fase se difiere y por que |
|---|---|
| Datos tick a tick, libro de ordenes, `bookTicker` en vivo | Diferido con disparador en `ROADMAP.md` (movimientos bajo 0,8%). Los `aggTrades` de PAXG se usan solo para la medicion de F1.11 y no entran al store. |
| Velas en vivo (WebSocket, `GET /api/v3/klines` de la ultima vela), relleno al reconectar | F5.9. Esta fase termina en "ayer". |
| `Decimal` en frames, `CostModel`, `clientOrderId` | Fase 2. El store entrega enteros exactos; que hacer con ellos es del venue. |
| `SimulatedVenue`, fills, entrada a la apertura siguiente | Fase 4. |
| Cualquier calculo de metricas o research sobre las series externas | Fase 6. Aca solo se guardan con su `kind`. |
| Resampleo a `3d`, `1w`, `1M` | Cuando exista fixture de Binance que lo verifique (F1.5 extendido). Se rechazan con error, no se aproximan. |
| Cache en disco de timeframes resampleados | No se hace (D4). |
| `rsi_bullish_divergence` causal | No entra: no es de esta fase y nadie la pidio. |
| Perpetuos de metales (`XAUUSDT`, `XAGUSDT`) y BNB | Fuera del universo por `ROADMAP.md`; el research de universo que los recomendaba es anterior a esa decision. |
| Parquet | Solo si entran ticks. |
| Muestreo en vivo de `bookTicker` de PAXG | Opcional, script fuera del paquete, decision de Santi. |
| Importar la base de velas de Aurum | No. Se baja de nuevo con checksum. |

---

## 10. Donde un implementador se puede equivocar sin que un test lo detecte

Lista para leer antes de cada commit. Cada punto es algo que compila, pasa
la suite tal como esta diseñada o casi, y esta mal.

1. **`git add` que no agrega el paquete.** Si el paso 1 se saltea o se hace
   despues, `src/sr_aurum/data/` queda ignorado; localmente todo funciona
   porque el paquete esta en disco, y el CI falla con `ModuleNotFoundError`
   recien en el pull request. Verificar con `git status` que los archivos
   aparecen.
2. **`Decimal(float)` en el parseo.** `Decimal("0.1")` y `Decimal(0.1)` no
   son lo mismo. El property test del camino exacto (`to_scaled` ->
   `Decimal(n) / SCALE`, sin float) lo atrapa si el implementador parsea
   desde texto; pero ese test llama a `to_scaled` con el texto directamente,
   asi que un parser que lee con `pd.read_csv(..., float_precision="round_trip")`
   y despues formatea con `f"{x:.8f}"` antes de `to_scaled` no lo ve, y pierde
   exactitud en valores con mas de 15 digitos significativos (BTC en quote
   volume). El test del borde float tampoco: ese solo exige que el float de
   `read_candles` sea el correctamente redondeado. Leer como `str`, siempre.
3. **`min_periods` despues de la siembra SMA.** Si la siembra se implementa
   poniendo la SMA en el indice `period-1` y NaN antes, `ewm(min_periods=period)`
   corre el primer valor un indice de mas. El test de referencia lo ve
   **solo si `first_valid` en `meta.json` es el de TA-Lib y no el que el
   implementador ajusto para que pase**. No editar `meta.json` a mano.
4. **`_calculate_true_range` en la primera vela.** TA-Lib no tiene TR en el
   indice 0. Si se deja `high - low` ahi, el ATR y el ADX difieren en la
   siembra. Se ve en la referencia, pero solo si `first_valid` es correcto
   (punto 3).
5. **El orden de las dos lineas del ADX.** Al reescribir el empate, escribir
   las mascaras sobre copias (`dm_plus_raw`, `dm_minus_raw`) antes de
   anular. Si se reusa el patron actual con el orden invertido, cambia el
   resultado y se parece a "arreglado".
6. **`resample` y el `origin`.** Se usa `origin="epoch"`. Pero ningun test
   puede distinguirlo del `origin="start_day"` por defecto de pandas: todos
   los timeframes que se resamplean (de `1m` a `1d`) dividen el dia, asi que
   anclar a la medianoche del primer dia o a la epoca da los mismos buckets.
   Arrancar el fixture a las 01:00 **no** prueba el origin (el diseño
   original decia que si; era falso). Lo que el fixture de las 01:00 si
   prueba es el descarte del bucket inicial parcial: el 4h de las 00:00 del
   14 y el 1d del 14 no aparecen, y `1d` compara solo el 15. El origin
   importa recien para `3d`, `1w` y `1M`, que hoy se rechazan. Relacionado:
   la frecuencia de pandas de `1d` es `"24h"`, no `"1D"`: para pandas `D` es
   dia calendario y no respeta `origin` (lo avisa con un `RuntimeWarning`).
7. **Bordes decididos por `n_base`.** La condicion es sobre el timestamp de
   la vela base del borde, no sobre la cuenta. Un bucket de 4h con
   `n_base == 200` cuya ultima vela no es el minuto 239 esta en formacion;
   uno con `n_base == 47` por un hueco y ultima vela en el minuto 239 esta
   cerrado. Lo mismo en la cabeza con el primer minuto.
8. **Copia superficial que no es copia.** `df.copy(deep=False)` es distinto
   de `df`; con copy-on-write de pandas 3, `df2 = df; df2["x"] = ...` agrega
   la columna a los dos. El test de independencia lo atrapa; anotarlo igual
   porque es facil "optimizarlo" mas adelante.
9. **`INSERT OR REPLACE`.** Pasa todos los tests salvo
   `test_reinsert_different_raises_conflict`. Si ese test se escribe
   despues del codigo, se escribe para que pase. Escribirlo primero.
10. **Rangos inclusivos en SQL.** `BETWEEN` es inclusivo en los dos
    extremos. `end_ms` exclusivo se escribe `ts_ms < ?`.
11. **`fetch_dump` que guarda el zip antes de verificar el checksum y no lo
    borra al fallar.** La segunda corrida lo encuentra en `raw_dir` y lo
    ingiere sin verificar. El test de checksum verifica que el archivo no
    quede; no verificar que la segunda corrida no lo use es el agujero.
    Variantes del mismo error, cubiertas por test en el paso 6: tratar un
    zip en disco sin `.CHECKSUM` al lado como verificado; degradar a
    `checksum_verified=False` ante un error de red o 5xx al pedir el
    `.CHECKSUM` (solo el 404 habilita eso); aceptar un `.CHECKSUM` que nombra
    otro archivo. Y una que ningun test ve bien en Linux: escribir con
    `os.rename` en vez de `os.replace`, que en Windows falla si el destino
    existe (re-descarga de un zip corrupto).
12. **Timestamps de FRED y Stooq como fechas locales.** `date_ms` es
    medianoche UTC del dia calendario que dice la fuente, sin conversion de
    zona. Un `pd.Timestamp("2024-03-15").tz_localize("America/Argentina/...")`
    corre todo tres horas y el `CHECK` de `date_ms % 86400000` lo rechaza,
    pero solo si se dejo el `CHECK`.
13. **La ventana de fin de semana en hora local de la maquina.** `weekend_profile`
    usa el `DatetimeIndex` UTC del frame. Cualquier `.tz_convert` es un
    error.
14. **Regenerar los fixtures de paridad "para que pasen" antes de que pase la
    referencia.** Ya esta en riesgos; es el error mas probable de toda la
    fase y no hay test que lo vea.
15. **`xfail` sin `strict=True`.** Un xfail no estricto que empieza a pasar
    se reporta como XPASS y la suite sigue verde: la correccion llega y nadie
    saca el marcador. Con `strict=True` la suite falla y obliga.
16. **Warmup del PSAR "medido" sobre el OHLCV sintetico.** El sintetico es un
    random walk de 500 velas; las rachas largas entre flips aparecen en
    series reales de 1d. La medicion es sobre BTCUSDT real en 1h, 4h y 1d,
    y el numero es el maximo entre los tres timeframes.
17. **Funding: `startTime` de la pagina siguiente igual al ultimo
    `fundingTime`.** Repite el ultimo evento; `insert_funding` lo salta como
    identico y nadie lo nota, pero si la API alguna vez devuelve el mismo
    evento con `markPrice` distinto salta un `CandleConflict`-equivalente en
    produccion. Avanzar con `+1`.
18. **`load_universe` aceptando `since` como string.** Pydantic lo convierte
    a `date`; una fecha con formato `DD/MM/YYYY` en el YAML falla bien, pero
    `2024-3-1` tambien pasa. No es un problema; se anota para que nadie
    agregue un parser propio.

19. **Cuarentena que se traga un archivo roto.** Ampliar lo que va a
    cuarentena (atrapar `CandleInvalid` en vez de `CandleValueInvalid`, o un
    error de parseo) convierte un archivo con columnas corridas en "unas
    velas en cuarentena" mientras quede bajo el tope. El tope solo ve fallas
    que rompen mas de 10 filas. `test_a_structural_error_still_fails_the_whole_file`
    fija la frontera fila por fila; no relajarlo para que "pase el sync".

---

## 11. Hechos externos a verificar en la implementacion

Cada uno tiene un lugar donde se comprueba y una consecuencia si sale al
reves. Ninguno cambia el diseño; cambian un numero o una rama de fallback.

| Hecho | Donde se verifica | Si es al reves |
|---|---|---|
| Los dumps de spot llevan cabecera desde cierta fecha y los anteriores no | Primer `sync` real; `parse_klines` ya soporta los dos | Nada |
| `.CHECKSUM` existe para todos los archivos, incluidos los de 2017 | Primer `sync`; `checksum_verified` en `ingest_log` | Se ingiere con `checksum_verified = 0` y el reporte lo lista |
| Formato del `.CHECKSUM`: `"<sha256>  <nombre>"` | **Verificado** en el paso 5 con los 12 dumps diarios de spot BTCUSDT de marzo de 2024; esos archivos de 2024 no traen cabecera | Ajustar el parser del checksum, no la verificacion |
| Binance emite velas de volumen cero en minutos sin trades, o las omite | Reporte de huecos de PAXGUSDT temprano | Ver riesgo correspondiente |
| `PAXGUSDC` existe en spot y desde cuando | 404 en todos los meses o no | F1.11 se cierra como "no comparable" |
| Fecha de listado de `PAXGUSDT` | Primer archivo mensual que no da 404 | Ajustar `since` en `universe.yaml` |
| `quote_volume` en los dumps tiene mas de 8 decimales | `to_scaled` con `allow_rounding=False` en la primera corrida | Habilitar el redondeo documentado de D6 solo para los dos campos quote |
| `fundingTime` devuelto por la API cae en milisegundos exactos o con resto | `funding.intervals` | Nada: se guarda lo que viene |
| `fundingInfo` devuelve solo simbolos con ajustes, no todos | `fetch_funding_info` | Para los que no aparecen, el intervalo se lee de `intervals` (ultimo tramo). **No se inventa una fila** en `funding_info` (decidido en el paso 8; el diseño original proponia guardarla con una nota) |
| Dumps `fundingRate` en Data Vision y sus columnas | No se usan (D7) | Nada |
| Data Vision no publica `bookTicker` de spot | Listado del bucket | Si lo publica, F1.11 puede usar spread real; se agrega como segunda fuente sin cambiar `effective_spread` |
| Inicio de la serie `XAUUSD` de Stooq | **Verificado** en el paso 9: diaria desde 1969-06-02; antes, 700 puntos trimestrales (desde 1793) y 17 mensuales, que se descartan (D2). Sin columna `Volume` | Nada: arranca mucho antes de 2000. `GC=F` queda como control opcional |
| Inicio diario de las otras series de Stooq (`^DAX`, `^FTM`, `XAGUSD`, `HG.F`, `PL.F`) | Primer `external` real: sin `daily_since`, un tramo no diario falla con las dos fechas | Declarar `daily_since` en `external.yaml` para esa serie |
| Hora de cierre de la barra diaria de Stooq | **Verificado el 2026-09-28** en las paginas de sesion de stooq.com (reloj en hora de Varsovia): XAUUSD 2026-09-23 ultima cotizacion 23:00:32 (21:00 UTC), 2026-09-25 22:00:32 (20:00 UTC, viernes); HG.F 2026-09-23 23:00:00 (21:00 UTC). La sesion del lunes ya esta fechada lunes a las 02:48 UTC: convencion del dia cambiario, de 17:00 a 17:00 de Nueva York. La barra `d` cierra entre las 20:00 y las 22:00 UTC de `d` | Lag 1 alcanza, con 2 a 4 horas de margen. XAGUSD y PL.F no se verificaron (misma convencion esperada); los indices europeos cierran antes |
| `^SPX` en Stooq | La busqueda de simbolos de Stooq: "^SPX zostal zmieniony na ^USLC" | Se saco de `external.yaml` (no esta confirmado que `^USLC` sea el S&P 500); queda `NASDAQCOM` |

**Lags de publicacion (`publication_lag_days`), fijados el 2026-09-28. NO se
midieron.** Se eligieron conservadores a partir del calendario de publicacion
de cada fuente:

| Series | Publicacion de la fuente original | Lag |
|---|---|---|
| Stooq (XAUUSD, XAGUSD, HG.F, PL.F, ^DAX, ^FTM), GC_F | Cierre de mercado del dia; la barra de Stooq cierra antes de las 00:00 UTC del dia siguiente (fila de arriba) | 1 |
| VIXCLS, NASDAQCOM, NIKKEI225, DGS10, DGS2 | Cierre de mercado del dia | 1 |
| DEXUSEU, DEXJPUS, DEXUSUK, DTWEXBGS | Fed, H.10: semanal (los lunes, con la semana anterior) | 14 |
| DCOILWTICO, DCOILBRENTEU, DHHNGSP | EIA, precios spot: semanal | 14 |

Por que alcanza sin medir: estas series son de **validacion cruzada**. La
regla corre sobre cada una por separado, asi que un lag uniforme solo corre
la serie en el tiempo y no cambia el resultado. El lag importa si una serie
externa se cruza con otra por fecha, y eso hoy no esta previsto. **Antes de
usar una serie externa cruzada con cripto por timestamp, hay que medir su lag
con ALFRED** (distribucion de `realtime_start` del primer vintage menos la
fecha de la observacion, con `output_type=4`; lag = maximo + 1).
| Cabecera de los CSV de FRED (`DATE` o `observation_date`) | `parse_fred_csv` acepta las dos | Nada |
| Cada serie FRED propuesta es diaria | `select_daily` en el primer `external` real (paso 9): una serie mensual falla con `ExternalFrequencyError` nombrando las dos fechas, no entra en silencio | Reemplazar por la alternativa de Stooq y anotar |
| Ancla de Binance para `3d`, `1w`, `1M` | Cuando se necesite, con su dump | Escribir su `pandas_freq` verificada, con fixture |

---

## 12. Trazabilidad de requerimientos

| Req. | Donde queda cubierto | Tests |
|---|---|---|
| F1.1 | DDL de `candles` (4.1), `Candle` (3) | `test_off_grid_timestamp_is_rejected`, `test_microsecond_timestamp_is_rejected_*` |
| F1.2 | `insert_candles` (3) | `test_insert_is_batched_in_one_transaction_per_batch` |
| F1.3 | `download.py` (3), flujo 5.1 | `test_checksum_mismatch_deletes_file_and_raises`, `test_dump_url_layout` |
| F1.4 | `CHECK (timeframe = '1m')`, `resample.py` | `test_only_base_timeframe_is_storable` |
| F1.5 | `resample.py`, fixture real de Binance | `test_resample_matches_binance_1h_4h_1d` |
| F1.6 | `gaps.py`, D5 | `test_find_gaps_partition`, `test_no_fill_function_exists`, `test_load_frames_raises_on_gap_by_default` |
| F1.7 | `funding.py`, D7, DDL sin grilla | `test_intervals_are_derived_not_assumed`, `test_parse_page_missing_field_fails_loud` |
| F1.8 | `external.py`, D2, `external.yaml` role `gold_validation` | `test_stooq_parse_fixture` |
| F1.9 | `external.yaml` con 18 `crossval`, `manifest.py` | `test_external_requires_at_least_15_crossval` |
| F1.10 | D1, pasos 11 a 15, `test_indicator_reference.py` | `test_matches_external_reference`, `test_psar_warmup_is_measured`, `test_warmup_is_sufficient` |
| F1.11 | `paxg.py`, con la correccion del spread (3) | `test_effective_spread_from_synthetic_trades`, `test_premium_uses_only_common_days` |
| F1.12 | `paxg.weekend_profile` | `test_weekend_window_is_utc_fri_21_to_sun_22` |
| Restriccion 1 | `plan_dumps` hasta ayer, descarte de la cola en formacion | `test_plan_covers_complete_months_and_daily_tail`, `test_open_tail_bucket_is_dropped` |
| Restriccion 2 | Ningun import de `config`/`rules` en `data/` | Agregar `test_data_package_does_not_import_strategy_code` (inspecciona `sys.modules` tras importar `sr_aurum.data`) al paso 2 |
| Restriccion 3 | `market.db` y `external.db`; el estado vendra en otro archivo | Por diseño |
| Restriccion 4 | `.gitignore` anclado, CI existente | CI |

Requerimientos que **no se pueden cumplir como estan escritos** y su
correccion propuesta: F1.11 en la parte "spread" (seccion 3, `paxg.py`).
Ninguno mas.

Invariantes de `CLAUDE.md` que este diseño obligaria a violar: ninguna.
