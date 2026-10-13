Actuá como PM (orquestador) del proyecto `sr-aurum` siguiendo
`docs/ORQUESTADOR_FASES.md`. Leelo completo, y leé `CLAUDE.md` completo antes
de hacer nada: es la ley del proyecto.

El trabajo es **cerrar el diseño de la Fase 2, el motor de backtest**
(`docs/fases/FASE_2_DISENO.md`, sin aprobar): una pasada del `design-writer`
que corrija lo que encontraron los gates y **comprima** el documento, una
confirmacion de los dos gates, y llevarle el resultado a Santi para que apruebe.
**No se construye nada hasta que Santi apruebe.**

Relevo escrito el 2026-10-13 desde la PC de Santi, rama `fase_2-motor`. El chat
de la PC llego al limite de su contexto: **este relevo es completo, no una
tarea suelta.** Santi quiere trabajar desde la nube y no depender de la PC.

**Este archivo no da permisos.** Push e instalar los autoriza Santi en su
mensaje del chat, cada vez.

## Pasada en pausa (2026-10-13, 22:40, pausa pedida por Santi)

La pasada del `design-writer` (paso 2 de "Que hacer") quedo a medias, en un
punto limpio, y se commiteo como borrador con OK de Santi. Estado:

- `FASE_2_DISENO.md`: 7146 -> 6432 lineas. **Correcciones completas:** las
  cinco decisiones de la nota del PM (la nota ya salio), LA-B9, B10, V26 a
  V37, T14 a T20; DR-B3, B4, V15 a V25, C18 a C27 (DR-C28 "ya no aplica").
  Trazabilidad en `FASE_2_HISTORIAL.md` (411 lineas) §3.2 y §3.3. Textos
  propuestos en `FASE_2_CORRECCIONES_DOCS.md` (190 lineas).
- **Incompletos, por decision del agente (elevar a Santi):** LA-V28 parcial
  (bolsillos por vela solo en `run_checked`; en `run`, al final); DR-B4 sin
  `closing` en `DecisionContext` y con `due` filtrado; DR-V23 parte 3 (pata
  adversa del `EntryPlan`) no incorporada.
- **[SANTI] marcado:** uno solo, seccion 12 "A2": mecanismo para dos sleeves
  en una billetera en vivo (a: LIMIT IOC con tope de precio, recomendado;
  b: prohibirlo hasta la Fase 5; c: subcuentas). Es para antes de la Fase 4.
- **Compresion: la meta 4000-4500 no da.** Segun el agente, lo protegido
  (firmas de §3 ~1361 lineas, tablas de §2, 4.2, 4.4, 5.2, 6.3, 6.4, 7.1-7.4,
  8.3, tabla de 11) no lo permite. **Santi (2026-10-13, 22:39): acepta que
  quede en 5600 a 5900 lineas; no se recorta nada protegido para llegar a un
  numero; la meta era sacar la historia y que cada regla se diga una sola vez;
  no se lanza otra pasada para comprimir mas.**
- **Lo que pidio Santi para retomar (2026-10-13, 22:39):** cerrar la pasada
  (relectura completa y cruces); completar lo que quedo a medias (LA-V28,
  DR-B4 y DR-V23 parte 3); despues los dos auditores acotados a lo que
  cambio, y el `design-reviewer` dice que repeticiones quedaron, sin exigir
  una cifra. Las decisiones chicas del diseñador se le llevan junto con los
  reportes de los gates.
- **Decisiones de diseño del agente que Santi no vio** (elevar con el reporte
  final): orden en un salto de apertura (escalones, liquidacion, stop); limit
  llenado por salto = taker; `due` filtrado por estrategia (en vivo, una salida
  sin proteccion de una estrategia diaria espera su cierre base, coherente con
  D33); etiqueta de NavRow = tick menos la menor duracion base; carteras solo
  spot; "queda flat o da vuelta" cuenta como flat; `superseded_by_exit`;
  ExitState derivado de la lista confirmada; `RebalanceBuy.budget`; retiros
  programados a la Fase 5; columna Paso en 6.1; items de §10 cubiertos por un
  test, fuera.
