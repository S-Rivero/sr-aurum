# Diario de Investigación y Decisiones (`sr-aurum`)

Registro cronológico, conceptual y experimental de **`sr-aurum`**: hipótesis, experimentos ejecutados, resultados reales (incluyendo `FAIL`s de Holdout), bugs críticos detectados y decisiones de rumbo.

> **Objetivos de este directorio:**
> 1. **Retomar en cualquier PC sin perder contexto:** cualquier humano o agente IA puede entender qué se probó, qué funcionó, qué falló y por qué se tomó cada decisión.
> 2. **Transparencia Open Source:** mostrar el proceso científico real detrás del motor cuantitativo, sin ocultar resultados negativos ni sobreajustes.

---

## 1. Protocolo Oficial de Documentación (Obligatorio para todo agente o colaborador)

Todo capítulo, decisión o entrada nueva en `docs/journal/` debe respetar estrictamente las siguientes reglas para mantener consistencia y evitar colisiones de IDs entre fases:

### 1.1 Convención de Nombres y Numeración (3 dígitos)
* **Numeración por fase (`0FN` temporal hasta renumeración correlativa final):**
  * `00N` → Etapa 0: Origen en Python y exploratorio inicial.
  * `01N` → Fase 1: Datos y Mercado (`market.db`, resampleo causal).
  * `02N` → Fase 2 y 2B: Motor Core (`SimVenue`, `Ledger`, `TradingLoop`, YAML/Runtime).
  * `03N` → Fase 3: Sweeper, Indicadores, Research (`v1`–`v3`) y cierre de fase.
  * `04N` → Fase 4: Conexión a Binance + Shadow Live (`v4` en adelante).
* **Capítulos (`capitulos/`):**
  * Formato obligatorio: **`CAP-0FN-fase_<F>_<tema_general>.md`** (todo minúsculas; prefijo separado con `-`, cuerpo con `_`).
  * Usar nombres **generales y sobrios** (ej. `CAP-032-fase_3_research_v2.md`, `CAP-034-fase_3_conclusiones_y_cierre.md`).
  * Evitar fragmentar en exceso: 1 capítulo por hito/ciclo cohesivo (~80–160 líneas).
* **Decisiones (`decisiones/`, estilo ADR):**
  * Formato obligatorio: **`DEC-0FN-<tema_particular>.md`** (todo minúsculas; prefijo separado con `-`, cuerpo con `_`).
  * Usar nombres **particulares y atómicos** (1 decisión estructural por archivo, ~30–50 líneas).
  * **Inmutabilidad:** si una decisión cambia en el futuro, **no se borra ni reescribe**; se crea una nueva `DEC-YYY` y la anterior se marca `Estado: Reemplazada por DEC-YYY`.
* **Resultados Negativos:** centralizados en [EXPERIENCIAS_FALLIDAS.md](EXPERIENCIAS_FALLIDAS.md).
* **Router para IAs:** centralizado en [index_ai.json](index_ai.json) (índice liviano con rutas, estado de fases, experimentos testeados con sus períodos/activos/veredicto y punteros a capítulos y decisiones).

### 1.2 Plantilla Fija de Capítulos (`CAP-0FN-*.md`)
Todo capítulo debe contener exactamente estas **5 secciones**:
1. **Objetivo:** qué problema técnico o hipótesis científica motivó esta etapa.
2. **Qué se construyó / experimentó:** alcance concreto (componentes, estrategias, universos, ventanas, fricción).
3. **Resultados reales:** tablas con números crudos (tanto éxitos como fracasos, sin maquillar).
4. **Hallazgos, Bugs y Autopsia:** qué explicó los números y qué errores técnicos o conceptuales se detectaron.
5. **Decisiones derivadas y Enlaces:** links relativos a `../decisiones/DEC-XXX-*.md`, a `../EXPERIENCIAS_FALLIDAS.md` y a documentos oficiales en `docs/`.

### 1.3 Plantilla Fija de Decisiones (`DEC-0FN-*.md`)
Toda ficha de decisión debe incluir:
* **Cabecera:** `ID`, `Fecha`, `Estado` (`Vigente` | `Reemplazada por DEC-XXX`), `Capítulos relacionados`.
* **1. Contexto / Dilema:** qué pregunta concreta había que resolver.
* **2. Decisión:** resolución clara y accionable.
* **3. Evidencia empírica:** datos exactos que respaldan la decisión.
* **4. Consecuencias y Excepciones:** qué cambia en código/research y qué excepción controlada se permite (si existe).

