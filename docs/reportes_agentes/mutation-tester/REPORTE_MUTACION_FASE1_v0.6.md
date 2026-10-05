# Mutation testing, Fase 1 (Datos): pasos 11 a 15, indicadores alineados con TA-Lib y warmups

- **Alcance:** rango `9f3876c..339f571` (pasos 11 a 15). Código mutado: `src/sr_aurum/rules/_helpers.py` (`_apply_ewm`, `_apply_wilder_sum`, `_calculate_true_range`), `_adx.py`, `_bb.py`, `_psar.py` y los `_warmup_*` de `_ema.py`, `_macd.py`, `_rsi.py`, `_atr.py`, `_srsi.py` y `_adx.py`.
- **Commit mutado:** `339f571`, en un worktree desechable. No es el HEAD de la rama: durante la corrida, HEAD pasó a `067fdd5` ("data: mediciones de PAXG"), que no está en el alcance.
- **Resultado:** **38 atrapadas de 55** (más 2 controles). 12 sobrevivientes y 5 equivalentes.
  - 8 de las 12 sobrevivientes son warmups: siete bajadas de margen que siguen siendo suficientes (WU2 a WU7 y WU9) y el warmup de la regla de par de EMAs (WU8). Las 4 restantes son de lógica: PS1, PS8, PS9 y EW6.
- **Bloqueantes: 1 sobreviviente (WU8)** y **1 hallazgo sobre el guard de look-ahead (H1)**: el guard no ve el look-ahead en la siembra.
- **Hay pedido de REDISEÑO DE TESTS para los warmups:** el guard especifica el piso, no el valor.
- **Fuera de mutación:** la suite **no está verde en un checkout limpio**. Ver H0.
- **Agente:** `mutation-tester`, una corrida, worktree `sr-aurum-mutacion-1790880993-1447` y subcarpeta propia en el scratchpad.
- **Fecha:** 2026-10-01.

## Resumen

| Grupo | Mutaciones | Atrapadas | Sobrevivientes | Equivalentes |
|---|---|---|---|---|
| `_apply_ewm` (siembra SMA) | 9 | 8 | 1 (EW6) | 0 |
| `_apply_wilder_sum` (siembra por suma) | 8 | 8 | 0 | 0 |
| `_calculate_true_range` | 2 | 2 | 0 | 0 |
| ADX (DM, empate, suavizados) | 10 | 8 | 0 | 2 (AD4, AD8) |
| BB (`ddof`) | 2 | 1 | 0 | 1 (BB2) |
| PSAR (flip al tocar, cota, warmup medido) | 14 | 9 | 3 (PS1, PS8, PS9) | 2 (PS3, PS7) |
| `_warmup_*` (un escalón abajo) | 10 | 2 | 8 | 0 |
| **Total** | **55** | **38** | **12** | **5** |

| Gravedad | Cantidad | Qué |
|---|---|---|
| BLOQUEANTE | 1 + H1 | WU8 (warmup del cruce de EMAs con `min`, fuera del guard). H1: el guard de truncamiento no ve las velas 0 a 305 |
| VALE LA PENA | 11 | PS1, PS8/PS9, EW6, WU2 a WU7, WU9 (en orden de prioridad) |

Todas las reglas nuevas que pidió el brief están especificadas por algún test que las mata, salvo dos:

- **Siembra:**
  - índice de la semilla (EW1, EW7), SMA contra primer valor (EW2), `period` contra `period - 1` (EW3) y salteo de NaN iniciales (EW4, WS7): todas atrapadas.
  - Siembra por suma de Wilder: `period - 1` contra `period` (WS1), escala (WS2), sin el valor de la semilla (WS3), SMA en vez de suma (WS4) y `com` (WS6): todas atrapadas.
- **TR de la primera vela** (TR1): atrapada.
- **Empate de DM:** `>=` de cada lado (AD1, AD2) y el orden de Aurum, con `dm_minus` comparando contra `dm_plus` ya anulado (AD5): atrapadas, las tres **solo** por `test_adx_dm_tie_cancels_both`.
- **`ddof`** (BB1): atrapada.
- **Flip al tocar:** `>=` contra `>` en el flip alcista (PS2) cae, solo por `test_psar_flips_on_touch`. El simétrico `<=` contra `<` en el flip bajista **(PS1) sobrevive**.
- **Cota del SAR en el flip:** sin `high[i]` (PS4), sin cota (PS5) y `min`/`max` invertido (PS6, PS10): atrapadas. Sin `low[i]` en el flip alcista **(PS8, PS9) sobrevive**. Sin `i-1` es equivalente (PS3, PS7, demostración abajo).

La respuesta corta a las dos preguntas del brief:

1. **Multiplicadores de warmup.** Bajar cualquiera un escalón no lo atrapa `test_warmup_is_sufficient`, ni por hypothesis ni vía `KNOWN_WORST_STARTS`, porque todos siguen siendo suficientes. Por debajo del piso medido, en cambio, `KNOWN_WORST_STARTS` lo atrapa **de forma determinista** en todos los kinds. Hypothesis lo vería solo de casualidad, con probabilidad 0,02 a 0,34 por corrida. Ver la tabla de la sección de REDISEÑO.
2. **Look-ahead en la siembra o en la cota del PSAR.** Las mutaciones de la siembra que leen una vela futura (EW1 en `_apply_ewm`, que afecta a ema, rsi, macd, atr, srsi y adx, y WS8 en `_apply_wilder_sum`) y la cota del flip bajista que lee `high[i+1]` (PS11) **no caen en `test_truncation_invariance.py`**. Las atrapa la referencia TA-Lib. La cota del flip alcista que lee `low[i+1]` (PS12) cayó en el guard por suerte de hypothesis (p ≈ 0,34). Ver H1.

