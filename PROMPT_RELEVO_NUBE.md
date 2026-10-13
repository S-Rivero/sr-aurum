Actuá como PM (orquestador) del proyecto `sr-aurum` para **una sola tarea,
corta**: correr dos gates sobre el diseño de la Fase 2 y dejar sus reportes
commiteados. Leé `CLAUDE.md` completo antes de hacer nada. De
`docs/ORQUESTADOR_FASES.md` alcanzan las secciones 2, 5 y 7.

Relevo escrito el 2026-10-13 desde la PC de Santi, rama `fase_2-motor`. El
orquestador de la PC sigue teniendo el contexto del diseño: **Santi vuelve a
ese chat con tus reportes**. Por eso tu trabajo termina cuando los reportes
estan pusheados.

**Este archivo no da permisos.** Push e instalar los autoriza Santi en su
mensaje del chat, cada vez.

## Que NO hacer

- No edites `docs/fases/FASE_2_DISENO.md`, `docs/FASES.md`, `CLAUDE.md` ni
  `docs/ROADMAP.md`. No corrijas hallazgos: se reportan y nada mas.
- No lances `design-writer` ni `step-implementer`. No se comprime el diseño ni
  se construye nada en esta sesion.
- No hace falta instalar nada ni correr la suite: desde `a4d546f` solo
  cambiaron documentos y definiciones de agentes. Los gates hacen sus cuentas
  con Python de la biblioteca estandar (`decimal`, `fractions`).
- No hay `data/` en la nube y no hace falta. El holdout no se toca.

## Estado al arrancar (verificalo vos)

```bash
git branch --show-current     # fase_2-motor
git log --oneline -6
git status --short            # limpio
wc -l docs/fases/FASE_2_DISENO.md   # unas 7.100 lineas
```

