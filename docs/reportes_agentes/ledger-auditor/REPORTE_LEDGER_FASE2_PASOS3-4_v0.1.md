# Reporte ledger-auditor: Fase 2, pasos 3 y 4 (libro, eventos, invariantes, cotas, reconcile, generador)

**Rango revisado:** `582c923..efceb2e` (commits `6737aec` y `efceb2e`), rama `fase_2-motor`.
**Archivos:** `src/sr_aurum/ledger/{events,journal,book,invariants,reconcile}.py`, `tests/helpers_ledger.py`, `tests/test_ledger_{book,journal,properties,reconcile}.py`.
**Diseño contrastado:** `docs/fases/FASE_2_DISENO.md`, líneas 3323-3563, 2615-2745, D9, D10, D11, D12, D26 y D35. Además, I1 a I6 (4655-4719) y la línea 6376 (tolerancia de I6b en Fase 5).
**Corrida:** 2026-10-14, Opus, exigencia alta.

**Tests: NO los corrió.** El entorno de esa sesión no tenía `pandas`, `pytest` ni `hypothesis`. Ejecutó dos scripts propios fuera del repo (`PYTHONPATH=src`) contra el código real del libro; las salidas están citadas en cada hallazgo.

---

## REDISEÑO

No hay. I2 por sleeve y en total con `capital_libro` como lado derecho; su contenido sale de I1 (contra un `Tally` que usa solo `flows`, pura), de I6c y del oráculo de caja. El esquema de copiar lo que informa el venue, acotarlo y compararlo es coherente con D26. Los hallazgos son de implementación y cobertura.

## BLOQUEANTE

Ninguno. No hay camino que rompa la identidad `aportes_netos + realizado - comisiones - cargos - funding_pagado (+ ajustes) == capital_libro`, ni clamp que la esconda, ni `except` que se trague un error, ni `float` en la ruta de dinero.

---

## VALE LA PENA (pocas líneas cada uno)

### V1. La cota c de la liquidación no detecta un `quote_qty` inventado
- **Dónde:** `book.py:946-971` (`_apply_liquidation`). El `Fill` tiene la cota b (`book.py:579-588`); la `Liquidation` no.
- **Qué rompe:** trazabilidad fiscal y reparto realizado/cargo. La cota c es circular si `quote_qty` no está acotado contra `qty x price`: el error mueve realizado y cargo por el mismo monto; caja e I2 cierran.
- **Caso (ejecutado):** depósito 3.000; largo 0,149 BTC a 60.000, margen 2.980. Liquidación a `price=40239` (monto real 5.995,611) informada con `quote_qty=13940`, `realized_pnl=5000`, `liquidation_fee=7980`, `margin_delta=-2980`. Salida: `aceptada: realized 5000 liq_fees 7980 caja 20`. La cuenta perdió todo el margen y el libro asienta +5.000 de PnL realizado. `test_book_bounds_on_what_the_venue_reports` (caso c) no lo ve; `cash_oracle` (`helpers_ledger.py:1037-1041`) tampoco, usa el mismo `quote_qty`.
- **Arreglo:** helper `_check_quote_bound(qty, price, quote_qty, side)` aplicado también a la `Liquidation` con `side = -pos.side_sign`; caso en el test de cotas e `invalid_events` "liquidation_quote_qty" en el generador.

### V2. En USD-M, un CLOSE parcial deja una posición con cantidad, cerrada y trabada
- **Dónde:** `book.py:783-816`. El CLOSE de USD-M exige margen y nocional en cero (`:808`) pero no `e.qty == pos.qty`. Si `split` HALF_EVEN redondea el nocional al total (precios bajos), pasa. `check_content` (`invariants.py:281-286`) solo mira `qty == 0 => costos en cero`.
- **Caso (ejecutado):** largo 100 DOGE a 0,1; CLOSE de 99,99999999 a 0,1. Queda `qty=1E-8, is_open=False, entry_notional=0, margin=0`; `mark({PD: 1000})` da 100,00000999. Después OPEN y CLOSE dan `LedgerError`: instrumento inoperable; un funding sobre el residuo sería rechazado.
- **Arreglo:** en `_PerpRules.apply_fill`, `if role is CLOSE and e.qty != pos.qty: raise _role_error(...)`. En I6a: USD-M `p.is_open == (p.qty > 0)`; todas `qty == 0 => not is_open` (hoy solo lo afirma `test_ledger_properties.py:129`).