---

## H0. La suite no está verde en un checkout limpio (fuera de mutación, va primero)

Línea de base en el worktree (`339f571`, checkout limpio): **1 failed, 744 passed**.

```
FAILED tests/test_indicator_reference.py::test_reference_meta_pins_talib_version_and_call
AssertionError: synthetic: la entrada cambio
assert 'd918ad3ca76c...f4b4ce23ddec1' == 'c4341b73eef6...e1fc386574b3d'
```

Causa:

- `tests/fixtures/reference/meta.json` fija `sha256 = c4341b73…` para `tests/fixtures/indicators/ohlcv.csv`. Ese es el hash del archivo con finales **CRLF**.
- `.gitattributes` pide `*.csv text eol=lf`. El índice tiene LF (`git ls-files --eol`: `i/lf`). En el árbol del usuario la copia de trabajo quedó en CRLF (`w/crlf`), de un checkout anterior al `.gitattributes`, y el hash coincide **solo ahí**.
- En un clone nuevo, en otro worktree o en el CI (`ubuntu-latest`), el archivo es LF, su hash es `d918ad3c…` y el test falla.
- `meta.json` no cambió entre `339f571` y `067fdd5`, así que el HEAD actual de la rama tiene el mismo problema.

Qué hacer (no lo arreglo): regenerar `meta.json` sobre la copia LF (o hashear el contenido normalizado, sin `\r`) y re-normalizar la copia del usuario (`git add --renormalize .` o volver a sacar el archivo). Mientras tanto, el PR de la Fase 1 va a dar rojo en el CI.

**Cómo seguí:** ese test solo compara metadatos de la referencia (versión de TA-Lib, spec, `first_valid` y hash de la entrada) y no ejecuta ningún indicador. Ninguna mutación de código de producción puede cambiar su resultado. Lo excluí con `--deselect` en todas las corridas, y con eso la línea de base quedó en **744 passed, código 0**.

---

## H1. El guard de look-ahead no ve la siembra. BLOQUEANTE (para el guard, no hay sobreviviente)

`test_truncation_invariance.py` sortea `t` en `[_T_MIN, _T_MAX] = [306, 498]`. El comentario lo justifica por el warmup más largo, pero el truncamiento corta el **final** de la serie y no necesita warmup: la serie truncada en `t` tiene que coincidir con la completa en `[0..t]` para **todo** `t`.

- **Con el código original, el guard pasa para todo `t` en `[0, 498]` en los 10 kinds** (barrido exhaustivo, 0 fallas). Bajar `_T_MIN` no rompe nada.
- Con `t >= 306`, la serie truncada siempre contiene las primeras 306 velas enteras. Un look-ahead que viva en la siembra (índice `first + period - 1`, entre 13 y 48 según el kind) es **estructuralmente invisible**: no hay ningún `t` del rango que lo muestre, con cualquier cantidad de ejemplos.

Demostración ejecutada (barrido exhaustivo de `t` con las funciones del propio test, `_calc_series` y `assert_prefix_invariant`):

| Mutación | Qué lee del futuro | `t` en `[0, 498]` que la detectan | Dentro de `[306, 498]` | P(40 ejemplos) |
|---|---|---|---|---|
| EW1: `seed_at = valid[period - 2]` con la media de `period` valores | la vela `first + period - 1` | ema 19, rsi 13, atr 13, macd 24 y 31, adx 26 (srsi ninguno: lo hereda del rsi) | 0 | **0** |
| WS8: semilla de Wilder con `values[seed_at + 1]` | la vela siguiente a la semilla | adx 14 | 0 | **0** |
| PS11: cota del flip bajista con `high[i+1]` | la vela siguiente al flip | psar 483 | 1/193 | 0,19 |
| PS12: cota del flip alcista con `low[i+1]` | la vela siguiente al flip | psar 114, 319, 399 | 2/193 | 0,34 |
| TR2: `close.shift(-1)` (control) | toda la serie | 486 | 193/193 | 1,00 |

En la corrida, EW1, WS8 y PS11 quedaron ATRAPADAS solo por `test_matches_external_reference` y `test_matches_frozen_fixture`. PS12 cayó además en `test_calc_is_truncation_invariant[psar]`, con la suerte de hypothesis.

Hoy la invariante 1 está protegida en estos indicadores **porque existe una referencia TA-Lib a rtol 1e-9**, que es causal por construcción. Pero CLAUDE.md dice que el guard genérico es `test_truncation_invariance.py` y que "un indicador o una regla nueva tiene que quedar cubierto ahí". Un indicador nuevo sin referencia externa, con una siembra que lea una vela de más, pasa el guard con certeza. Es exactamente la clase de error de la divergencia RSI de Aurum, corrida al principio de la serie.

