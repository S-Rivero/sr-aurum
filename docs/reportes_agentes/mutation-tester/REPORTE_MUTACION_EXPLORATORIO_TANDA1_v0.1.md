# Reporte de mutación, research exploratorio, cierre de la tanda 1, v0.1

> Transcrito por el PM desde la respuesta del agente, textual. Los dos commits
> de docs que el agente vio entrar mientras corría (`1a6df52`, `f4c944e`) los
> hizo el PM.

**Gate mutation-tester, tanda 1 del exploratorio.** Alcance: el código de producción del rango 57f6c20..b483355 (`backtest/position.py`, `backtest/simple.py`, `backtest/metrics.py`, `research/plateau.py`, `research/benchmarks.py`, `research/decision.py`, `research/holdout.py`, `rules/_sma.py`, `ema_trend_down` en `rules/_ema.py`; con menor prioridad `data/funding.py`, `config/schema.py` y un borde de `data/external.py`). HEAD medido: **b483355**. **Atrapadas: 85 de 89** (84 de 88 sin contar el control). No hay ningún BLOQUEANTE ni hace falta REDISEÑO de tests.

**Antes que nada, el árbol del usuario.** La comparación de `git status --porcelain` contra el estado inicial dio idéntica: el árbol quedó intacto. Mientras corría, otro agente commiteó en la rama: HEAD pasó de b483355 a **f4c944e**, con `1a6df52` (CLAUDE.md) y `f4c944e` (reporte del design-reviewer). Esos dos commits solo tocan docs, así que los resultados valen igual para f4c944e. No toqué ninguno de esos archivos. No había cambios sin commitear del usuario: el estado inicial estaba vacío, así que no quedó nada afuera de la copia.

**Montaje**
- **Worktree:** detached en `/tmp/claude-0/-home-user-sr-aurum/00c98ec6-a9bc-5983-b06e-08df4bf2800c/scratchpad/gate_mutation/mutacion-1791386795-7772/wt`.
- **Ruta de import:** `sr_aurum.__file__` resolvió dentro del worktree.
- **Línea de base:** 1745 verdes. El único rojo fue el aceptado (`test_every_registered_kind_has_a_reference_fixture`, la SMA sin fixture de TA-Lib). Lo deseleccioné en todas las corridas, y así la base dio exit 0.
- **Control C0** (MTF sin la duración de la vela): atrapado.
- **Ciclo:** decidí siempre por el código de salida, con una mutación por vez. Primero corrí los tests del módulo con `-x` y, si pasaban, la suite completa. Después de cada una revertí y verifiqué `git diff --quiet`; quedó limpio en las 89.
- **Property tests:** no hay hypothesis en los tests de estos módulos, así que ningún resultado es probabilístico.

