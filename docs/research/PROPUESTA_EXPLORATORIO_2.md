# Propuesta: exploratorio 2, ¿puede este proyecto ganar plata?

> **2026-10-09: superada como plan propio.** Santi decidio construir primero el
> motor definitivo (`docs/FASES.md`, "Fase 2 — Motor de backtest") y hacer el
> research con el (Fase 3). El cuerpo de abajo usa la numeracion vieja de las
> fases (Fase 4 = TradingLoop, Fase 6 = research). Lo
> que esta propuesta pide que el motor sepa hacer quedo en los requerimientos
> FM.1 a FM.10; el resto (candidatas, grillas, regimen, varas, test con precios
> inventados, holdout) es insumo del diseño del research, despues del motor.
> Correcciones de Santi posteriores a la v0.2: la reserva es 20% en dos tramos
> de 10% (el segundo por si sigue cayendo); los porcentajes de take profit se
> prueban en todos los contextos; las salidas combinadas de FM.1; aportes como
> monto inicial mas incrementos periodicos; la serie larga de BTC solo sirve si
> el resultado se parte por periodo; si el proyecto se cae lo decide Santi mas
> adelante.

Estado: **propuesta v0.2, sin aprobar.** Escrita por el PM el 2026-10-09,
despues del cierre del exploratorio 1 (`docs/research/RESULTADO_EXPLORATORIO.md`).
La v0.1 se rehizo con las correcciones de Santi del mismo dia (seccion 13). No
construye nada ni cambia el roadmap hasta que Santi la apruebe y responda la
seccion 12.

---

## 1. Por que existe

El exploratorio 1 pregunto "¿alguna regla le gana a tener mitad BTC y mitad
oro?" y la respuesta fue casi no. Santi pide una pregunta mas amplia y mas
directa:

> **¿Hay alguna forma, de las que este proyecto puede operar, que gane plata de
> manera demostrable, fuera de la muestra en la que se armo? Si no la hay, el
> proyecto se cae.**

Para contestarla se prueban tres cosas a la vez:

- **A. Carteras de BTC y oro con reserva de liquidez** (seccion 3).
- **B. Las reglas de trading del exploratorio 1, ahora con take profit en
  porcentaje**, y si alguna gana, **cuanto apalancamiento aguanta** (seccion 4).
- **C. Todo, separado por regimen de mercado** (alcista, bajista, lateral),
  para ver que hace cada cosa en una epoca bajista como 2022 (seccion 5).

**Sin tope de caida y sin sleeves en esta etapa** (decision de Santi): no se
filtra nada por drawdown. Cada estrategia se reporta con su retorno y su
caida, y la caida se mira al decidir, no antes.

## 2. Lo que NO es

- **No elige parametros por el maximo.** Las grillas son chicas, fijas antes de
  correr, y se mira la meseta (invariante 7).
- **No es la Fase 6** ni un motor paralelo al `TradingLoop` (seccion 10).
- **No opera ni manda ordenes.**

## 3. Bloque A: carteras con reserva

Todas solo compradas, en spot, con decision diaria al cierre y ejecucion en la
apertura siguiente. BTC con la vela diaria de spot y el oro con XAUUSD (un dia
de demora de publicacion), con el costo de PAXG.

**La reserva** (idea de Santi): una parte en caja (USDT) que no esta para
quedarse quieta. Se usa para comprar en momentos bajistas o con una señal de
compra fuerte, y vuelve a su tamaño cuando se rebalancea.

| Eje | Valores |
|---|---|
| Tamaño de la reserva | **10% y 20%** (el resto, mitad BTC y mitad oro) |
| Rebalanceo | Trimestral: devuelve la cartera a sus pesos, reserva incluida |

| # | Candidata | Cuando gasta la reserva |
|---|---|---|
| C0 | **Base: mitad y mitad**, sin reserva | Nunca: no hay reserva |
| C1 | **Reserva quieta** (control) | Nunca. Sirve para ver si usar la reserva agrega algo, o si da lo mismo que invertir menos |
| C2 | **Compra en la caida** | Un tramo (la mitad de la reserva del activo) cuando el activo cae un umbral desde su maximo de 365 dias, y otro tramo en un umbral mas hondo. BTC -30% y -50%; oro -15% y -25% |
| C3 | **Compra con señal fuerte** | Un tramo cuando el RSI diario de 14 del activo baja de 30 (sobreventa) |
| C4 | **Goteo** | Mientras el activo este mas de 20% abajo de su maximo, la reserva entra de a poco: un octavo por semana |
| C5 | **Compra la recuperacion** | Un tramo cuando el activo, estando mas de 20% abajo de su maximo, vuelve a cerrar sobre su media de 200 dias |
| C6 | **Filtro lento** (sin reserva) | No tiene reserva: cada mitad esta en el activo si su cierre esta sobre su media de 200 dias, y si no, en caja |