**Test que falta:**

1. `_T_MIN = 0`: no hay razón de warmup para truncar desde el final.
2. A nivel cálculo, un barrido **exhaustivo y determinista** de `t` en `[0, n - 2]` además del sorteo. Son unos 500 cálculos por kind y la corrida exhaustiva de los 10 kinds tardó segundos.
3. Un meta-test con una siembra que lea una vela futura, análogo a `test_the_guard_catches_a_centered_calc`, que pruebe que el guard la ve.

Con `_T_MIN = 0` y el barrido, el guard también atrapa EW6 (ver abajo), en `t = first + period - 1`.

---

## REDISEÑO DE TESTS: los `_warmup_*`

Sobre las 10 mutaciones de warmup sobreviven 8. En `_ema.py`, `_rsi.py`, `_atr.py` y `_srsi.py` sobrevive más de la mitad de lo mutado. No es mala suerte: el diseño del guard tiene dos huecos.

1. **`test_warmup_is_sufficient` especifica el piso, no el valor.**
   - El guard afirma "el warmup alcanza". Cualquier warmup entre el mínimo medido y el actual pasa.
   - Los docstrings dicen "deja margen", pero ningún test fija ese margen. Se puede bajar el RSI de 15n a 11n o el ADX de 20n a 15n con la suite en verde.
   - El caso del PSAR muestra la forma correcta a medias: `test_psar_warmup_is_measured` fija la medición (153 alcanza, 152 no). Pero el margen lo afirma con `warmup == _PSAR_WARMUP_MARGIN * measured`, que es tautológico ante un cambio de `_PSAR_WARMUP_MARGIN`. PS14 (margen 2 a 1) solo cayó porque `test_config_yaml` tiene 306 escrito a mano.
2. **El guard mide por kind, no por regla.**
   - `WARMUP_OF_KIND` usa un `_warmup_*` representativo por indicador. Tres funciones de warmup de reglas reales no pasan por el guard: `_warmup_ema_pair` (las reglas `ema_cross_*`), `_warmup_bb_squeeze` y `_warmup_obv_rising`.
   - La primera está en el alcance y su mutación WU8 sobrevive siendo **insuficiente** (abajo).

Umbrales medidos con un barrido exhaustivo de `s` sobre los dos datasets y la misma tolerancia del test:

| Kind | Warmup hoy | Necesita (peor `s`) | Un escalón abajo | ¿Lo ve el guard? | Primer multiplicador que falla | ¿Determinista vía `KNOWN_WORST_STARTS`? | P(hypothesis, 40 ej.) en necesidad − 1, btc / sint. |
|---|---|---|---|---|---|---|---|
| ema (21) | 5n = 105 | 72 (btc, s=1552) | 4n = 84 | no (sigue alcanzando)¹ | 3n = 63 | sí (los 4) | 0,08 / 0,10 |
| macd (12/26/9) | 6x = 210 | 173 (btc, s=1555) | 5x = 175 | no | 4x = 140 | sí (los 4) | 0,02 / 0,13 |
| rsi (14) | 15n = 210 | 146 (btc, s=254) | 14n = 196 | no | 10n = 140 | sí (btc 254) | 0,02 / 0,34 |
| atr (14) | 15n = 210 | 137 (btc, s=1549) | 14n = 196 | no | 9n = 126 | sí (btc 1549) | 0,02 / 0,13 |
| srsi (14/14/3/3) | 20n+20 = 300 | 190 (btc, s=211) | 19n+20 = 286 | no | 12n+20 = 188 | sí (btc 211) | 0,02 / 0,18 |
| adx (14) | 20n = 280 | 198 (btc, s=1555) | 19n = 266 | no | 14n = 196 | sí (btc 1555) | 0,02 / 0,31 |
| psar | 2×153 = 306 | 153 (btc, s=861) | 1×153 = 153 | no¹ | 152 | sí (btc 861, más `test_psar_warmup_is_measured`) | 0,02 / 0,19 |

¹ WU1 (ema 5n a 4n) y PS14 (margen 2 a 1) cayeron, pero por tests que tienen el número escrito a mano (`test_warmup_takes_the_max_per_timeframe` afirma `200 * 5`, y `test_smoke_yaml_loads_and_resolves` afirma 306). No los vio el guard.

Respuesta al brief: todo multiplicador por debajo del piso medido lo atrapa `KNOWN_WORST_STARTS` de forma determinista. Hypothesis sola lo vería con probabilidad 0,02 a 0,34 por corrida: sin los puntos fijos, el guard sería decorativo justo en el borde. Detalle menor: en ema/sintético el peor inicio real es s=321 (necesita 69), que no está en la lista (98 y 17 necesitan 65 y 68). No cambia nada, porque btc 1552/1555 (72) domina.

**Qué cambiar (descripción, no código):**

