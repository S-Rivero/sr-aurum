Actuá como PM (orquestador) del proyecto `sr-aurum` siguiendo
`docs/ORQUESTADOR_FASES.md`. Leelo completo, y leé `CLAUDE.md` completo antes
de hacer nada: es la ley del proyecto.

El trabajo ahora es **refinar con Santi y cerrar el diseño de la Fase M, el
motor** (`docs/fases/FASE_M_DISENO.md`, escrito y sin aprobar). Recién con el
diseño aprobado se construye. El exploratorio 1 está cerrado.

Relevo escrito el 2026-10-09 desde la nube, con HEAD `5a8eedd` en la rama
`ccr-6dd30829-4t6d1r` (más el commit de este archivo). Sirve para un
orquestador en la PC de Santi o en la nube.

**Este archivo no da permisos.** Push, PR, merge, instalar y bajar archivos los
autoriza Santi en el chat, cada vez.

## Estado al arrancar (verificalo vos, no confíes en esto a ciegas)

- La rama de la nube `ccr-6dd30829-4t6d1r` es `exploratorio-post_fase_1`
  (`9168f68`) más 5 commits de docs, en línea recta
  (`git log --oneline origin/exploratorio-post_fase_1..origin/ccr-6dd30829-4t6d1r`):
  `45825b0` cierre del exploratorio 1 (reporte v0.2 del `strategy-validator`,
  aprobado con pendientes, ya aplicados), `b968a1e` y `aa5c578` propuesta del
  exploratorio 2 (borradores), `d70adb1` orden nuevo del roadmap y Fase M en
  `FASES.md`, `5a8eedd` diseño de la Fase M (borrador).
- `exploratorio-post_fase_1` tiene 93 commits sobre `main`, sin mergear.
- **Santi hace los merges desde su PC**: trae los commits de la nube a
  `exploratorio-post_fase_1` (`git merge --ff-only origin/ccr-6dd30829-4t6d1r`
  si su PC no tiene commits propios sin subir), PR a `main`, CI, merge
  `--no-ff`, y rama nueva desde `main` para el motor (propuesta:
  `fase_m-motor`). Preguntale en qué punto de eso está.
- Suite: **no se corrió en esta sesión de nube** (solo cambiaron docs desde
  `9168f68`). Última cifra conocida: 2076 verdes al cerrar el exploratorio
  (`CLAUDE.md`, sección 2). Corréla en la PC antes de tocar nada.
- Los dos cierres del exploratorio (el de la PC, `cf15ca1` y `71c91b2`, y el
  de la nube) ya están juntos en la rama de la nube, con un merge. Hubo dos
  segundas pasadas del validador sobre el mismo commit: la oficial es la v0.2
  (PC); la de la nube quedó como v0.2b.
- Sin agentes corriendo ni reportes de gates sin transcribir.

## Qué leer antes de hacer nada

1. `docs/FASES.md`: el bloque "Orden vigente" del principio y la sección
   "Fase M — Motor (2a + 3a + 4)" entera (requerimientos FM.1 a FM.10, qué
   entra de las Fases 2, 3 y 4 y qué se difiere).
2. `docs/fases/FASE_M_DISENO.md`: sección 2 (decisiones; las `[SANTI]` son
   DM1, D13 y D18), 7 (25 pasos, carriles en paralelo y gates), 8.2
   (velocidad), 11 (`[VERIFICAR]`) y 12 (nueve correcciones propuestas a
   `FASES.md`).
3. `docs/research/PROPUESTA_EXPLORATORIO_2.md`: la nota de arriba. Ya no es un
   plan propio: es insumo del research que viene después del motor.
4. `docs/research/RESULTADO_EXPLORATORIO.md`, secciones 1 y 8 (el cierre).

## Decisiones ya tomadas por Santi (no las vuelvas a preguntar)

Las que cambiaron, con su motivo (vas a encontrar la versión vieja en commits
y documentos):

- **Orden del roadmap:** Datos → Motor (Fase M) → Research → solo si algo
  gana plata: Binance (2b), ledger persistente (3b), vivo y canario. El
  canario ya no corre en paralelo al research. Motivo: no construir la conexión
  al exchange para una estrategia que no existe, y no hacer un tercer motor
  provisorio.
- **No hay "exploratorio 2" aparte.** El research se hace una sola vez, con el
  motor definitivo. Reproducir el exploratorio 1 con el motor nuevo es la
  prueba de que calcula bien, no otro exploratorio.
- **Sin tope de caída ni sleeves en el research:** cada estrategia se reporta
  con su retorno y su caída. Los topes del roadmap (30% y 50%) siguen valiendo
  para operar.