Cada umbral tiene vecinos (±5 puntos en las caidas, RSI 25 y 35, media de 150
y 250 dias) para ver que no es un pico.

Referencias, que no compiten: solo BTC, solo oro y caja en letras del Tesoro.

**Como se mide.** Una cartera diaria: pesos objetivo por dia, que salen de una
funcion pura de los precios cerrados hasta ese dia, y un equity con costos
sobre lo que rota. Es la generalizacion de `research/benchmarks.py`
(`rebalanced_portfolio`, que ya hace la base).

## 4. Bloque B: reglas de trading con take profit, y apalancamiento

### 4.1 Take profit en porcentaje

En el exploratorio 1 ninguna familia tenia take profit en porcentaje: salian
por la señal contraria o por el stop. Santi propone sumar un take profit fijo
para asegurar ganancia.

**Que puede cambiar** (con los numeros del exploratorio 1):

- Las salidas por señal ya ganaban casi siempre. En el rebote de RSI, solo
  largo, en BTC: 48 salidas por señal, 43 con ganancia y +2,6% de media.
- Las perdidas venian todas del stop: 36 stops con -5,4%.
- Un take profit al X% hace dos cosas. **Salva** los trades que subieron X% y
  despues cayeron hasta el stop: esos pasan de perder 5,4% a ganar X%.
  **Recorta** los que iban a salir por señal con mas de X%.
- Cual de las dos pesa mas depende de cuantos stops primero subieron X%. No
  esta en los trades guardados; sale de las velas, y por eso se corre.

**Grilla** (fija antes de correr; "sin TP" es la corrida que ya existe):

| Velas de la familia | Familias | Take profit |
|---|---|---|
| 1h | Rebote de RSI, Bollinger, tendencia con dos medias | sin TP, 1,5%, 3%, 5% |
| 4h | Tendencia con ADX, MACD, cruce de medias en cripto | sin TP, 3%, 6%, 12% |
| Diaria | Cruce de medias del oro | sin TP, 5%, 10%, 20% |

Todas las familias, en sus dos variantes (solo largo, y largo y corto), con su
grilla del exploratorio 1 por el take profit. Son unas 1.500 corridas nuevas
de descubrimiento.

**Lo que hay que saber antes.** Cuatro familias no tienen stop (MACD, las dos
de cruce de medias y tendencia con dos medias). Ahi un take profit corta las
ganancias y deja correr las perdidas: lo mas probable es que empeore. Se corre
igual, porque es barato, y el resultado lo dice.

### 4.2 Apalancamiento

Solo para las reglas que ganan plata a 1x antes del corte (seccion 6), con su
centro:

- Se corren a **2x, 3x y 5x** con el motor, no multiplicando la corrida a 1x.
  El stop es porcentual a la posicion, como lo entiende Santi: a L veces, un
  stop de s es s/L en precio, asi que cambian los trades.
- Comision y funding sobre el nocional apalancado; liquidacion simulada con el
  precio de liquidacion aproximado del perpetuo.
- **Apalancable** quiere decir que el retorno sube con el apalancamiento sin
  liquidaciones y cumpliendo la regla de distancia a liquidacion del roadmap
  (el stop, tres veces mas cerca que la liquidacion). Se reporta el CAGR, la
  caida y las liquidaciones en cada nivel.

El motor semilla hoy rechaza el apalancamiento (`NotImplementedError`): hay
que construirlo (seccion 10).

## 5. Bloque C: regimen de mercado

2022 y 2023 fueron bajistas, y una estrategia con sesgo comprador ahi pierde.
No se ajusta nada a ese periodo; se mide que hace cada estrategia en cada tipo
de mercado, con una definicion fijada antes de correr:

- **Alcista:** cierre diario sobre su media de 200 dias y la media subiendo
  (mas alta que 20 dias antes).
