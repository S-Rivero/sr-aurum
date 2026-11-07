---
name: skill-manage-rules
description: Administrador y sincronizador determinista de reglas humanas y compilación a formato LLM (.ai/rules/human -> .ai/rules/compiled). Úsalo para registrar nuevas dependencias en modo Append-Only o añadir reglas de proyecto.
---

# SKILL: ADMINISTRADOR Y SINCRONIZADOR DE REGLAS DUALES

## 1. Propósito
Este skill gestiona la arquitectura de reglas en dos capas:
1. **Capa Humana (`.ai/rules/human/*.md`):** Fuente de la verdad redactada para ingenieros con explicaciones completas, tablas y fundamentos.
2. **Capa LLM (`.ai/rules/compiled/*`):** Archivos limpios generados por script (`dependencias.json`, `tipos_dominio.json`, `reglas_compilacion.md`) de máxima densidad y cero ruido.

---

## 2. Indicadores en Frontmatter Obligatorios

Todo nuevo archivo en `.ai/rules/human/` DEBE comenzar con el bloque YAML:

### Caso A: Tabla Markdown (Compila a JSON con múltiples campos o clave-valor)
```yaml
---
llm_export:
  target: "<nombre_archivo>.json"
  tipo: "tabla"
  clave: "<Nombre Columna Clave>"
  valores:
    campo_1: "<Nombre Columna 1>"
    campo_2: "<Nombre Columna 2>"
---
```

### Caso B: Sección Específica (Compila a Markdown limpio)
```yaml
---
llm_export:
  target: "<nombre_archivo>.md"
  tipo: "seccion"
  seccion: "## <Título Exacto de la Sección>"
---
```

### Caso C: Bloque Delimitado
```yaml
---
llm_export:
  target: "<nombre_archivo>.md"
  tipo: "bloque"
---
```

---

## 3. Protocolo de Registro de Nuevas Dependencias (Append Mode)

Cuando una tarea requiera una biblioteca no existente:
1. Verificar que respete el **Invariante 12** (sin dependencias CGO ocultas, sin memory leaks).
2. Abrir `.ai/rules/human/dependencias.md`.
3. Agregar la fila a la tabla canónica:
   `| **Propósito** | "paquete" | Cuándo usar | Paquetes prohibidos |`
4. Ejecutar el sincronizador:
   ```powershell
   python .ai/runner/sync_rules.py
   ```
5. Verificar que `.ai/rules/compiled/dependencias.json` refleje la nueva dependencia enriquecida.
