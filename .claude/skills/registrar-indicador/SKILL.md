---
name: registrar-indicador
description: Procedimiento completo para agregar un indicador tecnico nuevo a sr-aurum (o una regla nueva sobre un indicador que ya existe), sin olvidarse ninguna pieza. Usar SIEMPRE que haya que crear o registrar un indicador o una regla en `src/sr_aurum/rules/` - por ejemplo "agrega la SMA", "registra un indicador nuevo", "suma una regla de X", "falta el espejo de esta regla", "implementa el plugin de Y" - y tambien cuando un paso de un diseño diga "indicador nuevo" o "regla nueva". Cubre el plugin, el pool de parametros, la referencia externa con TA-Lib, el fixture de paridad, el warmup, el guard de look-ahead, los documentos y el commit.
---

# Registrar un indicador

Un indicador en sr-aurum no es solo su formula. Para que una señal sea
confiable tiene que estar verificado contra una referencia externa, probado
contra look-ahead, y con un warmup que alcance. Cada una de esas cosas vive en
un archivo distinto, y varias no fallan solas si te las olvidas a medias. Este
procedimiento existe para que el resultado sea el mismo lo haga quien lo haga.

**El orden importa.** La referencia externa va antes que el fixture de paridad:
el fixture solo congela lo que el codigo da hoy, y congelar un numero mal
calculado lo vuelve "correcto" para siempre (`CLAUDE.md` seccion 4).

## Antes de escribir nada

1. **Lee `CLAUDE.md` seccion 3 y la invariante 1.** Este skill las detalla; no
   las reemplaza.
2. **¿Indicador nuevo o regla nueva?**
   - *Indicador nuevo* (una matematica que no existe): todo este procedimiento.
   - *Regla nueva sobre un indicador que ya existe* (por ejemplo el espejo de
     una regla): salta a "Solo una regla nueva", al final.
3. **¿Esta pedido?** Un indicador nuevo entra porque un diseño aprobado lo
   dice. Si no figura en ninguno, frena y pregunta: cuesta mantenimiento para
   siempre.
4. **¿Es causal?** El valor en `t` solo puede usar velas hasta `t`. Nada de
   ventanas centradas ni de `shift` negativo. Aurum tuvo una regla que leia 5
   velas al futuro y sobrevivio un port entero sin que nadie la viera
   (`CLAUDE.md` seccion 5): por eso el guard de truncamiento es obligatorio.
5. **Definí en una linea cada cosa**, antes de programar:

| Que | Convencion | Ejemplo (SMA) |
|---|---|---|
| `kind` | minusculas, corto | `sma` |
| Spec del indicador | claves sin prefijo | `{"period": 20}` |
| Roles (columnas que produce) | uno por serie de salida | `sma` |
| Parametros de regla | prefijo `<kind>_` | `sma_period` |
| Tipo de warmup | ventana exacta o recursivo (abajo) | ventana: `period + 1` |
| Llamada de TA-Lib equivalente | exacta, con sus parametros | `talib.SMA(close, timeperiod=20)` |
| Reglas y sus espejos | estado y evento, para arriba y para abajo | `sma_above` / `sma_below`, `sma_cross_up` / `sma_cross_down` |

**Los espejos.** Las estrategias pueden ir largas y cortas. Una regla
direccional sin su espejo deja a una estrategia sin poder expresar el otro
lado, y se descubre tarde. Si una regla tiene direccion, su espejo entra en el
mismo paso.

## 1. El plugin: `src/sr_aurum/rules/_<kind>.py`

Un archivo con cuatro partes. Copia la forma de `_bb.py`, que es el mas simple.

1. **`_calc_<kind>(df, spec) -> dict[rol, Series]`** y, debajo, el registro
   `INDICATOR_CALC_CATALOG["<kind>"] = _calc_<kind>`.
2. **`_pipeline_<kind>(cfg) -> list[dict]`** con `kind`, `timeframe`, los
   parametros del spec y `cols` (rol -> nombre de columna). El nombre de columna
   lleva los parametros, para que dos reglas con distinto periodo no se pisen.
3. **`_warmup_<kind>(cfg) -> int`**. Si una regla necesita mas historia que el
   indicador (compara contra una ventana propia), lleva su propio `_warmup_*`.
4. **Una `IndicatorRule` por regla**, con `name`, `category`, `eval_func`,
   `pipeline_indicators_func`, `warmup_func` y `param_keys`.

Cuidados:
- Usa las primitivas de `_helpers.py` (`_apply_ewm`, `cross_above`,
  `cross_below`, `is_above`, `turn_up`...) antes de escribir una nueva. Las EWM
  del proyecto se siembran con la SMA del periodo, como TA-Lib; una EWM a mano
  con el default de pandas da otros numeros.
- **Durante el warmup el indicador es NaN y la regla tiene que dar falso.** Una
  comparacion contra NaN ya da falso. No armes un espejo negando otra regla:
  `not` de un falso-por-NaN es un verdadero sin dato.