- **Bajista:** cierre bajo la media y la media bajando.
- **Lateral:** el resto.

Se calcula sobre BTC para cripto y sobre el oro para el oro. Cada estrategia
reporta retorno y caida por regimen.

**Para adaptarse:** las familias que no tienen filtro diario (tendencia con
ADX, Bollinger, tendencia con dos medias, cruce de medias en cripto y el del
oro) se corren tambien **con filtro de regimen**: en regimen bajista no abren
compras (en "largo y corto", solo abren cortos). Es un eje mas, con y sin
filtro, y suma al N.

## 6. Cuando algo "gana plata" (se escribe antes de correr)

Dos varas, y se reportan las dos para todo:

1. **Gana plata:** el CAGR neto, despues de comisiones, deslizamiento y
   funding y descontada la inflacion, supera al de las letras del Tesoro
   (lo que rinde la plata quieta).
2. **Vale mas que tener:** supera a la cartera mitad y mitad en retorno y en
   retorno por unidad de caida (Calmar).

**Antes del corte**, una estrategia pasa si cumple la vara 1 en la ventana
completa y en sus dos mitades, en una meseta (al menos 3 de sus 4 vecinos
tambien la cumplen en la ventana completa) y con la muestra minima de trades
del exploratorio 1.

**Prueba definitiva:** las que pasan se corren **una sola vez** desde el corte
del holdout (2023-10-01) hasta hoy, con los parametros congelados. Pasa si
cumple la vara 1 ahi tambien.

**El proyecto:**

- Si nada pasa la prueba definitiva, **se cae** (Santi).
- Si pasa algo que gana plata pero no vale mas que tener, lo que se gana es
  por estar comprado, no por el sistema. El proyecto sigue, pero lo que hace
  falta construir es mucho menos (un rebalanceador, no las Fases 2 a 5 enteras).
  Es decision de Santi con el resultado en la mano.
- Si pasa algo que gana plata y vale mas que tener, las Fases 2 a 5 tienen
  sentido.

**El holdout.** Santi decidio usarlo ahora como prueba definitiva, como si no
lo conocieramos, porque lo que se prueba es general y no ajustado a ese
periodo. Queda escrito una vez: despues de 2023-10 BTC y el oro subieron
mucho, asi que la vara 1 (ganar plata) se la favorece a cualquier estrategia
compradora; la vara 2 es la que separa al sistema de tener los activos. Se
mira una sola vez (invariante 8) y queda gastado para estas ideas.

## 7. El test con precios inventados

Como en el paso 11c del exploratorio 1: se corre todo el bloque de decision
sobre precios sinteticos, para medir dos cosas antes de mirar los reales:

- **Falso pase:** con precios sin ningun edge, ¿cuantas veces alguna
  estrategia "gana plata" antes del corte y en el holdout simulado?
- **Potencia:** con un edge sembrado, ¿cuantas veces la encuentra?

Importa mas que en el primero, porque hay mas intentos (take profit, filtro de
regimen, reservas): con mas intentos, mas chance de que algo pase de casualidad.

## 8. Datos y ventanas

- **Reglas de trading:** las mismas series y ventanas del exploratorio 1
  (perpetuos de BTC y ETH con funding real, PAXG, XAUUSD), partidas en dos
  mitades.
- **Carteras:** BTC spot de Binance desde 2018-09-01 y XAUUSD. Es poca historia
  para BTC: la caida de 2018 (-84%) casi no esta. Propuesta: sumar una serie
  diaria larga de BTC como serie externa, por ejemplo la de Coinbase en FRED
  (`CBBTCUSD`, desde fines de 2014; [VERIFICAR] que siga publicada). La baja
  Santi en su PC.
- **Holdout:** 2023-10-01 hasta la ultima vela bajada, una vez, al final.

## 9. Costos y supuestos

- 10 bps de comision + 5 de deslizamiento por lado, sensibilidad al doble
  (como el exploratorio 1).
- La reserva y la caja rinden 0%; sensibilidad con la tasa de las letras
  (`DTB3`) como techo de lo que daria tenerlas rindiendo, con su riesgo de
  contraparte declarado.
