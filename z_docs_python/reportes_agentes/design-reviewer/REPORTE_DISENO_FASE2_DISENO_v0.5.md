# REPORTE design-reviewer: Fase 2, diseño del motor de backtest (v0.5, confirmacion de D38)

_Corrido el 2026-10-14 en la nube sobre 96354b2, contra d81e58a, despues de la aprobacion del diseño base por Santi. Modelo Opus, exigencia alta. Transcripto textual por el PM._

_Nota del PM: por un error del PM, este agente recibio el encargo pensado para el `ledger-auditor` (preguntas de dinero) y el `ledger-auditor` recibio el del `design-reviewer`. Cada uno lo dijo y reviso el diff con su propio criterio. La mirada contable esta en `REPORTE_LEDGER_FASE2_DISENO_v0.6.md`._

**Veredicto: el diseño base sigue aprobado y la pasada no tocó nada protegido. El paso 26b (D38) todavía no se puede construir: tiene un bloqueante (B6) que vale solo para ese paso. Como el 26b ya espera A3 y A4, B6 no demora nada más.**

**Aviso sobre el rol.** Soy el `design-reviewer`, no el `ledger-auditor`. Revisé `git diff d81e58a..96354b2 -- docs/fases/` con mi criterio: duplicación, ramas y contratos. Las preguntas de dinero que me pasaste las contesté leyendo el texto, y donde no llegué lo digo. **Esto no reemplaza el gate del `ledger-auditor` y no debería transcribirse como su v0.6.** Si hace falta su confirmación, hay que correrlo a él.

No hice `git pull`: los dos commits ya estaban en el repo local y el pull habría modificado el árbol de trabajo. No edité nada y no corrí ningún test. Las líneas que cito son de `docs/fases/FASE_2_DISENO.md` en 96354b2.

## REDISEÑO

Ninguno.

## BLOQUEANTE (solo para el paso 26b)

### B6. "Si la caja no alcanza, no compra" queda escrito dos veces, y en un caso se contradice

**Dónde:**
- D38 dice que `DrawdownBuyStrategy.decide` calcula la caja libre (`book.sleeve_balance(sleeve, spot, quote)` menos `orders.reserved(sleeve, spot)`) y, si no alcanza el monto, no compra. Es la regla de Santi: todo o nada.
- `risk.plan` calcula otra vez la misma caja (`SleeveBudget.free_cash`, 4010) y a un `RebalanceBuy` le aplica la regla contraria: lo achica en proporción.
- La alternativa que D38 descarta, "Comprar lo que alcance", pasa igual cuando otra estrategia del mismo sleeve gasta antes en el mismo tick. D38 lo dice ("`risk.plan` achica la compra") y `test_drawdown_buy_skips_when_the_sleeve_cash_is_short` lo fija.

**Por qué bloquea:**
- La caja libre de un sleeve queda calculada en dos lugares con dos fotos distintas: la de antes del tick en la estrategia y la de después del orden de D4.4 en el riesgo.
- Para la misma situación (falta caja) hay dos reglas, saltear o achicar, según quién gastó primero.

**Cambio:** que la decisión viva en un solo lugar, `risk.plan`, que es el que conoce la caja después de D4.4.
- La estrategia emite la compra sin mirar la caja.
- La regla todo o nada ya existe en el riesgo: "una escalera entra entera o no entra" (D37).
- La forma más barata es un miembro nuevo de la unión, por ejemplo `FixedBuy(strategy_id, instrument, amount)`, que `risk.plan` resuelve con esa misma regla y saltea con motivo si no entra entero. Hay que sacar la segunda mitad del test.
- Agrega un brazo al `match`, pero borra la segunda copia de la caja libre y la contradicción. Una bandera en `RebalanceBuy` sería una rama sin eliminar nada.

**Costo:** `intents.py` y `risk.py` (cambio aditivo, se puede hacer en el 26b) y `portfolio.py`. Hay que cambiar dos filas de 6.1.

## VERIFICADO (leyendo el texto)

- **Lo protegido no cambió.** Ningún hunk del diff cae en DM1, D8, D37 ni 4.2: el hunk que toca el final de D37 solo trae contexto, y D38 se agrega después.
- **No hay asientos nuevos.** La compra va por `RebalanceBuy(budget=monto)`, que es una compra de mercado por monto (D19). Eso produce `Fill` más `Commission`: no hay asiento, evento ni invariante nueva. Que monto más comisión nunca supere `P` ya es propiedad de D19 y tiene test.
- **El escalón calculado en `float` no toca dinero.** `prepare` entrega solo el índice del escalón, y el monto sale de la config en `Decimal`.
  - La comparación de `drop_band` es la misma que la de `drawdown_below`: `drops[k] <= -dd` es lo mismo que `dd <= -drop`.
  - La sección 10, punto 18, prohíbe recalcular la caída con el cierre exacto.
