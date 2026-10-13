# Reporte ledger-auditor: diseño de la Fase 2 (motor de backtest)

_Corrido el 2026-10-09 sobre el diseño sin aprobar, antes de construir. Transcripto textual por el PM._

**Veredicto: no aprobar la seccion 4.2 ni `ledger/events.py` como estan.** Hay un REDISEÑO acotado a esas dos piezas y a la correccion 2 de la seccion 12, mas cuatro bloqueantes. El resto del diseño contable se sostiene: diario append-only, libro como proyeccion, tabla de redondeo, formula de D8 y orden de D7.

**Objeto.** `C:\Users\santi\Documents\GitHub\sr-aurum\docs\fases\FASE_2_DISENO.md`, leido del disco (rama `fase_2-motor`, HEAD `a4d546f`, con las ediciones sin commitear). Los numeros de linea (L) son de esa version. Requisitos: `C:\Users\santi\Documents\GitHub\sr-aurum\docs\FASES.md`. Referencia: `src\sr_aurum\backtest\position.py` y `simple.py`.

**Que corri.** No hay codigo de dinero que probar y **no corri la suite**. Las cuentas salen de scripts propios en `Decimal` (prec 40 y los traps del diseño), corridos con `.venv\Scripts\python.exe` (Python 3.13.7, numpy 2.4.4). Estan fuera del repo: `C:\Users\santi\AppData\Local\Temp\claude\C--Users-santi-Documents-GitHub-sr-aurum\6902a5a5-31c4-4b95-83df-8f403105f4a6\scratchpad\` (`common.py`, `audit1.py`, `a2.py`, `a3.py`). No lei `data/`, no use red, no modifique nada.

**Etiquetas.** Uso las que pidio el PM. VALE LA PENA incluye lo que mi formato llama "a declarar"; NO TOCAR es lo que verifique y cierra.

---

## REDISEÑO (acotado a 4.2, `ledger/events.py` y la correccion 2 de la seccion 12)

**Que asume el diseño.** Que el libro se valida contra si mismo: el evento trae cantidad y precio, el libro deriva los flujos de dinero, y con I1 (saldo == suma de flujos) mas I2 (identidad de PnL) queda asertada la invariante 3.

**Por que no se sostiene.**

1. **Las dos invariantes leen la misma interpretacion del mismo evento.** I2 cierra para cualquier monto; el diseño lo admite (L1537-1538, L2269). La defensa que cita, I1 contra un acumulado independiente, solo compara saldos: no mira `realized`, `commissions`, `funding` ni `cost_basis`.
   - Ejemplo ejecutado, el riesgo que el propio diseño lista en L2421-2425: largo de 0,149 BTC a 60.000, tasa +0,01%, y el loop olvida invertir el signo al traducir venue a libro.
     - El venue descuenta 0,894 y queda en 999,106.
     - El libro acredita 0,894 y queda en 1000,894.
     - I1 cierra e I2 cierra. La diferencia de 1,788 no la ve nada.
   - El valor cuota sale del libro (`book.mark`), y en la Fase 2 nadie compara libro con venue (L896-898, L953-955).
2. **`flows(event)` no puede ser independiente en USD-M.** El flujo de un cierre es el PnL realizado, `s x (q p - B)`, y `B` sale del costo base que lleva `Book.apply` (L1520-1525, L1555). O `flows` lee el estado del libro, o es un segundo libro.
3. **Faltan datos para hacer lo que la tabla dice.**
   - `Fill` (L976-977) no trae apalancamiento ni margen, pero la tabla pide `margin += margen del aumento` (L1554) y el estado lleva `margin` y `liq_price` (L1514). El libro no importa `venue` (L629-630), asi que tampoco puede calcularlo. `Ledger.replay` (L1037) no puede reconstruir el margen: el reinicio de 5.6 no da el mismo estado.
   - El libro tiene que redondear a la precision del quote (`Rule.CHARGE` en L1554, `Rule.SPLIT` en L108). Esa precision vive en `AssetSpec`, dentro de `venue/instruments.py` (L709-712), y `Ledger(journal)` (L1030) no recibe nada mas.
   - `VenueFill` (L830-845) no informa el monto en quote ni el PnL realizado. Venue y libro calculan el mismo dinero por separado.
   - Ejemplo ejecutado: entradas de 0,001 a 60000,1, 0,002 a 59000,3 y 0,004 a 58123,7; cierres de 0,003, 0,003 y 0,001 a 61000,3. Por precio medio a 1e-8 da 16,50659999; por costo base con `SPLIT`, 16,50660000. Son 1e-8 de diferencia entre "exchange" y libro, sin detector.
   - En la Fase 5 eso es el error de reconciliacion. Recalcular un flujo en vez de leerlo es lo que F3.6 prohibe para la comision. Binance informa monto en quote y PnL realizado por trade **[VERIFICAR: de memoria, sin red]**.

**Que cambiar, antes de que el carril A programe el paso 4.**

- **a. Eventos con el flujo que informa el venue.** `VenueFill` y `Fill` suman monto en quote (spot), PnL realizado y variacion de margen (USD-M). `flows(event)` pasa a ser funcion pura del evento.
- **b. Reconciliacion exacta libro contra venue simulado en cada tick.** Saldos por `(mercado, activo)`, cantidad y margen por posicion, tolerancia cero. La interfaz ya tiene `balances()` y `positions()`. Son dos implementaciones separadas, asi que el chequeo no es tautologico. Entra al loop como pieza inyectada, sin rama por modo. Sin ese enganche la Fase 5 no puede sumar F3.8 "sin tocar el loop" (restriccion 3).
- **c. Invariantes con contenido propio.**
  - Posicion plana implica `cost_basis == 0` y `margin == 0`.
  - Al cerrar un viaje, su realizado es la suma con signo de los flujos de quote de sus fills (no depende de `SPLIT`).
  - El costo unitario queda dentro del rango de precios de entrada.
  - Todo saldo es multiplo de la precision de su activo (F3.5 hoy no se asierta).
- **d. El libro recibe las precisiones por activo.** `AssetSpec` pasa a `domain`; `Ledger(journal, assets)` y `replay` igual.
- **e. `ajustes` acotado:** ver B4.

---

## BLOQUEANTE

### B1. Posicion spot con comision en base: I4 se contradice y el ciclo del polvo no esta definido (L1543-1545, L1562-1565, L2426-2429, D11 L399-407)

Es el camino por defecto (`fee_asset: received`).

- I4 dice que la cantidad es "la suma con signo de sus fills" y que el saldo base es "la cantidad mas el polvo atribuido".
  - Compra de 0,01234 BTC a 60.000 con comision de 0,00001234 BTC: suma de fills 0,01234, saldo 0,01232766.
  - El "polvo atribuido" da -0,00001234. No es el polvo de D11.
  - Como el polvo no tiene definicion propia, la mitad spot de I4 es una tautologia.
- La lectura cambia el resultado e I2 cierra en las dos. Venta de 0,01232 a 61.000:

| Lectura de `qty` | B | Realizado | Costo base del polvo (0,00000766 BTC) |
|---|---|---|---|
| Saldo neto | 739,20 | 12,32 | 0,4596 (60.000 por BTC) |
| Suma de fills (texto literal) | 738,4608 | 13,0592 | 1,1988 (156.501 por BTC) |

- `apply` rechaza "un `CLOSE` que no deja plano", y con polvo ninguna venta total deja plano. O se rechaza todo cierre spot, o el viaje "de plano a plano" no termina nunca.
- No dice si el polvo se funde con la compra siguiente. Simulado con 600 viajes de ~1.000 USDT y paso 1e-5: si cada viaje deja el suyo quedan 0,00202 BTC (121 USDT, 12% del capital) sin vender. Fundido, nunca pasa de un paso (0,6 USDT).

**Arreglo.**
- `qty` spot es el saldo neto, e I4 pasa a `saldo base == qty`, exacta y sin termino libre.
- El polvo es `qty mod stepSize`, derivado, y se funde con la posicion siguiente del mismo dueño (D9).
- "Plano" para cerrar el viaje lo decide quien conoce la spec (`OrderManager`). El `CLOSE` spot admite residuo, que pasa al viaje siguiente con su costo base.

### B2. Con specs neutrales el asiento de compra no cierra tal como esta escrito, y el realizado de USD-M no tiene regla de redondeo (L1514, L1554-1555, L101, D24 L601-609)

Las specs neutrales son el camino de CI y de la reproduccion (L2114).

- El estado dice "todo `Decimal` cuantizado" y a la vez `cost_basis` = "suma exacta de `qty x precio`".
- Ejemplo ejecutado: q = 0,01234567 y p = 61234,56789012.
  - `q p` = 755,9817677640177804 (16 decimales).
  - Se debita 755,98176777 con `Rule.CHARGE` y se suma el exacto al costo base.
  - I2 queda abierta por 5,98e-9.
- En USD-M el realizado `q p - B` sale con 16 decimales (9,4497722358587629) y va al saldo. La tabla no da regla.
- Lo detecta el assert. El riesgo es que se "arregle" con una tolerancia.

**Arreglo.**
- El costo base se mueve siempre por el flujo efectivamente debitado o acreditado (sale solo con el cambio a del REDISEÑO).
- Declarar la regla del realizado en USD-M.
- Validar al cargar el `SpecBook` real que `tick x step` sea multiplo de la precision del quote, para que "exacto" quede asertado.

### B3. USD-M: el saldo puede quedar por debajo del margen bloqueado, y una liquidacion lo vuelve negativo (D8 L370-374, I3 L1539-1542, D19 L552-555, YAML de L1716-1723)

El funding y la comision salen de la billetera y el margen no se toca. I3 solo mira el saldo total.

- Ejemplo ejecutado, 3.000 USDT, `fixed_fraction` 1 a 3x, colchon de 50 bps:
  - Q = 0,149, nocional 8.940, margen 2.980, comision 8,94, libre 11,06.
  - Trece eventos de funding de 0,01% (104 horas) dejan saldo 2.979,438 y libre -0,562. Nada salta.
  - Liquidacion a 40.160,7: realizado -2.956,0557, resto 23,9443, saldo final **-0,562**. `InvariantViolation` y la corrida muere.
- El estado inconsistente (margen sin respaldo) es de rutina. El crash es raro: pide una liquidacion, que con stop obligatorio es un corto 1x sin stop o un hueco de datos.
- Cuando aparezca en un barrido, el parche tentador es un clamp.
- El colchon tampoco cubre la comision de entrada, que escala con el apalancamiento. Con margen 995 sobre 1.000:
  - 10x y comision 0,1%: comision 9,95, total 1.004,95.
  - 3x en `sensibilidad` (0,2%): total 1.000,97.

**Arreglo.**
- El funding pagado sale del margen aislado y la liquidacion se recalcula. Es lo que el diseño cree que hace Binance **[VERIFICAR]**, y es conservador.
- Sumar a I3 `saldo USD-M >= suma de margenes`.
- El sizer reserva la comision: `nocional = presupuesto / (1/L + comision)`.

### B4. La redaccion nueva de la invariante 3 es mas debil por el termino `ajustes` (seccion 12, correccion 2, L2498-2505; asiento L1560)

- **Mas precisa** que la actual: define `capital_libro` y contempla aportes. Eso hace falta.
- **Mas debil** en un punto: `Adjustment` mueve saldo y `adjustments` por el mismo monto, asi que cualquier diferencia cierra.
  - Ejecutado: un ajuste de -1,788 "arregla" el funding invertido del REDISEÑO e I2 da verdadero.
  - Es el clamp de Aurum en version append-only.
- **Hay que exigir cero en backtest.** No existe exchange del que divergir. Tres controles:
  - Assert de que el diario no tiene ningun `Adjustment`.
  - El venue simulado no lo emite.
  - Escaneo de que `engine` no lo construye.
- **En vivo (Fase 5):** cada ajuste referencia un hallazgo de conciliacion. Se controla la suma de valores absolutos por activo contra la tolerancia declarada (el neto deja que dos errores opuestos se cancelen), y pasarla es HALT.
- Sumar la clausula que le da contenido: "el saldo por activo coincide con el del venue: exacto contra el simulado, dentro de tolerancia contra el exchange".
- Conservar "se asierta, no se comenta" y "nada de `max(0, ...)`".
- Es texto de `CLAUDE.md`: lo decide Santi.

### B5. Asientos y terminos que el paso 5 tiene que programar y no estan definidos

- **I2 por sleeve.** El estado tiene `totals[sleeve]`, pero los saldos van por `(market, asset)` (L1513-1515). El lado derecho por sleeve no existe.
  - O es tautologico, o falta `cash[(sleeve, market, asset)]` con la invariante "suma de sleeves == saldo".
  - Hay que decir si un sleeve puede quedar negativo. En el ejemplo de B3 el agresivo le pide 0,562 al conservador sin aviso.
  - El reparto del aporte si es exacto por construccion (el primero recibe total menos los demas).
- **`Deposit`, `Withdrawal` y `Adjustment` en activo no quote** (L1552, L1560). No traen valuacion ni efecto en costo base, e I2 mezcla unidades.
- **Comision en un tercer activo (BNB).** Esta en el generador (L2022) y no en la tabla. Como el saldo de BNB no entra en `capital_libro`, tal como esta I2 no cierra. "Al precio del fill" (L994-996) no sirve para BNB. **Depende de D13.**
- **Mas de una moneda quote** (USDT y USDC, D9; USD, JPY, EUR, D24). "Saldos en quote" no dice si se suman. Declarar I2 por moneda, o que el `RunSpec` exige una sola.
- Menores: redondeo del margen liberado en una reduccion parcial; comision de monto cero (promo maker), que deberia ser valida; `order_qty` de una orden por monto.

---

## VALE LA PENA

- **V1. D19, "nunca falta saldo", es falso con `fee_asset: quote`**, que usan los tres escenarios de `costs.yaml` (L1659-1668).
  - Ejecutado: saldo 1.000, compra por monto 1.000 a 60000,01. q = 0,01666, costo 999,6001666, comision 0,99960017, saldo **-0,59976677**.
  - DM4 (L171) dice margen = `fraction x equity`; 6.3 (L2128-2131) dice que el motor compra `E0 / (1 + c)`. Escribir una sola formula.
  - En un rebalanceo las compras se dimensionan al cierre con el producido estimado de ventas que llenan en la apertura. Con oro diario, que abre con gap, la compra puede exceder el saldo. El test de 6.4 no lo ve: usa apertura igual al cierre anterior.
- **V2. Valor cuota: 5.2 contradice a D7 y D15.** El paso 3 asienta el `Deposit` y el paso 5 valua despues (L1877-1890).
  - Ejecutado: equity 1.000, 1.000 cuotas, aporte de 100. El valor cuota da 1,1 en vez de 1; se emiten 90,909 cuotas y queda en 1,00833 para siempre.
  - Lo atraparia el test previsto. Corregir el texto: valuar antes de aplicar los eventos de fase `CASH`.
  - Con cuotas a 1e-18 la igualdad exacta en `Decimal` falla (diferencia de 5e-22 en mi caso). Definir tolerancia y direccion.
- **V3. `check_positions` (I4) falta en dos lugares:** el paso 3 de 5.2 (L1880-1881) y el fixture comun (L1995-1997). 4.2 dice I1 a I4.
- **V4. El trap de `FloatOperation` no alcanza solo para la invariante 2.** Los tres ejemplos del diseño (L672-673) levantan, verificado. Lo que no atrapa, ejecutado:
  - `Decimal("0.1") == 0.1` devuelve `False` sin levantar; solo deja la bandera.
  - `Decimal(str(x))`, `Decimal(int(x))` y `from_config_number(x)` lavan un `float`; `from_scaled(int(nivel_float))` tambien.
  - `round()` y `//` (que trunca hacia cero) saltean `Rule`.
  - `Inexact` no esta atrapado: un producto que pasa de 40 digitos redondea callado.
  - Fuera de `money_context()` no levanta nada y la precision es 28. Los tests del carril A corren fuera.
  - Un producto `int64` de numpy desborda callado (1e13 x 1e8 dio 3875820019684212736).
  - Arreglos:
    - Assert de banderas `FloatOperation` e `Inexact` limpias al final de `run` y en el fixture (con `Inexact` permitido solo en los helpers de division).
    - `Ledger.append` exige el contexto.
    - `from_scaled` exige `type(x) is int`.
    - El escaneo de L2057 suma `engine/exits.py`, `portfolio.py`, `loop.py` y `feed.py`, y prohibe `round(` y `.quantize(` fuera de `money.py`.