- **El margen como dato.** Llevar el patrón del PSAR a cada kind: una constante con la necesidad medida (o el peor `s` y su necesidad) y un test que afirme las dos cosas. Primero, que la medición es exacta: con `need` alcanza y con `need - 1` falla, en el `s` fijado. Segundo, que `warmup(spec) >= margen_minimo × need`, con un `margen_minimo` explícito que no se derive de la misma constante que el warmup. Así, bajar el multiplicador por debajo del margen acordado rompe un test que lo nombra, y un cambio del cálculo que mueva la necesidad obliga a volver a medir.
- **El guard por regla, no por kind.** Iterar sobre las `IndicatorRule` registradas, con su `_warmup_func(params_for(rule))`, y sobre cada indicador de su pipeline (con el spec que arma la regla, por ejemplo `ema_slow` para el par). Así entran `ema_pair`, `bb_squeeze` y `obv_rising`, y una regla nueva con su propio warmup queda cubierta sola, igual que `test_rule_is_truncation_invariant` cubre la capa de evaluación.

---

## Montaje

- Worktree desechable con `git worktree add --detach … 339f571`. Los archivos sin seguimiento del usuario (`PROMPT_ORQUESTADOR.md` y `docs/research/PROPUESTA_EXPLORATORIO.md`) no estaban en la copia. Son docs y no afectan a la suite.
- Intérprete del `.venv` del repo, con `PYTHONPATH` al `src` del worktree y `PYTHONDONTWRITEBYTECODE=1`. `sr_aurum.__file__` resolvió a `…\sr-aurum-mutacion-1790880993-1447\src\sr_aurum\__init__.py`. Los scripts de demostración asertan lo mismo antes de correr.
- Línea de base: 744 passed, código 0, con `--deselect` de `test_reference_meta_pins_talib_version_and_call` (ver H0).
- Controles:
  - **C1**: `ON CONFLICT DO NOTHING` cambiado a `DO UPDATE SET close = excluded.close` en `candles.py`. **ATRAPADA** por `test_conflict_rolls_back_the_whole_batch`.
  - **C2**: `center=True` en el `rolling` de la desviación de BB. **ATRAPADA** por 16 tests, entre ellos `test_calc_is_truncation_invariant[bb]` y 5 `test_rule_is_truncation_invariant[bb_*]`.
- Un script del scratchpad aplica cada mutación por reemplazo exacto de texto, que tiene que ser único.
  - Corre **sin `-x`** los 7 archivos del módulo (`test_indicator_reference`, `test_warmup_sufficiency`, `test_truncation_invariance`, `test_indicator_parity`, `test_warmup`, `test_pipeline` y `test_rules_tree`), para ver todos los tests que la atrapan. Si pasan, corre la suite completa con `-x`.
  - Veredicto por código de salida: 0 es sobrevivió, 1 es atrapada. Ninguna dio otro código.
  - Antes de cada corrida se borra `.hypothesis/` del worktree, para que un ejemplo guardado de una mutación no ayude a la siguiente.
  - Después de cada una, `git checkout -- <archivo>` y `git diff --quiet` en 0.

---

## Tabla de resultados

### `_helpers.py`: `_apply_ewm`

| # | Línea | Original | Mutado | Resultado | Test que la atrapó |
|---|---|---|---|---|---|
| EW1 | :38 | `seed_at = valid[period - 1]` | `valid[period - 2]` (semilla una vela antes, **lee una vela futura**) | ATRAPADA | `test_matches_external_reference` (ema, rsi, macd, atr, srsi, adx; 18), `test_adx_dm_tie_cancels_both`, parity (6). **No** truncamiento (H1) |
| EW2 | :39 | semilla `mean(valid[:period])` | `values[valid[0]]` (primer valor, como Aurum) | ATRAPADA | ídem (25 tests) |
| EW3 | :39 | `valid[:period]` | `valid[:period - 1]` | ATRAPADA | ídem (25) |
| EW4 | :35 | `valid = flatnonzero(~isnan)` | `arange(len)` (sin saltear NaN iniciales) | ATRAPADA | macd, rsi, atr, srsi, adx en referencia, más el test del empate (15), y parity (5). EMA no, porque no tiene NaN iniciales |
| EW5 | :40 | `seeded[seed_at + 1:]` | `seeded[seed_at + 2:]` (pierde la vela siguiente a la semilla) | ATRAPADA | ídem (25) |
| EW6 | :37 | `valid.size >= period` | `> period` | **SOBREVIVIÓ** | – |
| EW7 | :38 | `valid[period - 1]` | `valid[period]` (semilla una vela tarde) | ATRAPADA | ídem (25) |
| EW8 | :39 | `valid[:period]` | `valid[1:period + 1]` (ventana corrida, lee el futuro) | ATRAPADA | ídem (25). No truncamiento |
| EW9 | :39 | NaN antes de la semilla | copia los valores crudos antes de la semilla | ATRAPADA | ídem (25) |

### `_helpers.py`: `_apply_wilder_sum` y `_calculate_true_range`