| # | Archivo:línea | Original | Mutado | Resultado | Test que la atrapó |
|---|---|---|---|---|---|
| C0 | rules/rule_classes.py:82 | `series.index + Timedelta(tf)` | `series.index` | ATRAPADA | test_rules_tree::test_mtf_alignment_no_lookahead |
| S01 | backtest/simple.py:391 | `leg.entry[j]` | `leg.entry[j + 1]` (decide con la vela siguiente) | ATRAPADA | test_backtest::test_signal_roundtrip |
| S02 | simple.py:308 | `condition[1:] & ~condition[:-1]` | `condition[1:]` (nivel, no flanco) | ATRAPADA | test_no_reentry_after_stop_until_new_signal[long] |
| S03 | simple.py:308 | flanco con `edge[0]=False` | `edge[0] = condition[0]` | ATRAPADA | test_state_already_on_at_start_does_not_enter |
| S04 | simple.py:431 | SL con gap llena en la apertura | llena siempre en el nivel | ATRAPADA | test_sl_gap_fills_at_open[long] |
| S05 | simple.py:430 | `sign*(adverse-level) <= 0.0` | `< 0.0` | **SOBREVIVIO** | — |
| S06 | simple.py:435 | TP llena en el nivel | con gap llena en la apertura | ATRAPADA | test_tp_gap_fills_at_level[long] |
| S07 | simple.py:427 | el stop se evalúa antes que el TP | el TP antes | ATRAPADA | test_sl_beats_tp_in_the_same_candle |
| S08 | simple.py:291 | `min(stops)` | `max(stops)` (manda la liquidación) | ATRAPADA | test_no_reentry_after_stop_until_new_signal[short] |
| S09 | simple.py:395 | `len(entering) == 1` | `>= 1` (el conflicto entra) | ATRAPADA | test_conflicting_entries_do_not_enter |
| S10 | simple.py:297 | `entries > 1` | `entries > 0` | ATRAPADA | test_short_roundtrip |
| S11 | simple.py:364 | corta la corrida si hay ruina en la apertura | sigue operando | ATRAPADA | test_run_ends_when_a_trade_wipes_the_equity |
| S12 | simple.py:477 | `t_out` al cierre para sl/tp/liq/end | `t_out = labels[-1]` | ATRAPADA | test_funding_window_follows_the_fill_hour[inside_sl] |
| S13 | simple.py:118 | `_EXIT_AT_OPEN={signal,flip}` | + `end` | ATRAPADA | test_funding_window_follows_the_fill_hour[inside_end] |
| S14 | simple.py:316 | `index >= trade_start` | `>` | ATRAPADA | test_no_entry_before_trade_start |
| S15 | simple.py:405 | cierra el `end` | no lo cierra | ATRAPADA | test_signal_on_last_candle_does_not_enter |
| S16 | simple.py:367 | entra a `open[j]` | entra a `close[j-1]` | ATRAPADA | test_signal_roundtrip |
| S17 | simple.py:507 | ruina con `<= 0.0` | `< 0.0` | ATRAPADA | test_run_ends_when_a_trade_wipes_the_equity |
| S18 | simple.py:434 | `sign*(favorable-level) >= 0.0` | `> 0.0` | **SOBREVIVIO** | — |
| S19 | simple.py:357 | `_ruin(trade, cost, exposure)` | exposición 1.0 | ATRAPADA | test_run_ends_when_a_trade_wipes_the_equity |
| S20 | simple.py:479 | `t_in = labels[0]` (apertura) | `labels[0] + vela` | ATRAPADA | test_funding_window_follows_the_fill_hour[entry_label] |
| P01 | backtest/position.py:90 | `liq_pct` 0.9 | 0.5 | ATRAPADA | test_sides_are_a_catalog |
| P09 | position.py:90 | corto: adverso `high`, favorable `low` | invertidos | ATRAPADA | test_sides_are_a_catalog |
| P02 | position.py:166 | `times < t_out` | `<=` | ATRAPADA | test_only_events_inside_the_holding_are_charged[signal] |
| P03 | position.py:166 | `times >= t_in` | `>` | ATRAPADA | test_funding_path_charges_each_event_on_the_open_of_its_candle |
| P04 | position.py:173 | `rates*opens[candle]/entry_price` | `rates` | ATRAPADA | idem |
| P05 | position.py:172 | `searchsorted(side="right")-1` | `side="left"` | ATRAPADA | test_only_events_inside_the_holding_are_charged[signal] |
| P06 | position.py:303 | costo de salida `c(1-c)·X` | `c(1-c)` (sobre el nocional de entrada) | ATRAPADA | test_trade_net_matches_units_accounting[...] |
| P07 | position.py:380 | `- s*funding` | `+ s*funding` | ATRAPADA | test_equity_follows_units_accounting[True-1.0-long] |
| P08 | position.py:384 | `marks <= 0.0` | `< 0.0` | ATRAPADA | test_equity_exactly_zero_counts_as_a_wipeout |
| X01 | backtest/metrics.py:80 | 365.25 | 365.0 | ATRAPADA | test_cagr_uses_calendar_days |
| X02 | metrics.py:224 | 365 o 252 | siempre 365 | ATRAPADA | test_sharpe_annualizes_with_252_without_a_bar_every_day |
| X03 | metrics.py:232 | `ddof=1` | `ddof=0` | ATRAPADA | test_sharpe_annualizes_with_365_when_every_day_has_a_bar |
| X04 | metrics.py:86 | piso 0.1 | 0.01 | ATRAPADA | test_passive_short_is_floored |
| X05 | metrics.py:398 | base = cierre anterior | base = apertura | ATRAPADA | test_passive_long_without_funding_is_plain_log_return |
| X06 | metrics.py:414 | `2 - ratio + phi` | `- phi` | ATRAPADA | test_passive_with_funding_by_hand |
| X07 | metrics.py:659 | raíz menor | raíz mayor | ATRAPADA | test_breakeven_cost_is_the_smaller_root |
| X08 | metrics.py:190 | pico con el capital inicial | sin el capital inicial | ATRAPADA | test_max_drawdown_counts_the_initial_capital |
| X09 | metrics.py:291 | pico de las velas anteriores `[:-1]` | `[1:]` (incluye la propia) | ATRAPADA | test_adverse_drawdown_sees_the_extreme_of_the_candle |
| X10 | metrics.py:433 | `len-1` salvo en `end` | `len` siempre | ATRAPADA | test_side_fractions_count_candles_in_position |
| X11 | metrics.py:334 | `nets > 0` | `>= 0` | ATRAPADA | test_trade_stats_edges |
| X12 | metrics.py:555 | hash con `exit_price` | sin `exit_price` | ATRAPADA | test_trades_hash_is_stable |
| X13 | metrics.py:604 | barrido ascendente (solución menor) | descendente | ATRAPADA | test_cagr_at_target_dd_unreachable_reports_one_x |
| X14 | metrics.py:475 | `f_lado × L_pasiva` | sin `f_lado` | ATRAPADA | test_timing_excess_by_hand |
| X15 | metrics.py:95 | `_FILL_AT_CLOSE` con sl y liq | sin sl ni liq | ATRAPADA | test_trade_profile_duration_and_excursions |
| L01 | research/plateau.py:179 | sin las vecinas de ejes inertes | con ellas | ATRAPADA | test_inert_axis_leaves_the_median |
| L02 | plateau.py:241 | segundo mejor | el mejor | ATRAPADA | test_center_is_chosen_per_variant |
| L03 | plateau.py:238 | mediana de la vecindad | valor de la celda (pico) | ATRAPADA | test_inert_axis_changes_the_center |
| L04 | plateau.py:233 | descarta esquinas | no las descarta | ATRAPADA | test_corners_are_never_center |
| L05 | plateau.py:229 | `needed=min(2,n)` | 1 | ATRAPADA | test_eligibility_needs_the_minimum_in_two_instruments |
| L06 | plateau.py:59 | `4: 3` | `4: 2` | ATRAPADA | test_required_neighbors_table[4-3] |
| L07 | plateau.py:154 | `all` | `any` | ATRAPADA | test_one_different_pair_makes_the_axis_live |
| L08 | plateau.py:243 | desempate por cercanía al medio | por lejanía | ATRAPADA | test_inert_axis_changes_the_center |
| B01 | research/benchmarks.py:176 | `(month-1)//3` | `month//3` | ATRAPADA | test_fifty_fifty_pays_entry_on_the_whole_capital_and_the_rebalance_only_on_what_rotates |
| B02 | benchmarks.py:112 | `ffill()` | `ffill().bfill()` | ATRAPADA | test_align_daily_has_nothing_before_the_first_datum_of_a_series |
| B03 | benchmarks.py:190 | cobra la rotación | no la cobra | ATRAPADA | test_fifty_fifty_pays_entry_... |
| B04 | benchmarks.py:220 | cobra la salida | no la cobra | ATRAPADA | test_buy_and_hold_pays_one_cost_per_side |
| B05 | benchmarks.py:246 | IPC con `ffill` | `nearest` (look-ahead) | ATRAPADA | test_deflate_with_rising_cpi_uses_only_the_last_published_level |
| B06 | benchmarks.py:189 | pesa solo las series que ya existen | pesa todas | ATRAPADA | test_equal_weight_series_that_appears_mid_window_enters_at_the_next_rebalance |
| D01 | research/decision.py:373 | Sharpe estricto | no estricto | ATRAPADA | test_criterion1_is_strict_at_the_threshold[sharpe-...] |
| D02 | decision.py:374 | `max(gate_calmar, 0)` | `gate_calmar` | ATRAPADA | idem [calmar-...] |
| D03 | decision.py:378 | `neighbors[required-1]` | `neighbors[0]` | ATRAPADA | test_each_row_is_one_comparison_in_the_documented_order |
| D04 | decision.py:378 | criterio 2 no estricto | estricto | ATRAPADA | test_criterion2_requires_the_neighbors_of_the_border_table[2-2] |
| D05 | decision.py:375 | timing estricto | no estricto | ATRAPADA | idem [timing-...] |
| D06 | decision.py:235 | `n >= minimum` | `>` | ATRAPADA | test_criterion4_sample_minimum_per_family[H2-...] |
| D07 | decision.py:387 | criterio 6 no estricto | estricto | ATRAPADA | test_criterion6_breakeven_of_at_least_30_bps[0.003-pasa] |
| D08 | decision.py:294 | `2·pos > n` | `>=` (3 a 3 positivo) | ATRAPADA | test_h1_currencies_vote_positive_only_with_more_than_half[3-False] |
| D09 | decision.py:488 | el pase incluye el criterio 6 | lo excluye | ATRAPADA | test_the_pass_needs_criterion6_in_the_instruments_that_hold_it |
| D10 | decision.py:512 | H1 da GO reducido | H1 da GO completo | ATRAPADA | test_conclusion[passed2-GO...] |
| D11 | decision.py:449 | `holding` con (1, 2, 3) | con (1, 2) | **SOBREVIVIO** | — |
| D12 | decision.py:389 | pisa a "no medible" | no lo pisa | ATRAPADA | test_instrument_below_the_sample_minimum_is_not_measurable_but_keeps_its_margins |
| D13 | decision.py:310 | fracción de la validación cruzada no estricta | estricta | ATRAPADA | test_h1_criterion5_needs_both_counts[cv_args1-...] |
| D14 | decision.py:450 | en el oro `needed=1` | `min_instruments` | ATRAPADA | test_h1_criterion5_needs_both_counts[cv_args0-...] |
| D15 | decision.py:491 | `holding >= umbral` | `>= 1` | ATRAPADA | test_the_pass_needs_criterion6_in_the_instruments_that_hold_it |
| H01 | research/holdout.py:216 | `end_ms > cutoff` | `> cutoff + 60_000` | ATRAPADA | test_range_touching_the_cutoff_is_rejected_before_delegating[...] |
| H06 | holdout.py:216 | `>` | `>=` | ATRAPADA | test_range_ending_at_the_cutoff_passes[velas] |
| H02 | holdout.py:249 | cierre = apertura + duración | apertura | ATRAPADA | test_post_check_catches_candles_closing_after_the_cutoff[1m] |
| H03 | holdout.py:286 | `last_ms >= cutoff` | `>` | ATRAPADA | test_post_check_catches_a_funding_event_at_the_cutoff |
| H04 | holdout.py:270 | verifica disponibilidad y fecha de la fuente | solo disponibilidad | ATRAPADA | test_post_check_catches_a_source_date_after_the_cutoff |
| H05 | holdout.py:245 | post-chequeo de `[BASE_TF, *timeframes]` | solo `[*timeframes]` | **SOBREVIVIO** | — |
| Q01 | rules/_sma.py:24 | `rolling(period)` | `center=True` | ATRAPADA | test_truncation_invariance::test_calc_is_truncation_invariant_for_every_t[sma] |
| Q04 | _sma.py:24 | sin `min_periods` | `min_periods=1` | ATRAPADA | test_indicator_parity::test_matches_frozen_fixture[sma] |
| Q02 | _sma.py:48 | warmup `period + 1` | `period` | ATRAPADA (en la suite completa, no en los de warmup) | test_rules_tree::test_sma_pipeline_names_the_column_by_period_and_warmup_is_period_plus_one |
| Q03 | _sma.py:62 | `>` | `>=` | ATRAPADA | test_rules_tree::test_sma_rules_on_a_hand_computed_series[sma_above] |
| Q05 | rules/_ema.py:86 | `<` | `<=` | ATRAPADA | test_rules_tree::test_ema_trend_down_mirrors_ema_trend |
| F01 | data/funding.py:362 | relleno hacia atrás y hacia adelante | solo hacia adelante | ATRAPADA | test_sync_funding_backfills_before_the_first_stored_event |
| F02 | funding.py:204 | rechaza eventos fuera de rango | no los rechaza | ATRAPADA | test_fetch_rejects_an_event_before_start_ms |
| K01 | config/schema.py:107 | `both` en spot es error | se acepta | ATRAPADA | test_config_yaml::test_both_on_spot_is_rejected |
| E01 | data/external.py:329 | índice `fecha + lag` | índice `fecha` (oro sin el D+1) | ATRAPADA | test_data_external::test_read_is_half_open_on_availability |

