# Reporte de validacion, segunda pasada: texto agregado al cierre del resultado

Objeto: `git diff 76f74e6 9168f68 -- docs/research/RESULTADO_EXPLORATORIO.md` (23 lineas nuevas en la seccion 8). Gate: strategy-validator. Fecha: 2026-10-09.

**Veredicto: B1 queda resuelto.** El texto nuevo trae las ocho filas, los numeros coinciden y la implicancia dice el REDISEÑO sin ablandarlo. Quedan tres retoques de redaccion, ninguno bloqueante. Sigue sin aceptarse el GO reducido como sustento del recorte de S4, que es justo lo que ahora dice el documento.

## REDISEÑO

Sin novedad. El de la v0.1 esta recogido en "Implicancia, corregida por el gate".

## BLOQUEANTE

Ninguno.

## A DECLARAR

1. **La ultima frase de la implicancia dice un poco mas que yo.**
   - Arriba, en negrita: "no alcanza por si solo para el recorte". Eso es lo mio.
   - Al final: "Cualquier recorte ... no se apoya en este resultado". Eso lo deja en peso cero y choca con S4, que lo llama insumo obligatorio de la Fase 2.
   - Las dos frases no dicen lo mismo. Sugiero cerrar con: "y no puede citar este resultado como evidencia suficiente".
   - El desvio es hacia el lado prudente; no cambia ninguna decision.

2. **El parrafo original de abajo: alcanza, con una salvedad.**
   - Alcanza para quien lee la seccion 8 en orden: la correccion va antes y lo nombra.
   - No alcanza para quien lee solo la seccion 1. La linea 8 sigue diciendo "ver el cierre (seccion 8) para el recorte segun que variante paso", sin avisar que el GO no lo sostiene.
   - Sugiero una linea a mano en la seccion 1: "Este GO reducido no alcanza por si solo para el recorte de S4 (seccion 8)".
   - Los bloques nuevos no repiten que `report.py reporte` los pisa. Si se regenera, queda solo "vale el recorte". Conviene decirlo, como en los otros bloques a mano.

3. **Centros en el borde: el PM tiene razon y el error era mio.**
   - Lo confirme con `centros.json` contra las grillas del pre-registro: 13 de 14 estan en un borde; el unico interior es H3 "solo largo".
   - H3 "largo y corto" esta en el ultimo valor de `fsg`; mi v0.1 lo omitio.
   - Falta contexto para no leerlo de mas: con ejes de tres valores casi toda celda que no es esquina es borde (4 de 5 en las grillas de 3x3, 18 de 19 en las de 3x3x3). Lo que pesa en H1 no es estar en el borde, sino que la superficie sube hacia el: eso ya esta en la fila de la arista.

4. **Omisiones menores respecto de mi v0.1.** Ninguna cambia la lectura.
   - Criterio 1: falta "sin la esquina de 28 trades tampoco pasa" (el dato de los 28 trades si esta).
   - Simulacion: falta que no simule la validacion cruzada dentro del tercer mundo.
   - "9 de 12 no es azar" vale suponiendo series independientes. La salvedad esta, pero tres parrafos mas abajo.
   - El 8% y 19% de un solo instrumento se midio con la fraccion de la mitad, no de un cuarto.

## VERIFICADO

| Punto | Como | Resultado |
|---|---|---|
| El commit solo toca docs | `git diff --stat 76f74e6 9168f68` | Dos archivos, los dos en `docs/`. Registro con cadena OK y el mismo ultimo hash |
| Las ocho filas de B1 | Lectura del diff contra mi tabla | Estan las ocho: siete vinetas y la implicancia |
| Numeros del registro | Recalculo desde `corridas.jsonl` | Coinciden: 0,05331 / 0,02717 / 0,05434; Sharpe y Calmar de las cuatro celdas y del gate; 3 de 12 celdas, (20,150) por 0,0004; caida de 45%; verificacion 3,19% a 3,75%, 0,308 a 0,351, 0,092 a 0,110 y timing 0,088, 0,031, 0,028, 0,002; CAGR al DD objetivo 1,02%, 2,22%, 2,15%, 3,63% con exposicion 0,09 y 0,23; real 1,72% y 1,29%; letras 6,20% |
| Numeros de los trades | Contra mi recalculo de la primera pasada | Coinciden: 133,2 a 587,05; 1,48 de 1,90 (78%); 1,31%; 4 de 26; -0,054 |
| Numeros de mi simulacion | Contra mi v0.1 | Bien citados y como mios: 2% a 4,5%; 21% (16 a 27); criterio 3 cerca de 3 de 10; signo positivo 20% a 32%. Con sus limites: gaussiana, velas planas, tercer mundo post hoc |
| Implicancia | Lectura contra mi REDISEÑO | Fiel: conclusion formal intacta, nada se re-corre, que sostiene y que no, decision de Santi en `ROADMAP.md`. Salvo la frase final (punto 1) |
| A DECLARAR 2 a 8 | Uno por uno | Recogidos sin distorsion. Deflated Sharpe 0,78 / 0,68 / 0,35 y "contra cero"; monedas -0,48%, +0,07%, +0,30%; holdout no ciego, sin escribir que hizo el oro; desfasaje de una barra como cota; error estandar 0,18 como estimacion gruesa |
| Frases nuevas | Busque afirmaciones falsas o que vendan de mas | Ninguna |

**No verificado.**
- Que el PM volvio a calcular los numeros y que Santi pidio cerrar asi: son afirmaciones de proceso.
- La transcripcion de mi v0.1 en `927ad6e`: no la compare.

## Que corri

- `git diff` y `git diff --stat` entre `76f74e6` y `9168f68`.
- `python scripts/exploratorio/registro.py verificar`.
- Un script de lectura sobre `corridas.jsonl`, `centros.json` y las grillas del pre-registro.
- No corri pytest ni simulaciones.
- No abri `data/` ni modifique el repo (`git status` limpio).

## Confianza

**ALTA.** Es texto contra numeros que ya habia recalculado, y volvi a leer del registro los que cita. Lo unico de juicio es la redaccion de los puntos 1 y 2.

---

Transcripto por el PM el 2026-10-09, textual. El gate corrio con Opus, retomando el mismo agente de la v0.1. Los cuatro puntos de "A DECLARAR" se aplicaron al resultado en el mismo commit que este reporte: la frase final de la implicancia, la salvedad en la seccion 1, el aviso de que el script pisa los bloques a mano, el contexto de los centros en el borde y las cuatro omisiones menores. Esos retoques no pasaron por una tercera pasada del gate.