- **V5. `Rule.CHARGE` y `Rule.CREDIT` sobre valores con signo.** -0,894000001 da -0,89400001 con `ROUND_UP` y -0,89400000 con `ROUND_CEILING`. Declarar que reciben magnitudes no negativas y rechazar lo demas.
- **V6. Una sola convencion de signo para el funding.** `VenueFunding.amount` es flujo de billetera y el libro acumula "pagado positivo": mismo nombre, signo opuesto.
- **V7. `Journal` sin alta atomica de varios eventos** (L1003-1007). `Fill` mas `Commission`, o los N `Deposit` de un aporte, quedan a medias si algo falla entre uno y otro. La interfaz se declara definitiva: sumar `append_batch` ahora.
- **V8. Regla de ruina.** El motor semilla corta con equity menor o igual a cero; el nuevo no dice nada. Con valor cuota 0, el aporte siguiente divide por cero.
- **V9. D8, columna del corto.** Es mas estricto que el largo; conviene mostrarlo en la tabla y en el test de L2019.

| L | Liquidacion del corto | Un tercio |
|---|---|---|
| 3x | +32,80% | 10,93% |
| 5x | +19,52% | 6,51% |
| 10x | +9,56% | 3,19% |

- **V10. Funding dentro de la vela de salida (D7, L327-330).** Se aplica antes del stop. Es conservador cuando se paga y optimista cuando se cobra: un corto con stop en vela diaria cobra hasta dos eventos que quiza no le tocaban. Con velas de 1h no ocurre. Declararlo. **Depende de D18** (resolver con velas de 1m lo disuelve).
- **V11. El resto del margen en una liquidacion va a `commissions`.** Infla las comisiones del reporte; etiquetarlo aparte.
- **V12. Volumen `int64` en 1e-8 sumado al resamplear (L264-266).** Un dia de DOGE puede acercarse a 9,2e18. No lo medi (no lei `data/`): **[VERIFICAR]** con assert de no desborde.

