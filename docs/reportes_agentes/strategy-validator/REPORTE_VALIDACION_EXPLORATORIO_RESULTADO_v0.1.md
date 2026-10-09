# Reporte de validacion: resultado del research exploratorio

Objeto: `docs/research/RESULTADO_EXPLORATORIO.md` (commit `76f74e6`) y su evidencia, commits `a952515..76f74e6`, rama `exploratorio-post_fase_1`. Gate: strategy-validator. Fecha: 2026-10-08.

**Veredicto: el proceso esta limpio y el numero se reproduce, pero el GO reducido no se acepta tal como esta como insumo de la Fase 2.**

- Holdout, orden, seleccion, look-ahead y costos: sin hallazgos. Recalcule el pase de H1 "solo largo" desde el registro y desde los archivos de trades, y coincide.
- "GO reducido" es lo que da la regla pre-registrada. Eso no se discute ni se re-corre.
- Lo que no se sostiene es lo que el documento deja habilitado con ese GO (el recorte "solo spot, sin perps ni funding"). Va primero, como REDISEÑO acotado.
- No abri `data/`. No modifique ningun archivo del repo (`git status` limpio al terminar).

---

## REDISEÑO (acotado): el pase de H1 no puede sostener el recorte de las Fases 2 a 5

No toca motor, registro, corridas ni umbrales. Toca que habilita el GO reducido.

**Que asume el diseño.** Que un pase de H1 "solo largo" por los criterios 1 a 6 mide "potencial" operable en oro spot, y que por eso alcanza como insumo de S4. La seccion 8 del resultado lo escribe asi: "vale el recorte 'solo spot, sin perps ni funding'".

**Por que no se sostiene.** Tres cosas medidas.

1. **Lo que la regla detecta en H1 es que hubo un regimen largo en descubrimiento, no que el edge siga.** Corri la regla de H1 "solo largo" completa sobre series sinteticas, con el motor, las metricas, `plateau.py` y `decision.py` del repo (200 caminos por mundo; entre corchetes, Wilson 95%):

| Mundo sintetico | Pasa 1, 2, 4 y 6 (descubrimiento) | Pasa el 3 (verificacion) | Pasa 1, 2, 3, 4 y 6 |
|---|---|---|---|
| Sin persistencia, deriva 5,5% y vol 17% anual | 9,5% | 27% | 4,5% [2,4 a 8,3] |
| Sin persistencia, sin deriva | 10% | 28% | 2% [0,8 a 5,0] |
| Una suba y una baja larga solo en descubrimiento (forma del oro 1976 a 2007); verificacion sin ninguna persistencia | 70,5% [64 a 76] | 29% | 21% [16 a 27] |

   - Con una historia con la forma de la del oro, los criterios 1, 2, 4 y 6 salen casi solos.
   - El unico filtro fuera de muestra es el criterio 3, y una regla sin ningun edge en verificacion lo pasa cerca de 3 de cada 10 veces.
   - La forma del oro era conocida antes de elegir la familia (es la "razon estructural" de 1.2): el descubrimiento de H1 relee historia conocida.

2. **Fuera de muestra el resultado real es marginal y pierde contra comprar y mantener.** En verificacion (2007-12 a 2023-10) las cuatro celdas de la vecindad rinden menos que el oro en CAGR, Sharpe y Calmar. El exceso de timing es 0,088 en el centro y 0,031, 0,028 y 0,002 en las vecinas, en 16 años.

3. **El pase cuelga de tres hilos, y ninguno esta en el documento.**
   - Criterio 2: pasa solo con la fraccion de un cuarto. Con la mitad (el umbral de partida) falla por 0,001: vecina exigida 0,05331 contra 0,05434.
   - Criterio 1: de las 4 celdas de la vecindad, 2 estan debajo del gate en Sharpe y en Calmar. Con 4 valores la mediana es el promedio de los dos del medio, que son el centro elegido y la mejor de las que pierden. Sin el centro, no pasa.
   - Un solo trade explica el 78% del retorno de descubrimiento.

**Lo que si muestra, para ser justo.** No es ruido puro. La validacion cruzada es la parte fuerte: sobre series sin persistencia el signo del exceso de timing de esta regla sale positivo solo entre 20% y 32% de las veces (300 caminos por caso), asi que 9 de 12 no es azar. Con series independientes y P(signo positivo) de 0,3 a 0,4, las dos cuentas pasan entre 0,9% y 5,4% de las veces. Pero esas 13 series cubren sobre todo la misma epoca (1955 a 2023) y el mismo efecto ya publicado de seguir tendencia en series macro. Confirma que el efecto existio; no dice si sigue en oro despues de 2007.

**Que habria que cambiar.**