| # | Línea | Original | Mutado | Resultado | Test que la atrapó |
|---|---|---|---|---|---|
| WS1 | :66 | `valid[: period - 1]` | `valid[:period]` | ATRAPADA | referencia adx (5), `test_adx_dm_tie_cancels_both`, `test_the_guard_catches_a_short_warmup[adx…]`, parity adx |
| WS2 | :66 | `.sum() / period` | `/ (period - 1)` (escala) | ATRAPADA | referencia adx (6), tie, parity adx |
| WS3 | :67 | `prior + (x - prior) / period` | `prior` (sin el valor de la semilla) | ATRAPADA | ídem |
| WS4 | :67 | siembra por suma | SMA de `period` (como `_apply_ewm`) | ATRAPADA | ídem |
| WS5 | :65 | `valid[period - 1]` | `valid[period - 2]` | ATRAPADA | ídem |
| WS6 | :69 | `com=period - 1` | `com=period` | ATRAPADA | ídem |
| WS7 | :62 | saltea NaN iniciales | `arange(len)` | ATRAPADA | ídem, más `test_the_guard_catches_a_short_warmup[adx…]` |
| WS8 | :67 | `values[seed_at]` | `values[seed_at + 1]` (**lee una vela futura**) | ATRAPADA | referencia adx (6), tie, parity. **No** truncamiento (H1) |
| TR1 | :88 | `tr.where(prev_close.notna())` | `tr` (TR = H−L en la primera vela) | ATRAPADA | referencia atr y adx (6), tie, parity atr y adx |
| TR2 | :79 | `close.shift(1)` | `shift(-1)` | ATRAPADA | referencia (6), tie, `test_calc_is_truncation_invariant[adx]` y `[atr]`, parity |

### `_adx.py`

| # | Línea | Original | Mutado | Resultado | Test que la atrapó |
|---|---|---|---|---|---|
| AD1 | :36 | `up > down` | `up >= down` (el empate va a DM+, como Aurum) | ATRAPADA | **solo** `test_adx_dm_tie_cancels_both` |
| AD2 | :37 | `down > up` | `down >= up` | ATRAPADA | **solo** `test_adx_dm_tie_cancels_both` |
| AD3 | :36 | `(up > down) & (up > 0)` | `(up > 0)` | ATRAPADA | referencia adx (4), tie, parity |
| AD4 | :36 | `up > 0` | `up >= 0` | **EQUIVALENTE** | – |
| AD5 | :37 | `down > up` | `down > dm_plus` (dependencia de orden de Aurum) | ATRAPADA | **solo** `test_adx_dm_tie_cancels_both` |
| AD6 | :36 | `.where(up.notna())` | sin él (DM+ = 0 en la primera vela) | ATRAPADA | referencia adx (4), tie, parity |
| AD7 | :45 | ADX con `_apply_ewm` (SMA de DX) | `_apply_wilder_sum` | ATRAPADA | referencia adx-adx (2), tie, parity |
| AD8 | :33-34 | movimientos crudos | `.clip(lower=0)` a los dos | **EQUIVALENTE** | – |
| AD9 | :39 | TR con `_apply_wilder_sum` | `_apply_ewm(wilder=True)` | ATRAPADA | referencia adx (4), tie, parity |
| AD10 | :41-42 | DM con `_apply_wilder_sum` | `_apply_ewm(wilder=True)` | ATRAPADA | referencia adx (6), tie, parity |

### `_bb.py`

| # | Línea | Original | Mutado | Resultado | Test que la atrapó |
|---|---|---|---|---|---|
| BB1 | :28 | `std(ddof=0)` | `std()` (muestral) | ATRAPADA | `test_bb_uses_population_std`, referencia bb (8), parity bb |
| BB2 | :28 | `rolling(window=period)` | `rolling(window=period, min_periods=2)` | **EQUIVALENTE** | – |

### `_psar.py`

| # | Línea | Original | Mutado | Resultado | Test que la atrapó |
|---|---|---|---|---|---|
| PS1 | :68 | `low[i] <= new_psar` | `<` (flip bajista solo al cruzar) | **SOBREVIVIÓ** | – |
| PS2 | :85 | `high[i] >= new_psar` | `>` | ATRAPADA | **solo** `test_psar_flips_on_touch` |
| PS3 | :70 | `max(prev_ep, high[i-1], high[i])` | sin `high[i-1]` | **EQUIVALENTE** | – |
| PS4 | :70 | ídem | sin `high[i]` | ATRAPADA | **solo** `test_psar_matches_after_first_flip[psar-psar-btcusdt_1h]` |
| PS5 | :70 | ídem | `prev_ep` (sin cota) | ATRAPADA | **solo** `test_psar_matches_after_first_flip[psar-psar-btcusdt_1h]` |
| PS6 | :70 | `max(...)` | `min(...)` | ATRAPADA | touch, referencia psar (4), `test_psar_warmup_is_measured`, parity |
| PS7 | :87 | `min(prev_ep, low[i-1], low[i])` | sin `low[i-1]` | **EQUIVALENTE** | – |
| PS8 | :87 | ídem | sin `low[i]` | **SOBREVIVIÓ** | – |
| PS9 | :87 | ídem | `prev_ep` (sin cota) | **SOBREVIVIÓ** | – |
| PS10 | :87 | `min(...)` | `max(...)` | ATRAPADA | touch, referencia psar (4), `test_psar_warmup_is_measured`, parity |
| PS11 | :70 | ídem | `+ high[i+1]` (**lee una vela futura**) | ATRAPADA | referencia psar (2), parity. **No** truncamiento (H1) |
| PS12 | :87 | ídem | `+ low[i+1]` (**lee una vela futura**) | ATRAPADA | referencia psar (2), parity, `test_calc_is_truncation_invariant[psar]` (probabilístico, p ≈ 0,34) |
| PS13 | :127 | `_PSAR_MEASURED_CONVERGENCE = 153` | `152` | ATRAPADA | `test_psar_warmup_is_measured` |
| PS14 | :128 | `_PSAR_WARMUP_MARGIN = 2` | `1` | ATRAPADA (de rebote) | `test_config_yaml::test_smoke_yaml_loads_and_resolves` (306 a mano) |

