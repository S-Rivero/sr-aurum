# Propuesta: exploratorio 2, como tener BTC y oro

Estado: **propuesta, sin aprobar.** Escrita por el PM el 2026-10-09, despues
del cierre del exploratorio 1 (`docs/research/RESULTADO_EXPLORATORIO.md`). No
construye nada ni cambia el roadmap hasta que Santi la apruebe y responda la
seccion 12. Aprobada, es el insumo del plan detallado (como
`EXPLORATORIO_DISENO.md` lo fue del primero).

---

## 1. Por que existe

El exploratorio 1 pregunto "¿alguna regla le gana a tener mitad BTC y mitad
oro?". La respuesta fue casi no: pasaron 1 de 14 variantes (el cruce de medias
del oro, por poco y sin ganarle al oro despues de 2007) y ninguna de cripto.
Lo que si dejo:

- Tener los activos rindio mas que operarlos con velas de 1h y 4h.
- Lo que mejor anduvo fue lento: la regla trivial (BTC sobre su media de 200
  dias) y el filtro de tendencia del oro.
- Las reglas de tendencia sirvieron para caer menos, no para ganar mas.
- Comprar caidas de corto plazo (RSI, Bollinger) perdio antes de costos; el
  corto destruyo en el segundo periodo.

El exploratorio 2 cambia la pregunta por la del objetivo formal del proyecto
(`CLAUDE.md`: maximizar CAGR sujeto a un drawdown maximo):

> **Para la caida maxima que se acepta, ¿que forma de tener BTC y oro deja mas
> retorno anual?** Y, de paso: **¿alguna necesita apalancamiento para usar todo
> el tope?**

Tener los activos deja de ser el rival y pasa a ser la candidata base.

## 2. Lo que NO es

- **No busca parametros.** Cada candidata tiene reglas y numeros fijos de
  antemano. Hay vecinos de cada numero, pero solo para comprobar que no es un
  pico (invariante 7), nunca para elegir.
- **No es la Fase 6** ni un motor paralelo al `TradingLoop` (ver 11).
- **No opera ni manda ordenes.** No toca claves ni exchange.
- **No vuelve sobre las familias del exploratorio 1** (seccion 10).

## 3. La pregunta, en numeros

Cada candidata se escala hasta que su peor caida (mark-to-market, de pico a
valle, sobre el valor de la cartera) sea exactamente el tope. Se compara el
CAGR que queda. Escalar es cambiar que fraccion de la plata esta invertida:
0,7 es 70% invertido y 30% en caja; 2 es apalancado al doble.

Los topes salen del roadmap, que ya los fijo por sleeve (`ROADMAP.md`,
"Drawdown maximo" y "Apalancamiento"):

| Medicion | Tope de caida (backtest) | Escala permitida | Por que |
|---|---|---|---|
| **Conservador** | 20% | hasta 1x | El conservador va sin apalancar |
| **Agresivo** | 33% | hasta 5x, con costo del apalancamiento | Maximo del roadmap |
| Informativo | 50% y sin tope | hasta 1x | Para que Santi vea el precio de cada punto de caida |

Asi el exploratorio responde para los dos sleeves sin cambiar ninguna decision
tomada. Si Santi quiere otros topes, se cambian aca, antes de correr
(seccion 12).

Ejemplo grueso con la base (numeros del exploratorio 1, ventana 2020 a 2022):
la mitad BTC y mitad oro cayo 44%. Para un tope de 20% se invierte cerca de
45% y el resto queda en caja; para 33%, cerca de 75%. Ninguno de los dos pide
apalancar. **Es probable que el apalancamiento solo aparezca si una candidata
cae mucho menos que la base** (seccion 8).

## 4. Candidatas

Todas solo compradas, en spot, con decision diaria al cierre y ejecucion en la
apertura siguiente (el motor ya lo hace asi). BTC con la vela diaria de spot y
el oro con XAUUSD (un dia de demora de publicacion, como en el exploratorio 1),
con el costo de PAXG.

| # | Candidata | Regla | Numeros fijos | Vecinos (solo robustez) |
|---|---|---|---|---|
| C0 | **Base: mitad y mitad** | 50% BTC, 50% oro, rebalanceo trimestral | - | Rebalanceo mensual y anual |
| C1 | **40/40/20 quieta** (control) | 40% BTC, 40% oro, 20% caja, rebalanceo trimestral, la caja no se usa | - | - |
| C2 | **40/40/20 con reserva** (idea de Santi) | Como C1, pero la caja compra cuando un activo cae fuerte desde su maximo y se rearma cuando se recupera (detalle abajo) | BTC: tramos a -30% y -50%. Oro: -15% y -25% | ±5 puntos en cada umbral |
| C3 | **Filtro lento** | Mitad y mitad, pero cada pata esta en el activo solo si su cierre esta sobre su media de 200 dias; si no, esa mitad va a caja | Media de 200 dias | 150 y 250 dias |
| C4 | **Filtro con reserva** (combinacion) | C3 con la reserva de C2, que solo compra cuando el activo esta abajo de su maximo **y** volvio a estar sobre su media de 200 | Los de C2 y C3 | Los de C2 y C3 |