### V3. Una `Commission` con otra estrategia del mismo sleeve se acepta
- **Dónde:** `book.py:849-854`; compara sleeve, no `strategy_id`.
- **Caso (ejecutado):** fill `t1` de `s1`, comisión con `strategy_id="OTRA"`: aceptada. El dinero cierra, pero el diario atribuye mal (F3.11, métricas por estrategia).
- **Arreglo:** `if e.header.strategy_id != fill.header.strategy_id: raise LedgerError(...)`.

### V4. Eventos repetidos que el libro no rechaza
- **Dónde:** `book.py:842-864` (sin registro de comisiones por `fill_trade_id`), `914-943` (sin clave de idempotencia del funding), `950` (el `trade_id` de la liquidación no se registra).
- **Casos (ejecutados):** dos `Commission` de 0,6 sobre `t1` dan 1,2, aceptado. Un `Fill` con `trade_id="LQ"` después de la liquidación `LQ`, aceptado.
- **Por qué:** D26 pide que no se pierda ni se repita un evento. En Fase 5, con tolerancia por activo, un duplicado bajo tolerancia pasa y se acumula.
- **Arreglo:** registro de ids en `_State`: `trade_id` de fills y liquidaciones en el mismo espacio, a lo sumo una comisión por `fill_trade_id`, `source` de `FundingPayment` único. Todo `LedgerError`.

### V5. `Ledger.__init__` y `Ledger.replay` no exigen el contexto de dinero
- **Dónde:** `book.py:1031-1032` y `1069-1074`; `require_money_context()` solo en `append` y `append_batch`.
- **Caso (ejecutado):** `Ledger.replay` fuera de `money_context()` reconstruye sin error (precisión 28, `Inexact` sin atrapar). Cuotas a 1e-18 sobre 1e10 se redondearían en silencio; es el camino de reconstrucción de F3.3.
- **Arreglo:** `require_money_context()` al comienzo de `_reproject` con diario no vacío; test igual a `test_ledger_requires_the_money_context` para `replay`.

### V6. Los property tests no comparan el libro contra el modelo independiente del generador
- **Dónde:** `helpers_ledger.py:150-176` (`VenueModel` por `(sleeve, market)`) y `test_ledger_properties.py:108-119`; solo se usa el costo agregado al final.
- **Qué no se ve:** atribución por sleeve. Mutante: en `_apply_third_asset_commission` (`book.py:909-911`) cobrar al sleeve `cuenta` en las dos líneas; hoy lo frena solo `test_third_asset_commission_entry`. El `PocketReconciler` de D35 no lo cubre (el simulado no cobra en BNB).
- **Arreglo:** tras cada paso válido, `book.sleeve_balance(s, m, QUOTE) == model.c(s, m)`, `qty/cost_basis/entry_notional/margin` por estrategia y `holding == model.hold`.

### V7. Rechazos listados por el implementador que ningún test ejercita
- Comisión en base de una venta (`book.py:873-874`).
- Fill de la cuenta con `strategy_id` (`book.py:617-618`).
- Fill de la cuenta con `realized_pnl` o `margin_delta` (`book.py:624-625`).
- Clave repetida en la foto del venue (`reconcile.py:63-71`); además levanta con `kind="wallet"` aunque la clave sea de posiciones.
- **Arreglo:** sumar los tres primeros a `test_rejected_event_leaves_journal_and_book_unchanged` y un caso de foto con posiciones repetidas con el `kind` correcto.

### V8. Una `Transfer` de un activo distinto de la moneda de la cuenta da `InvariantViolation` y no `LedgerError`
- **Dónde:** `book.py:550-558`.
- **Caso (ejecutado):** 0,01 BTC de spot a USD-M da `InvariantViolation I4 ('spot','BTC')`. En Fase 5 la distinción decide HALT o rechazo.
- **Arreglo:** `if e.asset != book.account_quote: raise LedgerError(...)`. Idem comisión en base posterior a un CLOSE total (hoy `InvariantViolation I3`): rechazar antes con `pos.qty < e.amount`.

### V9. Las cuotas pueden quedar negativas
- **Dónde:** `book.py:547`; sin chequeo en `invariants.py`.
- **Caso (ejecutado):** depósito de 10 cuotas, retiro de 50: `units() = -40`, aceptado.
- **Arreglo:** en I3, `book.units() >= 0`.

---

## A DECLARAR (no se arregla en este paso)