### `_warmup_*`

| # | Archivo | Original | Mutado | Resultado | Test que la atrapó |
|---|---|---|---|---|---|
| WU1 | `_ema.py` | `ema_period * 5` | `* 4` | ATRAPADA (de rebote) | `test_rules_tree::test_warmup_takes_the_max_per_timeframe` (`200 * 5` a mano) |
| WU2 | `_ema.py` | `max(fast, slow) * 5` | `* 4` | **SOBREVIVIÓ** | – |
| WU3 | `_macd.py` | `(slow + signal) * 6` | `* 5` | **SOBREVIVIÓ** | – |
| WU4 | `_rsi.py` | `rsi_period * 15` | `* 14` | **SOBREVIVIÓ** | – |
| WU5 | `_atr.py` | `atr_period * 15` | `* 14` | **SOBREVIVIÓ** | – |
| WU6 | `_srsi.py` | `rsi_period * 20 + ventanas` | `* 19 + ventanas` | **SOBREVIVIÓ** | – |
| WU7 | `_adx.py` | `adx_period * 20` | `* 19` | **SOBREVIVIÓ** | – |
| WU8 | `_ema.py` | `max(fast, slow) * 5` | `min(fast, slow) * 5` | **SOBREVIVIÓ** | – |
| WU9 | `_srsi.py` | `20n + stoch + k + d` | `20n` (sin las ventanas) | **SOBREVIVIÓ** | – |
| WU10 | `_macd.py` | `(slow + signal) * 6` | `slow * 6` (sin la señal) | ATRAPADA | `test_warmup_is_sufficient[macd-btcusdt_1h]`, `…_at_known_worst_starts[macd-synthetic-94]` y `[macd-btcusdt_1h-1555]` |

---

## Sobrevivientes: demostración, test que falta y gravedad

Cada demostración es un script ad-hoc del scratchpad, fuera de `tests/`, ejecutado en el worktree con el código original y con la mutación aplicada. Los contraejemplos del PSAR se verificaron además contra `talib.SAREXT` 0.8.1 (el del `.venv`).

### WU8: el warmup del cruce de EMAs con `min` (`_ema.py`, `_warmup_ema_pair`). BLOQUEANTE
- **Evidencia:** con `PARAM_POOL` (`ema_fast=9`, `ema_slow=21`):
  - Original: `_warmup_ema_pair = 105`, suficiente para la EMA lenta en btc s=1552 y sintético s=321.
  - Mutado: `45`. Con ese warmup y la EMA(21):
    - `WARMUP INSUFICIENTE en ema.ema [btcusdt_1h]: cargando desde s=1552 con warmup=45, en t=1597 … rel=0.00127 … 27 puntos fuera.`
    - `[synthetic]: s=321 … rel=0.000928 … 24 puntos fuera.`
- **Error real:** live carga 45 velas para `ema_cross_up`/`ema_cross_down`. La EMA lenta todavía arrastra la siembra y el cruce cae en otra vela que en el backtest, que arranca en el principio del store. Es lo que el docstring del guard llama romper la invariante 6 sin que ningún otro test lo vea.
- **Por qué no lo ve nadie:** `WARMUP_OF_KIND["ema"]` usa `_warmup_ema_single`. `_warmup_ema_pair` no pasa por el guard de suficiencia, y ningún test lo afirma.
- **Test que falta:** el guard de suficiencia por regla (ver REDISEÑO DE TESTS). Mínimo: para `ema_cross_*`, el warmup de la regla con `PARAM_POOL` alcanza para la EMA de `ema_slow` en los `KNOWN_WORST_STARTS` de ema. Un test directo, `_warmup_ema_pair({"ema_fast": 9, "ema_slow": 21}) == _warmup_ema_pair({"ema_fast": 21, "ema_slow": 9}) == _warmup_ema_single({"ema_period": 21})`, también la mata.
- **Gravedad:** BLOQUEANTE. Deja la decisión de backtest y live divergiendo (invariante 6), y hoy ningún test lo ve.

### PS1: el flip bajista solo al cruzar, no al tocar (`_psar.py:68`). VALE LA PENA (prioridad alta)
- **Evidencia:** 2.000 series aleatorias de precios enteros (300 velas). Con la mutación, **1.461 de 2.000 difieren**. Primera, serie 0, vela 93: highs `[108, 106, 106, 109, 104]`, lows `[107, 105, 104, 104, 104]`. El SAR alcista acotado vale 104 y `low[93] = 104` lo toca.
  - TA-Lib: `SAREXT[93] = -112.0` (da vuelta a bajista).
  - Original: `-112.0`.
  - Mutado: `+104.0` (sigue alcista; el flip llega tarde y con otro SAR).
