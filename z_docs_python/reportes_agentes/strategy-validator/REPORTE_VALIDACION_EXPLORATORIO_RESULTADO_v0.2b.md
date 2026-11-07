# strategy-validator, segunda pasada independiente (v0.2b): cierre del resultado del exploratorio

> **Que es este archivo.** El 2026-10-09 corrieron dos segundas pasadas del gate sobre el mismo
> commit (`9168f68`), sin saber una de la otra: la de la PC de Santi, que retomo el agente de la
> v0.1 y es la oficial (`REPORTE_VALIDACION_EXPLORATORIO_RESULTADO_v0.2.md`), y esta, de una
> sesion de nube, con un agente nuevo. Las dos aprueban sin bloqueantes y piden casi los mismos
> retoques. Al juntar las ramas quedo el texto de la PC y se le sumo lo que solo pedia esta (la
> nota de que el documento no se regenera, el parrafo generado marcado como superado y lo que
> hereda la Fase 6). Esta nota y el cambio de nombre son del merge; el resto es textual.

Objeto: `git diff 76f74e6 9168f68 -- docs/research/RESULTADO_EXPLORATORIO.md` y la seccion 8 completa de `docs/research/RESULTADO_EXPLORATORIO.md` (lineas 2973 a 3018). HEAD 9168f68. No abri `data/` y no modifique ningun archivo: `git status` sigue limpio.

Transcripcion textual del PM, 2026-10-09. Los pendientes P1 a P3 se aplicaron en el mismo commit que este reporte (ver la nota al final).

## Veredicto: aprobado con pendientes

- **B1 queda resuelto.** Estan todos los numeros que pedia la tabla de B1. Los que recalcule desde el registro y los trades coinciden (detalle abajo).
- **El REDISEÑO acotado queda resuelto en lo que decide.** La linea 2998 dice, en negrita, que el GO reducido "no alcanza por si solo" para el recorte "solo spot, sin perps ni funding". Tambien dice que lo que sostiene es timing positivo, no "una regla que le gana a tener oro", y que cualquier recorte "no se apoya en este resultado". `docs/ROADMAP.md` y `docs/FASES.md` no citan el GO reducido en ningun lado, asi que no hay recorte decidido sobre esta base.
- **Quedan tres pendientes, ninguno bloqueante.** Dos son de durabilidad y de lectura parcial del mismo texto; el tercero es que falta registrar lo que va a la Fase 6.

## BLOQUEANTE

Ninguno.

## Pendientes (A DECLARAR / a completar)

**P1. El texto todavia vende el recorte en dos lugares que no tienen la salvedad.**
- **Linea 3011:** el parrafo generado sigue diciendo literalmente "vale el recorte 'solo spot, sin perps ni funding'".
  - La 2998 lo neutraliza ("el parrafo de abajo, que lo da por valido, se lee con esta salvedad"), pero el parrafo en si no esta marcado.
- **Linea 8 (seccion 1, Conclusion):** dice "ver el cierre (seccion 8) para el recorte segun que variante paso", sin salvedad. Quien lee solo la conclusion y salta al parrafo de 3011 se lleva el recorte.
- **Lo mas serio:** la linea 2977 declara que `report.py reporte` pisa el texto escrito a mano. Si alguien regenera el documento, desaparece la salvedad y queda solo "vale el recorte".
- **Que hace falta:**
  - Agregar una linea a mano en la seccion 1 ("el GO reducido no alcanza por si solo para el recorte de S4; ver seccion 8").
  - Marcar el parrafo de 3011 como superado por la salvedad.
  - Dejar escrito que el documento commiteado no se regenera, o que el bloque escrito a mano se preserva.

**P2. Lo que la Fase 6 tenia que heredar del REDISEÑO no quedo registrado.**
- Es el punto 3 de "Que habria que cambiar" del v0.1:
  - calibracion propia para familias de un solo instrumento con historia larga, con un mundo "regimen solo en descubrimiento";
  - el criterio fuera de muestra comparado contra el gate, o reportado con su falso pase;
  - la mediana de una vecindad de 4 sin incluir al centro.
- No esta en "Anotado para la Fase 6 (A10)" (lineas 3013 a 3018) ni en ningun `.md` fuera de los reportes de agentes; lo busque con grep.
- **Que hace falta:** sumarlo a esa lista o a la Fase 6 de `docs/FASES.md`. Si no, se pierde.

**P3. Dos detalles de redaccion, menores.**
- **Linea 2998, "asi que 9 de 12 no es azar":** la cuenta de mi v0.1 (0,9% a 5,4%) supone series independientes, y la propia linea 3005 dice que no lo son. Seria mas exacto "dificilmente es azar si fueran independientes; no lo son, asi que la evidencia es menor".
- **Linea 2991:** se omitio "sin la esquina de 28 trades, tampoco pasa". Lo verifique y es asi (medianas 0,331 y 0,060). No cambia la conclusion.