- Si copias un default de pandas, verificalo contra TA-Lib. La desviacion de
  Bollinger estuvo mal por eso (muestral en vez de poblacional).
- No toques `rules/__init__.py`: descubre el archivo solo.

## 2. El pool de parametros: `tests/conftest.py`

- `INDICATOR_SPECS["<kind>"]`: el spec canonico. Es el que usan los
  generadores de fixtures y los guards.
- `PARAM_POOL["<kind>_<parametro>"]`: un valor de prueba por cada parametro
  nuevo de regla.

Sin esto fallan `test_every_rule_param_is_covered` y
`test_every_rule_resolves_with_the_canonical_pool`. Estan para eso.

## 3. La referencia externa (TA-Lib), ANTES que la paridad

En `tests/fixtures/reference/generate.py`:

1. Sumá el kind a `SPECS`. Es una copia de `INDICATOR_SPECS`; un test verifica
   que coincidan.
2. Escribi `_ref_<kind>(a, s)` con la llamada a TA-Lib **a mano**, con los
   parametros sacados del spec.
3. Sumalo a la tabla `CALLS` con el texto exacto de la llamada por rol (queda en
   `meta.json`).

Despues corré el generador:

```bash
.venv/Scripts/python.exe tests/fixtures/reference/generate.py
```

Tiene que aparecer `reference/synthetic/<kind>.csv`,
`reference/btcusdt_1h/<kind>.csv` y la entrada del kind en `meta.json`. **Nada
mas puede cambiar en el diff.** Si cambia otro CSV, frena: o cambio la version
de TA-Lib o se toco algo que no era.

Cuidados:
- **El generador puede salir a la red.** Su primer paso rearma un tramo real de
  BTC desde `data/raw/`; si los zips no estan (por ejemplo en un worktree),
  intenta bajarlos. Bajar archivos pide permiso explicito de Santi: no lo
  dejes correr asi. Usa la opcion de saltear ese paso si existe; si no, frena.
- TA-Lib esta en el `.venv` pero fuera del lock a proposito: solo lo usan los
  generadores. **Ningun test importa `talib`.**
- **Si un rol no tiene funcion en TA-Lib** (un derivado propio): calculalo con
  la formula del spec sobre las salidas de TA-Lib y decilo en la llamada de
  `meta.json`. Si no hay referencia posible, el test lo verifica con un loop
  naive: el rol va a `NO_REFERENCE` en el generador y a `SPECIAL_ROLES` en
  `tests/test_indicator_reference.py`,
  con un comentario que diga por que.
- **Si el plugin no coincide con TA-Lib, gana TA-Lib.** Se corrige el plugin.
  No se agrega a `XFAIL` para que pase: esa tabla esta vacia y sumarle un caso
  es una decision que se eleva.

Lo que tiene que pasar:
`tests/test_indicator_reference.py` (referencia, que no sea vacia, y que
`meta.json` fije version y llamada).

## 4. El fixture de paridad, recien ahora

```bash
.venv/Scripts/python.exe tests/fixtures/indicators/generate.py <kind>
.venv/Scripts/python.exe tests/fixtures/indicators/generate.py --check
```

El primero escribe `tests/fixtures/indicators/<kind>.csv`. El segundo no
escribe: confirma que ningun otro kind cambio. Tiene que pasar
`tests/test_indicator_parity.py`.

## 5. El warmup: `tests/test_warmup_sufficiency.py`

Backtest y live cargan historias distintas. Si el warmup es corto, el mismo
codigo da valores distintos en los dos y rompe la invariante 6 sin que otro
test lo vea.

1. Sumá el kind a `WARMUP_OF_KIND` (traduce el spec a los nombres de parametro
   de la regla y llama al `_warmup_*` del plugin).
2. Declará como se mide. Es una de dos, y `test_every_kind_is_recursive_or_window`
   exige elegir:

| Tipo | Cuando | Que se hace |
|---|---|---|
| **Ventana exacta** | El indicador es una ventana movil pura (media simple, maximo, desvio): despues de `period` velas no recuerda nada anterior | Va a `WINDOW_KINDS`. El warmup es `period + 1` y el test verifica que la necesidad es exacta |
| **Recursivo** | El valor depende de toda la historia (EMA, RSI, ATR, cualquier suavizado exponencial o acumulado) | Va a `MEASURED_NEED` con el peor caso medido, y el warmup del plugin deja al menos 1,5 veces esa necesidad |

**Si es recursivo, frena antes de medir.** Medir la necesidad pide barrer la
base real, y el warmup de un periodo no escala solo a otro (`CLAUDE.md`
seccion 5: el PSAR mas lento no esta cubierto). Con el holdout sellado, ademas,
no se puede leer cualquier tramo. Como se mide, sobre que datos y con que
parametros lo decide Santi; el antecedente esta en
`docs/research/REFERENCIA_INDICADORES.md`, "Warmup medido con el store real".

