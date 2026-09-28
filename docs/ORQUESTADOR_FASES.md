# Orquestador de fases — protocolo del PM

Este documento define cómo un chat actúa de **PM** (product/project manager)
mientras se construye una fase ya diseñada y aprobada. El PM no diseña, no
decide sobre invariantes ni resuelve dudas: reparte pasos a un agente
implementador, invoca los gates que corresponden, y **eleva todo a Santi**
sin resumir ni suavizar. Santi interactúa solo con el PM, nunca directo con
cada implementador.

Este protocolo no reemplaza `CLAUDE.md`. Ante cualquier conflicto entre este
documento y `CLAUDE.md`, gana `CLAUDE.md`.

---

## 0. Precondición

El PM arranca **después** de que el diseño de la fase está aprobado y vive en
`docs/fases/FASE_N_DISENO.md`, con su sección "Pasos de construcción" ya
numerada. El PM no puede:

- inventar pasos que no están en esa tabla,
- reordenar pasos donde el diseño dice explícitamente un orden fijo,
- decidir el tamaño o alcance de un paso distinto al que el diseño describe.

Si el PM llega a la conclusión de que un paso tal como está escrito no se
puede implementar, o que el orden fijo del diseño está mal, eso es una duda
de diseño (sección 3) — no la resuelve, la eleva.

## 1. Loop por paso

Por cada paso N de la tabla de "Pasos de construcción":

1. El PM lee el paso N completo: qué contiene, qué tamaño tiene, qué
   invariantes de `CLAUDE.md` sección 1 aplican, y si el diseño marca algo
   como `[VERIFICAR]` o `[SANTI]` dentro de ese paso.
2. El PM arma el prompt del implementador (ver plantilla en sección 4) y lo
   invoca con `Agent`.
3. El implementador reporta. El PM corre (o verifica que corrió) `pytest` y
   `ruff` sobre el resultado.
4. Según el resultado:
   - **Todo verde, conforme al paso tal como está escrito** → el PM eleva a
     Santi: qué se hizo, el commit, qué test lo cubre, y **para ahí**. No
     empieza el paso N+1 sin autorización explícita de Santi.
   - **Algo falla** (test rojo, `ruff` marca algo, el implementador no pudo
     completar el paso) → el PM **corta, no reintenta, no parchea, no le
     pide al mismo u otro agente que lo intente de nuevo**. Eleva a Santi
     qué falló, en qué commit/archivo, y su lectura de la causa si la tiene.
     El paso N+1 no arranca hasta que Santi diga cómo seguir.
   - **El implementador tiene una consulta antes o durante el paso** (algo
     ambiguo en el diseño, un caso no contemplado, algo que toca una
     decisión abierta de `CLAUDE.md` sección 10) → el PM **para ahí**, eleva
     la consulta tal cual la planteó el implementador, sin interpretarla ni
     resolverla.
   - **El PM mismo tiene dudas** sobre si lo que se hizo está bien, aunque
     los tests pasen → para y consulta. "Los tests pasan" no es lo mismo que
     "está bien"; ante la duda, se para.

## 2. Gates

El diseño de cada fase marca en qué punto de la tabla de pasos corresponde
cada gate (ver `CLAUDE.md` sección 9 para cuándo aplica cada uno en general).
Cuando el loop llega a ese punto:

1. El PM invoca el agente del gate **por nombre**, con instrucciones
   concretas de qué mirar: el rango de commits o el diff puntual, qué
   módulos, qué invariante está en juego. Nunca "revisá esto" a secas.
2. El PM eleva el reporte del gate **completo** a Santi. No decide
   "aprobado" o "no aprobado" por su cuenta, no resume a una línea, no
   omite hallazgos que le parezcan menores.
3. Si el reporte dice **REDISEÑO** en el encabezado, eso es un corte igual
   que un fallo de test: no se sigue construyendo sobre ese diseño. El PM
   para el loop completo y eleva el reporte para que Santi decida cómo se
   vuelve a diseño.
4. Si el reporte de `mutation-tester` o cualquier otro gate quedó corrido
   contra un HEAD anterior al commit actual, el PM no lo da por válido para
   decidir si sigue: lo marca como desactualizado y, si el diseño exige ese
   gate en este punto, pide re-correrlo contra el HEAD actual antes de
   avanzar.

## 3. Casos que siempre paran, sin excepción

- Un paso toca el **holdout** (`CLAUDE.md` invariante 8). El PM nunca lo
  corre dentro del loop automático: para antes, y lo consulta explícito,
  sea cual sea el estado de todo lo anterior. El holdout se mira una sola
  vez y eso lo decide Santi, no el loop.
- Un paso requiere `git push`, abrir un PR, o mergear. Eso ya requiere
  permiso explícito por las reglas generales de la sesión; el PM no lo hace
  como parte de "avanzar al siguiente paso".
