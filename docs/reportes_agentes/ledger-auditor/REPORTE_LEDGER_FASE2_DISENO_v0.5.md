# REPORTE ledger-auditor: Fase 2, diseño del motor de backtest (v0.5, confirmacion de B11)

_Corrido el 2026-10-14 en la nube sobre 201aad2, contra cbe88d8, antes de construir. Modelo Opus, exigencia alta. Transcripto textual por el PM._

**Veredicto: SÍ, se puede aprobar para construir.** B11 quedó cerrado sin contradicciones, y `flat_after_fill` no toca ningún asiento ni invariante. Lo protegido no cambió salvo la frase de D37 que cita D33 y una referencia en 4.2. No encontré bloqueantes nuevos. Quedan cinco puntos VALE LA PENA para la construcción: dos nuevos (V41 y V42) y tres que siguen abiertos desde v0.4 (V38, V39 y V40 puntos 1 a 3).

**Objeto.** `git diff cbe88d8..201aad2 -- docs/fases/FASE_2_DISENO.md` (198 líneas). Extraje con `git show` las dos versiones y comparé con `diff` DM1, D8, D37 y 4.2 enteras. Los números de línea (L) son de 201aad2. **No corrí la suite**: no hay código y el encargo es solo lectura. No edité ni commiteé nada.

---

## REDISEÑO

Ninguno.

---

## BLOQUEANTE

Ninguno.

---

## VERIFICADO

**1. B11 está cerrado, sin contradicciones, y cancelar los escalones por esta causa es una causa más de la regla única.**
- **D7, regla 1 (L709-712).** Ahora dice que una pata adjunta no está en reposo en el salto: nace con el fill, y si su `level` ya quedó cruzado contra el fill se rechaza y no llena. Se fue la segunda lectura, la de "llena a la apertura".
- **D29 (L1840-1842) y D33 punto 6 (L2046-2056)** dicen lo mismo: se rechaza con `WOULD_TRIGGER_IMMEDIATELY`, como el -2021 de Binance.
- `would_trigger_immediately` sigue siendo una sola copia; ahora la usa también el venue contra el precio del fill.
- **La frase "por construcción"** quedó limitada a las patas con `offset`.
- **La cancelación aparece como una causa más en todos los lugares de la regla:** la regla 3 de D7 ("Es la regla única de D29"), la lista de causas de D29, la docstring de `AttachedProtection`, la responsabilidad "en un solo lugar" de `simulated.py`, el comentario de `POSITION_GONE` y 5.5. D33 punto 6 lo dice explícito: "una causa más de la regla única de D29, no otra regla". No hay un segundo camino de cancelación.
- **Cuándo se cancela.** Se cancela en `OPEN_FILL` de `t`. Los escalones se resuelven en la vela, con hora `t+1`, así que ninguno llena. Así lo fija `test_ladder_initial_fill_past_its_stop_after_a_gap`, con 90 y 91,06 y el resultado esperado de cada paso.
- **El chequeo común** exige `unprotected == 0` y deja aparte `protection_crossed_at_fill`.
- Se corrigieron `test_simulated_venue_never_fails_on_purpose`, 8.1 y 8.3 punto 8.
- La alternativa "llena a la apertura" queda descartada con el 35,46%.
- Se sacó "o se da vuelta" (V40, punto 4), con la razón correcta: dar vuelta son dos fills y pasa por plana.

**2. `flat_after_fill` no cambia ningún asiento ni invariante.**
- La regla es la misma que tenía `translate.flat_after`: en USD-M, plana si y solo si la cantidad es cero; en spot, `is_unsellable` al precio del fill. Ahora vive en `instruments`.
- `translate.flat_after` calcula la cantidad que queda según el libro y la llama, "sin regla propia". El venue la usa con su saldo.
- **Las dos cantidades coinciden:**
  - en los bordes de cada tick, porque libro y venue se comparan en cada vela (D26);
  - dentro de un `poll`, porque el libro aplica los mismos fills en el mismo orden de `seq`.
- 4.2 solo cambió la referencia, en la lista de rechazos (L4694): ahora nombra a `instruments.flat_after_fill` envuelta por `translate.flat_after`. Ni los asientos ni I1 a I6c cambiaron.
- Los tests están extendidos: `test_is_unsellable_cases`, `test_fill_role_uses_the_single_flat_function` y el residuo spot en el test de `linked_entries`.

**3. Lo protegido no cambió.**
- `diff` de las secciones enteras entre cbe88d8 y 201aad2:
  - **DM1:** sin cambios.
  - **D8:** sin cambios.
  - **D37:** una sola frase agregada después de "0,70 puntos", que remite a D33 punto 6. Fórmulas y tablas idénticas.
  - **4.2:** solo la referencia del punto 2.
- La invariante contable, Decimal, `check_all`, el contexto de dinero y `ForbidAdjustments` no se tocaron.

**4. DR-C29 y C30** (el complemento en el tick siguiente de la corrida, en D4.2): no tocan dinero.

---

## VALE LA PENA (durante la construcción)

**V41. Que la excepción de `run_checked` no esconda un error del motor (antes del paso 22).**
- El `OrderManager` clasifica la salida en `protection_crossed_at_fill` por el motivo del rechazo, `WOULD_TRIGGER_IMMEDIATELY` (L4007-4010).
- Si un error en `attached_level` deja cruzada una pata con `offset`, el venue la rechaza con ese mismo motivo. Eso cae en el contador exento y `run_checked` pasa: un error del motor contado como camino de mercado.
- Arreglo: `run_checked` verifica cada `protection_crossed_at_fill`. La pata rechazada tiene que tener `level`, y `would_trigger_immediately(sign, level, precio del fill)` tiene que ser verdadero. Si no, falla.

**V42. "Con su saldo" (L3223).**
- En spot, el venue tiene que llamar a `flat_after_fill` con el saldo **total** del activo, libre más bloqueado, que es lo que el libro llama cantidad (4.2).
- Con el saldo libre, una venta en reposo que todavía bloquea el remanente daría "plana" antes de tiempo.
- Arreglo: escribir "saldo total".

**Siguen abiertos de v0.4, sin cambios:**
- **V38.** El oráculo toma la liquidez del tipo de orden (L5365), y eso choca con "un límite que llena por salto cobra taker".
- **V39.** Falta escribir qué activos tienen bolsillo para `PocketReconciler` (L2175).
- **V40, puntos 1 a 3.**
  - "30,0003% (BTC a 3x)" en L880: debería decir 2x, o 30,0004% a 3x.
  - Falta la dirección del redondeo de `liquidation_ratio`.
  - "3,1% del presupuesto" en D37 debería decir "de lo puesto".

Los cinco fallan de forma ruidosa o son de texto. Ninguno bloquea.

---

## NO TOCAR

- Lo de v0.4.
- D33 punto 6 tal como quedó: rechazo como en Binance, escalones cancelados en ese mismo punto y salida `unprotected` en la decisión siguiente.
- `instruments.flat_after_fill` como única definición de "plana" para el venue y para el libro.

## Qué no verifiqué

- **La suite: no la corrí.**
- **Hechos de Binance:** que el -2021 aplique a un `STOP_MARKET` con `closePosition` que se coloca después del fill sigue siendo `[VERIFICAR]` para la Fase 4.
- **Fuera de mi recorrido:** los cambios de `FASE_2_HISTORIAL.md` y el reporte del design-reviewer v0.3.

**Confianza: ALTA**: los cambios son de texto acotado y los comparé sección por sección con `diff`.