1. Nada de lo corrido: ni umbrales, ni corridas, ni la conclusion formal. Reintentar seria peor.
2. El resultado tiene que decir que el GO reducido **no alcanza por si solo para el recorte de S4**. Lo que sostiene es "un filtro lento de tendencia, solo largo, tuvo timing positivo en oro y en series macro historicas", no "hay una regla que le gana a tener oro". Mi recomendacion: que la Fase 2 no saque perpetuos ni funding citando este resultado. La decision es de Santi y va escrita en `ROADMAP.md`.
3. Para la Fase 6: una familia de un solo instrumento con historia larga necesita calibracion propia, con un mundo "regimen solo en descubrimiento". El criterio fuera de muestra tiene que comparar contra el gate, o reportarse con su falso pase. La mediana de una vecindad de 4 no deberia incluir al centro.

**Limites de mi simulacion.**
- Velas con O=H=L=C, retornos gaussianos.
- El tercer mundo lo arme yo mirando la forma conocida del oro: es post hoc por definicion.
- No simule la validacion cruzada dentro de ese mundo.
- Fija ordenes de magnitud, no porcentajes.

---

## BLOQUEANTE

**B1. El texto de cierre vende de mas en el punto que decide.**
- Donde: `RESULTADO_EXPLORATORIO.md`, seccion 8, "Implicancia para las Fases 2 a 5" (linea 2988) y "Como leer el GO reducido" (lineas 2977 a 2986).
- Que: los numeros escritos a mano son todos correctos (los verifique uno por uno), pero faltan justo los que muestran de que cuelga el pase.
- Que hace falta: agregar a mano, declarado como el resto, lo siguiente. No requiere correr nada.

| Falta | Numero (del registro y de los trades) |
|---|---|
| El criterio 2 depende del cambio del 11c | Vecina exigida 0,05331. Umbral con un cuarto, 0,02717; con la mitad, 0,05434. El cambio se commiteo antes de la primera corrida (`192e664`, 20:04; primera corrida 22:26), sobre una calibracion que no midio H1 |
| El criterio 1 pasa con el centro adentro de la mediana | Sharpe por celda: (1,200) 0,311; (10,150) 0,331; (10,200) 0,431 (centro); (20,200) 0,439, con 28 trades. Gate 0,362. Calmar: 0,053; 0,060; 0,109; 0,112. Gate 0,076. Sin el centro las medianas son 0,331 y 0,060: no pasa. Sin la esquina de 28 trades, tampoco |
| La superficie es una arista en el borde, no una meseta | Solo 3 de 12 celdas le ganan al gate en Sharpe y en Calmar: (10,200), (20,200) y (20,150), esta ultima por 0,0004 de Calmar. De S=200 a S=150 el Calmar del centro cae 45% y queda debajo del gate |
| Concentracion en descubrimiento | El trade 1976-11-10 a 1980-12-15 (133,2 a 587,05, +339% neto) aporta 1,48 de 1,90 de retorno logaritmico. Sin el, el CAGR de 32 años es 1,31% en vez de 6,08% |
| Concentracion en verificacion | 4 ganadores de 26. Sin el mejor (2008-12 a 2011-12, +89%), el retorno logaritmico de los 16 años es negativo (-0,054) |
| En verificacion pierden las cuatro celdas, no solo el centro | CAGR 3,19% a 3,75% contra 5,53%; Sharpe 0,308 a 0,351 contra 0,396; Calmar 0,092 a 0,110 contra 0,124 |
| El CAGR al drawdown objetivo, que es el objetivo formal del proyecto | Descubrimiento: 1,02% anual a DD 20% (exposicion 0,09) y 2,22% a DD 33% (0,23). Verificacion: 2,15% y 3,63%. Nominales. CAGR real a 1x: 1,72% y 1,29%. En descubrimiento las letras dieron 6,20% |
| La implicancia | Lo del REDISEÑO: el GO reducido no alcanza por si solo para el recorte |

---

## A DECLARAR