## Las que sobrevivieron

### BLOQUEANTE
Ninguna. Todos los bordes que listaste quedaron atrapados: latencia y flanco, signo y extremo adverso del corto, ventana del funding y valuación a la apertura, costo en los dos lados y en el flip, ruina, piso 0,1, 365 contra 252, raíz menor, mediana contra pico, ejes inertes, estrictos o no, trimestre, D+1 del oro y sello en el corte.

### VALE LA PENA

**S05 y S18: el toque exacto del nivel del stop y del TP (simple.py:430 y 434).** Las cambio juntas porque son el mismo agujero.
- **Error real:** un stop o un TP no llena cuando el extremo de la vela toca exactamente su nivel. La sección 2 (M3) dice "tocado por el extremo". El caso pesa con niveles redondos, que suelen atraer el extremo (30000 × 0,98 = 29400,0). Si no se ve, un trade sigue abierto con una pérdida mayor o se pierde el TP.
- **Test que falta:** largo y corto, entrada 100, SL de 5% y una vela con `low` = 95,0 exacto (`high` = 105,0 en el corto). Afirma `reason="sl"` y fill en 95,0. Lo mismo para el TP con un nivel que sea exacto en float, por ejemplo un TP de 5% contra un `high` de 105,0.
- **Hallazgo del código sin mutar (no es una mutación), comprobado en la copia:** el nivel se calcula como `entry * (1 ± pct)` y puede quedar corrido un ulp. Por eso el toque exacto hoy depende del porcentaje:
  - `_resting_exit(1, 100.0, None, 0.10, 100.0, 99.0, 110.0)` devuelve `None`: un TP de 10% con el high exactamente en 110 no llena, porque `100*(1+0.10) = 110.00000000000001`.
  - Un SL de 7% desde 30000 da un nivel de `27899.999999999996`, y un low de exactamente 27900 no lo dispara.
  - Así el contrato "tocado por el extremo" no se cumple en todos los porcentajes, y el test de arriba fallaría con algunos. Quien implemente decide si compara con tolerancia o redondea el nivel al tick. Yo no lo arreglo.
