# REPORTE ledger-auditor: Fase 2, diseño del motor de backtest (v0.4, confirmacion acotada)

_Corrido el 2026-10-14 en la nube sobre cbe88d8, contra d1cdedc, antes de construir. Modelo Opus, exigencia alta. Transcripto textual por el PM._

**Veredicto: todavía NO se puede aprobar para construir.** B9 y B10 quedaron resueltos. Pero aparece un bloqueante nuevo, **B11**, que es de texto (dos o tres frases) y vive en el contrato que se congela en los pasos 12 y 15. **No lo introdujo esta pasada:** ya estaba en d1cdedc (L2151 y el campo `AttachedLeg.level`) y yo no lo vi en v0.3. Con B11 escrito, sí se puede aprobar. Lo demás de este reporte se arregla durante la construcción.

**Objeto.** `/home/user/sr-aurum/docs/fases/FASE_2_DISENO.md` en cbe88d8 (6.450 líneas), comparado contra d1cdedc (7.122). También leí `FASE_2_HISTORIAL.md` §3, `FASE_2_CORRECCIONES_DOCS.md` §1 y §2, y mi v0.3. Los números de línea (L) son de cbe88d8.

**Qué hice.** Extraje con `git show` las dos versiones y comparé con `diff` DM1, D8, D37 y 4.2 enteras, y el conjunto de nombres de test. Conté los términos de las invariantes en las dos versiones. Hice dos cuentas en `Fraction`: la liquidación del corto a 1x y la pérdida del caso de B11. **No corrí la suite**: no hay código y el encargo es solo lectura. No edité ni commiteé nada.

---

## REDISEÑO

Ninguno.

---

## BLOQUEANTE

### B11. El stop de una escalera, que va con nivel absoluto en la protección adjunta, puede quedar ya cruzado cuando llena la inicial, y el texto da dos comportamientos contradictorios

**Dónde**
- `AttachedLeg.level` (L2885): "nivel absoluto (el stop de una escalera)".
- D33 (L2026-2027) y el chequeo común (L5311): "el nivel de una pata adjunta queda del lado correcto del fill por construcción", y `unprotected == 0` en toda corrida con el venue simulado.
- `test_simulated_venue_never_fails_on_purpose` (L5445): el venue no "rechaza una protección adjunta bien formada".
- D29 (L1863) dice que el venue rechaza un stop que dispararía al instante (`WOULD_TRIGGER_IMMEDIATELY`).
- D7, regla 1 (L688-698), dice lo contrario: en el punto de apertura, un stop ya cruzado llena a la apertura.

"Por construcción" vale para las patas con `offset`, porque su nivel sale del precio del fill. No vale para `level`: ese nivel se fijó con el cierre de la decisión (D37, L2236-2240), y la inicial llena después, en la apertura.

**Caso concreto**
- Escalera larga de la tabla de Santi a 5x: P0 = 100, stop en 91,06, escalones hasta 94,725, precio medio con la escalera llena 96,87.
- Hay un hueco con `on_gap: allow` (D20), y la próxima vela existente abre en 90.
- La inicial llena a 90 en `OPEN_FILL`. Su stop adjunto (91,06) queda por encima del fill de un largo.

Lo que pasa depende de qué texto se aplique:
- **Lectura D29 (rechazo).** Es lo que hace Binance (-2021). La protección se rechaza y D33 lo marca `unprotected`. Los cinco escalones llenan en su nivel en esa misma vela (regla 1: el límite, en su nivel), y queda la escalera entera sin stop durante una vela. `run_checked` falla en un camino legítimo de mercado, igual que en B10.
- **Lectura D7 regla 1 (llena).** Llenan los escalones y el stop sale a 90. Pierde 5 × (96,87 − 90) / 96,87 = **35,46% de lo puesto** (ejecutado con `Fraction`), con motivo `sl`. En vivo el mismo hecho termina en `unprotected` y una salida en la vela siguiente. Backtest y vivo hacen cosas distintas (invariante 6).

Cada implementador va a elegir una lectura sin que ningún test lo frene. Con la primera, además, el property test con huecos (`test_random_market_never_breaks_the_book`) se cae.