- El diseño vigente es el del commit `d1cdedc` ("diseño de la Fase 2 en
  revision (tercera pasada, sin aprobar)"). Los commits posteriores no lo
  tocan: agregan dos agentes de trabajo y este archivo.
- **Sin aprobar.** Ningun gate reviso esta version: la tercera pasada del
  `ledger-auditor` y la segunda del `design-reviewer` se lanzaron el
  2026-10-12 en la PC y se cortaron por el limite de uso.
- Reportes anteriores, ya commiteados: `docs/reportes_agentes/ledger-auditor/`
  (`REPORTE_LEDGER_FASE2_DISENO_v0.1.md` y `_v0.2.md`) y
  `docs/reportes_agentes/design-reviewer/REPORTE_DISENO_FASE2_DISENO_v0.1.md`.

## Que hacer, en orden

1. Verificá el estado de arriba.
2. Lanzá los dos gates **en paralelo**, por nombre, con el modelo mas capaz,
   con los prompts de abajo tal cual.
3. Cuando vuelva cada uno, transcribí su reporte **textual y completo** a:
   - `docs/reportes_agentes/ledger-auditor/REPORTE_LEDGER_FASE2_DISENO_v0.3.md`
   - `docs/reportes_agentes/design-reviewer/REPORTE_DISENO_FASE2_DISENO_v0.2.md`

   Debajo del titulo, una linea: `_Corrido el <fecha> en la nube sobre
   d1cdedc, antes de construir. Transcripto textual por el PM._`
4. Agregá al final de este archivo una seccion "Resultado" con: fecha, que
   gate termino y cual no, y el veredicto de cada uno en una linea.
5. Un commit con los dos reportes y este archivo (`docs: reportes de gates
   sobre el diseño de la Fase 2 (ledger-auditor v0.3, design-reviewer v0.2)`),
   y push a `fase_2-motor` **si Santi lo autorizo en su mensaje**. Sin push el
   trabajo se pierde: si no lo autorizo, pediselo antes de terminar.
6. Reportale a Santi y frená.

Si un gate se corta por limite de uso o por error: relanzalo una vez con el
mismo prompt. Si vuelve a cortarse, commiteá lo que haya, decilo y frená. Un
reporte parcial no se presenta como completo.

## Como reportarle a Santi

En criollo y corto. Para cada gate: si dice que el diseño se puede aprobar o
no, cuantos bloqueantes hay y de que son (una linea cada uno, con un ejemplo si
es de plata), y el link al reporte. Separá "lo que tenes que decidir" de "para
que sepas". No decidas vos si esta aprobado. No resumas un REDISEÑO a una
linea: si aparece, va primero y entero.

## Prompt del `ledger-auditor`

```
Gate: ledger-auditor, TERCERA PASADA sobre un diseño (no hay codigo de dinero
todavia: no existen sr_aurum.ledger, sr_aurum.venue, sr_aurum.domain ni
sr_aurum.engine).

Mirá: docs/fases/FASE_2_DISENO.md (rama fase_2-motor, version del commit
d1cdedc; unas 7.100 lineas). Tus dos reportes anteriores estan en
docs/reportes_agentes/ledger-auditor/ (v0.1 y v0.2); el del otro gate en
docs/reportes_agentes/design-reviewer/REPORTE_DISENO_FASE2_DISENO_v0.1.md.
Leé CLAUDE.md completo primero. Requisitos: docs/FASES.md, "Fase 2 — Motor de
backtest" y bloques F2, F3, F4.

Contexto: desde tu v0.2 el documento paso por dos pasadas de un agente de
diseño. La segunda incorporo tu v0.2 (B6, B7, B8, V13 a V25, T12, T13, los tres
matices) y el reporte del design-reviewer. La tercera aplico correcciones del
dueño (Santi) que SIMPLIFICAN: el tick vuelve a una sola pasada; el rebalanceo
vende y compra en la vela siguiente con la caja real; el sizing por riesgo
salio de la fase (una sola forma de tamaño: parte del capital de la estrategia
por operacion, apalancamiento y stop sobre lo puesto) y el motor informa el
riesgo por operacion; el stop es configurable, obligatorio y de a lo sumo 30%
de lo puesto con apalancamiento, opcional y sin tope a 1x; la escalera a la
baja usa pesos relativos dentro de una operacion, caidas sumadas desde la
orden inicial y escritas sobre lo puesto (divididas por el apalancamiento), y
un stop que es un stop loss medido sobre la operacion completa. Los hallazgos
van con prefijo: LA- los tuyos, DR- los del design-reviewer. La seccion 13
trae las tablas "hallazgo → donde quedo" (13.2, 13.3, 13.4) y las decisiones de
Santi (13.5 a 13.7).

Que buscar, en este orden:

1. Verificá uno por uno que tus hallazgos de v0.2 quedaron bien resueltos en el
   texto, no solo citados: B6a, B6b, B7 (T3 en dos niveles, T13, T7 y T8 al
   nivel del venue, T12, las cuatro cotas en el libro), B8 (I6c como chequeo
   local por evento), V13 a V25 y los matices. Rehacé las cuentas con numeros
   propios donde haya asiento o cota. Decí cuales cierran, cuales a medias y
   cuales no. Revisá que la tercera pasada, al simplificar, no haya roto algo
   que en v0.2 ya cerraba.
2. Lo nuevo que toca dinero y que NO viste:
   - D35: caja por "bolsillo" (sleeve y billetera) dentro del venue simulado.
     ¿Cierra con I3, I5 y la comparacion libro contra venue? En vivo Binance
     no separa y el diseño lo deja abierto para la Fase 5: ¿eso es una
     diferencia entre backtest y vivo que hay que declarar o resolver ahora?
   - Funding que supera el margen: excedente de la caja libre del sleeve y, si
     no alcanza, liquidacion comun (se pierde la ganancia sin realizar). Santi
     lo acepto como aproximacion pesimista. Verificá el asiento
     wallet_flow <= margin_delta <= 0 y los ejemplos.
   - D37, escalera a la baja: pesos normalizados, distancias sumadas, caidas
     sobre lo puesto, stop sobre la operacion completa, capital reservado
     desde la orden inicial, linked_entries. Recalculá la tabla (2% y 1,5,
     cinco escalones, pesos 10 / 10 / x1,5, stop 30%, a 1x, 2x, 3x y 5x) y la
     seccion "Seguridad de liquidacion": el diseño afirma que en ningun estado
     intermedio la posicion parcial se liquida antes del escalon siguiente ni
     antes del stop, que a medio llenar la liquidacion queda 2,2 a 2,8 veces
     mas lejos que el stop (no 3), y agrega una condicion que nadie pidio (en
     cada estado intermedio la liquidacion tiene que quedar mas alla del stop;
     si no, la entrada se saltea entera), que es la decision abierta A2 de
     12.4 con opciones (a), (b), (c). Auditalo con margen aislado que crece
     con cada escalon, con funding de por medio, en largo y en corto, y con
     mas de un tramo de margen si aplica. Dá tu opinion sobre (a), (b), (c).
   - DM4: una sola forma de tamaño, la formula que reserva la comision, y el
     dato nuevo risk_of_capital (lo puesto por el stop, como % del capital de
     la estrategia; en la escalera, el presupuesto entero por su stop; sin
     stop, la parte puesta entera). ¿Es coherente entre SizeDecision,
     RoundTrip y RunResult?
   - D34 y 6.4: rebalanceo en etapas (vende; en la vela siguiente compra con
     la caja real, recalculando con los precios de ese cierre y prorrateando
     si no alcanza; reintento con tope). La cota de 6.4,
     c^2 x rotacion / (1 - 2c)^2, y la formula del desfase
     -B x r/(1+r) x p_t/p_i. Recalculalas.
   - D8: tope de 30% al cargar y formula exacta al armar la orden. Un stop
     escrito justo en 30% puede dar 30,0008% despues de cuantizar al tick:
     ¿hay un rechazo espurio o un tope que se pasa?
   - D15: cuotas dentro de los eventos Deposit y Withdrawal. D11:
     VALUATION_RULES_VERSION.
   - Elecciones chicas del diseño: el precio inicial de la escalera es el
     cierre de la decision, no el fill; el stop de la escalera cierra con
     motivo sl; el apalancamiento se fija una vez antes del primer tick.
3. La redaccion propuesta de la invariante 3 (12.2) y los textos propuestos
   para F4.4 y F4.8 (12.1) en lo que tocan dinero.
4. Contradicciones internas entre las secciones 2, 3, 4, 5 y 6 en nombres de
   campos, signos y quien calcula que. Señalá donde un implementador del libro
   o del venue podria leer dos cosas distintas.

No modifiques ningun archivo ni commitees nada. No uses red. No corras la
suite. Si corrés Python para verificar cuentas, usá solo la biblioteca estandar
y escribí tus scripts en un directorio temporal fuera del repo.

Devolvé el reporte completo en tu formato habitual como mensaje final (el PM
lo transcribe textual): veredicto arriba, diciendo sin vueltas si desde el lado
contable el diseño se puede APROBAR para construir o no; REDISEÑO primero si
corresponde; BLOQUEANTE / VALE LA PENA / NO TOCAR con seccion, linea y ejemplo
numerico; la tabla "hallazgo v0.2 → estado"; y que no verificaste. Seguí tu
numeracion (bloqueantes desde B9, vale la pena desde V26, tests desde T14).
Separá lo que impide aprobar de lo que se puede arreglar durante la
construccion.
```

## Prompt del `design-reviewer`

```
Gate: design-reviewer, SEGUNDA PASADA sobre un DISEÑO antes de construir
(todavia no existe codigo del motor: no hay sr_aurum.ledger, sr_aurum.venue,
sr_aurum.domain ni sr_aurum.engine).

Mirá: docs/fases/FASE_2_DISENO.md (rama fase_2-motor, version del commit
d1cdedc; unas 7.100 lineas). Tu reporte anterior esta en
docs/reportes_agentes/design-reviewer/REPORTE_DISENO_FASE2_DISENO_v0.1.md (sin
REDISEÑO; bloqueantes B1 y B2; V1 a V14; contratos C1 a C17). Leé CLAUDE.md
completo primero (invariantes 1, 2, 3 y 6; seccion 6). Requisitos:
docs/FASES.md, "Fase 2 — Motor de backtest" y bloques F2, F3, F4. Protocolo de
frentes: docs/ORQUESTADOR_FASES.md, seccion 8. Codigo existente en el que el
diseño se apoya: src/sr_aurum/config/, src/sr_aurum/pipeline/,
src/sr_aurum/data/resample.py, src/sr_aurum/research/holdout.py,
src/sr_aurum/rules/rule_classes.py, src/sr_aurum/backtest/,
tests/test_backtest.py.

Contexto: desde tu v0.1 el documento paso por dos pasadas de un agente de
diseño. La segunda incorporo tu reporte y el v0.2 del ledger-auditor. La
tercera aplico correcciones del dueño (Santi) que SIMPLIFICAN: el tick vuelve a
una sola pasada (se sacaron unas "vueltas de seguimiento"); el rebalanceo vende
y compra en la vela siguiente; el sizing por riesgo salio de la fase (el
catalogo SIZERS quedo con una sola entrada porque vuelve mas adelante); la
escalera a la baja se configura con seis parametros, con pesos relativos y un
stop que es un stop loss sobre la operacion completa; las unidades de las
salidas se traducen una sola vez al construir la estrategia. Los hallazgos van
con prefijo: DR- los tuyos, LA- los del ledger-auditor. La seccion 13.4 trae la
tabla "hallazgo del design-reviewer → donde quedo". La parte contable la revisa
en paralelo el ledger-auditor: no la audites; mirá la estructura.

Que buscar:

1. Verificá uno por uno que tus hallazgos de v0.1 quedaron bien resueltos en el
   texto, no solo citados: B1 (posicion sin proteccion: reaccion en
   engine/orders.py, ReplaceOutcome, venue envoltorio en tests), B2 (la
   resolucion por vela base se escribe, no se infiere; que la reproduccion del
   exploratorio 1 siga siendo expresable), V1 a V14 y C1 a C17. Decí cuales
   cierran, cuales a medias y cuales no. La tabla 13.4 marca algunos como "ya
   no aplica" o "resuelto de otra forma" (DR-C7, DR-V4, DR-V10...): confirmalo
   contra el texto.
2. Lo nuevo de estructura que NO viste:
   - Modulos nuevos de engine (records.py, intents.py, cash.py, build.py,
     validate.py) y el grafo interno de engine. ¿Cierra sin ciclos? ¿Cada
     modulo se gana el lugar?
   - El tick de una sola pasada (D7, 5.2, engine/loop.py): una posicion que
     queda sin proteccion (D33) reacciona en el tick SIGUIENTE, o sea que en
     vivo puede pasar hasta una vela base sin stop (una hora con velas de 1h,
     un dia con diarias). ¿Esta declarado con honestidad? ¿La interfaz deja
     lugar para que el vivo reaccione antes (ante un evento de orden) sin tocar
     el loop ni duplicar la decision, o el diseño cierra esa puerta?
   - LoopSettings.leverage y Built.leverage: el loop llama set_leverage una vez
     antes del primer tick. ¿Orquestacion aceptable o pieza de un modo?
   - D35: caja por "bolsillo" (sleeve y billetera) dentro del venue simulado.
     Los sleeves son contabilidad del motor. ¿Esto mete un concepto del motor
     en el venue? ¿Un adaptador real de Binance, que no separa caja por sleeve,
     cumple el mismo contrato, o simulador y vivo responden distinto a la misma
     orden?
   - linked_entries en la interfaz del venue (cancelar los escalones pendientes
     cuando la posicion se cierra): ¿abstraccion correcta para spot y USD-M, o
     deberia ser una reaccion del motor como B1?
   - La escalera (D37, LadderEntry, EntryPlan, EntryPlanError): su geometria se
     rechaza al construir la estrategia (engine/axes.py), no al cargar la
     config. ¿Queda la validacion repartida de un modo que se pueda duplicar?
   - El rebalanceo por etapas (D34): quien es dueño del estado "vendi, me falta
     comprar" y donde vive la regla de recalcular y prorratear la compra.
   - SIZERS con una sola entrada y la traduccion de unidades: ¿quedo
     indireccion que sobra despues de simplificar?
3. Invariante 6: ¿sigue sin haber logica de decision fuera de lo compartido con
   vivo, y sin ramas por modo escondidas? Mirá venue/simulated.py,
   engine/backtest.py, build.py, validate.py, twin.py, cash.py.
4. La interfaz venue/base.py como definitiva: ¿un adaptador real de Binance
   spot y de USD-M la implementa sin que el loop cambie y sin decidir nada?
5. Seccion 7: 33 pasos (32 mas un 21b), siete tandas, frentes A a L. Verificá
   que ningun archivo se repite entre frentes de una misma tanda, que 7.3
   alcanza, que ningun paso usa algo que se crea despues, y que la
   transcripcion fija que pediste esta y sirve.
6. TAMAÑO. Esto importa especialmente: el documento paso de 4.590 a 7.100
   lineas en dos pasadas, la ultima de las cuales SACABA piezas. Santi pidio
   comprimirlo. La seccion 2 (decisiones) tiene 2.400 lineas, la 3 (contratos)
   2.000 y la 13 lleva siete tablas con la historia de las rondas. Decí,
   seccion por seccion, que esta repetido (lo mismo dicho en la 2, la 3, la 4,
   la 5 y la 10), que es historia y no estado vigente, que se puede sacar a un
   archivo aparte, y que NO se puede recortar porque un implementador lo
   necesita. Dá una estimacion de a cuantas lineas deberia quedar.
7. Contradicciones internas (nombres de clases, campos o modulos que cambian
   entre secciones; tests citados que no existen; pasos que crean un archivo
   que otro ya usaba).

No es revision de bugs ni de estilo de redaccion. No modifiques ningun archivo
ni commitees nada. No uses red. No corras la suite.

Devolvé el reporte completo en tu formato habitual como mensaje final (el PM
lo transcribe textual): veredicto arriba, diciendo sin vueltas si desde el lado
de la estructura el diseño se puede APROBAR para construir o no; REDISEÑO
primero si corresponde; BLOQUEANTE / VALE LA PENA / NO TOCAR con seccion y
linea, que cambiarias y que cuesta; la tabla "hallazgo v0.1 → estado"; la
seccion de tamaño del punto 6; y que no verificaste. Seguí tu numeracion
(bloqueantes desde B3, vale la pena desde V15, contratos desde C18). Separá lo
que impide aprobar de lo que se puede arreglar durante la construccion, y en lo
que impide aprobar decí antes de que paso o tanda hay que tenerlo.
```

## Lo que no se o no verifique

- La suite no corrio desde el 2026-10-09 (2076 verdes en `a4d546f`). Desde ahi
  cambiaron solo documentos y `.claude/agents/`.
- La tercera pasada del diseño no la reviso nadie mas que su autor; el PM de la
  PC la verifico por muestreo, no entera.
- Si las definiciones de `ledger-auditor` y `design-reviewer` de
  `.claude/agents/` cargan igual en la nube: si no aparecen como tipos de
  agente, usá un agente general con el contenido de su archivo como
  instrucciones, y decilo en el reporte.

## Pendiente que no es de esta sesion (para que no lo toques)

Queda para el orquestador de la PC, con Santi: comprimir el diseño
(`design-writer`), incorporar lo que encuentren estos dos gates, la decision A2
de la seccion 12.4, la aprobacion del diseño y la construccion.

## Resultado

2026-10-13, en la nube, sobre `d1cdedc`. Los dos gates corrieron como tipos de
agente propios (cargaron desde `.claude/agents/`), en paralelo y sin cortes.
El reporte del `design-reviewer` se commiteo aparte (`e091466`) mientras el
`ledger-auditor` seguia corriendo.

- `ledger-auditor` v0.3: termino. Sin REDISEÑO; no se puede aprobar todavia:
  dos bloqueantes de texto (B9, tope de 30% medido sobre el % escrito o sobre
  el nivel cuantizado; B10, escalones que quedan vivos sin posicion o sin
  proteccion). Con B9 y B10 escritos, aprobable. Opina (a) en A2, con dos
  cambios. `docs/reportes_agentes/ledger-auditor/REPORTE_LEDGER_FASE2_DISENO_v0.3.md`
- `design-reviewer` v0.2: termino. Sin REDISEÑO; no se puede aprobar todavia:
  dos bloqueantes de texto (B3, una sola regla para cancelar los escalones al
  quedar plana la posicion por cualquier causa; B4, quien decide en cada tick
  segun `Tick.closing`). Estima el diseño comprimido en 4.000 a 4.500 lineas.
  `docs/reportes_agentes/design-reviewer/REPORTE_DISENO_FASE2_DISENO_v0.2.md`