- **Gravedad:** VALE LA PENA. Cambia resultados solo en velas de toque exacto, que son raras con precios de cripto a 0,01. Si el research usa porcentajes redondos sobre aperturas redondas (oro diario, series de FRED), conviene subirle la prioridad.

**H05: el post-chequeo del sello omite la base de 1m (holdout.py:245).**
- **Error real:** el comentario dice que se verifica la base de 1m "primero: todo timeframe que se le pida despues al cache sale de ella", pero ningún test lo exige. Supongamos un `load_frames` con un bug que lee 1m pasado el corte mientras se pide solo `1d`. El resampleo descarta el bucket abierto, así que el frame `1d` sale limpio y el chequeo pasa. Después, un `cache.get("1h")` sobre ese `FrameCache` entrega velas del holdout.
- **Test que falta:** un cargador "leaky" (como el de `_leaky`) que agrega un minuto de 1m pasado el corte. Se piden solo timeframes donde ese minuto cae en el bucket abierto que se descarta (por ejemplo `["1d"]`), y se afirma `HoldoutViolation`.
- **Gravedad:** VALE LA PENA, alta dentro de esta categoría (invariante 8). No es bloqueante: hace falta además un bug en `load_frames`, y el pre-chequeo `end_ms <= cutoff` sigue en pie. Pero es exactamente la defensa en profundidad que el módulo dice tener.