Referencias (no compiten): solo BTC, solo oro, y caja en letras del Tesoro.

**Por que C1 existe.** Una reserva que nunca se usa equivale a invertir el 80%:
escalada al tope, C1 da lo mismo que C0. Si C2 le gana a C1, lo que suma es la
regla que gasta la reserva; si no, la reserva no hace nada que no haga invertir
menos.

**Detalle de C2** (propuesta; los numeros se fijan al aprobar):

- La reserva (20%) se divide en dos mitades, una por activo. Cada mitad tiene
  dos tramos iguales (5% de la cartera cada uno).
- Un tramo se compra cuando el activo cae el umbral desde su maximo de cierre
  de los ultimos 365 dias (BTC 30% y 50%, oro 15% y 25%; el oro cae menos, por
  eso umbrales mas chicos). Compra el activo que cayo.
- Se rearma cuando el activo hace un maximo nuevo de 365 dias: en el siguiente
  rebalanceo trimestral, la cartera vuelve a 40/40/20.
- El rebalanceo trimestral mantiene los pesos que corresponden al estado de la
  reserva (por ejemplo, con el primer tramo de BTC usado: 45/40/15).

**La tension de C4, y como se resuelve.** El filtro vende cuando el precio cae;
la reserva compra cuando el precio cae. Son apuestas opuestas. En C4 manda el
filtro: la reserva compra "la recuperacion" (el activo sigue lejos de su
maximo, pero ya volvio sobre su media), no "el cuchillo cayendo".

**Los umbrales no son ciegos.** BTC -30% y -50% o la media de 200 dias se
eligieron sabiendo como fue 2018 a 2023. Por eso: vecinos para ver que no es
un pico, y el holdout como prueba final (seccion 6). Se declara en el
resultado.

## 5. Como se mide

**Motor.** Una cartera diaria: pesos objetivo por dia, que salen de una funcion
pura de los precios cerrados hasta ese dia, y un equity con costos sobre lo que
rota. Es la generalizacion de `research/benchmarks.py` (`rebalanced_portfolio`,
que ya hace la base); no se reusa `backtest/simple.py`, que es de una posicion
por instrumento. Ver 11 por la invariante 6.

**Metrica principal.** CAGR a cada tope (seccion 3). `metrics.cagr_at_target_dd`
existe pero escala trades y corta en 1x; para carteras hace falta la version
con escala hasta 5x y costo de financiamiento.

**Ademas, por candidata:** CAGR y caida a 1x, Sharpe, Calmar, tramo plano mas
largo, cantidad de operaciones, rotacion, cuanto tiempo estuvo en caja, CAGR
real (con el IPC) y el peor año.

**Costos.** Los del exploratorio 1: 10 bps de comision + 5 de deslizamiento
por lado, sobre lo que rota; sensibilidad al doble. La caja rinde 0%;
sensibilidad con la tasa de las letras (`DTB3`) como techo de lo que daria
tener USDT o USDC rindiendo, con su riesgo de contraparte declarado.

**Costo del apalancamiento** (solo en la medicion del agresivo, para la parte
por encima de 1x): en BTC, el funding real del perpetuo donde existe; antes,
la tasa de las letras mas un margen fijo declarado. En oro no habia oro
apalancado en Binance antes de 2025: misma tasa mas margen, y el resultado
dice que esa pata apalancada no era operable. Con escala mayor a 1, una caida
diaria que deja el equity en cero es ruina y se reporta. La regla de distancia
a liquidacion del roadmap se aplica al resultado.

**Dos mitades.** La ventana se parte en dos mitades iguales y cada candidata
se mide en las dos, ademas de la ventana completa. No hay "descubrimiento" que
elegir: las mitades estan para ver si el orden se sostiene.

## 6. Datos, ventanas y holdout

- **BTC:** spot de Binance desde 2018-09-01. Es año y medio de ciclo: la caida
  de 2022 (-77%) esta, la de 2018 (-84%) casi no. **Para medir caidas eso es
  poco.** Propuesta: sumar una serie diaria larga de BTC como serie externa,
  por ejemplo la de Coinbase en FRED (`CBBTCUSD`, desde fines de 2014
  [VERIFICAR] que siga publicada y desde cuando), con la misma demora y el
  mismo trato que el resto de `external.db`. Eso agrega 2014-2015 y la caida
  completa de 2018. La baja Santi en su PC (seccion 12).
