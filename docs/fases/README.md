# Disenos detallados por fase

Uno por fase (numeracion vigente desde el 2026-10-09: ver `../FASES.md`), generado con `../PLANTILLA_DISENO_FASE.md` a partir de los
requerimientos de `../FASES.md`. Se aprueba antes de escribir codigo.

| Fase | Diseño | Estado |
|---|---|---|
| 1. Datos | `FASE_1_DISENO.md` | Cerrada. 18 pasos de construccion (seccion 7), rama `Fase_1-Datos`. |
| 2. Motor de backtest | `FASE_2_DISENO.md` | Diseño **aprobado** (2026-10-14), en construccion. Rama `fase_2-motor`. |

Los reportes de los gates de cada fase (design-reviewer, mutation-tester,
security-reviewer) estan en `../reportes_agentes/<agente>/`, uno por pasada y
con version en el nombre (p. ej. `REPORTE_MUTACION_FASE1_v0.6.md`). Los resultados de
la corrida real de la Fase 1 estan en `../research/`: `HUECOS.md`,
`RESULTADO_PAXG.md` y `REFERENCIA_INDICADORES.md`.