**D11: el criterio 5 cuenta instrumentos que cumplen 1 y 2 sin exigir el 3 (decision.py:449).**
- **Error real:** la fila de conteo del criterio 5 del tablero muestra "pasa" y nombra un par (`instrumento`) aunque uno de los dos no cumplió el criterio 3. Probé por razonamiento que `variant_passes` y `conclusion` no cambian: exigen 1, 2, 3, 4 y 6 por instrumento por su cuenta, la mutación solo agranda `holding`, y en H1 la validación cruzada depende de `all_pass(1, 2, 3, 4, 6)`. Por eso no es un agujero del GO/NO-GO. Sí lo es del tablero, que la sección 5 manda publicar: el criterio 5 tiene que decir qué par lo sostuvo.
- **Test que falta:** dos instrumentos que pasan 1, 2, 4 y 6, uno de ellos con timing de verificación negativo. Afirma que la fila de conteo del 5 tiene `valor == 1`, el estado `no pasa` y en `instrumento` solo el que cumplió.
- **Gravedad:** VALE LA PENA, baja: solo afecta el reporte.

### NO TOCAR
- **Q02:** la atrapó la suite completa (`test_rules_tree`), no los tests de warmup. Está cubierta y no hace falta otro test.
- **Dos mutaciones que pensé y no corrí, porque son equivalentes:**
  - Gap del stop `sign*(open_-level) <= 0` a `< 0`: con la apertura justo en el nivel, llena en el mismo precio por las dos ramas.
  - `len(daily) == calendar_days` a `>=` en `sharpe`: los días con barra nunca superan los de calendario.
- **No mutado, a propósito:** `deflated_sharpe` y `compound_discount_rate`, que no están implementadas. `config/loader.py` solo quedó cubierto indirectamente, por K01 y por los tests del corto en `test_backtest`.

**Notas**
- Corrí 89 mutaciones, más que las 10 a 25 de mi procedimiento, porque el alcance son nueve módulos y pediste revisar bordes concretos.
- Archivos de la corrida, todos dentro de tu carpeta del scratchpad: `/tmp/claude-0/-home-user-sr-aurum/00c98ec6-a9bc-5983-b06e-08df4bf2800c/scratchpad/gate_mutation/mutacion-1791386795-7772/`. Ahí están `mutations.py`, `harness.py`, `results.jsonl`, los logs por mutación y las dos líneas de base. No escribí nada en el repo ni commiteé.

**Cierre:** el worktree se borró con `git worktree remove --force` y `prune`; `git worktree list` muestra solo el repo. El árbol del usuario quedó intacto: `git status --porcelain` igual al inicial y los únicos cambios de HEAD son los dos commits de docs de otro agente, señalados arriba.

Confianza: **ALTA**. El control se atrapó, la ruta de import estaba verificada dentro de la copia, la base estaba verde con el código de salida y cada revert quedó limpio.