- **Oro:** XAUUSD diario desde 1969 para la pata de oro; las carteras arrancan
  cuando arranca la serie de BTC.
- **Corte:** el mismo holdout (`config/research/holdout.yaml`, 2023-10-01).
  Antes del corte se mide todo. Despues, una sola vez y al final.
- **Holdout, dicho claro.** Despues de 2023-10 el oro casi se duplico y BTC
  subio fuerte, y eso es publico: cualquier candidata comprada va a dar bien
  ahi. **No es una prueba ciega del nivel de retorno**; lo que si informa es el
  orden entre candidatas y si la caida real quedo dentro del tope con la escala
  fijada antes del corte. En el holdout la escala no se recalcula.
- La unica prueba ciega de verdad es hacia adelante: registrar desde ahora que
  haria cada candidata cada semana. Es barato y se puede sumar (seccion 12).

## 7. Regla de decision (se escribe antes de correr)

Para cada tope (conservador y agresivo):

1. Se ordenan las candidatas por CAGR al tope en la ventana completa.
2. Una candidata **le gana a la base** si su CAGR al tope supera al de C0 en la
   ventana completa **y** en las dos mitades, **y** al menos 3 de sus 4 vecinos
   tambien le ganan a C0 en la ventana completa.
3. La elegida para ese tope es la de mayor CAGR entre las que le ganan a la
   base. Si ninguna le gana, **la elegida es la base**: con tan poca historia,
   lo simple gana los empates.
4. Holdout, una vez, con la escala fijada antes del corte: se reporta el CAGR
   y la caida de la elegida y de la base. Si la elegida rinde menos que la base
   o su caida pasa el tope por mas de la mitad (por ejemplo 30% contra un tope
   de 20%), queda la base.

**Diferencias chicas son ruido.** Con 5 a 9 años de BTC, unos pocos puntos de
CAGR entre candidatas no significan nada. El resultado lo dice con numeros
(error de la estimacion por bloques, informativo) y no cambia la regla.

## 8. Apalancamiento e instrumentos

Lo que se sabe hoy, para no repetir el debate:

- **A 1x el spot es mejor que cualquier futuro:** no paga diferencia de precio
  con el spot, no hay vencimientos que renovar y no se liquida.
- **COIN-M usa la moneda como garantia.** Un largo "a 1x" con BTC de garantia
  es cerca de 2x de exposicion en dolares y se liquida con una caida de
  alrededor de 50%. Si alguna vez se apalanca, va en USD-M (garantia en USDT).
- **El trimestral no paga funding, pero paga la diferencia con el spot**, que
  en mercado alcista fue del orden de lo que se paga en funding o mas. Se
  conoce de entrada, no es gratis.
- **No hay trimestral de oro en Binance** hasta donde se sabe [VERIFICAR]; hay
  perpetuo de PAXG desde 2025-03.

Por eso el estudio de instrumentos (spot, perpetuo, trimestral USD-M y COIN-M:
diferencia historica con el spot, costo de renovar, liquidacion, oro
disponible, minimos) **es condicional**: se hace solo si la medicion del
agresivo elige una escala mayor a 1. Si ninguna candidata la pide, se archiva
y queda anotado para la Fase 6.

## 9. Aportes y DCA

Depende de una respuesta de Santi (seccion 12, pregunta 1).

- **Si la plata entra de una vez:** el DCA no entra. Repartir la entrada en
  semanas es solo entrar mas tarde, y eso se puede medir aparte, como una
  linea informativa sobre la base.
- **Si hay aportes periodicos:** todas las candidatas corren con los mismos
  aportes, y se suman dos formas de meter cada aporte en la base: **DCA
  semanal** (cada semana, a mitad y mitad) y **DCA por caida** (el aporte
  espera en caja y entra cuando el RSI diario de 14 del activo baja de 30, o
  a las 8 semanas si no pasa). Con aportes, la caida y el retorno se miden
  sobre el valor de cada unidad de la cartera (como un fondo), no sobre el
  saldo: el saldo sube con cada aporte y esconde las caidas.

## 10. Lo que no entra, y por que

- **RSI y Bollinger con take profit.** Las salidas de esas dos familias ya
  funcionaban como toma de ganancia (salir cuando el RSI se normaliza o el
  precio vuelve a la media), y ganaban casi siempre. Las perdidas venian todas
  del stop. En el centro de "rebote de RSI", solo largo, en BTC
  (descubrimiento): 48 salidas por señal con ganancia media de +2,6% y 36
  stops con -5,4% (con costos). Para no perder hacia falta acertar 68% y se
  acerto 57%. Un take profit achica las ganancias, no salva los stops. Ademas
  es trading de 1h, y el tema de este exploratorio es otro. Queda para la
  Fase 6 (A10 del primer plan).