- **Error real:** es la mitad simétrica de D1 del paso 15. Con precios reales cuantizados a tick, un mínimo que repite exactamente el SAR acotado (que vale un mínimo previo) es el mismo fenómeno que el docstring documenta para el lado alcista. Lo único que lo especifica hoy es que los dos datasets no tengan ese caso.
- **Por qué no lo ve el test actual:** `test_psar_flips_on_touch` arma solo un toque **alcista** (`high == sar`), y ni el sintético ni BTCUSDT 1h tienen un toque bajista exacto.
- **Test que falta:** el espejo de `test_psar_flips_on_touch`: velas enteras donde en tendencia alcista el SAR acotado queda en un mínimo previo y la vela siguiente tiene `low` igual a ese valor. Afirmar el flip en esa vela y los valores de TA-Lib copiados a mano. Sirve la serie de arriba, o el espejo (`C - low`, `C - high`) de `_TOUCH_*` con una inicialización que no interfiera.

### PS8 y PS9: el flip alcista no se acota con `low[i]` (`_psar.py:87`). VALE LA PENA
- **Evidencia:** en el mismo fuzz, PS8 (sin `low[i]`) y PS9 (sin cota) difieren en **87 de 2.000 series**. Una lejos del arranque: serie 667, vela 294, después de 27 flips. Highs `[166, 167, 166, 167]`, lows `[162, 165, 162, 161]`. La vela 294 toca el SAR bajista **y** hace un mínimo nuevo (barra envolvente).
  - TA-Lib: `SAREXT[294] = 161.0`.
  - Original: `161.0`.
  - Mutado: `162.0` (el `ep` de la racha, sin acotar por el mínimo de la vela del flip).
- **Error real:** en un flip alcista sobre una vela envolvente, el SAR nuevo queda por encima del mínimo de la vela que lo disparó. El stop o la señal de reversa siguiente se calcula desde un SAR que TA-Lib no da.
- **Por qué no lo ve el test actual:** ningún dataset tiene un flip alcista sobre vela envolvente. El simétrico (PS4, sin `high[i]` en el flip bajista) cae **solo** porque BTCUSDT 1h tiene un caso: también está colgado de un único test y un único dataset.
- **Test que falta:** un caso chico de velas enteras con un flip de cada lado sobre vela envolvente (en el bajista, `high[i] > ep`; en el alcista, `low[i] < ep`). Afirmar `psar[i] == high[i]` y `psar[i] == low[i]` respectivamente, más los valores de TA-Lib. Así PS4, PS8 y PS9 caen por un test que nombra la regla, no por la casualidad del dataset.

### EW6: la siembra exige un valor de más (`_helpers.py:37`). VALE LA PENA
- **Evidencia:**
  - `_apply_ewm(Series(1..21), 21).iloc[-1]`: original `11.0`, mutado `nan`.
  - `_apply_ewm([NaN]*3 + 1..14, 14, wilder=True).iloc[-1]`: original `7.5`, mutado `nan`.
- **Error real:** una serie con exactamente `period` valores válidos da todo NaN. Sobre una serie larga no cambia nada (de ahí que la referencia no lo vea). Pero cambia el primer índice con valor cuando la carga es exactamente la mínima: una regla evaluada en la primera vela posible da False en vez de su valor.
- **Por qué no lo ve el test actual:** la referencia y la paridad corren sobre series de 500 y 2.000 velas. El guard de truncamiento lo vería en `t = first + period - 1` (ema 20, rsi 14, atr 14, macd 25 y 33, adx 27), pero esos `t` están debajo de `_T_MIN` (H1).
- **Test que falta:** `_apply_ewm` con exactamente `period` valores válidos (con y sin NaN iniciales) da un valor en el último índice, igual a la SMA. `_apply_wilder_sum` tiene la misma guarda (`valid.size >= period`) y no se mutó en esta corrida: conviene el mismo test, con la siembra por suma. Con `_T_MIN = 0` y el barrido exhaustivo de H1 también cae.

### WU2 a WU7 y WU9: bajar el margen de un warmup. VALE LA PENA (prioridad baja, cubierto por el REDISEÑO)
- **Evidencia:** la tabla de umbrales de arriba. Cada valor mutado sigue por encima de la necesidad medida:
  - ema par: 84 contra 72.
  - macd: 175 contra 173, dos velas de margen.
  - rsi y atr: 196 contra 146 y 137.
  - srsi: 286 (WU6) y 280 (WU9) contra 190.
  - adx: 266 contra 198.
- **Error real:** ninguno sobre estos dos datasets. El riesgo es el margen: los docstrings justifican 5n, 15n y 20n como "medido más margen", y nada impide comerse el margen en un refactor. Sobre otro activo o en otro timeframe, la necesidad puede ser mayor que la del peor `s` de BTCUSDT 1h.
- **Test que falta:** el margen como dato, en la sección de REDISEÑO.

---

## Equivalentes: demostración

