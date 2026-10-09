---
name: relevo-orquestador
description: Escribe el prompt de relevo para que un orquestador (PM) nuevo siga el trabajo de sr-aurum en otro chat sin perder nada. Usar SIEMPRE que Santi pida "el prompt de relevo", "un prompt para el siguiente orquestador", "pasar esto a otro chat", "delegar a otro orquestador", "seguir en un chat nuevo", o cuando diga que el chat tiene mucho contexto y quiere continuar en otro. Tambien al llegar a un corte natural del protocolo (plan aprobado, fin de una tanda, antes de las corridas) si Santi pidio relevar ahi. Deja el archivo PROMPT_RELEVO.md en la raiz del repo, local y sin commitear.
---

# Relevo de orquestador

El chat que orquesta acumula historia: decisiones que cambiaron, versiones
viejas de un plan, idas y vueltas. Para dirigir bien solo hace falta el estado
vigente y las reglas. Un relevo pasa eso, y nada mas, a un chat nuevo.

El orquestador nuevo arranca con contexto limpio. Va a tener `CLAUDE.md`, la
memoria del proyecto (si corre en esta misma maquina) y lo que diga tu prompt.
**Todo lo que solo exista en esta conversacion se pierde si no lo escribis.**
Ese es el trabajo: encontrar lo que vive solo aca y dejarlo en un lugar que
sobreviva.

## Antes de escribir

Hace estas cuatro cosas en orden. Las tres primeras son la diferencia entre un
relevo que sirve y uno que hace repetir trabajo.

### 1. Verifica el estado real del repo

No lo escribas de memoria: corré los comandos y copia lo que dan.

```bash
git branch --show-current
git log --oneline -8
git status --short
```

Anota: rama, HEAD, que esta commiteado y sin push, que esta en disco sin
commitear y que esta sin trackear. Para cada archivo sin commitear deci si
Santi ya lo aprobo o si esta esperando su OK: el orquestador nuevo no puede
adivinarlo y commitear algo sin aprobar es un error dificil de ver.

Si la suite corrio en esta sesion, deci cuando y como dio. No la corras solo
para el relevo salvo que Santi lo pida.

### 2. Cerra lo que esta en el aire

- **Agentes en segundo plano:** un chat nuevo no puede retomarlos. Si hay uno
  corriendo, espera a que termine y verifica su resultado, o deci explicito que
  quedo a medias y que hay que relanzarlo (con el prompt que usaste, resumido).
- **Reportes de gates:** un reporte que solo esta en la conversacion se
  transcribe a `docs/reportes_agentes/<agente>/` antes del relevo.
- **Decisiones de Santi que no estan en ningun documento:** el prompt de relevo
  no puede ser el unico lugar donde vive una decision, porque es local y se
  pisa en el relevo siguiente. Si el documento de diseño esta en edicion,
  escribila ahi; si no, decile a Santi que queda solo en el prompt y por que.

### 3. Separa lo vigente de lo que cambio

Repasa la conversacion buscando decisiones que se dieron vuelta. Son el mayor
riesgo del relevo: el orquestador nuevo va a leer commits y documentos viejos,
va a encontrar la idea descartada y puede revivirla de buena fe.

Para cada una, una linea: que quedo y por que. Ejemplo real de este proyecto:
"El apalancamiento sale del exploratorio y pasa a la Fase 6: con velas de 1h no
se puede probar scalping, y el stop es porcentual a la posicion, asi que
apalancar cambia los trades."

### 4. Actualiza la memoria del proyecto

El archivo de estado de la memoria tiene que coincidir con lo que vas a
escribir. Si el relevo y la memoria dicen cosas distintas, el orquestador nuevo
no sabe a cual creerle.

## Que lleva el prompt

Escribilo dirigido al orquestador nuevo, en segunda persona, en el español del
proyecto. Esta estructura es la de `PROMPT_EXPLORATORIO.md`, que ya se uso para
arrancar un orquestador y funciono:

```markdown
Actua como PM (orquestador) del proyecto `sr-aurum` siguiendo
`docs/ORQUESTADOR_FASES.md`. Leelo completo, y lee `CLAUDE.md` completo antes
de hacer nada. <Una o dos lineas: que trabajo es y en que punto esta.>

Relevo escrito el <fecha>, con HEAD `<hash>`.

## Estado al arrancar (verificalo vos, no confies en esto a ciegas)
<Rama, HEAD, commits sin push, archivos sin commitear y si estan aprobados,
suite. Cada dato con el comando que lo confirma.>

## Que leer antes de hacer nada
<Lista corta y ordenada: el diseño vigente con sus secciones clave, el
protocolo, el ultimo reporte de cada gate que aplique.>

## Decisiones ya tomadas por Santi (no las vuelvas a preguntar)
<Apunta al documento y seccion donde estan. Aca solo las que no se deducen
facil de ahi, y las que cambiaron (punto 3), cada una con su motivo.>

## Decisiones abiertas (son de Santi: presentalas con opciones y frena)
<Las que hay, o "ninguna hasta <el proximo punto de decision>".>

## Que hacer, en orden
<El proximo paso concreto primero. Despues los siguientes, hasta el proximo
corte. Que necesita el OK de Santi y que no.>

## Donde frenar
<Los casos del protocolo que aplican a este tramo, mas los propios del
trabajo: holdout, push, descargas, calibracion, lo que sea.>

## Como trabajamos
<Lo que no es obvio del protocolo: como reportarle a Santi, CPU, reglas para
los agentes implementadores. Corto: la memoria del proyecto ya lo tiene.>

## Lo que no se o no verifique
<Honesto. Lo que quedo sin comprobar, con el por que.>
```

