# Reporte de mutación: ledger, Fase 2, pasos 3, 4 y 4b (v0.1)

**Alcance:** `src/sr_aurum/ledger/{book,invariants,reconcile,events,journal}.py`, rango 582c923..92b62a8. **HEAD medido: 92b62a8** (`git diff 92b62a8..0d59a8a -- src/sr_aurum/ledger` vacío: vale también para 0d59a8a). **Resultado: 44 atrapadas de 55 no equivalentes** (58 mutaciones, 3 equivalentes). Corrió solo `tests/test_ledger_*.py` (122 tests). Corrida del 2026-10-14, Opus, exigencia alta.

## Método

- Worktrees aparte en 92b62a8, borrados al final; `sr_aurum.__file__` dentro del worktree; línea de base verde (122 passed).
- Control M00 (signo de la pata quote del Fill spot): atrapada por `test_spot_qty_is_the_net_balance`.
- Problema de método encontrado y corregido: dos mutaciones del mismo archivo, mismo tamaño y mismo segundo podían correr el `.pyc` viejo. Se rehicieron las 54 con `PYTHONDONTWRITEBYTECODE=1` y borrando `__pycache__`; resultados idénticos. **Recomendación:** agregar `PYTHONDONTWRITEBYTECODE=1` a la Regla 2 del agente.
- Se borró `.hypothesis` antes de cada corrida. Cada sobreviviente se reprodujo a mano contra el código sin mutar y mutado.

## Tabla