- Futuros trimestrales y COIN-M: no entran a esta medicion. A 1x el spot es
  mejor; si algo resulta apalancable, se estudia el instrumento despues
  (COIN-M con garantia en la moneda es cerca de 2x en dolares y se liquida con
  una caida de ~50%; el trimestral paga la diferencia con el spot en vez de
  funding; no hay trimestral de oro en Binance [VERIFICAR]).

## 10. Construccion

Un paso por commit, suite verde en cada uno, tests en el mismo commit.

| Paso | Que | Lo cubre |
|---|---|---|
| 1 | Plan detallado y gate `strategy-validator` sobre el plan | - |
| 2 | Motor de cartera diaria (pesos por dia → equity, costos sobre lo que rota, reserva, caja con tasa) | Con pesos fijos da lo mismo que `rebalanced_portfolio`; invariancia de truncamiento |
| 3 | Reglas de pesos de C0 a C6 como funciones puras de velas cerradas | Guard de look-ahead; casos a mano |
| 4 | Clasificador de regimen y metricas por regimen | Guard de look-ahead; casos a mano |
| 5 | Apalancamiento en el motor semilla: nocional, stop s/L, comision y funding sobre el nocional, liquidacion | Casos a mano; la invariante de que a 1x da lo mismo que hoy |
| 6 | Filtro de regimen como regla del arbol (si no alcanza con `sma_above`) | Truncamiento y paridad, segun `registrar-indicador` |
| 7 | Pre-registro versionado (`config/research/exploratorio2.yaml`) y su cargador | Test de que dice lo que dice el plan |
| 8 | Runner, registro encadenado y reporte, reusando los del exploratorio 1 | Corrida punta a punta con datos sinteticos |
| 9 | Test con precios inventados (seccion 7) | Reproducible por camino |
| 10 | Serie larga de BTC, si se aprueba | El sync y su reporte (PC de Santi) |
| 11 | Corridas, prueba definitiva y resultado, con Santi | `strategy-validator` sobre el resultado |

**Invariante 6.** Las reglas de pesos y el filtro de regimen se escriben como
funciones de velas cerradas que el `TradingLoop` de la Fase 4 pueda usar tal
cual. El `design-reviewer` lo mira despues del paso 5.

Es mas trabajo que la v0.1 (sobre todo el apalancamiento y el regimen), y menos
que el exploratorio 1, porque el registro, el runner y el reporte ya existen.

## 11. Riesgos y limites

- **Mas intentos, mas casualidad.** Take profit, filtro y reservas multiplican
  el N. El test con precios inventados (seccion 7) mide cuanto, y el resultado
  lo dice.
- **Pocos ciclos de BTC.** La caida medida es una muestra; la proxima puede ser
  peor.
- **Umbrales conocidos.** Los de las reservas (-30%, -50%, media de 200) se
  pensaron sabiendo como fue 2018 a 2023. Los vecinos y la prueba definitiva
  lo mitigan, no lo eliminan.
- **Take profit en velas de 1h:** si en una misma vela se tocan el take profit
  y el stop, el motor no sabe cual fue primero. Se toma el stop (lo
  pesimista) y se cuenta cuantas veces pasa.
- **`float`.** Fracciones de una cartera normalizada, sin dinero ni ledger. No
  se hereda a la Fase 3.

## 12. Lo que tiene que decidir Santi

1. **La reserva:** ¿10%, 20% o las dos? (La propuesta prueba las dos.)
2. **Los usos de la reserva (C2 a C5) y la grilla de take profit:** ¿asi, o
   cambias algun numero?
3. **La vara del proyecto:** ¿"se cae" si nada gana plata (vara 1), como
   propone la seccion 6, o tambien si nada vale mas que tener (vara 2)?
4. **Serie larga de BTC (desde 2014):** ¿la sumamos? La descarga la corres vos.
5. **¿La plata entra de una vez o con aportes periodicos?** Si hay aportes
   periodicos se suman las formas de meterlos (DCA semanal y por caida); si
   no, no.

## 13. Que cambio contra la v0.1

- Sin tope de caida y sin conservador ni agresivo: todo se evalua y se reporta
  con su caida.
- Entran las reglas de trading de vuelta, con take profit en porcentaje y
  apalancamiento.
- Reserva de 10% y 20%, con cuatro formas de usarla, y rebalanceo que la
  repone.
- Regimen de mercado, como medicion y como filtro.
- Test con precios inventados y prueba definitiva en el holdout, decididos.
