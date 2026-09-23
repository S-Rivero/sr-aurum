# Plantilla de diseño de fase

Como se pasa de los requerimientos de `FASES.md` a un diseño ejecutable.

El resultado va a `docs/fases/FASE_N_DISENO.md` y se aprueba antes de escribir
codigo. Si al implementar aparece algo que el diseño no previo, se actualiza el
diseño, no se improvisa en el codigo.

---

## Como se usa

Al arrancar una fase, pegar el prompt de abajo reemplazando `<N>`. El asistente
ya tiene `CLAUDE.md`, `ROADMAP.md` y `FASES.md` en contexto.

Si preferis, el mismo texto sirve como checklist para revisar un diseño que ya
existe.

---

## El prompt

```
Diseña la Fase <N> en detalle.

Antes de escribir nada, lee:
- CLAUDE.md, sobre todo las invariantes duras y la deuda conocida.
- docs/ROADMAP.md, seccion de escalas y la fase correspondiente.
- docs/FASES.md, la seccion de la Fase <N> completa.
- El codigo que ya existe y que esta fase toca o extiende.

Entregame un diseño con estas nueve secciones. Si una no aplica, deci por que
en vez de saltearla.

1. RESUMEN
   Que queda funcionando cuando la fase termina, en cinco lineas. Escrito para
   alguien que no leyo FASES.md.

2. DECISIONES
   Una por cada punto de "Decisiones a tomar en el diseño" de FASES.md.
   Para cada una: las opciones que consideraste, cual elegis, y por que.
   Si alguna depende de mi, marcala y frena ahi en vez de elegir por mi.

3. MODULOS Y CONTRATOS
   Archivo por archivo: que responsabilidad tiene y cuales son sus funciones o
   clases publicas, con firma y tipos.
   No escribas el cuerpo. Quiero ver la forma, no la implementacion.
   Marca explicitamente que codigo existente se toca y como.

4. DATOS
   Si la fase persiste algo: DDL completo, indices con su justificacion,
   migraciones, y una estimacion de tamaño con numeros.
   Si la fase define estructuras en memoria: los dataclasses o modelos.

5. FLUJO
   El camino que recorre un dato o una orden de punta a punta, en pasos
   numerados, nombrando en cada paso la funcion que interviene.
   Incluí al menos un camino de error.

6. TESTS
   Tabla: que test, que propiedad protege, y que falla del mundo real atrapa.
   Marca cuales son property tests con hypothesis y por que ahi.
   Incluí los tests de rechazo, no solo los del camino feliz.
   Deci explicitamente que tests existentes hay que adaptar.

7. PASOS DE CONSTRUCCION
   El orden, en pasos que terminen cada uno con la suite en verde.
   Un paso es un commit. Si un paso no se puede verificar solo, es dos pasos.
   Estima el tamaño relativo de cada uno.

8. RIESGOS
   Que puede salir mal, como se detecta, y que se hace.
   Incluí especificamente: que invariante de CLAUDE.md podria romper esta fase
   sin que los tests lo noten.

9. FUERA DE ALCANCE
   Que queda explicitamente afuera y a que fase se difiere.

Reglas:
- No escribas codigo de produccion en este paso. Solo el diseño.
- Si un requerimiento de FASES.md no se puede cumplir como esta escrito, decilo
  y propone la correccion, no lo implementes distinto en silencio.
- Si el diseño obliga a violar una invariante de CLAUDE.md, frena y explicalo.
  Las invariantes ganan.
- Cita el numero de requerimiento (F<N>.x) donde corresponda, para poder
  rastrear despues que quedo cubierto.
```

---

## Despues del diseño

1. **Reviso el diseño** y respondo las decisiones que me tocan.
2. **Se construye** paso a paso, con la suite verde en cada commit.
3. **Corre el gate** que indica `FASES.md` para esa fase.
4. Si el gate devuelve un hallazgo con encabezado **REDISEÑO**, se vuelve al
   punto 1. No se parchea un diseño equivocado.
5. Se actualiza `CLAUDE.md` con lo que cambio: estructura, tests, deuda.

---

## Que mirar al revisar un diseño

- **¿Cada requerimiento de `FASES.md` esta cubierto por algo concreto?** Si un
  `F<N>.x` no aparece en ninguna seccion, falta.
- **¿Los tests atrapan fallas del mundo real o solo ejercitan funciones?** Un
  test que llama a una funcion y verifica que no explota no protege nada.
- **¿Hay logica de decision duplicada?** Sobre todo entre backtest y vivo.
- **¿Algun `float` toca dinero?**
- **¿Los pasos de construccion terminan cada uno en verde?** Si el paso tres
  deja la suite rota hasta el paso cinco, esta mal cortado.
- **¿Que pasa cuando el exchange devuelve algo raro?** Tiene que estar en el
  camino de error de la seccion 5.
