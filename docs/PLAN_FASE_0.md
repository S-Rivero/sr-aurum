# Fase 0 — Auditoria de Aurum y plan del port

Registro de por que este repo existe, que se trajo del proyecto anterior, que
se descarto y con que fundamento. Es el documento al que volver cuando alguien
pregunte "por que no reusamos X".

**Estado: completa.** 128 tests en verde, ruff limpio.

---

## 1. Contexto

Aurum fue el proyecto anterior: bot de trading en Python con backtesting,
sweep de parametros y arquitectura por capas. Quedo en standby a mitad de un
refactor grande, con dos generaciones de codigo conviviendo en la misma branch
y casi todo sin commitear.

Al escribirse el brief del sistema nuevo, tres preguntas decidian cuanto se
podia reusar. Se auditaron los motores, el ledger y la generacion nueva.

---

## 2. Las tres preguntas del brief

| Pregunta | Respuesta | Evidencia en Aurum |
|---|---|---|
| El backtester devenga funding? | **No.** Cero referencias a funding en todo el codigo. Tampoco slippage. Maker y taker declarados y nunca leidos. "Futuros" en backtest era spot con otra constante de fee. | `engines/backtest.py:100-106`, `accounting/ledger.py:97,144` |
| El sweep elige por meseta o por pico? | **Por pico puro.** Ordenamiento por la metrica objetivo sobre hasta 600.000 combinaciones, sin walk-forward, holdout, out-of-sample ni correccion por multiple testing. El profit factor se fijaba en 100 cuando no habia trades perdedores, premiando flukes de 5 trades. | `engines/sweep.py:289`, `engines/backtest.py:262` |
| El ledger usa `Decimal`? | **No.** `float` en todo, columnas SQLite `REAL`. Sin invariante asertada. Los clamps `max(0.0, ...)` ocultaban la ruptura en lugar de exponerla. El ledger ni siquiera estaba cableado al loop live. | `accounting/ledger.py:153-159`, `database/config_repo.py:66-82` |

Conclusion: los tres modulos que el brief ponia en duda se reescriben. Coincide
con la expectativa previa del brief.

---

## 3. Hallazgos criticos adicionales

Ninguno estaba documentado en Aurum.

1. **Look-ahead en una regla activa.** `rsi_bullish_divergence` usaba
   `rolling(2*window+1, center=True)` con `window=5`: leia 5 velas al futuro.
   Estaba en las dos generaciones y en el perfil de desarrollo, asi que todo
   backtest que la incluyera era ficcion.
2. **El live evaluaba la vela en formacion.** Traia 10 velas (la ultima sin
   cerrar), la escribia en la base historica con REPLACE y evaluaba el ultimo
   indice. Repintaba cada 10 segundos. El "filtro de confirmacion" de 3 ciclos
   eran 30 segundos, no 3 barras cerradas.
3. **Kill-switch muerto por bug.** El contador de errores consecutivos se
   reseteaba al principio de cada iteracion, asi que nunca llegaba al umbral.
   Las funciones de validacion de orden y circuit breaker existian, estaban
   testeadas, y ningun codigo de produccion las llamaba.
4. **Sin idempotencia.** Ningun identificador de cliente en las ordenes, y una
   capa de reintento que repetia market orders hasta 5 veces ante timeout.
5. **Sin reconciliacion.** No habia consulta de trades, ordenes abiertas ni
   posiciones. El estado al arrancar salia de un JSON escrito sin atomicidad:
   un crash a mitad de escritura se leia como "sin posicion" y el bot abria
   otra encima.
6. **Secretos en texto plano** en la base de perfiles.
7. **Capa de datos.** Base de velas de 4,86 GB con el log de trades adentro,
   inserts fila a fila, timestamp como texto, sin tipo de mercado en la clave
   (spot y perp colisionaban), seeder que truncaba los gaps a dias enteros. Las
   velas venian de mainnet mientras las ordenes iban a testnet.
8. **Metricas.** Drawdown sobre trades cerrados, Sharpe por trade sobre costo
   de posicion, Calmar como ROI sobre DD en vez de CAGR sobre DD.

---

## 4. Decision

Ni reconstruir de cero ni continuar el refactor.

**Por que no continuar:** el 60% pendiente del refactor de Aurum (ledger,
venue, executor) era exactamente lo que el brief redefine. Ademas: dos
generaciones conviviendo, ~40 tests rotos preexistentes, base de datos de
4,86 GB acoplada al log de trades, y la guia del proyecto desactualizada.

**Por que no de cero:** el arbol de reglas, la alineacion multi-timeframe y la
capa de persistencia mapeaban 1:1 a lo que el brief pide y ya estaban
testeados. Tirarlos era regalar trabajo correcto.

Decisiones tomadas al aprobar (21/09/2026):

1. **Repo nuevo** (`sr-aurum`), portando a mano.
2. **Single-operator**, no plataforma multi-usuario.
3. **YAML versionado = config, SQLite = estado.**
4. **Motor de backtest propio event-driven**, compartiendo la logica de
   decision con el live.

---

## 5. Que se porto

