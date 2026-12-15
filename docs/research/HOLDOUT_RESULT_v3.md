# Resultado Oficial del Holdout Virgen — Ciclo `v3` (`sr-aurum`)

**Fecha de ejecución:** `2026-11-26`  
**Pre-registro congelado:** [HOLDOUT_PRE_REG_v3.md](HOLDOUT_PRE_REG_v3.md) (`commit 28f6e3e`)  
**Veredicto oficial:** **`FAIL` (NO APROBADO PARA PRODUCCIÓN GENERALIZADA)**  
**Reporte interactivo local:** `temp/reportes_html/v3_holdout_official.html`  

---

## 1. Tabla Maestra — Corrida Única sobre los 7 Activos Vírgenes Sellados

*(Cero parámetros tocados post-congelamiento. Fricción realista `10 bps` comisión + `5 bps` slippage por pata; `1m+1d` nativo con `loop.Run` en `XRPUSDT` y `PAXGUSDT`; `1d` nativo con `loop.RunDaily` en Stooq CSVs; `0` liquidaciones y `0` cierres forzados verificados).*

| Activo | Grupo / Ventana | `B&H` | `SMA200` puro | **`ONLY_A_100`** (`DC25/DC10 SL2.5`) | **`MINI_SW_50`** (`A 100% + D 1x 50%`) | Criterio Pre-Reg |
|---|---|---|---|---|---|---|
| **`XRPUSDT`** | Cripto (`2021-04 -> 2026-10`, `1m+1d`) | `1.47x` (`DD 83.2%`, `Cal 0.09`) | `0.26x` (`DD 96.3%`, `Cal -0.23`) | **`0.61x`** (`-8.6%/a`, `DD 86.1%`, `Cal -0.10`) | **`0.59x`** (`-9.1%/a`, `DD 88.5%`, `Cal -0.10`) | **FAIL** (exigía `>1x`, `DD<45%`, `Cal>B&H`) |
| **`PAXGUSDT`** | Oro Cripto (`2021-04 -> 2026-10`, `1m+1d`) | **`2.37x`** (`DD 28.1%`, **`Cal 0.61`**) | `1.73x` (`DD 26.4%`, `Cal 0.40`) | `1.21x` (`+3.5%/a`, `DD 24.3%`, `Cal 0.14`) | `1.20x` (`+3.3%/a`, `DD 27.0%`, `Cal 0.12`) | **FAIL** (`DD 24.3% > 20%`, pierde vs `B&H` y `SMA200`) |
| **`MELI`** | Growth Alta Vol (`2011-01 -> 2026-10`, `1d`) | **`27.14x`** (`DD 69.1%`, **`Cal 0.34`**) | `5.22x` (`DD 58.2%`, `Cal 0.19`) | `2.41x` (`+5.7%/a`, `DD 51.0%`, `Cal 0.11`) | `1.24x` (`+1.4%/a`, `DD 64.0%`, `Cal 0.02`) | **PARCIAL** (`>1x` y `DD<B&H`, pero `Cal 0.11 << 0.34`) |
| **`GLD`** | ETF Oro (`2011-01 -> 2026-10`, `1d`) | **`2.84x`** (`DD 45.2%`, **`Cal 0.15`**) | `1.92x` (`DD 40.1%`, `Cal 0.11`) | `1.43x` (`+2.3%/a`, `DD 25.0%`, `Cal 0.09`) | `1.37x` (`+2.0%/a`, `DD 25.2%`, `Cal 0.08`) | Frontera: protege DD, pierde en Calmar vs `B&H` |
| **`QQQ`** | Nasdaq-100 (`2011-01 -> 2026-10`, `1d`) | **`15.76x`** (`DD 35.1%`, **`Cal 0.54`**) | `6.76x` (`DD 28.3%`, `Cal 0.46`) | `2.30x` (`+5.4%/a`, `DD 19.7%`, `Cal 0.27`) | `1.64x` (`+3.2%/a`, `DD 30.0%`, `Cal 0.11`) | Frontera: protege DD, pierde feo en retorno/Calmar |
| **`VT`** | Global ETF (`2011-01 -> 2026-10`, `1d`) | **`4.70x`** (`DD 32.6%`, **`Cal 0.32`**) | `2.73x` (`DD 21.2%`, `Cal 0.31`) | **`0.79x`** (`-1.5%/a`, `DD 28.8%`, `Cal -0.05`) | **`0.63x`** (`-2.9%/a`, `DD 40.0%`, `Cal -0.07`) | **FAIL** (negativa en 16 años) |
| **`JNJ`** | Defensiva (`2011-01 -> 2026-10`, `1d`) | **`6.32x`** (`DD 22.1%`, **`Cal 0.56`**) | `1.64x` (`DD 51.6%`, `Cal 0.06`) | `1.41x` (`+2.2%/a`, `DD 30.7%`, `Cal 0.07`) | **`0.96x`** (`-0.3%/a`, `DD 42.3%`, `Cal -0.01`) | Frontera: pierde en retorno, DD y Calmar vs `B&H` |