1. **Centro en el borde, sin anotar.** La seccion 5 del plan (fila "Celdas de borde") pide anotar para la Fase 6 un centro en un borde. H1 (10,200) esta en el ultimo valor de S, y tambien estan en un borde los centros de H2, H4, H5, H6 y H7. La lista "Anotado para la Fase 6" de la seccion 8 no lo trae.
2. **Deflated Sharpe ausente.** La seccion 4 del plan lo lista como informativo; el resultado no lo menciona. Mi cuenta con `metrics.deflated_sharpe`, suponiendo asimetria 0 y curtosis 3 porque no tengo los retornos diarios: centro en descubrimiento 0,78 con N=12, 0,68 con N=24 y 0,35 con N=240. Es contra cero, no contra el oro.
3. **H1 pasa con un solo instrumento.** `CALIBRACION_ALTERNATIVAS.md`, seccion 2, midio ese regimen para H2 y H3: el GO sin edge sube de 1% y 2% a 8% y 19%. El resultado dice que la calibracion no midio H1, pero no cita ese numero, que es el mas cercano que hay.
4. **Validacion cruzada: signo positivo no es ganar plata.** De las 4 monedas positivas, 3 quedan en cero o pierden: `DEXSZUS` CAGR -0,48% anual, `DEXUSUK` +0,07%, `DEXUSEU` +0,30%. El signo es positivo porque tener la serie comprada esa fraccion del tiempo perdia mas. Es lo que mide el exceso de timing, y esta bien, pero el lector tiene que saberlo. Las series no son independientes entre si.
5. **"Prioridad media" es el techo, no una nota.** Con cualquier centro de S de 150 o mas las chicas no tenian ventana. La tabla de 1.3 ya lo decia. Ninguna variante de H1 podia llegar a "alta".
6. **El holdout del oro es de conocimiento publico.** Lo que hizo el oro despues del corte lo sabe cualquiera (no lo lei de `data/`). Una mirada futura al holdout de una regla solo largo de tendencia en oro no va a ser ciega, y la decision de hoy tampoco lo es. El documento solo dice "un solo regimen".
7. **Desfasaje de una barra entre el gate y la estrategia en el oro.**
   - `bh_oro` toma la ventana por disponibilidad (`scripts/exploratorio/benchmarks.py`, `_available`, linea 235).
   - La estrategia la toma por etiqueta (`run.py`, `external_candles`, linea 495).
   - `XAUUSD` tiene `publication_lag_days` de 1 (`config/data/external.yaml`, default).
   - El gate compra una barra antes. En 8.168 barras no mueve el margen de 0,019. No lo medi: es una cota.
8. **Margen del criterio 1 contra su ruido.** +0,019 de Sharpe en 32 años. El error estandar de un Sharpe de 32 años ronda 0,18 (cuenta de servilleta, no medida).
9. **Ritmo.** Pre-registro, corridas y resultado ocurrieron el mismo dia, en unas tres horas y media, sin frenar entre pasos. Esta declarado. El orden que protege el resultado esta en git y lo verifique.

---

## VERIFICADO (no tocar)