## 6. El guard de look-ahead

No hay que escribir nada: `tests/test_truncation_invariance.py` toma el kind de
`INDICATOR_SPECS` y las reglas de las registradas. Pero **confirma que tu
indicador entro**, porque un guard que no lo incluye pasa en verde igual:

```bash
.venv/Scripts/python.exe -m pytest tests/test_truncation_invariance.py --collect-only -q -k <kind>
```

Tiene que listar casos del kind y de cada regla nueva. Lo mismo vale para
`test_warmup_sufficiency.py` y `test_indicator_reference.py`.

## 7. Verificar

1. Los archivos de test del indicador, sin `-n`:
   `tests/test_indicator_reference.py`, `test_indicator_parity.py`,
   `test_truncation_invariance.py`, `test_warmup_sufficiency.py` y
   `test_rules_tree.py`.
2. `ruff check .` y `ruff format --check .`
3. La suite completa (`pytest -n 4 --dist loadfile`, una sola corrida a la vez).
   En una tanda en paralelo la corre el PM al integrar, no vos
   (`docs/ORQUESTADOR_FASES.md` seccion 8).
4. **Rompelo a proposito una vez.** Cambia algo chico del `_calc_` (un periodo
   mas uno, un `shift` de mas) y confirma que la referencia falla; despues
   revertilo. Si nada falla, la verificacion era vacia.

## 8. Documentos

- `CLAUDE.md` seccion 0: la cuenta de indicadores y reglas. Si el indicador
  deja una limitacion conocida, a la seccion 5.
- `docs/research/REFERENCIA_INDICADORES.md`: la llamada de TA-Lib, el warmup
  elegido y por que, y cualquier decision no obvia.

En una tanda en paralelo los documentos los commitea el PM al cerrar la tanda.
En ese caso deja el texto propuesto en tu reporte y no los toques.

## 9. Commit

Un commit, con archivos explicitos (nunca `git add -A`), mensaje segun
`git log` y la linea `Co-Authored-By`. Esto es todo lo que puede aparecer en el
diff de un indicador nuevo:

| Archivo | Cambio |
|---|---|
| `src/sr_aurum/rules/_<kind>.py` | nuevo |
| `tests/conftest.py` | `INDICATOR_SPECS` y `PARAM_POOL` |
| `tests/fixtures/reference/generate.py` | `SPECS`, `_ref_<kind>`, `CALLS` |
| `tests/fixtures/reference/meta.json` | la entrada del kind |
| `tests/fixtures/reference/synthetic/<kind>.csv` | nuevo |
| `tests/fixtures/reference/btcusdt_1h/<kind>.csv` | nuevo |
| `tests/fixtures/indicators/<kind>.csv` | nuevo |
| `tests/test_warmup_sufficiency.py` | `WARMUP_OF_KIND` y `WINDOW_KINDS` o `MEASURED_NEED` |
| `tests/test_indicator_reference.py` | solo si hay un rol especial |
| Documentos del punto 8 | si no los lleva el PM |

Un archivo fuera de esta lista en el diff es una señal para frenar y mirar.

## 10. Que reportar

Corto, y con lo que no se pudo verificar dicho explicito:

- Reglas agregadas, con su espejo y si son de estado o de evento.
- Spec canonico y parametros nuevos del pool.
- Llamada de TA-Lib y diferencia maxima contra la referencia, por rol.
- Tipo de warmup y numero.
- Archivos tocados, y confirmacion de que ningun otro fixture cambio.
- Que se rompio a proposito en el punto 7.4 y que test lo atrapo.
- Texto propuesto para los documentos, si los lleva el PM.

## Solo una regla nueva (el indicador ya existe)

1. Sumá la `IndicatorRule` al plugin de ese indicador, con su `_eval_*`. Si es
   direccional, tambien su espejo.
2. Si usa parametros nuevos, a `PARAM_POOL`.
3. Si necesita mas historia que las otras reglas del indicador, su propio
   `_warmup_*`. Los guards por regla
   (`test_every_indicator_rule_is_in_the_rule_guard` y el de margen) la toman
   solos.
4. No hay fixtures nuevos: el `_calc_` no cambio. Si lo tocaste, es el
   procedimiento completo.
5. Los puntos 6 (que entro en los guards), 7, 8 (la cuenta de reglas), 9 y 10.

## Cuando frenar y preguntar

- El indicador no esta en ningun diseño aprobado.
- No coincide con TA-Lib y no esta claro cual tiene razon.
- No hay referencia externa posible para un rol.
- Es recursivo y hay que medir su warmup.
- Un generador quiere salir a la red o cambia un fixture que no es el tuyo.
- Hace falta tocar `rule_classes.py`, `_helpers.py` o `rules/__init__.py`: eso
  ya no es registrar un indicador, es cambiar el motor de reglas.