### 1.4 Regla de Actualización
No se escribe a diario. Se actualiza **solo al cerrar un hito/ciclo** (o al completar una fase histórica faltante), manteniendo sincronizados en el mismo commit: el capítulo, las `DEC-XXX` nuevas, [EXPERIENCIAS_FALLIDAS.md](EXPERIENCIAS_FALLIDAS.md), las tablas de este `README.md` y [index_ai.json](index_ai.json).

---

## 2. Índice de Capítulos

| ID | Capítulo | Fase | Estado | Resumen |
| :---: | :--- | :---: | :---: | :--- |
| `CAP-00N` | *Reservado: Origen Python y exploratorio* | `0` | `PENDIENTE` | A completar por el chat/agente de esa etapa. |
| `CAP-01N` | *Reservado: Fase 1 — Datos y Mercado* | `1` | `PENDIENTE` | A completar por el chat/agente de Fase 1. |
| `CAP-02N` | *Reservado: Fase 2 y 2B — Motor Core y Config* | `2` | `PENDIENTE` | A completar por el chat/agente de Fase 2. |
| `CAP-031` | *Reservado: Fase 3 — Sweeper Core e Indicadores* | `3` | `PENDIENTE` | A completar por el chat/agente de Fase 3 (`B1..B5`). |
| `CAP-032` | [CAP-032-fase_3_research_v2.md](capitulos/CAP-032-fase_3_research_v2.md) | `3` | `COMPLETO` | Freeze `v2.2` → `v2.2.1` (`usr_00000002`), Holdout oficial `2023-10 → 2026-10` (`FAIL` doble) y autopsia 2018–2026. |
| `CAP-033` | [CAP-033-fase_3_research_v3.md](capitulos/CAP-033-fase_3_research_v3.md) | `3` | `COMPLETO` | Ciclo `v3`: 4 familias (A/B/C/D), herramientas Go (`ATR`, ML, Stooq `1d`, Portfolio), bugfix `MiniSwitch` y Holdout Virgen en 7 activos (`FAIL`). |
| `CAP-034` | [CAP-034-fase_3_conclusiones_y_cierre.md](capitulos/CAP-034-fase_3_conclusiones_y_cierre.md) | `3` | `COMPLETO` | Auditoría de 5 IAs externas, cierre de backlog F3 (`risk_basis`, Block Bootstrap, `cmd/sweep report`) y puente a Fase 4 / `v4`. |

---

## 3. Índice de Decisiones (`DEC-XXX`)

*(Los rangos `DEC-00N`, `DEC-01N` y `DEC-02N` quedan reservados para que los agentes de Fases 0, 1 y 2 registren sus decisiones fundacionales sin colisionar IDs).*

| ID | Decisión | Estado | Capítulos |
| :---: | :--- | :---: | :---: |
| `DEC-031` | [Protocolo de Holdout Pre-Registrado y Consumo Irreversible](decisiones/DEC-031-holdout_sellado_y_consumo.md) | `Vigente` | [CAP-032](capitulos/CAP-032-fase_3_research_v2.md), [CAP-033](capitulos/CAP-033-fase_3_research_v3.md) |
| `DEC-032` | [Stops Adaptativos por ATR y `risk_basis` (`CAPITAL_ROI` vs `PRICE_PCT`)](decisiones/DEC-032-stops_adaptativos_atr_y_risk_basis.md) | `Vigente` | [CAP-033](capitulos/CAP-033-fase_3_research_v3.md), [CAP-034](capitulos/CAP-034-fase_3_conclusiones_y_cierre.md) |
| `DEC-033` | [Descarte de Shorts `2x` y Orquestación `Mini-Switch A+D`](decisiones/DEC-033-descarte_shorts_2x_y_miniswitch.md) | `Vigente` | [CAP-033](capitulos/CAP-033-fase_3_research_v3.md) |
| `DEC-034` | [Divorcio de TradFi y Foco 100% en Binance Cripto](decisiones/DEC-034-divorcio_tradfi_y_foco_binance.md) | `Vigente` | [CAP-034](capitulos/CAP-034-fase_3_conclusiones_y_cierre.md) |
| `DEC-035` | [Giro `v4`: De Grid Search + Stops Apretados a Primas Estructurales, Vol-Targeting y DSR](decisiones/DEC-035-giro_v4_primas_vol_target_y_dsr.md) | `Vigente` | [CAP-034](capitulos/CAP-034-fase_3_conclusiones_y_cierre.md) |

---

## 4. Accesos Rápidos

* **Experiencias fallidas y bugs blindados:** [EXPERIENCIAS_FALLIDAS.md](EXPERIENCIAS_FALLIDAS.md)
* **Índice estructurado para agentes IA:** [index_ai.json](index_ai.json)
* **Plan maestro de fases:** [INDICE_FASES.md](../fases/INDICE_FASES.md)
* **Invariantes del sistema:** [INVARIANTES.md](../INVARIANTES.md)