- **AD4** (`up > 0` a `up >= 0`): si `up == 0`, `up.where(cond, 0.0)` da `0.0` con la condición verdadera o falsa. El valor es el mismo. Fuzz: 0 de 2.000 series difieren.
- **AD8** (movimientos clipeados a 0): sean `u, d` crudos y `u⁺ = max(u, 0)`, `d⁺ = max(d, 0)`.
  - Si `u > 0`: `u⁺ = u` y `u > max(d, 0)` ⇔ `u > d`. Misma condición y mismo valor.
  - Si `u ≤ 0`: el original da 0 por `u > 0`, y el mutado da 0 por `u⁺ > 0`.
  - Simétrico para DM−. El NaN de la primera vela se conserva, porque `clip` deja NaN.
  - Fuzz: 0 de 2.000. Conclusión: "movimientos crudos" no es una decisión observable. Lo que importa del paso 13 es que DM− no dependa de DM+ ya anulado (AD5, atrapada).
- **BB2** (`min_periods=2` en la desviación): las cinco salidas pasan por `middle`, que sigue con `rolling(window=period)` y es NaN antes de `period - 1`. `upper` y `lower` son `middle ± k·std`, y `width` y `pctb` se arman con `upper`, `lower` y `middle`. El `std` adelantado nunca sale. Fuzz: 0 de 2.000.
- **PS3 y PS7** (cota del flip sin `i-1`): invariante del `ep`.
  - Si `trend[i-1] == 1`, la vela `i-1` pertenece a la racha alcista: o es su vela de flip, con `ep[i-1] = high[i-1]`, o la continúa, con `ep[i-1] = max(ep[i-2], high[i-1])`. La inicialización también cumple, porque `ep[0] = high[0]`. Por lo tanto `prev_ep >= high[i-1]` siempre, y `max(prev_ep, high[i-1], high[i]) == max(prev_ep, high[i])`.
  - Simétrico en la bajista: `prev_ep <= low[i-1]`.
  - Fuzz: 0 de 2.000 en cada una.
  - El término `i-1` es redundante, y TA-Lib lo tiene igual. Si algún día cambia cómo se actualiza el `ep` (por ejemplo, con un `ep` que no incluya la vela actual), deja de ser equivalente y no hay test que lo vea.

---

## Atrapadas por un solo test o de rebote

- **AD1, AD2 y AD5** (empate de DM): solo `test_adx_dm_tie_cancels_both`. Está bien, porque es el test dedicado y afirma valores de TA-Lib. Pero ningún dataset de referencia tiene un empate exacto: si ese test se borra o se relaja, el empate queda libre.
- **PS2** (toque alcista): solo `test_psar_flips_on_touch`.
- **PS4 y PS5** (cota del flip bajista): solo `test_psar_matches_after_first_flip[psar-psar-btcusdt_1h]`. El sintético no tiene el caso. Ver PS8/PS9.
- **PS14** (margen del PSAR 2 a 1) y **WU1** (ema 5n a 4n): solo tests con el número escrito a mano en otro archivo (`test_config_yaml`, `test_rules_tree`). `test_psar_warmup_is_measured` afirma `warmup == MARGIN * MEASURED`, que no ve un cambio de `MARGIN`.
- **WS1 y WS7** caen además en `test_the_guard_catches_a_short_warmup[adx…]`: con la siembra rota, el meta-test del guard deja de fallar con 14n. Es un efecto lateral esperable, no un problema.
- **Look-ahead (EW1, EW8, WS8, PS11):** atrapadas por la referencia y la paridad, no por el guard de look-ahead (H1). No hubo mutaciones que atrapara **solo** un property test.

## Observaciones (no son mutaciones)

1. **H0 bloquea el CI** independientemente de todo lo demás. Conviene resolverlo antes de abrir el PR de la Fase 1.
2. **La referencia TA-Lib es hoy el guard más fuerte del paquete.** De las 38 atrapadas, 34 las vio `test_matches_external_reference` o un test dedicado con valores de TA-Lib. Eso está bien, pero es específico de los indicadores con referencia: los guards genéricos (truncamiento y suficiencia) son los que tienen que cubrir lo que venga sin referencia, y hoy tienen los dos huecos de H1 y del REDISEÑO.
3. `test_indicator_reference` compara desde `first_valid` y no verifica que sr-aurum dé NaN antes. Lo cubre `test_matches_frozen_fixture`, que sí compara el patrón de NaN. Si algún día se borran los fixtures de paridad (son regresión, no verdad), ese chequeo se pierde.

## Limpieza

- Worktree `sr-aurum-mutacion-1790880993-1447` borrado con `git worktree remove --force` y `git worktree prune`. `git worktree list` muestra solo el principal y la carpeta ya no existe.
- `git status --porcelain` del árbol del usuario es idéntico al de antes de empezar (`diff` vacío): "arbol del usuario intacto". HEAD del usuario pasó de `339f571` a `067fdd5` durante la corrida: es el commit del otro agente (PAXG), no de esta corrida. Este reporte se escribió **después** de esa comparación y es el único archivo nuevo que agregó esta corrida.
- No hubo commits.

**Confianza: ALTA.**
- Montaje verificado (import desde la copia), línea de base verde con el único `--deselect` justificado en H0, y los dos controles atrapados.
- Veredictos por código de salida, y `.hypothesis/` borrado entre corridas.
- Cada sobreviviente y cada equivalente tiene una demostración ejecutada con el original y con la mutación. Los contraejemplos del PSAR están verificados contra TA-Lib 0.8.1.
- Las probabilidades de hypothesis salen de barridos exhaustivos de `t` y de `s`, no de estimaciones.