- **Take profit en porcentaje y apalancamiento entran** (en el exploratorio 1
  estaban afuera). Las salidas combinadas de Santi están en FM.1.
- **Reserva de liquidez: 20% en dos tramos de 10%** (el segundo por si sigue
  cayendo); se repone al rebalancear.
- **Aportes:** monto inicial más incrementos periódicos.
- **Resultados partidos por período y por régimen**, para que un tramo
  excepcional (el trade del oro de 1976 a 1980) no domine.
- **Holdout (desde 2023-10-01):** se usa en el research como prueba
  definitiva, una sola vez, "como si no lo conociéramos" (Santi).
- **Si el proyecto se cae lo decide Santi** con el resultado del research.
- **Dinero en `Decimal`** en el motor (invariante 2 sin excepción); `float`
  solo para indicadores, señales y métricas que no son dinero. Precisión por
  activo (no es lo mismo 0,00002 BTC que 0,00002 USDT).

## Decisiones abiertas (de Santi: presentalas con opciones y frená)

1. **DM1, cuantización:** `Decimal` con `quantize` por activo (recomendado) o
   enteros en unidad mínima. Es decisión abierta de `CLAUDE.md` §10. El paso 1
   de construcción la necesita.
2. **D18:** las dos interpretaciones de sus salidas combinadas (el stop sube al
   TP desde la vela siguiente; señal con ganancia → stop un poco debajo del
   cierre, que solo sube). Explicáselas con un ejemplo de precios.
3. **D13:** tabla de comisiones vigente (decisión abierta de `CLAUDE.md`).
   Mientras tanto, los costos del exploratorio 1.
4. **Las nueve correcciones a `FASES.md`** (sección 12 del diseño). Las de
   fondo: apalancamiento fijo solo como medición; la invariante 3 con aportes;
   la reproducción del exploratorio 1 en CI con datos sintéticos y una vez con
   datos reales; una estrategia por instrumento y cuenta.
5. Si quiere una revisión del `design-reviewer` sobre el diseño antes de
   aprobarlo.
6. Tareas manuales suyas (pasos 23 y 24): foto de `exchangeInfo` con `curl`,
   tabla de margen de mantenimiento a mano, y la reproducción contra el
   registro real.

## Qué hacer, en orden

1. Confirmá con Santi el estado de los merges y de la rama nueva; corré la
   suite y `ruff` en la PC (con worktrees: `--exclude .claude/worktrees`).
2. Repasá el diseño con Santi decisión por decisión (la lista de arriba). Las
   correcciones que pida van al documento de diseño, no al chat.
3. Cuando lo apruebe: commit "diseño de la Fase M aprobado" en la rama del
   motor, y lo que el diseño diga de `FASES.md` y `CLAUDE.md`.
4. Recién ahí, la construcción según `ORQUESTADOR_FASES.md` y la sección 7 del
   diseño (paso 1 primero; los carriles en paralelo después).

## Dónde frenar

- Cualquier decisión `[SANTI]` del diseño, y cualquier cambio de invariante.
- Push, PR, merge, instalar algo fuera del lock, bajar archivos: con OK
  explícito.
- **El holdout no se toca** hasta el research, y una sola vez.
- Un gate con REDISEÑO o BLOQUEANTE.

## Cómo trabajamos

- A Santi, en criollo y corto: qué se hizo, por qué, qué tiene que decidir.
  Separá "lo que tenés que decidir" de "para que sepas". El detalle largo, a un
  archivo. Cuando pregunta si una idea suya está bien, quiere crítica
  objetiva. Sin plazos ni recortes de alcance por fecha.
- Un plan se commitea una vez, cuando lo aprueba.
- El PM no diseña: los cambios grandes al diseño los hace un agente de diseño
  con `docs/PLANTILLA_DISENO_FASE.md`; el PM verifica y eleva.
- Agentes implementadores: cada uno en su worktree, `PYTHONPATH` a su `src`,
  solo los tests de su frente, sin red ni instalar, un commit por paso, una
  carpeta temporal propia. El PM corre la suite completa al integrar, una a la
  vez, y verifica a mano.
- Gates por nombre, diciéndoles qué mirar; sus reportes van textuales a
  `docs/reportes_agentes/<agente>/`.

## Lo que no sé o no verifiqué

- La suite no corrió en esta sesión (cambios solo de docs).
- El diseño tiene `[VERIFICAR]` sobre datos de Binance (pasos de cantidad,
  nocional mínimo histórico, márgenes de mantenimiento): sección 11.
- Si la PC de Santi tiene commits locales sin subir sobre
  `exploratorio-post_fase_1`.