## Criterios

- **Apunta, no copies.** El plan y el protocolo son la fuente de verdad. El
  prompt dice donde mirar y que seccion importa. Una copia de una tabla del plan
  queda vieja en la primera correccion y nadie se entera.
- **Solo el presente.** Nada de como se llego a una decision, salvo el motivo
  de una linea de las que cambiaron. La historia esta en git y en los reportes.
- **Todo dato de estado se puede comprobar.** Si escribis "la tanda 0 esta
  integrada", al lado va el rango de commits. Por eso la primera seccion le pide
  al orquestador nuevo que verifique.
- **Nada de datos sellados.** Ni precios, ni retornos, ni resultados posteriores
  al corte del holdout. Tampoco secretos. El prompt es un archivo suelto en la
  raiz del repo.
- **Corto.** Entre 60 y 140 lineas. Si pasa de ahi, casi seguro esta copiando
  algo que ya esta en un documento.
- **Lo repetido en la memoria, igual va si es critico.** La memoria no viaja a
  otra maquina. Las tres o cuatro reglas que mas duelen si se olvidan (como
  reportar, permiso explicito para push y descargas, limite de CPU, no tocar el
  holdout) se repiten en una linea cada una.

## Donde se guarda

`PROMPT_RELEVO.md`, en la raiz del repo. Local: no se commitea ni se stagea
nunca (los `PROMPT_*.md` de la raiz son de Santi y quedan fuera de git). Esta
en `.gitignore` a proposito: el runner del exploratorio se niega a correr con
cualquier archivo sin trackear, y un relevo suelto lo frenaba. Si aparece otro
`PROMPT_*.md` sin trackear en la raiz, avisale a Santi antes de una corrida.

Si ya existe uno, leelo antes de pisarlo: puede tener algo que seguia pendiente
y que esta conversacion no menciono. Lo que siga vigente pasa al nuevo; despues
se sobrescribe. Un solo archivo a proposito: un relevo viejo es justo el tipo de
documento con decisiones vencidas que este skill existe para evitar.

## Relevo a una sesion de nube

Cuando el orquestador que sigue corre en la nube (Santi lo arranca desde el
celular, sin la PC), cambian tres cosas, y el prompt tiene que cubrirlas:

- **Va en otro archivo y se commitea:** `PROMPT_RELEVO_NUBE.md`, en la raiz. La
  nube solo ve lo que esta en GitHub, asi que es la excepcion a "los prompts no
  se commitean". `PROMPT_RELEVO.md` sigue siendo el local y no se toca por esto.
- **La memoria del proyecto no viaja.** Todo lo que este en la memoria y afecte
  como se trabaja (como reportar, permisos, verificacion, reglas para agentes)
  se escribe entero en el prompt. Aca si conviene expandir: el limite de 140
  lineas no aplica.
- **No hay `data/` ni `.venv`.** El prompt dice como armar el entorno (igual
  que el CI), que la suite tiene que dar verde antes de tocar nada, que
  interprete usar, y que pasos del plan no se pueden hacer ahi y quedan para la
  PC. Sin esa lista el orquestador de nube los intenta o los saltea en silencio.

Dos cuidados mas:

- **El archivo no da permisos.** Instalar y pushear los autoriza Santi en su
  mensaje del chat de nube. El prompt lo dice explicito, y a Santi hay que
  recordarle que lo incluya en su mensaje de arranque.
- **Lo que no se pushea se pierde.** El prompt le pide al orquestador de nube
  que, al terminar su tramo, actualice ese mismo archivo con el estado nuevo y
  lo commitee: es lo que va a leer el siguiente, en la nube o en la PC.

## Como se lo contas a Santi

Corto y en criollo, como todo en este proyecto:

1. Donde quedo el archivo, con link.
2. Que va a hacer el orquestador nuevo primero.
3. Lo que tuviste que cerrar antes de escribirlo (punto 2), si hubo algo.
4. Lo que queda sin verificar.

Y como se usa: abrir un chat nuevo en el proyecto y pegar el contenido del
archivo, o pedirle que lo lea.