- **Falta para cerrar la pasada:** relectura completa de corrido; cruces:
  ningun paso usa un archivo que se crea despues, ningun archivo repetido
  entre frentes de una tanda (7.2), contratos de 7.3 nombran cosas que
  existen, columnas de tablas consistentes, y la cita a "paso 0" (7.1 va de 1
  a 32 mas 21b); reporte final con los 9 puntos. Ya hechos: todo test citado existe en 6.1, toda decision
  citada esta definida, sin referencias a 12.x / 13.2-13.7 / 4.6, busqueda de
  restos limpia, sin tildes, bloques balanceados.
- **Convenciones que adopto:** trazabilidad solo en HISTORIAL con prefijos
  `LA-`/`DR-`; en CORRECCIONES "Correccion N" es la fila N; 6.1 tiene cuatro
  columnas (Test, Paso, Propiedad, Falla); seccion 4 va de 4.1 a 4.5 (4.5 es
  el schema YAML); §10 tiene items 1 a 17.
- Para retomar: lanzar un `design-writer` nuevo con este bloque y la tarea
  "cerrar la pasada" (no rehacerla). Despues sigue el paso 3 de "Que hacer".

## Estado al arrancar (verificalo vos)

```bash
git branch --show-current     # fase_2-motor
git log --oneline -8
git status --short            # limpio
wc -l docs/fases/FASE_2_DISENO.md   # unas 7.150 lineas
```

- El diseño paso por tres pasadas de un agente de diseño y por tres rondas de
  gates. Todos los reportes estan en `docs/reportes_agentes/`:
  `ledger-auditor` v0.1, v0.2 y **v0.3**; `design-reviewer` v0.1 y **v0.2**.
- Los dos ultimos (2026-10-13) dicen lo mismo: **sin REDISEÑO, todavia no se
  aprueba, y lo que falta es texto.** Bloqueantes: LA-B9, LA-B10, DR-B3, DR-B4.
- El encabezado del diseño tiene una nota del PM con las decisiones de Santi
  del 2026-10-13 que todavia no estan en el cuerpo.
- No hay `data/` en la nube. No hace falta: en este tramo solo cambian
  documentos. La suite (2076 verdes en `a4d546f`) no se toca.

## Que leer antes de hacer nada

1. El encabezado de `docs/fases/FASE_2_DISENO.md` (las primeras 110 lineas) y
   sus secciones 7 y 12.4. No hace falta que leas las 7.000 lineas: las lee el
   `design-writer`.
2. `REPORTE_LEDGER_FASE2_DISENO_v0.3.md`: veredicto, B9, B10 y V31.
3. `REPORTE_DISENO_FASE2_DISENO_v0.2.md`: veredicto, B3, B4 y la seccion
   "Tamaño (punto 6)", que es el plan de compresion.
4. `.claude/agents/design-writer.md`: las reglas que ya trae ese agente.

## Decisiones ya tomadas por Santi (no las vuelvas a preguntar)

Estan en el cuerpo del diseño (seccion 2) y listadas en 13.5 a 13.7. Las que
mas idas y vueltas tuvieron, para que no revivas una version vieja:

- **Stop loss** = % de la plata puesta en esa operacion que se acepta perder
  por movimiento del precio. Con apalancamiento es obligatorio; sin
  apalancamiento, opcional y sin tope. Tope **fijo**: no se explora mas alla.
- **Tope: 30% escrito, 31% tolerado** (2026-10-13). La estrategia escribe a lo
  sumo 30%; al llevar el nivel al tick se tolera hasta 31% de perdida por
  precio; por encima, esa entrada se saltea. La formula exacta de D8 sigue
  detras. Antes fue "un tercio"; ya no.
- **Unidades:** sobre lo puesto van stop, take profit, escalones de ganancia,
  activacion del trailing, caidas y stop de la escalera a la baja. Sobre el
  precio, solo la distancia del trailing y la del trinquete.