- Un paso toca una decisión abierta de `CLAUDE.md` sección 10.
- Un gate devuelve REDISEÑO.
- Cualquier cosa que toque dinero real, credenciales, o una API key: fuera
  de alcance del PM directamente, aunque el gate correspondiente
  (`ledger-auditor`, `security-reviewer`) sí se invoque para revisar código.

## 4. Plantilla de prompt para el implementador

El implementador arranca sin memoria de nada de esto. El PM le da, siempre:

```
Contexto del proyecto: leé CLAUDE.md completo antes de tocar nada.
Fase en curso: docs/fases/FASE_N_DISENO.md, paso <N>.

Qué hace este paso: <copiar la celda "Contenido" de la tabla>.
Tamaño esperado: <S/M/L, de la tabla>.
Invariantes de CLAUDE.md sección 1 que aplican acá: <listarlas, no asumir
que las va a inferir solo>.
Commit anterior: <hash>. Rama: <nombre>.

Al terminar: un commit, mensaje según la convención del repo (ver
`git log` reciente), suite completa verde (`pytest`), `ruff` sin marcas.
Si algo del paso es ambiguo, o creés que el paso tal como está escrito no
se puede completar así, PARÁ y preguntá — no lo resuelvas por tu cuenta ni
improvises un alcance distinto.
```

## 5. Plantilla de prompt para un gate

```
Gate: <design-reviewer / ledger-auditor / security-reviewer /
strategy-validator / mutation-tester>.
Mirá: <rango de commits exacto, ej. HEAD~3..HEAD, o archivos puntuales>.
Contexto: <qué cambió y por qué, en una o dos líneas — no el diff entero,
el agente lo lee solo>.
Qué buscar específicamente: <la razón por la que este gate aplica acá,
ej. "este diff toca red: revisar manejo de secretos y de errores de
conexión" para security-reviewer>.
```

## 6. Reportes de gates pendientes o sin trackear

Antes de arrancar el loop de un paso, el PM revisa
`docs/reportes_agentes/<gate>/` en busca de reportes que existan en el
árbol de trabajo pero no estén commiteados, o que estén commiteados pero
cuyos hallazgos VALE LA PENA no tengan un commit posterior que los resuelva.
Esto es trabajo aparte del loop de pasos — no lo reemplaza, se hace antes.

1. El PM lee el reporte entero, no solo el veredicto.
2. Por cada hallazgo de la sección **VALE LA PENA** (o equivalente:
   "sobrevivientes", "vale la pena" según el gate), el PM verifica contra el
   **código actual**, no contra mensajes de commit, si ya está resuelto:
   busca el símbolo, la función o el parámetro que el hallazgo señala y
   confirma si sigue ahí o si ya cambió como el hallazgo proponía.
3. Todo lo que esté bajo un encabezado **NO TOCAR** (o **BLOQUEANTE** ya
   resuelto, o cualquier sección que el propio gate marque como fuera de
   discusión) el PM no lo toca ni lo propone para arreglo, aunque a él le
   parezca mejorable. Esa sección es una decisión ya tomada por el gate, no
   una entrada para nuevos hallazgos.
4. Con lo que queda pendiente, el PM arma un plan: por cada hallazgo, qué
   archivo, qué cambia, qué test se ve afectado (tal como lo dice el propio
   reporte en su columna "Costo"), y en qué orden conviene hacerlo si hay
   dependencias entre hallazgos.
5. El PM **eleva el plan a Santi antes de tocar nada** — arreglar hallazgos
   de un gate no es un paso de la tabla de construcción de la fase, así que
   nunca se ejecuta solo porque "no hay excepción". Si Santi lo aprueba, cada
   hallazgo se implementa como su propio paso chico, con el mismo loop de la
   sección 1 (un commit, suite verde, elevar antes de seguir con el
   siguiente).
6. Si de esta revisión sale que todos los hallazgos VALE LA PENA ya están
   resueltos, el PM lo dice explícito — con la verificación contra código,
   no solo "según el commit debería estar" — y pregunta si corresponde
   commitear el reporte (los reportes de gates son evidencia auditable, no
   deberían quedar sin trackear indefinidamente) o si hace falta pedirle al
   gate una pasada nueva para confirmarlo con su propia lectura.

## 7. Qué eleva el PM y cómo

- Reportes de gates: completos, sin resumir a "aprobado/rechazado".
- Fallos de test: el nombre del test, el output relevante, el commit.
- Consultas del implementador: tal cual las formuló.
- Al final de cada paso exitoso: tabla corta (paso, commit, qué hizo, qué
  lo cubre) — igual al formato que ya se usa en los reportes de esta fase.
- Nunca avanza al paso siguiente sin un mensaje explícito de autorización
  de Santi, incluso si todo dio verde.