**Arreglo, antes del paso 12** (recomiendo el de Binance, por la invariante 6):
1. En D29 y en `venue/simulated.py`: una pata adjunta con `level` que ya está cruzada contra el precio del fill se rechaza con `WOULD_TRIGGER_IMMEDIATELY`.
2. En ese mismo punto se cancelan sus `linked_entries`. Si no, los escalones agrandan, en la misma vela, una posición que el motor va a cerrar. Es la misma plomería de la decisión 1, pero con un disparador nuevo, así que **Santi lo tiene que confirmar**.
3. El motor sale con `unprotected` en la decisión siguiente (D33), como en vivo. Se cuenta con una causa propia (`protection_crossed_at_fill`).
4. `run_checked` exige `unprotected == 0` salvo esa causa.
5. Corregir la frase "por construcción" de D33 y el alcance de "bien formada" en `test_simulated_venue_never_fails_on_purpose`.
6. Test nuevo, `test_ladder_initial_fill_past_its_stop_after_a_gap`, en los pasos 15 y 22.

---

## VALE LA PENA (durante la construcción)

**V38. El oráculo de T14 contra la decisión de V29 (antes del paso 22).**
- El chequeo común (L5298) recalcula la comisión "con la tasa de la liquidez que sale del tipo de orden".
- D37 (L2318-2321) dice que un límite que llena por salto en la apertura cobra taker.
- Con un escalón llenado por salto, el oráculo calcula maker y el test falla, o alguien "arregla" el venue para que cobre maker.
- La falla es ruidosa, no silenciosa.
- Arreglo: el oráculo toma la liquidez del tipo de orden y de la marca de salto de `SimFillDetail`.

**V39. Qué claves compara `PocketReconciler` (antes de los pasos 14 y 22).**
- D35 dice "todo flujo de la moneda de la cuenta tiene bolsillo". Pero `pocket_balances()` va por `(bolsillo, mercado, activo)`, y el docstring compara contra `Book.sleeve_balance` "y al revés".
- No queda escrito si el BTC de una posición spot tiene bolsillo. Si no lo tiene, cada compra spot da una `Divergence` `pocket`.
- Tampoco queda escrito cómo entra `ACCOUNT_SLEEVE`. En backtest no aparece, porque el venue nunca cobra en BNB (D11).
- Arreglo: escribir el conjunto de activos que tienen bolsillo, y que el "al revés" mira ese mismo conjunto.
- La falla también es ruidosa.

**V40. Menores**
- D8, punto 3 (L82): dice "30,0003% (BTC a 3x)", pero 30,0003% es a 2x; a 3x es 30,0004%.
- `margin.liquidation_ratio` (L2783): falta la dirección del redondeo a 1e-8. Como `build_strategy` compara en estricto, conviene hacia el stop, que es lo conservador. `risk.plan` re-verifica igual.
- D37 (L2381): "3,1% del presupuesto" debería decir "de lo puesto", con el vocabulario de V26.
- D7, regla 3 (L703-709), dice "queda plana", y D29 y la docstring dicen "plana o se da vuelta". No muerde, porque un fill que cruza cero se rechaza (4.2), pero conviene unificar.

---

## VERIFICADO

**1. B9 y B10: resueltos.**
- **B9.** Se resolvió en las seis partes del arreglo: D8 (puntos 2 a 4 y la tabla "Dónde se aplica"), `check_stop_config` contra `check_stop` en `margin.py`, `STOP_TOLERANCE_OF_MARGIN`, el motivo de la fila 13 de DM1, `test_stop_at_exactly_30_is_not_skipped` y la corrección de F4.8.
  - La pérdida realizada se mide sobre el margen, y eso coincide con V26.
  - El 31% no choca con la fórmula: el factor 3 admite al menos 31,0% en el universo hasta 10x.
- **B10.** La regla está unificada en la regla 3 de D7, en D29, en las dos docstrings (`OrderList` y `AttachedProtection`), en `simulated.py` ("en un solo lugar"), en D19 y D20, en 5.5 y en T16.
  - Cubre la liquidación por precio y por funding, la salida a mercado, `EXPIRED` por el tope de participación e `INSUFFICIENT_MARGIN`.
  - Revisé el orden de fases: los escalones se resuelven en la vela, con hora `t+1`, y la inicial llena antes, en `OPEN_FILL` de `t`. No hay carrera dentro del simulador.

**2. V26 a V37, T14 a T20 y V13, V18 y V19: incorporados o con paso asignado.**
- **V26.** Lo puesto es el margen y `P` es el presupuesto. "nocional / nivel", el colchón y el test con 2,9955% y 2,9805% coinciden con mi cuenta.
- **V27.** DM4, F4.4 y el texto para `ROADMAP.md`.
- **V28, en especial.**
  - `PocketReconciler(ExactReconciler(), venue)` lo arma `backtest.run` en toda corrida (L4201, L5012) y compara en cada vela (5.2, paso 8).
  - `Divergence.kind` incluye `"pocket"`, con clave `(sleeve, market, asset)`.
  - Está `test_pocket_mismatch_stops_the_run_in_that_bar`, sin `run_checked`.
  - `pocket_rejections` se cuenta.
  - La caja libre excluye márgenes y bloqueos.
  - El vivo está en la sección 12 (A2), como `[SANTI]` antes de la Fase 4.
  - Queda abierto V39.