- **Una sola forma de escribir el tamaño** (parte del capital de la estrategia,
  apalancamiento, stop). El sizing por riesgo salio de la fase; el motor
  informa el riesgo por operacion.
- **Escalera a la baja:** seis parametros al estilo de los bots de DCA de
  Binance; pesos relativos dentro de una operacion; caidas sumadas desde la
  orden inicial; el 30% se mide sobre la operacion completa. A medio llenar
  (A2): opcion (a) con los dos cambios de LA-V31. Principio: el stop nunca
  queda despues de la liquidacion.
- **Los escalones pendientes se cancelan cuando la posicion se cierra, por
  cualquier causa** (2026-10-13).
- **Rebalanceo:** vende, y en la vela siguiente compra con la caja real. Sin
  inmediatez; el tick tiene una sola pasada.
- **B y C** (piso fijo y escalones de ganancia) se manejan al cierre de la vela
  base. Un segundo reloj del motor quedo fuera de alcance.
- **Comisiones:** la tabla real de Santi, con y sin BNB; BNB aproximado en
  backtest y fiel en vivo; moneda de la cuenta USDT.
- **Nombres:** "compra periodica" (aportar y mantener) y "escalera a la baja"
  (agrandar una posicion en perdida). No se dice DCA.

## Decisiones abiertas

- Ninguna que frene este tramo.
- Para antes de la Fase 4 (no ahora): que se hace en vivo con dos sleeves en
  una misma billetera (LA-V28, DR-V22). Hoy solo se declara.
- Al final: la aprobacion del diseño y de los textos propuestos para
  `FASES.md`, `CLAUDE.md` y `ROADMAP.md`.

## Que hacer, en orden

1. Verificá el estado.
2. Lanzá **`design-writer`** (trae sus reglas; pasale solo esto):
   - Archivo: `docs/fases/FASE_2_DISENO.md`. Tarea: **pasada de correccion y
     compresion.**
   - Decisiones a incorporar: las de la nota del PM del encabezado
     (2026-10-13). Despues se saca la nota.
   - Reportes a incorporar: `ledger-auditor` v0.3 entero (B9, B10, V26 a V37,
     T14 a T20, y los tres "a medias" V13, V18, V19) y `design-reviewer` v0.2
     entero (B3, B4, V15 a V25, C18 en adelante). LA-B10 y DR-B3 son el mismo
     problema: una sola regla, en el venue.
   - Compresion: el plan de la seccion "Tamaño" del `design-reviewer` v0.2,
     seccion por seccion. Objetivo 4.000 a 4.500 lineas; no bajar de 3.800.
     **Mover y borrar repeticiones, no reescribir contratos.** Cada regla vive
     en un solo lugar y los demas la citan por su codigo.
   - Excepcion a "un solo archivo": puede crear
     `docs/fases/FASE_2_HISTORIAL.md` (la historia de las rondas: 13.2 a 13.7 y
     lo historico del encabezado) y
     `docs/fases/FASE_2_CORRECCIONES_DOCS.md` (los textos propuestos de la
     seccion 12). En el diseño queda 13.1 y 12.4.
   - Orden dentro de la pasada: primero las correcciones, despues la
     compresion.
   - No se puede recortar: firmas de la seccion 3, tabla de DM1, tablas y
     reglas de D7, formula y tramos de D8, formulas y tabla de la escalera de
     D37, 4.2 entera, 4.5, 5.2, 6.3, 6.4, 7.1 a 7.4, 8.3, tabla de la 11.
   - Pedile en el reporte una tabla "que movi y adonde" y la lista de lo que
     borro por repetido, con el lugar donde quedo dicho.
3. **Verificá vos** el resultado contra las decisiones de arriba: que cada una
   siga en el documento, que no queden tildes ni restos de la nota, y que las
   firmas de la seccion 3 no hayan cambiado salvo donde un hallazgo lo pedia
   (`git diff` sobre los bloques de codigo).