---

## Recorrido de la tabla de asientos (punto 1 del encargo)

| Asiento | Veredicto |
|---|---|
| Deposito o retiro en quote | Cierra |
| Transferencia | Cierra en total; por sleeve sin definir (B5) |
| Compra spot, comision en quote | Cierra con specs reales; abierta con neutrales tal como esta escrita (B2) |
| Compra spot, comision en base | Cierra **por construccion para cualquier valuacion**; I4 contradictoria (B1) |
| Venta parcial con `SPLIT` | Cierra **para cualquier B**: tautologia. La suma de partes es exacta (verificado, queda en 0) |
| Venta total con polvo | Sin definir (B1) |
| USD-M abre o aumenta | Trivial (sin flujo); el margen no tiene de donde salir (REDISEÑO) |
| USD-M reduce o cierra | Signo del corto correcto; tautologia en B; sin regla de redondeo (B2) |
| Vuelta de lado | Dos fills, correcto. Un solo fill que cruza cero se rechaza: declararlo para el adaptador de la Fase 4 |
| Funding pagado y cobrado | Cierra, tambien con el signo invertido (REDISEÑO); deja saldo menor al margen (B3) |
| Liquidacion | El asiento cierra y el resto es `mmr x Q x LP - cum >= 0` (verificado: 23,9357 largo y 47,4900 corto, sobre 0,149 BTC a 3x, antes de redondear al tick). Saldo negativo en el caso de B3 |
| Comision en tercer activo | Sin definir; no cierra con el estado actual (B5, D13) |
| Ajuste | Cierra siempre: valvula de escape (B4) |

