# Skills Operativas — sr-aurum

Para consultar la descripción detallada, ejemplos de código y cuándo utilizar cada una, remitirse al reporte oficial consolidado:

👉 **[Ver Catálogo Oficial de Skills en docs/skills/CATALOGO_SKILLS.md](../../docs/skills/CATALOGO_SKILLS.md)**

## Directorio de Skills
- [`skill-create-domain-type/`](./skill-create-domain-type/SKILL.md): Factory de Value Objects y simetría de API en `pkg/domain/types.go`.
- [`skill-create-sqlite-repo/`](./skill-create-sqlite-repo/SKILL.md): Persistencia SQLite con transacciones atómicas y streams `iter.Seq2`.
- [`skill-generate-test-candles/`](./skill-generate-test-candles/SKILL.md): Generador determinista de velas sintéticas y trampas para testing.
- [`skill-audit-zero-alloc/`](./skill-audit-zero-alloc/SKILL.md): Auditoría de latencia y cero alocaciones de memoria en el hot-path.
- [`skill-go-docstrings/`](./skill-go-docstrings/SKILL.md): Estándar y validador determinista de docstrings Go estilo V3.
- [`skill-plan-atomic-tasks/`](./skill-plan-atomic-tasks/SKILL.md): Planificación y descomposición lean de fases a tareas atómicas.
- [`atomic/`](./atomic/SKILL.md): Flujo Lean de 2 Sesiones (Co-diseño + Ejecución Continua).
- [`atomic_local/`](./atomic_local/SKILL.md): Variante híbrida con inferencia local (Qwen3-8B / Qwen3-30B MoE).