- **Apalancar lo mas volatil.** El apalancamiento multiplica lo que hay; en
  una regla que pierde, pierde mas rapido. Lo que admite apalancar es lo que
  cae poco para lo que rinde, y eso lo mide la seccion 3.
- **ETH, SOL, XRP.** Las carteras son de BTC y oro, como el gate del
  exploratorio 1. Sumar cripto es otra pregunta.
- **Corto.** Afuera: en el exploratorio 1 destruyo en el segundo periodo.

## 11. Construccion

Estimacion gruesa: menos que el exploratorio 1. Un paso por commit, suite
verde en cada uno, tests en el mismo commit.

| Paso | Que | Donde | Lo cubre |
|---|---|---|---|
| 1 | Plan detallado (como `EXPLORATORIO_DISENO.md`) y gate `strategy-validator` sobre el plan | Nube | - |
| 2 | Motor de cartera diaria: pesos por dia → equity, costos sobre lo que rota, caja con tasa, escala con costo, ruina; aportes si entran | `research/` o `backtest/` | Con pesos fijos da lo mismo que `rebalanced_portfolio`; identidad contable de la cartera; invariancia de truncamiento |
| 3 | Las reglas de pesos de C0 a C4 (y DCA si entra), como funciones puras de velas cerradas | Mismo modulo | Guard de look-ahead; casos a mano |
| 4 | CAGR al tope con escala hasta 5x | `backtest/metrics.py` | Casos cerrados a mano |
| 5 | Pre-registro versionado (`config/research/exploratorio2.yaml`) y su cargador | `research/` | Test de que dice lo que dice el plan |
| 6 | Runner, registro encadenado y reporte (reusando los del exploratorio 1) | `scripts/exploratorio2/` | Corrida punta a punta con datos sinteticos |
| 7 | Serie larga de BTC en `external.yaml`, si se aprueba | Config + PC de Santi | El sync y su reporte |
| 8 | Corridas y resultado, con Santi; holdout al final | PC de Santi | `strategy-validator` sobre el resultado |

**Invariante 6.** Las reglas de pesos se escriben como funciones de velas
cerradas que el `TradingLoop` de la Fase 4 pueda llamar tal cual; el motor de
cartera es una herramienta de research, como `simple.py`. El plan detallado lo
dice y el `design-reviewer` lo mira despues del paso 3.

**Implicancia para el roadmap.** Si gana una cartera con rebalanceo y reglas
lentas, lo que hay que construir es mucho menos que las Fases 2 a 5 tal como
estan (un rebalanceador spot con ledger y reconciliacion). Ese recorte es una
decision de Santi escrita en `ROADMAP.md`, con el resultado en la mano.

## 12. Lo que tiene que decidir Santi

1. **¿La plata entra de una vez o con aportes periodicos?** Si hay aportes,
   ¿cada cuanto y cuanto, aproximadamente? Define la seccion 9.
2. **Topes:** ¿conservador a 20% sin apalancar y agresivo a 33% hasta 5x, con
   50% y sin tope como informativos? (Recomendado: si, son los del roadmap.)
3. **Candidatas:** ¿C0 a C4 como estan? ¿Los umbrales de C2 (BTC -30% y -50%,
   oro -15% y -25%)? ¿Sumas o sacas alguna?
4. **Serie larga de BTC** (2014 en adelante): ¿la sumamos? Recomendado: si; sin
   ella la caida de 2018 casi no esta y la escala sale optimista. La descarga
   la corres vos.
5. **Holdout:** ¿se usa al final de este exploratorio (recomendado, con la
   salvedad de la seccion 6) o se guarda para la Fase 6?
6. **Registro hacia adelante:** ¿anotamos desde ahora, cada semana, que haria
   cada candidata? Es la unica prueba ciega posible.

## 13. Riesgos y limites

- **Pocos ciclos.** Con BTC la muestra son 1 o 2 ciclos. La peor caida medida
  es una muestra: la proxima puede ser peor. El tope en vivo (30% y 50%) ya
  tiene el margen de 1,5 veces por eso.
- **Umbrales conocidos.** Las reglas se pensaron mirando 2018 a 2023 (seccion
  4). Los vecinos y el holdout lo mitigan, no lo eliminan.
- **El oro sin costo de PAXG en la serie larga**, y el premio de PAXG contra el
  oro sin modelar, como en el exploratorio 1.
- **Escalar no es apalancar en la practica.** La escala fija se rebalancea
  sola cada dia; un futuro real deriva entre rebalanceos. Si el agresivo pide
  escala mayor a 1, el estudio de la seccion 8 mide esa diferencia.
- **`float`.** Como en el exploratorio 1: fracciones de una cartera
  normalizada, sin dinero ni ledger. No se hereda a la Fase 3.