| Punto | Que revise y como | Resultado |
|---|---|---|
| Holdout, ventanas | Las 1.784 lineas del registro: `ventana` y `trade_start` contra el corte | Ninguna pasa 2023-10-01. Mayor fin de ventana: el corte |
| Holdout, trades | Los 86.688 trades de los 696 archivos | Ultima salida 2023-09-30 23:00. Toda entrada es posterior al `trade_start` de su corrida. `n` del registro igual a los trades cerrados, en todos |
| Holdout, codigo | `research/holdout.py`, `run.py` (Loader), `benchmarks.py` (IPC por `load_cpi`); grep propio y `tests/test_holdout_seal.py` | Nada abre `data/` fuera del sello. El IPC, los benchmarks y la validacion cruzada cargan hasta el corte |
| Pre-registro sin cambios | `git diff a952515 76f74e6 -- config/` | Vacio. Ultimo commit de `exploratorio.yaml`: `16b0bf3`, 21:48; primera corrida 22:26 |
| Codigo sin cambios durante las corridas | `git diff a952515 c2bdde5 -- src/ scripts/ tests/ config/` | Vacio |
| Registro solo se agrega | El archivo en `d1d39b7`, `f0a29a1`, `86d6cfb` y `c2bdde5` contra el actual | Los cuatro son prefijo identico (394, 1.414, 1.758 y 1.784 lineas). Cadena de hash OK, 892 `run_id`, cada uno con inicio y fin, ninguna anulacion |
| Orden de centros y aprobadas | Commit anotado en cada linea y hora | Verificacion en `f233960` (centros commiteados 22:35; corre 22:39). Validacion cruzada en `6dad22a` (lista 22:53:44; corre 22:53:50) |
| Centros por meseta | `report.py centros` sobre el registro del commit `f0a29a1` (solo descubrimiento) | Identico a `centros.json`. H1 lo recalcule a mano: (10,200) tiene la mayor mediana de vecindad (0,0841). No es el maximo: (20,200) da mas y es esquina |
| Lista de la validacion cruzada | `report.py aprobadas --etapa crossval` sobre el registro del commit `86d6cfb` | Identica a `aprobadas_crossval.json`. El tablero provisorio que vio Santi no dejaba nada por elegir |
| Tablero de H1 "solo largo" | Recalculo desde el registro, sin `report.py` | Criterios 1 a 6 coinciden: 0,381 / 0,0841 / 0,720; 0,05331; 0,0879 y 0,0294; 42 y 26; 424,8 bps |
| Lo mismo desde los trades | Neto por trade con 15 bps, compuesto, y costo de ruptura, con mi propia cuenta | CAGR 6,08% y 3,75%, expectativa, acierto, payoff y costo de ruptura iguales al registro. Exceso de timing aproximado 0,98 y 0,083 contra 0,990 y 0,088 |
| Vecindad y ejes inertes | 12 `trades_hash` distintos; vecinas (1,200), (20,200), (10,150) | Sin ejes inertes; se exigen 3 de 3 |
| Validacion cruzada | Las 13 lineas y sus trades | 9 de 12 y 6 de 8. `DEXUSEU` tiene 20 trades cerrados y ningun `end`. No es pivote: sin ella da 8 de 11 y 6 de 8; con signo negativo, 8 de 12 y 6 de 8 |
| Validacion cruzada contando velas | `resolve_trade_start` (`run.py`, linea 205) y el `trade_start` de cada linea | El inicio depende solo de contar 1.600 velas desde la primera. Sin look-ahead ni ventana elegida |
| Look-ahead del motor | `backtest/simple.py`: apertura siguiente, flanco, `trade_start`; tests | Causal. Sin `shift(-n)`, `center=True` ni `bfill` en reglas, pipeline, motor o research |
| Costos | Campo `costo` de cada linea | 15 bps por lado en todo; 30 en sensibilidad. `bh_oro` paga los mismos |
| Funding | `eventos_funding` contra 3 por dia de ventana | Coincide (BTC H2: 2.418 y 1.209). Cero en oro, PAXG y validacion cruzada. Ningun largo cobro neto |
| 15b y 15c | Diff `c2bdde5..76f74e6`, y el `report.py` de `c2bdde5` corrido sobre el mismo registro | Mismo tablero y misma conclusion. Cambia la prioridad de H1 de "pendiente" a "media", los margenes del criterio 6 pasan a bps y aparece la tabla de chicas. No toca `evaluate_variant`, `variant_passes`, `conclusion` ni umbrales. Bien declarado |
| El documento reproduce | `report.py reporte --salida` a carpeta temporal, diff contra el commiteado | Identico salvo los dos bloques escritos a mano |
| Numeros escritos a mano | Uno por uno contra el registro | Todos correctos, incluidos 604 velas incompletas, 337 trades junto a hueco, 0 liquidaciones, 240 celdas, 651 corridas, 10.146 dias planos y criterio 3 fallido en 11 de 14 |

**No verificado.**
- Que las velas no cambiaron con el `sync` entre 14a y 14b. Evidencia indirecta: las 28 corridas de sensibilidad (posteriores) dan el mismo `trades_hash` que sus pares de descubrimiento (anteriores), y H1 y la validacion cruzada leen `external.db`, que ese `sync` no toca. Las ventanas de verificacion de cripto no tienen par para comparar.
- La calidad de los datos en si (por ejemplo `stooq:XAUUSD` en 1980) y el reporte de huecos.
- Que nadie miro `data/` a mano. Git no lo puede mostrar.

---

## Que corri

- `python scripts/exploratorio/registro.py verificar`: cadena OK.
- `report.py reporte`, `centros` y `aprobadas`, siempre con `--salida` a la carpeta temporal. Tambien el `report.py` del commit `c2bdde5`, copiado ahi.
- `pytest -n 4 --dist loadfile` sobre 10 archivos (truncamiento, sello, integracion, motor, posicion, metricas, meseta, decision, benchmarks, pre-registro): 800 pasan. **No corri la suite completa.**
- Scripts propios de lectura del registro y los trades, y dos simulaciones sinteticas: `sim_h1.py` (semillas 11, 12 y 13) y `sim_xval.py` (21, 22 y 23).
- Todo en la carpeta temporal de la sesion (`scratchpad/gate_resultado/`). Estan fuera del repo: si se quieren conservar, hay que copiarlos.
- No corri `run.py`.

## Confianza

**MEDIA.** ALTA en integridad y reproduccion: holdout, orden, centros, tablero y validacion cruzada salen de git, del registro y de los trades, por dos caminos. MEDIA en el REDISEÑO: los hechos del registro son firmes, pero las tasas de falso pase salen de una simulacion simplificada, de 200 caminos y con un mundo armado despues de ver el resultado.

---

Transcripto por el PM el 2026-10-09, textual salvo las rutas absolutas del objeto y de la carpeta temporal del gate (abreviadas). La fecha y las horas del reporte son hora local (UTC-3): las corridas fueron el 2026-10-09 UTC. El gate corrio con Opus. Las dos simulaciones y sus salidas quedaron copiadas, fuera de git, en `data/gate_resultado_2026-10-09/`.