| # | Archivo:línea | Original | Mutado | Resultado | Test que la atrapó |
|---|---|---|---|---|---|
| M00 | book.py:775 | `-e.side_sign * e.quote_qty` | `+e.side_sign * …` | ATRAPADA (control) | test_spot_qty_is_the_net_balance |
| M01 | book.py:1007 | `funding_paid, -e.wallet_flow` | `e.wallet_flow` | ATRAPADA | test_funding_against_the_margin_then_liquidation |
| M02 | book.py:985 | cota a: `-pos.side_sign * _sign(rate)` | `pos.side_sign * …` | ATRAPADA | test_funding_against_the_margin_then_liquidation |
| M03 | book.py:1036 | cota c con `pos.side_sign` | sin `side_sign` | ATRAPADA (solo property) | test_invariants_hold_after_every_event |
| M04 | book.py:840 | I6b reduce USD-M con `side_sign` | sin | ATRAPADA | test_unit_cost_step_accepts_the_neutral_specs_example |
| M05 | book.py:310 | `mark` con `side_sign` | sin | ATRAPADA | test_mark_values_positions_and_holdings_at_cost |
| M06 | book.py:975 | comisión tercer activo a `sleeve` | a `ACCOUNT_SLEEVE` | ATRAPADA | test_third_asset_commission_entry |
| M07 | book.py:607 | cota b `0 <= gap < unit` | `<= unit` | ATRAPADA | test_book_bounds_on_what_the_venue_reports |
| M08 | book.py:607 | cota b `0 <= gap < unit` | `-unit < gap < unit` | ATRAPADA | test_book_bounds_on_what_the_venue_reports |
| M09 | book.py:848 | cota d `> -margin_delta + unit` | `+ unit + unit` | **SOBREVIVIÓ** | — |
| M10 | book.py:992 | `wallet_flow <= margin_delta <= 0` | sin `<= 0` | EQUIVALENTE | — |
| M11 | book.py:997 | rechazo excedente de funding | `and False` | ATRAPADA | test_funding_over_the_margin_entry |
| M12 | book.py:1003 | rechazo funding cobrado que mueve margen | `and False` | ATRAPADA | test_funding_over_the_margin_entry |
| M13 | book.py:794 | open/increase USD-M `margin_delta <= 0` | `< 0` | ATRAPADA | test_rejected_perp_events_leave_journal_and_book_unchanged |
| M14 | book.py:837 | rechazo reduce con `margin_delta > 0` | `and False` | **SOBREVIVIÓ** | — |
| M15 | book.py:1025 | rechazo `liquidation_fee < 0` | `and False` | **SOBREVIVIÓ** | — |
| M16 | book.py:1017 | trade_id repetido en Liquidation | `and False` | ATRAPADA | test_repeated_events_are_rejected |
| M17 | book.py:908 | comisión repetida | `and False` | ATRAPADA | test_rejected_event_…[comision_repetida] |
| M18 | book.py:903 | comisión de otra estrategia | `and False` | ATRAPADA | test_rejected_event_…[comision_de_otra_estrategia] |
| M19 | book.py:911 | comisión en otro mercado que su fill | `and False` | **SOBREVIVIÓ** | — |
| M20 | book.py:511 | dueño funding/liquidación (sleeve, estrategia) | solo sleeve | ATRAPADA | test_rejected_perp_events_leave_journal_and_book_unchanged |
| M21 | book.py:497 | `owner != (sleeve, strategy)` | `owner[0] != sleeve` | ATRAPADA | test_dust_merges_into_the_next_position |
| M22 | book.py:486 | polvo con dueño (`qty > 0`) | `and is_open` | ATRAPADA | test_dust_merges_into_the_next_position |
| M23 | book.py:527 | Deposit `amount <= 0` | `< 0` | ATRAPADA | test_rejected_event_…[deposito_cero] |
| M24 | book.py:576 | Withdrawal `p.units = -e.units` | `e.units` | ATRAPADA | test_units_live_in_the_journal |
| M25 | book.py:583 | Transfer misma billetera | `and False` | ATRAPADA | test_rejected_event_…[transfer_misma_billetera] |
| M26 | book.py:932 | comisión en base `Rule.CHARGE` | `CREDIT` | ATRAPADA (solo property) | test_book_matches_the_independent_model_after_every_step |
| M27 | book.py:757 | reduce spot `split(…, unit)` | `unit*10` | ATRAPADA (solo property) | test_invariants_hold_after_every_event |
| M28 | book.py:967 | tercer activo `split(…, unit)` | `unit*10` | ATRAPADA | test_third_asset_commission_entry |
| M29 | book.py:929 | comisión en base sobre venta | `and False` | ATRAPADA | test_rejected_event_…[comision_en_base_de_una_venta] |
| M30 | book.py:665 | cuenta: `side_sign != 1 or role not in (OPEN, INCREASE)` | solo rol | **SOBREVIVIÓ** | — |
| M31 | book.py:626 | Fill con otra quote | `and False` | ATRAPADA | test_fill_in_another_quote_or_without_strategy_is_rejected |
| M32 | book.py:1021 | Liquidation `qty != pos.qty` | `and False` | ATRAPADA | test_rejected_perp_events_leave_journal_and_book_unchanged |
| M33 | book.py:979 | funding `source` repetido | `and False` | ATRAPADA | test_repeated_events_are_rejected |
| M34 | book.py:533 | Deposit quote `valued_quote != amount` | `and False` | ATRAPADA | test_deposit_in_non_quote_asset_needs_value_and_account_owner |
| M35 | book.py:1156 | `_reproject()` en el except de `append` | se borra | ATRAPADA | test_negative_balance_raises_never_clamps |
| M36 | book.py:1136 | bucle I6c | vacío | ATRAPADA | test_ledger_asserts_every_invariant_after_each_event[check_unit_cost_step] |
| M37 | book.py:866 | realizado USD-M a `sleeve` | a `ACCOUNT_SLEEVE` | ATRAPADA | test_unit_cost_step_accepts_the_neutral_specs_example |
| M38 | invariants.py:218 | I3 `cash < total` | `cash < 0` | ATRAPADA | test_book_rejects_cash_below_margins |
| M39 | invariants.py:245 | I4 `p.margin != margin` | `and False` | ATRAPADA | test_invariants_see_a_tampered_book[_tamper_i4_perp_margin…] |
| M40 | invariants.py:303 | I6b con `side_sign` | sin | ATRAPADA | test_pnl_identity_per_sleeve_and_total |
| M41 | invariants.py:320 | I6d por sleeve | bucle vacío | EQUIVALENTE | — |
| M42 | invariants.py:400 | I6c reduce `> u * qb` | `> 2 * u * qb` | **SOBREVIVIÓ** | — |
| M43 | invariants.py:386 | I6c open `- u` | `- 2*u` | **SOBREVIVIÓ** | — |
| M44 | invariants.py:414 | I6c comisión en base `> u` | `> 2*u` | **SOBREVIVIÓ** | — |
| M45 | invariants.py:375 | `concerns_fill … and sleeve == ref.sleeve` | sin sleeve | EQUIVALENTE | — |
| M46 | invariants.py:193 | I3 `units() < 0` | `and False` | ATRAPADA | test_units_cannot_go_negative |
| M47 | invariants.py:314 | I6a tenencia en cero con costo | `and False` | ATRAPADA | test_invariants_see_a_tampered_book[_tamper_i6a_holding…] |
| M48 | reconcile.py:88 | `qty_book = side_sign * qty` | `qty` | ATRAPADA | test_matching_book_and_venue_have_no_divergence |
| M49 | reconcile.py:58 | ausente == 0 | `a != b` | ATRAPADA | test_zero_on_one_side_and_missing_on_the_other_is_not_a_divergence |
| M50 | reconcile.py:95 | `_compare("position_entry_notional", …)` | se borra | ATRAPADA | test_exact_reconciler_reports_every_divergence |
| M51 | reconcile.py:112 | `ExactReconciler`: `if found:` | `if len(found) > 1:` | **SOBREVIVIÓ** | — |
| M52 | journal.py:84 | `_events[seq:]` | `[seq + 1:]` | ATRAPADA | test_since_returns_what_came_after |
| M53 | book.py:564 | rechazo Withdrawal `units < 0` | `and False` | **SOBREVIVIÓ** | — |
| E01 | events.py:58 | rechazo no finitos | `False and …` | ATRAPADA | test_money_fields_only_take_finite_decimals[nan] |
| E02 | events.py:69 | `type(value) is not int` | `not isinstance(...)` | ATRAPADA | test_event_types_are_checked_not_values |
| E03 | events.py:115 | `strategy_id` como texto | se saltea | **SOBREVIVIÓ** | — |
| E04 | events.py:92 | mercado en `_MARKETS` | solo `str` | ATRAPADA | test_event_types_are_checked_not_values |