- **V42 (saldo total).** Con el saldo total, libre más bloqueado, `flat_after_fill` no da por plana una posición de spot cuya cantidad está bloqueada por la lista de venta. Así coincide con la cantidad del libro.
- **C31 y C32 están cerrados.** C31: la línea de D18 ahora dice que en backtest `unprotected` aparece solo por la pata adjunta cruzada al llenar. C32: `flat_after_fill` está en la fila del frente B de 7.3.
- **La cartera en USD-M se rechaza en el schema** (`PortfolioSpec.market: Literal["spot"]`, 240). El caso salió de la lista de `validate_run` y del test, y entró `test_portfolio_market_is_spot_only`. No queda en el diseño otra frase que diga lo contrario.
- **El frente K suma `validate.py` y `test_engine_validate.py`.** Los creó el 21b, que va en serie, así que no se cruzan con el frente L en la tanda 5. Las dependencias 26 → 26b → 28 cierran.

## VALE LA PENA (antes del 26b)

- **V43. El nocional mínimo se chequea dos veces y con dos números distintos.**
  - `validate_run` compara el monto del escalón (`P`) contra el nocional mínimo.
  - `risk.plan` compara la orden real: con la comisión en quote, la orden es `P/(1+c)`, según D19.
  - Un escalón justo en el mínimo pasa la validación y después `risk.plan` lo saltea en cada compra, con `BELOW_MIN_NOTIONAL` anotado pero sin que la corrida se caiga.
  - **Cambio:** `validate_run` llama a la misma función privada de `risk.py` que calcula el monto de la orden. Es el mismo patrón que `is_beyond`.
- **V44. `drop_band(...)` recibe `None` cuando la caída es NaN, y nadie dice qué hace `decide` con eso.** Un implementador puede tomarlo como el escalón 0 y comprar 10. Hay que escribir que con `None` no compra, el motivo del `skip`, y si el intervalo se da por pasado. Va con un caso en `test_drop_band_cases`.
- **V45. No está escrito el tipo de `drop` en `DrawdownBuySpec`.** Si la config lo carga como `Decimal` (D16), convertirlo a `float` dentro de `engine/portfolio.py` choca con `test_no_float_in_money_paths`, que prohíbe `float(` en todo `engine`. Hay que escribir que `drop` es `float`, como `dd_pct`, y que `amount` es `Decimal`.

## A3 y A4: costos que Santi debería saber (no los resuelvo)

- **A3.** Las opciones (a) y (b) no agregan ninguna pieza. La (c) cambia el indicador del paso 10 y la ventana de D30: el vivo tendría que cargar toda la historia diaria, y la igualdad entre backtest y vivo (invariante 6) pasaría a depender de que las dos historias empiecen en el mismo dato. No le veo costo contable a ninguna.
- **A4.**
  - **(b) Aportes dirigidos.** Tal como está escrita, agrega una rama en `build_cash_schedule` además de `split_cash`, que es "la única copia del reparto". Se puede hacer sin rama: cada aporte lleva sus propios pesos por sleeve, y por defecto son los pesos de los sleeves. Así un aporte dirigido es `{reserva: 1}` y el reparto sigue siendo uno.
  - **(c) Redistribuir entre sleeves.** Agrega un asiento a 4.2, que está protegida y es del `ledger-auditor`, o reabre los retiros programados (FM.5). En vivo es solo contable: Binance no ve sleeves. Es el costo contable que Santi tiene que conocer antes de elegirla.

## NO TOCAR

- **`drawdown_buy` como `kind` propio dentro de `STRATEGY_KINDS`.** Es polimorfismo: evita sumarle a la cartera una segunda forma con ramas.
- **`PeriodCalendar` con `day` y `week` como parámetro**, sin clases nuevas.
- **Reusar la compra por monto de D19.** Lo que hay que cambiar es solo de quién es la decisión de cuando falta caja (B6), no la forma de comprar.
- **Cerrar la cartera en USD-M en el schema** y no en `validate_run`. Es un dato de la config sola.
- **Que el máximo sea una ventana móvil** hasta que Santi decida A3. Es lo único que da lo mismo en backtest y en vivo sin pieza nueva.
- **La sección 10, punto 18**: el escalón sale de `prepare`, no se recalcula en `decide`.

## Qué no verifiqué

- Los asientos y las invariantes como lo haría el `ledger-auditor`. No recorrí 4.2 contra D38: lo deduzco de que el camino es el de D19 y no agrega eventos.
- Que el nocional mínimo real de BTCUSDT spot sea compatible con 10 USDT.
- `FASE_2_RESUMEN.md`, `README.md` y la tabla completa de correcciones fuera de las filas 21 y 23.
- Ningún test: no hay código del motor.

**Confianza: MEDIA.** ALTA en B6, V43 y V44, que se ven en el texto. BAJA como sustituto del `ledger-auditor`, que no soy.