---

## 2. Diagnóstico Forense (Sin Autoengaño)

1. **`ONLY_A_100` (`DC25 + SMA200 + DC10 + SL 2.5 ATR`) perdió en Calmar contra `Buy & Hold` en 7 de 7 activos vírgenes** y perdió contra `SMA200` puro en **6 de 7**.
2. **`MINI_SW_50` (`A 100% + D Short 1x 50%`) empeoró a `ONLY_A_100` en 7 de 7 activos vírgenes** (menor retorno y mayor MaxDD en todos los casos). El módulo Short `D` queda descartado para producción.
3. **Causa raíz estructural:**
   * En **`XRPUSDT`**, las rupturas de `DC25` sobre `SMA200` ocurren tras picos explosivos de 2–3 días que revierten violentamente, atrapando a `DC25` en el techo y sacándola en el piso con `DC10 / SL 2.5 ATR` (`-38.3%` peor semestre, `DD 86.1%`, `0.61x`).
   * En **Oro y Equities (`PAXG`, `GLD`, `QQQ`, `MELI`, `VT`, `JNJ`)**, salir en `DC10` corta las tendencias en cada pullback normal y obliga a re-entrar mucho más arriba en `DC25`, regalando la mayor parte del recorrido frente a `SMA200` o `B&H`.
4. **Bug crítico detectado y corregido durante la auditoría:** En la primera corrida apareció un falso positivo extremo en `MINI_SW_50` causado por un bug en `internal/research/portfolio/multisleeve.go` (`runMiniSwitchAsymmetric` retiraba el capital antes de aplicar `sa.Return`/`sd.Return` en el día de cierre/Stop-Loss). El bug fue corregido y blindado con test de regresión (`TestRunMultiSleeve_MiniSwitchAppliesExitDayReturn`) antes de emitir esta tabla oficial.

---

## 3. Regla de Disciplina Post-Holdout

* **Prohibido re-optimizar sobre estos 7 activos:** `PAXGUSDT`, `XRPUSDT`, `MELI`, `GLD`, `QQQ`, `VT` y `JNJ` quedan formalmente **consumidos** como Holdout de `v3`.
* **Conclusión operativa honesta:** `ONLY_A_100` demostró edge real en `BTCUSDT` y `ETHUSDT` (y parcial en `SOLUSDT`), pero **no generalizó a altcoins erráticas (`XRP`) ni a activos tradicionales/oro**. Si se avanza a **Fase 4 (Paper Live con `$0` riesgo)**, debe hacerse estrictamente con `ONLY_A_100` (sin `MINI_SW_50`) acotado a `BTC/ETH/SOL` bajo monitoreo vivo, o bien replantear el diseño de señales de fondo antes de escalar a otros activos.