| Modulo de Aurum | Destino en sr-aurum | Cambios |
|---|---|---|
| `rules_indicators/rule_classes.py` | `rules/rule_classes.py` | Ya no muta el nodo de entrada; valida operadores sin hijos, reglas desconocidas y params faltantes; se quito el stub `RiskRule`. |
| `rules_indicators/_helpers.py` | `rules/_helpers.py` | `.values` a `.to_numpy()`. |
| 10 plugins de indicadores | `rules/_*.py` | Sin `rsi_bullish_divergence`. Deuda conocida documentada en el codigo. |
| `global_context_loader/pipeline.py` | `pipeline/indicators.py` | Sin cambios de logica. |
| `global_context_loader/warmup.py` | `pipeline/warmup.py` | Se quito el bloque de tests inline (56 de 95 lineas). |
| `global_context_loader/evaluator.py` | `rules/rule_classes.evaluate_tree` | Absorbido: eran 2 lineas de codigo y 25 de docstring. |
| `domain/entities.py` | `config/schema.py` | Dataclasses a modelos Pydantic con `extra="forbid"` y validacion de combinaciones imposibles. Sin `User`: single-operator. |
| `persistence/platform_engine.py` | `persistence/engine.py` | Se agregaron migraciones por `user_version`, modo solo lectura y `synchronous = NORMAL`. |
| `engines/backtest_strategy.py` | `backtest/simple.py` | Redocumentado como semilla del SimulatedVenue. Rechaza tambien leverage distinto de 1. |
| `tests/unit/test_platform_stack.py` | Repartido en varios | Los tests de repos de usuarios no aplican. |

**No se porto:** todo el motor viejo (modos, señales, indicadores, backtest,
sweep, scoring), el ledger, el scheduler, la capa de datos, el seeder, los
repos de config, los bocetos y `user_classes.py` (codigo muerto).

---

## 6. Ajustes pedidos en la aprobacion

Los ocho puntos, y que se hizo con cada uno.

1. **No commitear a ciegas en Aurum.** Se verifico el historial completo: ningun
   `.db` ni `.env` fue commiteado nunca, en ninguna branch, y los siete archivos
   de `data/` estan correctamente ignorados. El commit se descarto por
   innecesario: migrar es copiar hacia afuera, no toca Aurum.
2. **Test de invariancia por truncamiento con hypothesis.** Hecho, y mas fuerte
   de lo pedido: compara el PREFIJO ENTERO `[0..t]`, no solo el punto `t`. Un
   rolling centrado de radio `w` rompe la invariancia en los ultimos `w`
   indices, asi que comparar solo `t` dejaba pasar casos. Cubre los 10 calculos
   y las 26 reglas, mas dos meta-tests que registran look-ahead a proposito.
3. **Los fixtures son guard de regresion, no de correccion.** La regla de
   precedencia esta escrita en el docstring del test, en `CLAUDE.md` y en la
   tabla de deuda conocida: cuando la referencia externa discrepe, gana la
   externa y el fixture se regenera.
4. **`dev_smoke.yaml` es fixture, no estrategia.** El archivo abre con un bloque
   que lo dice explicitamente, y `CLAUDE.md` lo repite en "lo que NO hacer".
5. **CI con pytest en ubuntu-latest.** Hecho, mas lint, formato y un chequeo de
   que no haya secretos ni bases de datos versionadas.
6. **Lock file.** `requirements.lock` con 20 paquetes pineados. CI instala
   desde ahi, no desde `pyproject.toml`.
7. **Backtest y live son el mismo `TradingLoop(clock, venue)`.** Incorporado al
   roadmap y al docstring de `backtest/simple.py`, que se documenta como semilla
   del SimulatedVenue y no como motor paralelo.
8. **El canario corre en paralelo al research.** Reordenado el roadmap: el
   canario arranca en la fase Live, antes del research, no al final.

---

## 7. Detalle tecnico: los fixtures de paridad

Primer intento: generar los CSV calculando sobre el DataFrame en memoria.
Fallaron tres indicadores (`bb.width`, `macd.line`, `srsi.k`) con diferencias
relativas de ~1e-12.

Causa: el CSV no round-trippea exacto (diferencia maxima de 2,8e-14 en el
input), y esos tres indicadores involucran resta de numeros casi iguales, que
amplifica el error de entrada en varios ordenes de magnitud.

Solucion: el generador escribe `ohlcv.csv`, lo **relee**, y calcula desde ahi.
El input del test es entonces byte a byte el mismo que el de generacion, y
cualquier diferencia que quede es una diferencia real de codigo. La tolerancia
quedo en `rtol=1e-12`.

Vale como recordatorio general: cualquier comparacion contra valores
serializados tiene que calcular desde el valor serializado, no desde el
original en memoria.

---

## 8. Verificacion de Fase 0

```bash
pytest                    # 128 passed
ruff check .              # All checks passed
ruff format --check .     # 34 files already formatted
```

Chequeos estructurales que quedaron como tests permanentes:

- Ningun indicador registrado sin fixture de paridad.
- Ninguna regla registrada con parametros fuera del pool canonico.
- El inventario de reglas no esta vacio (si el auto-registro se rompe, los
  tests parametrizados quedarian vacios y pasarian sin probar nada).
- Los fixtures no son vacuos: cada indicador produce mas de 50 valores finitos.
- El YAML de smoke test no contiene ninguna regla de divergencia.

---

## 9. Decisiones tecnicas pendientes

No bloquean el arranque de Fase 1, pero hay que fijarlas.

1. Herramienta de referencia externa para los indicadores EWM: `talib`,
   `pandas_ta`, o valores exportados de TradingView.
2. La divergencia RSI: se reescribe causal con lag, o queda fuera.
3. Esquema de velas: guardar cada timeframe o resamplear desde el base.
4. Datos no-Binance para el set de validacion cruzada (15 a 20 instrumentos
   diarios): en este repo o en un paquete de research aparte.
5. Tolerancia numerica de reconciliacion, por activo.
6. Cuantizacion del ledger: `Decimal` con `quantize` a la precision de
   `exchangeInfo`, o enteros en unidades minimas.

Las decisiones abiertas del brief (tolerancia de drawdown, estrategia del
sleeve agresivo, elegibilidad de TradFi desde Argentina, tabla de fees vigente,
velas sinteticas de fin de semana) estan listadas en `CLAUDE.md`.