`capital_libro` es coherente con USD-M: el saldo es saldo de billetera sin PnL no realizado y el margen esta adentro. El riesgo es que spot y USD-M comparten el nombre `cost_basis` para cosas distintas (capital desplegado y nocional memo). Sumarlo en USD-M rompe I2 con ruido, no en silencio.

---

## Tests que faltan (punto 6)

El generador de F3.12 prueba que `apply` es coherente consigo mismo. Hoy ningun test puede romper estas propiedades:

1. Libro == venue simulado despues de cada tick, en el fixture comun.
2. Plano implica costo base y margen en cero; suma de `B` exacta en N ventas parciales (hypothesis).
3. Oraculo al final de cada secuencia generada, calculado por el test desde los eventos y no por `flows`: todo cerrado implica `capital_libro == aportes + ventas - compras - comisiones - funding`.
4. Costo unitario dentro del rango de precios de entrada (atrapa la lectura mala de B1).
5. Todo saldo multiplo de su precision.
6. Cero `Adjustment` en todo backtest.
7. Funding al azar mas liquidacion: `saldo >= suma de margenes` siempre (hypothesis).
8. Ida y vuelta al mismo precio nunca aumenta el quote.
9. `test_quote_amount_buy_never_lacks_balance` con comision en quote y en base.
10. Banderas `FloatOperation` e `Inexact` limpias.
11. `check_positions` en el fixture.