- **D1.** El CLOSE spot puede dejar cualquier residuo, no solo polvo (`book.py:706-718`); caso: CLOSE 0,005 sobre 0,01 deja `qty=0.005, is_open=False`. El libro no conoce `stepSize`; que lo cubra una propiedad del venue (residuo < `stepSize`).
- **D2.** El primer fill fija `base` sin validarlo contra el símbolo (`book.py:589-594`); un OPEN `BTCUSDT` con `base="ETH"` se asienta. Lo detecta la comparación de billeteras en la vela.
- **D3.** El funding solo tiene cota de signo (`book.py:918-923`); decisión de D26 (cota a). En backtest una cota de magnitud sería gratis.
- **D4.** La liquidación exige `qty == pos.qty` (`book.py:952`); correcto en tramo 1; Binance liquida en parcial en tramos altos. Anotar para Fase 5.
- **D5.** Igualdad exacta por fill de I6b en USD-M (`book.py:791-798`); está en el diseño (5580) y como tolerancia de Fase 5 (6376). Primer lugar donde un fill real dará `LedgerError`.
- **D6.** `ledger.book` expone un `Book` con `apply` público que salta diario e invariantes; I1 no lo ve con comisión de monto cero. Que el loop reciba solo el `Ledger` y las decisiones solo `BookSnapshot`.
- **D7.** En el alta incremental `fills` guarda el `Fill` sin sellar (con el `seq` del llamador); en el replay, el sellado (`book.py:1080-1081`). Hoy no se observa.

---

## NO TOCAR (verificado leyendo el código)

- Tipos: ningún `float`, `round(`, `int(` ni `0.0` en `ledger/`. `events.py:55-64` exige `type(x) is Decimal` finito; `_FIELD_CHECKS` levanta `KeyError` ante un campo sin validar. Cotas e I6c en `Fraction`. Cuantización solo `money.quantize(..., Rule.CHARGE)` y `money.split`.
- I2 por sleeve y total con igualdad exacta (`invariants.py:167-183`), tras cada evento, también en lote (`book.py:1056-1067`, `1094-1095`), sin interruptor. `InvariantViolation` no hereda de `AssertionError`.
- Sin clamps: `min/max/abs` de `invariants.py:373-401` son bordes de tolerancia. Los dos `except BaseException` (`book.py:1082`, `1097`) reproyectan y re-lanzan. `apply` valida todo antes de mover (`_Pending` y `_commit`).
- Signos y unidades: `flows` coincide con la tabla (3523-3534); funding con `wallet_flow` y `funding_paid = -wallet_flow` (D12), correcto con tasa cero; regla de D8 de margen y excedente; liquidación `realized - fee == margin_delta == -margin`.
- Asientos de D11 correctos; tenencia insuficiente da `LedgerError`.
- D9 (un dueño) en fills, depósitos de tenencia y compras de la cuenta.
- `Tally` independiente para I1; `flows` pura.
- `MemoryJournal`: solo agrega, `seq` denso desde 1, lote sella todo antes de agregar.
- `diff` y `ExactReconciler`: unión de claves, falta = cero, tolerancia cero; cantidad con signo, margen y nocional (D26 b).
- `ForbidAdjustments` obligatoria, sin default.
- El generador cubre parciales, parcial de parcial, polvo, vuelta en dos fills, comisión en quote/base/BNB/cero/mayor al resultado, funding de los dos signos con excedente y liquidación, liquidación con PnL positivo, reloj desordenado, replay a mitad, 15 tipos de evento inválido y oráculo de caja en `Fraction` desde `quote_qty`.

### Avisos del implementador

| Aviso | Veredicto |
|---|---|
| Lecturas agregadas a Book y BookSnapshot | Correcto: copias o vistas congeladas, testeado. |
| Compra de la cuenta en `usdm_perp` rechazada | Correcto (D11), con test. |
| `Fill` con quote distinto de la moneda de la cuenta | Correcto (D13), con test. |
| base/quote que no coinciden con la posición | Correcto pero incompleto: no valida el primer fill (D2). |
| `trade_id` repetido | Correcto para fills; la liquidación no registra su id (V4). |
| `Liquidation` con cantidad distinta | Correcto para esta cuenta; parcial queda para Fase 5 (D4). |
| Comisión en base de una venta | Correcto; sin test (V7). |
| REDUCE que deja cero tiene que ser CLOSE | Correcto; falta la recíproca en USD-M (V2). |
| Fill del sleeve `cuenta` con `strategy_id=None` | Correcto (D11); sin test (V7). |
| I6a extendida a tenencias | Correcto, con test de manipulación. |
| Ajuste admitido igual da `LedgerError` | Correcto para esta fase (D26 e). |
| `capital()` y `mark()` recorren todo | No es de corrección; medir cuando exista el loop. |

**Confianza: MEDIA.** Leyó entero el código del rango y confirmó ejecutando V1 a V5, V8, V9, D1 y D2. No corrió tests del repo por falta de dependencias.
