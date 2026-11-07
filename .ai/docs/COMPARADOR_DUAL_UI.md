# Comparador Dual / Tripartito Interactivo (UI de Auditoría)

> **Módulo:** `.ai/runner/generate_comparator_ui.py`  
> **Integración:** Nativa en `atomic_local_runner.py` vía `--dual` o `--comparator`  
> **Compatibilidad:** Agnóstico al proyecto y lenguaje (Go, Python, TypeScript, Rust). Funciona 100% offline sin servidores Node/React: abre directamente con doble clic en cualquier navegador web.

---

## 1. Propósito y Filosofía

Cuando ejecutamos el arnés local en modo **Dual-Sampling (Best-of-2: Strict vs. Free)**:
* **Candidato Strict ($T=0.20$, Top-P=0.90):** Solución conservadora, lineal y determinista que sigue al pie de la letra las reglas.
* **Candidato Free ($T=0.60$, Top-P=0.95):** Solución exploratoria que busca atajos semánticos, composiciones idiomáticas o estructuras más compactas.

Comparar estas variantes leyendo archivos completos en el editor de código causa fatiga y riesgo de pasar por alto pequeñas diferencias en variables, manejo de errores o alocaciones de memoria.

El **Comparador Dual** resuelve esto generando una interfaz HTML/Tailwind autónoma de 4 columnas sincronizadas que permite auditar función por función en pocos minutos.

```
┌─────────────────────────────────────────────────────────────────────────────────────────────────┐
│ HEADER: Selector de Tarea (Pestañas) | [Audit Izq/Der] | [3 Col / 2 Col / Diff] | [📋 Exportar] │
├───────────────┬─────────────────────────┬─────────────────────────┬─────────────────────────────┤
│ 1. AUDITORÍA  │ 2. BASELINE (Opcional)  │ 3. STRICT (T=0.20)      │ 4. FREE (T=0.60)            │
│ [Base|Str|Fre]│ Código original legacy  │ Líneas en Esmeralda     │ Líneas en Púrpura           │
│ Altura exacta │ Nivelado por función    │ Resaltado de diff       │ Resaltado de diff           │
│ Bloque x Blq  │ Espaciadores (·)        │ Idéntico = Fondo Oscuro │ Idéntico = Fondo Oscuro     │
└───────────────┴─────────────────────────┴─────────────────────────┴─────────────────────────────┘
  ▲                                                                                             ▲
  └────────────── SCROLL SINCRONIZADO EN LOCKSTEP MATEMÁTICO (0 SALTOS AL VOTAR) ───────────────┘
```

---

## 2. Características Clave del Comparador

### 2.1 Nivelación Horizontal por Función (`align_all_blocks`)
Dado que todos los candidatos parten del mismo `skeleton` con stubs neutros, el parser descompone cada variante en bloques canónicos (`func:Name`, `type:Name`, `const`, `header`). 
* Calcula la longitud máxima de cada bloque: $\text{max\_len} = \max(\text{len}_B, \text{len}_S, \text{len}_F)$.
* Rellena las variantes más cortas con filas espaciadoras rayadas (`·`).
* **Resultado:** La firma de cada función arranca en el **mismo renglón exacto horizontal** en todas las columnas.

### 2.2 Diffs Visuales Resaltados en Tiempo Real
El comparador no muestra texto plano; detecta las discrepancias línea por línea:
* **Líneas Idénticas:** Fondo oscuro estándar sin distracciones.
* **Discrepancia Strict vs. Free:**
  * En **Strict:** Resaltado verde esmeralda (`rgba(16, 185, 129, 0.13)`) + borde izquierdo verde (`border-emerald-500`) + número de línea verde negrita.
  * En **Free:** Resaltado púrpura (`rgba(168, 85, 247, 0.13)`) + borde izquierdo púrpura (`border-purple-500`) + número de línea púrpura negrita.
* **Mejora Conjunta sobre Baseline:** Resaltado tenue cuando ambos candidatos coincidieron pero mejoraron el código original.
* **Espaciadores (`·`):** Patrón rayado diagonal tenue que indica ausencia de la línea en esa variante.

### 2.3 Columna de Auditoría Dedicada e Inteligente
En lugar de banners horizontales que interrumpen la lectura del código, la botonera de decisión vive en su **propia columna vertical**:
* Cada tarjeta de decisión (`audit-block-card`) tiene la altura matemática exacta del bloque de código (`height: line_count * 1.5em`).
* **Scroll Lockstep:** Al deslizar la rueda del ratón, las 4 columnas se mueven en perfecta sincronía.
* **Retención de Scroll (Zero-Jump):** Al hacer clic en un veredicto (`Base`, `Strict`, `Free` o `💬 Discutir`), el estado se guarda en `localStorage` y la UI actualiza únicamente los botones activos sin resetear el scroll (`mockElement.scrollTop`). No hay saltos de pantalla.

