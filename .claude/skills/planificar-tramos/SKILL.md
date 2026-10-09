---
name: planificar-tramos
description: Planifica un tramo de trabajo de sr-aurum repartido en el tiempo, separando lo que necesita a Santi (decisiones, permisos, chequeo frecuente) de lo que puede correr sin el (construccion con plan aprobado, computo largo, integracion), con duraciones estimadas, consumo de uso y despertares programados. Usar SIEMPRE que Santi pida "planificar los proximos pasos con tiempos", "que siga mientras duermo", "que pare y retome a tal hora", "organizar horarios", "dejarlo corriendo de noche", o cuando un paso va a tardar horas o el uso de la sesion esta por agotarse.
---

# Planificar tramos supervisados y desatendidos

Nacio en la sesion de nube del 2026-10-07/08 (9e, tanda 2 y calibracion 11c).
Funciono asi: Santi autorizo de corrido con frenos fijos, el PM paralelizo
agentes, y antes de que Santi se fuera a dormir dejo el computo largo corriendo
y un despertar programado para cerrar despues del reset de uso. Esto es lo que
hay que repetir y mejorar.

## 1. El mensaje de arranque (lo escribe Santi; el PM se lo pide si falta)

- **Permisos explicitos**: instalar del lock, push a que rama y en que momento.
- **Hasta donde de corrido**: que pasos o tandas, y los frenos que no se saltean
  (BLOQUEANTE, REDISEÑO, una decision abierta, el holdout, y donde frena siempre:
  por ejemplo despues del 11c).
- **Decisiones ya tomadas** que el PM no vuelve a preguntar.

## 2. Clasificar cada paso

| Tipo | Que es | Cuando se hace |
|---|---|---|
| **Supervisado** | Una decision de Santi; algo que toca el holdout, dinero o datos de su PC; push sin permiso; una consulta de un agente que cambia el pre-registro o un contrato | Con Santi presente. Se agrupan: varias decisiones juntas, con opciones y recomendacion |
| **Desatendido** | Construccion con plan aprobado; gates sin BLOQUEANTE; integracion con suite verde; computo largo (calibraciones, barridos sinteticos) | Cuando sea, incluso de noche |
| **De reloj** | Computo que corre solo, sin modelos | Ideal de noche: no consume uso |

Una pregunta que aparece a mitad de un tramo desatendido no se resuelve: se
anota (en un `DECISIONES_*.md`) y lo demas sigue.

## 3. Estimar tiempo y uso antes de lanzar

- **Medir antes de comprometer.** Un camino, una corrida o un archivo primero;
  despues se extrapola. Todo agente de computo largo lleva un tope en el prompt
  ("si el total pasa de ~3 h, no lo corras: frena y reporta la estimacion con
  opciones").
- **Uso del plan (ventana de 5 h)**: lo consumen los modelos (PM y agentes:
  leer, pensar, escribir), NO la CPU del contenedor. Un proceso de Python en
  segundo plano no gasta uso mientras corre; gasta cuando un agente se despierta
  a leer su salida.
- Referencias de esta sesion (2026-10-07/08): agentes implementadores de 3 a 25
  min; gate de diseño ~5 min; suite completa ~35 s con `-n 4`; calibracion 11c
  ~2 h 50 min de CPU con 4 procesos (400 caminos, ~180 corridas por camino);
  ~40 USD de uso en 1 h 45 min con 9 agentes (Opus casi todo).

## 4. Armar el calendario

Una tabla en el plan del tramo, antes de lanzar nada:

| Paso | Quien | Tipo | Duracion estimada | Uso estimado | Freno / condicion |
|---|---|---|---|---|---|

Reglas:
- Lo supervisado va cuando Santi esta; lo de reloj, cuando no esta.
- Antes de que Santi se vaya: dejar lanzado el computo largo, **pushear todo lo
  verificado**, y programar el despertar.
- Las decisiones que salgan de la noche se juntan para la mañana, en un archivo.

## 5. Despertares programados

- `send_later` (servidor `claude-code-remote`) con hora UTC (Buenos Aires es
  UTC-3) **despues** del reset de uso, con margen (por ejemplo +10 min).
- El mensaje es **autocontenido**: que mirar primero, que hacer si termino, si
  quedo a medias o si se perdio todo, y donde frenar. Se escribe como si quien
  lo lee no recordara nada.
- El despertar vive fuera del contenedor: llega aunque el contenedor se
  recicle. Lo que vive DENTRO del contenedor (archivos sin pushear, `/tmp`, el
  scratchpad, procesos) puede perderse si la nube lo recicla por inactividad.

## 6. Riesgos aprendidos

- **Un agente que se queda sin uso muere, pero su proceso en segundo plano
  sigue** (2026-10-08: K se corto por el limite y la calibracion siguio). El
  script tiene que escribir su propia salida final, sin depender del agente.
- **Un reinicio de la maquina mata los procesos largos** (2026-10-08, 04:16 UTC:
  la calibracion murio en 348 de 400 caminos; el disco sobrevivio). Todo computo
  de horas guarda su resultado a medida que avanza (uno por camino, por corrida)
  y tiene una opcion para retomar (`--reanudar`): asi se completo en 20 min en
  vez de repetir 3 h. El despertar programado revisa primero si el proceso sigue
  vivo y, si no, retoma desde lo guardado.
- **Lo no pusheado se pierde si el contenedor se recicla.** Antes de dormir, push
  de todo lo verificado; si hay trabajo a medias valioso, pedir permiso para una
  rama de respaldo.
- **Los worktrees que crea la herramienta de agentes arrancan en `main`**: cada
  agente se pone primero en la punta de la rama de trabajo (o el PM crea los
  worktrees con `git worktree add` desde esa punta y le da la ruta).
- **Con worktrees en `.claude/worktrees`**, `ruff` se corre con
  `--exclude .claude/worktrees`.
- **Un reinicio del proceso del PM pierde los reportes de agentes en vuelo**:
  el PM verifica el trabajo contra el worktree (commits, diff, tests) en vez de
  esperar el reporte.
- **Explicarle a Santi en criollo y con un ejemplo** cuando una pregunta es
  tecnica: si no la entiende, no la puede decidir.

## 7. Al cerrar el tramo

Reporte corto (tabla de pasos, commits, que lo cubre), lo que tiene que decidir,
relevo actualizado (`relevo-orquestador`) y push. Despues de un tramo
desatendido, el primer mensaje de la mañana es: que se hizo, que fallo, que
espera su decision.