---

## NO TOCAR (verificado)

- **Arquitectura del libro.** Diario append-only, libro como proyeccion, aplicar-verificar-agregar, `InvariantViolation` que `-O` no borra, invariantes sin interruptor, I3 sin clamp.
- **Validacion de `role` contra el estado.** Es un chequeo real: lo asigna el loop y lo verifica el libro.
- **Direcciones de la tabla de DM1.** Ninguna combinacion crea dinero a favor de la cuenta: compra arriba, venta abajo, comision arriba, funding pagado arriba y cobrado abajo, cantidad y monto abajo. Con specs reales `tick x step` entra en 1e-8 para los instrumentos de ejemplo.
- **D8.** La formula general y sus dos formas cerradas coinciden. La tabla recalculada da -33,07 / 11,02, -19,68 / 6,56 y -9,64 / 3,21. El corto a 1x liquida a +99,20%. Redondear la liquidacion hacia la entrada mantiene el resto no negativo. Perder el margen entero tambien con gap es correcto.
- **D12.** Signo y formula del funding, redondeo, y error si falta `mark_price`.
- **D7.** Reproduce M8 de `position.py` (`t_in <= evento < t_out`).
- **D10, D16 y D5.** Reparto de aportes exacto; conversion por `repr`; precio entero sin `float`.
- **F3.11.** Estan fecha, par, cantidad, precio, comision y su activo.
- **5.6.** El venue simulado no se reinicia.

---

## Dependencias con lo que esta en discusion

- **D13:** solo la comision en BNB (B5). La excepcion de comision por par no toca el libro: la comision se lee del fill.
- **D18:** V10. Un OCO en spot agrega saldo bloqueado; la reconciliacion del cambio b tiene que comparar libre mas bloqueado.

**Confianza: ALTA** en la aritmetica (ejecutada) y en las contradicciones citadas por linea; **MEDIA** en lo marcado [VERIFICAR] sobre Binance (que informa por trade, de donde descuenta el funding en aislado), porque no hubo red.