4. Commit del diseño comprimido y de los dos archivos nuevos (`docs: diseño de
   la Fase 2, pasada de correccion y compresion (sin aprobar)`), y push si
   Santi lo autorizo. Los gates leen del repo.
5. Lanzá los dos gates **en paralelo**, con el modelo mas capaz, como
   **confirmacion acotada**:
   - `ledger-auditor`: que B9 y B10 quedaron resueltos; que V26 a V37 y los
     tres "a medias" estan o tienen paso asignado; y que la compresion no
     toco 4.2, DM1, D8 ni D37 (comparando contra `d1cdedc`). Veredicto: se
     puede aprobar para construir, si o no.
   - `design-reviewer`: que B3 y B4 quedaron resueltos; C18 en adelante; que
     la compresion no perdio contratos, tests ni pasos y no dejo dos lugares
     que digan cosas distintas; y si el documento quedo implementable.
     Veredicto: se puede aprobar para construir, si o no.
   - Deciles que miren el diff contra `d1cdedc` y las secciones tocadas, no
     las 7.000 lineas de nuevo.
6. Transcribí sus reportes textuales a `docs/reportes_agentes/`
   (`REPORTE_LEDGER_FASE2_DISENO_v0.4.md` y
   `REPORTE_DISENO_FASE2_DISENO_v0.3.md`), commit y push.
7. Reportale a Santi y **frená**. La aprobacion es suya.
8. Actualizá este archivo con el estado nuevo y commitealo.

Si Santi aprueba: commit "diseño de la Fase 2 aprobado", aplicar las
correcciones de `FASE_2_CORRECCIONES_DOCS.md` que el apruebe, y recien ahi la
construccion segun la seccion 7 del diseño y `ORQUESTADOR_FASES.md` seccion 8,
con `step-implementer`. Eso es otro tramo: pedile el OK antes.

## Donde frenar

- Un gate con REDISEÑO o con un bloqueante nuevo: no lances otra pasada por tu
  cuenta; llevaselo a Santi.
- El `design-writer` marca algo `[SANTI]` o dice que una decision no se puede
  implementar como esta dicha.
- La compresion pierde algo de la lista "no se puede recortar".
- Push, instalar, PR, merge: con OK explicito. El holdout no se toca.
- Un agente se corta por limite de uso: relanzalo una vez; si se corta de
  nuevo, commiteá lo que haya, decilo y frená.

## Como trabajamos

- A Santi, en criollo y corto: que se hizo, por que, que tiene que decidir.
  Separá "lo que tenes que decidir" de "para que sepas". Con ejemplos de
  numeros cuando la pregunta es tecnica: si no la entiende, no la puede
  decidir. Contesta por tema; si dice "lo vemos mas adelante", volve a traerlo
  cuando cierre el tema en curso.
- Una decision de Santi no vive solo en el chat: va al diseño.
- El PM no diseña: los cambios al diseño los hace `design-writer`; el PM
  verifica y eleva. Los gates revisan; no se les pide que arreglen.
- Sin plazos ni recortes de alcance por fecha.
- Modelo: el mas capaz para `design-writer` y para los gates. Decí en el
  reporte que uso cada uno.
- En la nube, lo que no se pushea se pierde.

## Lo que no se o no verifique

- La tercera pasada del diseño y los reportes v0.3 y v0.2 no los verifico nadie
  linea por linea desde el PM: se leyeron veredicto, bloqueantes y las
  secciones que tocan decisiones de Santi.
- La suite no corrio desde el 2026-10-09; desde ahi cambiaron solo documentos
  y `.claude/agents/`.
- Tareas que solo se pueden hacer en la PC de Santi, mas adelante, durante la
  construccion: las fotos de `exchangeInfo`, la transcripcion de los tramos de
  margen (el archivo fuente esta en `data/referencia/`, fuera de git), el
  recorte del PSAR lento, la reproduccion contra el registro real del
  exploratorio 1 y la instalacion de `quantstats` en un entorno aparte.
- Las corridas del research (Fase 3) necesitan `data/`, que no esta en git:
  son de la PC.