**Equivalentes:** M10 (la línea 997 ya rechaza; I3 garantiza `pos.margin >= 0`). M41 (hoy ninguna parte de sleeve puede dejar de ser múltiplo si el total lo es; importa con el `Adjustment` de Fase 5: falta entonces un caso de manipulación). M45 (`_require_owner` garantiza que la posición es del sleeve del fill).

## Sobrevivientes

### M51: `ExactReconciler` deja pasar una sola divergencia (reconcile.py:112) — **BLOQUEANTE**
- Libro y venue difieren en una sola clave y el loop sigue sin halt. Es el caso más común (una comisión mal asentada mueve un solo saldo). Los tests solo prueban 0 y 6 divergencias.
- Test que falta: libro y venue que difieren en exactamente una clave; `ExactReconciler().check` levanta `ReconciliationError` con esa divergencia. Mejor parametrizado: una por cada `kind`.
- Gravedad: error tragado en la conciliación; invariante 4 de CLAUDE.md (divergencia = HALT).

### M15: liquidación con cargo negativo aceptada (book.py:1025) — VALE LA PENA
- Reproducido: largo 0,149 a 60.000, margen 2.980, liquidado a 39.800, `realized_pnl = -3009.8`, `liquidation_fee = -29.8`: se asienta. I1 e I2 cierran.
- El caso "cargo negativo" actual tiene `quote_qty` 5.940 (lo exacto es 5.960): lo rechaza la cota b antes. Parece cubierto y no lo está.
- Test que falta: esa liquidación con `quote_qty` exacto, `LedgerError` "cargo negativo", diario y libro sin cambios. Revisar que cada caso de esa lista falle solo por su chequeo, con `match=`.