### 2.4 Soporte Nativo para Fases Nuevas (Modo 2 Columnas)
* **Fases de Migración (con código preexistente):** Botón `3 Col` activo mostrando Baseline + Strict + Free.
* **Fases Nuevas (sin baseline preexistente):**
  * La cabecera incluye el toggle `[2 Col (Strict vs Free)]`.
  * La columna de Baseline se oculta por completo y los candidatos Strict y Free se expanden al **50% / 50% de la pantalla**.
  * La botonera de auditoría adapta su grilla a 3 opciones: `[Strict]`, `[Free]`, `[💬]`.
  * Si la carpeta de la fase no contiene un directorio `baseline`, el comparador **entra en modo 2 Columnas de forma 100% automática**.

### 2.5 Campo de Notas y Sugerencias Humanas por Función
* Cada tarjeta de decisión incluye un campo integrado `💡 Observación / sugerencia...` que se activa en funciones de 5+ líneas o automáticamente al pulsar **`💬 Discutir`**.
* Las notas se persisten en tiempo real en `localStorage` (`aurum_phase1_audit_notes`).
* Permite anotar ideas de refactorización (ej. *"usar cs.IsEmpty() y cs.Len() en vez de len(cs.Candles)"*) sin salir de la vista de código.

### 2.6 Exportador al Portapapeles para Revisión Conjunta
* El botón **`📋 Copiar Resumen para Chat`** recopila todas las decisiones y notas tomadas en la sesión y las formatea en Markdown estructurado listo para pegar en el chat del asistente o PR de GitHub:
  ```markdown
  #### T3 domain series (pkg/domain/series.go)
    - `OpensFloat()`: **💬 DISCUTIR EN CONJUNTO**
      > 💡 *Sugerencia/Observación:* usar cs.IsEmpty() y cs.Len() para encapsular el acceso
  ```

---

## 3. Comandos de Uso

### Opción A: Automático tras ejecución Dual del Runner
Cuando ejecutas el runner con `--dual`, el comparador se compila automáticamente al finalizar:
```powershell
python .ai/runner/atomic_local_runner.py --plan .ai/tasks/<nombre_fase>/local_tasks.json --dual
```
*Salida generada:* `.ai/tasks/<nombre_fase>/comparador_tripartito.html`

### Opción B: Generación bajo demanda con el Runner
Si ya ejecutaste las tareas y solo quieres re-generar o refrescar el HTML:
```powershell
python .ai/runner/atomic_local_runner.py --plan .ai/tasks/<nombre_fase>/local_tasks.json --comparator
```

### Opción C: Ejecución directa del Script Standalone
Sin necesidad de invocar al runner:
```powershell
python .ai/runner/generate_comparator_ui.py --plan .ai/tasks/<nombre_fase>/local_tasks.json
```
O especificando una ruta de salida personalizada:
```powershell
python .ai/runner/generate_comparator_ui.py --plan .ai/tasks/<nombre_fase>/local_tasks.json --output mi_comparador.html
```

---

## 4. Guía de Portabilidad al Otro Proyecto

Para llevar esta herramienta a tu otro proyecto que ya cuenta con el runner local:

### Paso 1: Copiar los 2 archivos del runner
Copia desde este repositorio (`sr-aurum`):
1. `.ai/runner/generate_comparator_ui.py` $\to$ `<otro-repo>/.ai/runner/generate_comparator_ui.py`
2. `.ai/runner/atomic_local_runner.py` $\to$ `<otro-repo>/.ai/runner/atomic_local_runner.py`

*(O copia directamente la carpeta `.ai/runner/` desde `atomic_local_kit/`)*.

### Paso 2: Verificar la estructura de candidatos
El generador busca automáticamente los candidatos en:
* `.ai/candidates/<task_id>/candidate_strict.<ext>`
* `.ai/candidates/<task_id>/candidate_free.<ext>`
* `.ai/candidates/<task_id>/strict_meta.json`
* `.ai/candidates/<task_id>/free_meta.json`

Si ejecutaste el runner con `--dual`, estos archivos ya se generan de manera estándar en cada tarea.

### Paso 3: Generar y Abrir
Ejecuta en la terminal del nuevo proyecto:
```powershell
python .ai/runner/generate_comparator_ui.py --plan .ai/tasks/<tu_fase>/local_tasks.json
```
Abre el archivo `.html` resultante con cualquier navegador:
```powershell
Start-Process .ai/tasks/<tu_fase>/comparador_tripartito.html
```
Listo. Tienes la suite de auditoría comparativa funcionando con soporte para 2 columnas, 3 columnas, diffs resaltados y exportación instantánea.