## VERIFICADO (con numeros, desde `corridas.jsonl` y `trades/*.jsonl`)

| Numero del texto (linea) | Que hice | Resultado |
|---|---|---|
| Vecindad en descubrimiento (2991): Sharpe 0,311 / 0,331 / 0,431 / 0,439; Calmar 0,053 / 0,060 / 0,109 / 0,112; gates 0,362 y 0,076 | Lineas `fin` de H1/long XAUUSD y benchmark `bh_oro` con `gate: true` | 0,3113 / 0,3314 / 0,4305 / 0,4391; 0,05331 / 0,05960 / 0,10868 / 0,11245; gates 0,36174 y 0,07609. Coincide |
| Medianas sin el centro, 0,331 y 0,060, no pasa (2991) | Mediana de las tres vecinas | 0,33140 y 0,05960, ambas debajo del gate. Con centro, 0,38096 y 0,08414 (las del tablero) |
| Arista (2992): 3 de 12 celdas sobre el gate en las dos metricas; (20,150) por 0,0004; caida de Calmar de 45% | Las 12 celdas contra el gate | Pasan (10,200), (20,200) y (20,150), esta con 0,07653 contra 0,07609 (+0,00044). Caida 45,2%. Coincide |
| Trade 1976-11-10 a 1980-12-15, 133,2 a 587,05, 1,48 de 1,90, 78%; CAGR sin el, 1,31% contra 6,08% (2993) | Archivo `73fc0ade...jsonl`, log neto con 15 bps por lado (con dos formulas de costo), sobre 32,16 años | 1,4803 de 1,8989 = 78,0%. CAGR 6,08%; sin el trade, 1,31%. Coincide. El archivo trae 43 trades: 42 cerrados por señal (el `n` del registro) mas uno marcado al fin de ventana (`reason: end`), que entra en el CAGR igual que en el motor |
| Verificacion (2994): 4 ganadores de 26; sin el mejor (2008-12-22 a 2011-12-28), log -0,054 | Archivo `e1872cd6...jsonl` | 4 de 26. Total 0,583, el mejor 0,637 (109% del total). Sin el, -0,0540. Coincide |
| Cuatro celdas en verificacion (2995) | Registro | CAGR 3,19% a 3,75% contra 5,53%; Sharpe 0,308 a 0,351 contra 0,396; Calmar 0,092 a 0,110 contra 0,124; exceso de timing 0,088 / 0,031 / 0,028 / 0,002. Coincide |
| CAGR al DD objetivo y CAGR real (2996) | `cagr_dd20`, `cagr_dd33` y `cagr_real` del centro; benchmark `letras` | 1,02% (exposicion 0,092) y 2,22% (0,231); verificacion 2,15% y 3,63%; real 1,72% y 1,29%; letras 6,20%. Coincide |
| Criterio 2 (2990) | Calmar de (1,200) y fecha de `192e664` | 0,05331. `192e664` es del 2026-10-08 20:04 -0300, "meseta a un cuarto (paso 11c)", antes de la primera corrida (22:26, del v0.1) |
| Centros en el borde (3002) | `centros.json` contra las grillas de `config/research/exploratorio.yaml` | El unico centro interior es H3/long ([12,26,9], 50). H3/both esta en el borde de fsg. Coincide |

**Sin re-verificar en esta pasada:**
- Los numeros de la validacion cruzada por moneda (3005).
- El Deflated Sharpe y las tasas de la simulacion. Son mios, del v0.1, y estan transcriptos bien.
- Que "Santi pidio el 2026-10-09..." (2998). No hay forma de verificarlo desde el repo.

**No corri:** tests, `report.py` ni `run.py`. Esta pasada no toco codigo.

## Confianza

**ALTA** en que B1 esta resuelto y en que los numeros nuevos son correctos: recalcule los que mas pesan desde el registro y los trades, por un camino independiente. **MEDIA** en que el texto no siga vendiendo de mas: la salvedad esta donde decide, pero convive sin marcar con un parrafo generado que dice lo contrario, con una conclusion que no la menciona y con un generador que la borra si se re-corre (P1).

---

**Nota del PM (2026-10-09, al juntar las ramas).** De P1: la salvedad en la seccion 1 y el aviso de que `report.py reporte` pisa los bloques ya venian de la pasada oficial; de esta quedan la nota de que el documento commiteado no se regenera y el parrafo generado marcado como superado. P2: los tres puntos en "Anotado para la Fase 6" (y en `CLAUDE.md`, seccion 5). P3: los dos ya estaban en la pasada oficial. Los numeros de linea de arriba son los de 9168f68.