- **V29.** Ver V38.
- **V30, V31, V32, V33, V35 y V36.** Incorporados. Detalle de V31: el chequeo va en `build_strategy`, la erosión está declarada, el corto a 1x está cubierto, el rango del corto es 2,09 a 2,72 y la frase "válida a 1x" quedó corregida.
- **V34 y T14.** El oráculo recalcula comisión, funding y margen.
- **V37.** Los nueve menores están.
- **T15 a T20.** Están en 6.1 con su paso.
- **V13, V18 y V19.** Cerrados por V30, V33 y B9.

**3. La compresión no debilitó lo protegido.**
- **4.2.** Solo se sacaron referencias LA-x y frases de historia. Asientos, invariantes I1 a I6c, cotas (a) a (d) y ejemplos numéricos: idénticos.
- **Tabla de DM1.** Las 15 filas con sus direcciones están intactas. Solo cambió el motivo de la fila 13 (B9), y la tabla de alternativas quedó resumida.
- **D8.** La fórmula y la tabla por L son idénticas; solo se renombró un encabezado. Los tramos no cambiaron; se agregó un `[VERIFICAR]` contra la foto del paso 31.
- **D37.**
  - Las tablas de niveles y de estados intermedios: idénticas (32 de 32 filas).
  - Las fórmulas no cambiaron.
  - La liquidación de la parcial pasó a la forma con signo, `(1 − s/L)/(1 − s·mmr)`, que es correcta: el corto a 1x da +99,2%.

**4. La invariante y Decimal siguen asertadas donde estaban.**
- `Ledger.append` y `append_batch` asiertan después de cada evento.
- `InvariantViolation` sigue sin poder borrarse con `-O`.
- `check_all`, `money_context`, `FloatOperation` e `Inexact`, `assert_clean_flags`, `test_no_float_in_money_paths`, `ForbidAdjustments`, `test_negative_balance_raises_never_clamps` y `test_dm1_rounding_table_row_by_row` siguen en sus lugares.
- Las ocurrencias que bajaron son todas de las tablas de trazabilidad que se mudaron al historial.
- La invariante 3 propuesta ya trae `+ ajustes`, "funding neto pagado", el valor de libro y "cada posición".
- Comparé los nombres de test: no se perdió ninguno de dinero. Se renombraron `test_target_weights_stages` y el de `linked_entries`.

**5. Lo nuevo de la pasada.** No encontré un bloqueante introducido por ella. V38 y la tolerancia de 31% son nuevos y están bien planteados. B11 viene de antes.

---

## NO TOCAR

Lo de v0.3 sigue en pie y agrego lo verificado en esta pasada:
- la regla del funding que agota el margen y su asiento;
- las cotas (a) a (d) y el I6c local;
- D34 y las dos pruebas de 6.4;
- las cuotas y `VALUATION_RULES_VERSION`;
- la fórmula de DM4;
- el reparto por `split`;
- el `sl` de la escalera;
- el apalancamiento fijo antes del primer tick;
- I3 con el margen negativo prohibido;
- la regla "30% escrito, 31% tolerado" tal como quedó en `margin.py`;
- la regla única de `linked_entries` en el venue;
- A2 en `build_strategy`, con `risk.plan` como red;
- `PocketReconciler` como pieza de composición.

## Qué no verifiqué

- **La suite: no la corrí.**
- **Hechos de Binance** (siguen `[VERIFICAR]`): cómo cobra un límite que llena por salto, si una liquidación cancela las órdenes abiertas, y los ticks de SOL, XRP y DOGE.
- **Fuera de mi recorrido:** las secciones que no tocan dinero (DR-B4 en el loop, 8.2 y la sección 3 fuera de `margin`, `base`, `simulated`, `risk`, `reconcile`, `backtest` y `events`).

**Confianza: ALTA** en que B9 y B10 están cerrados y en que la compresión no tocó 4.2, DM1, D8 ni D37 (comparado con diff). **MEDIA** en cuánto pesa B11 en la práctica: depende de huecos con `on_gap: allow` y de saltos mayores que la distancia al stop de la escalera.