### M14: reduce USD-M con `margin_delta` positivo (book.py:837) — VALE LA PENA
- Reproducido: reduce de la mitad con ganancia y `margin_delta=+10`: el margen sube de 2.980 a 2.990.
- Test que falta: `perp(..., role=REDUCE, md="10")` que solo viole este chequeo.

### M19: comisión en otra billetera que su fill (book.py:911) — VALE LA PENA
- Reproducido: comisión USDT de un fill spot asentada en `usdm_perp`. I1, I2 e I5 cierran.
- Test que falta: fill spot y `fee(tid, "0.6", market="usdm_perp")`: `LedgerError`.

### M53: retiro con cuotas negativas emite cuotas (book.py:564) — VALE LA PENA
- Reproducido: 10 cuotas pasan a 15 con un retiro. Distorsiona el valor cuota (D15).
- Test que falta: `retiro_cuotas_negativas` (`wd("1", units="-1")`) en la lista de rechazos.

### M09: cota d sin probar en su borde (book.py:848) — VALE LA PENA
- Test que falta: pérdida = margen liberado + 1 unidad (aceptado) y + 2 unidades (`LedgerError` "cota d").

### M42, M43, M44: tolerancias de I6c sin probar en su borde — VALE LA PENA
- Duplicar la tolerancia pasa: los tests usan desvíos groseros (factores 0,6, 1,3, 2; 0,01 USDT).
- Test que falta: por rama de `check_unit_cost_step`, un `after` exactamente en el límite (aceptado) y a límite + 1 unidad (`InvariantViolation` "I6c").

### M30: venta de la cuenta con rol OPEN (book.py:665) — VALE LA PENA
- La frena I1 como `InvariantViolation`, no `LedgerError` (contrato V8).
- Test que falta: `spot("b2", -1, ..., role=OPEN, sleeve="cuenta", strat=None)`: `LedgerError` "solo compras".

### E03: `EventHeader.strategy_id` sin validar (events.py:115) — VALE LA PENA
- `""` o `123` entran al diario; `""` pasa el `is None`.
- Test que falta: `strategy_id=""` y `strategy_id=1` dan `TypeError`.

## Solo los atrapan los property tests (probabilístico)

M03, M26 y M27 cayeron 2 de 2 veces solo en `test_ledger_properties.py` (M03 y M27 tardaron 3 a 5 minutos por shrinking). Faltan ejemplos fijos:
- M03: ninguna liquidación de un corto en `test_ledger_book.py`.
- M26: comisión en base con `amount × price` no múltiplo de la unidad, redondeo CHARGE en `totals.commissions` y `cost_basis`.
- M27: reduce spot parcial con costo no redondo, `assigned` contra `money.split`.

## Por módulo

| Módulo | Sobrevivientes / no equivalentes |
|---|---|
| book.py | 6/37 |
| invariants.py | 3/8 |
| reconcile.py | 1/4 |
| journal.py | 0/1 |
| events.py | 1/4 |

Ningún módulo supera la mitad: no corresponde REDISEÑO DE TESTS. Patrón: **los rechazos usan `pytest.raises(LedgerError)` sin `match=`**, y varios fallan por un chequeo anterior. Agregar `match=` y que cada caso viole una sola cota haría visibles M14, M15, M19, M30 y M53.

**Confianza: ALTA.** Control atrapado, 54 mutaciones con resultados idénticos en dos pasadas, cada sobreviviente reproducido.
