# PROTOCOLO UNIVERSAL DE REVISIÓN HUMANA Y TRAZABILIDAD (FASES 1 A 6)

Este protocolo define el estándar obligatorio de entrega, reporte y auditoría de código entre el asistente (`Antigravity`) y el revisor humano para todas las fases de desarrollo del proyecto `sr-aurum`.

---

## 1. Filosofía de Calidad y Principios Rectores

1. **Calidad antes que Velocidad de Intentos ($k$):**
   * Un intento $k=1$ rápido no es valioso si el código es descuidado.
   * Si una solución requiere $k=2$ o $k=3$ para pulir detalles pero produce un código más robusto, modular, limpio y seguro, esa solución es **cualitativamente superior**.
   * Las métricas de tiempo o tokens no condicionan ni recortan la calidad arquitectónica.

2. **Nomenclatura Auto-Explicativa (Cero Ambigüedad Cognitiva):**
   * Prohibido usar identificadores genéricos o crípticos (ej. `ts_ms`, `val`, `data`, `res`).
   * Cada variable debe expresar explícitamente su naturaleza de negocio sin depender del contexto:
     * `open_time`: timestamp de apertura de vela (ms).
     * `close_time`: timestamp de cierre de vela (ms).
     * `funding_time_ms`: timestamp de liquidación de funding.
     * `quarantined_at_ms`: timestamp en que una fila corrupta fue aislada.
     * `unscaled_price`: entero en escala 1e-8.
     * `float_price`: representación de punto flotante para indicadores.

3. **Inmunidad a Atajos de LLMs mediante Tests de Frontera (Boundary Resistance):**
   * Las LLMs tienden por naturaleza a satisfacer el camino mínimo para que el test devuelva verde (`PASS`), a veces incurriendo en atajos ingenuos (ej. chequear `len(dst)` en vez de `cap(dst)`).
   * Todo test unitario de aceptación debe contener aserciones obligatorias para:
     * Buffers vacíos con capacidad (`make([]T, 0, N)`), buffers `nil` y buffers insuficientes.
     * Colecciones vacías (`len == 0`) y de 1 solo elemento.
     * Límite exacto de módulo temporal ($t \pmod{\text{dur}} == 0$) y offsets de $\pm 1\text{ ms}$.
     * Casos de desborde numérico (`math.MaxInt64`, ceros, tasas negativas).
   * Ninguna tarea se considera lista para el runner si su test de aceptación no contiene esta batería de blindaje.

---

## 2. Clasificación Dinámica de Tareas por Criticidad

En cada fase del proyecto, las tareas se dividen en dos categorías operativas:

### Tier 1: Cimientos Críticos (Bloqueantes para la Siguiente Fase)
* **Definición:** Algoritmos matemáticos puros, estructuras de datos en memoria (RAM), gestión temporal (prevención de look-ahead bias), hot-path Zero-Alloc y contratos de dominio.
* **Impacto:** Si un cimiento tiene un bug sutil, **contamina matemáticamente todas las fases superiores**.
* **Régimen:** **Exige revisión humana y aprobación explícita** antes de poder pasar a diseñar o ejecutar la fase siguiente.

### Tier 2: Soporte e Infraestructura (Auditoría Asíncrona No Bloqueante)
* **Definición:** Mecanismos de persistencia en disco (tablas SQLite, serializadores, migradores de base de datos), formateadores de reportes humanos, wrappers de I/O y lectura de variables de entorno.
* **Impacto:** Están desacoplados detrás de interfaces y tipos fuertes. Mientras cumplan el contrato de entrada y salida, su implementación interna no altera la matemática financiera.
* **Régimen:** **No bloquean el avance**. El usuario puede auditarlas con calma en paralelo mientras se arranca la fase siguiente.

---

## 3. Estructura Obligatoria del Reporte de Integridad

Al finalizar la implementación de cualquier fase o módulo importante, el agente generará obligatoriamente un **Reporte de Integridad y Trazabilidad** con las siguientes 5 secciones:

### Sección 1: Mapa Funcional ("Qué y Dónde")
Tabla exhaustiva mapeando la anatomía del código nuevo:
* **Ubicación:** Archivo y número de líneas.
* **Símbolo / Firma:** Nombre exacto de la función, struct o interfaz.
* **Propósito de Negocio:** Qué problema financiero o computacional resuelve en una oración.
* **Consumidores:** Quién o qué módulo llama a esta función.

### Sección 2: Diagrama de Flujo Macro (Vista de Pájaro)
Diagrama conceptual simple en formato Mermaid mostrando la tubería a alto nivel:
```text
Origen de Datos ➔ Memoria / RAM ➔ Motor de Transformación ➔ Estructura Final Lista
```

### Sección 3: Diagrama de Flujo Micro (Trazabilidad Granular de Variables)
Diagrama técnico detallado paso a paso con trazabilidad total de variables y operaciones:
* Consulta o entrada exacta ejecutada.
* Variable donde se recibe el dato crudo.
* Formateo / Casting de tipos fuertes aplicado.
* Llamada a función intermedia y parámetros exactos enviados.
* Mutación o acumulación en variables temporales.
* Variable final retornada y estructura expuesta.

### Sección 4: Invariantes y Reglas Críticas Validadas
Verificación de los invariantes aplicables a la fase:
* Garantía contra Look-Ahead Bias (Invariante 1).
* Ausencia de alocaciones en el heap / Zero-Alloc (Invariante 2).
* Paridad bitwise y de centavos contra exchanges (Invariante 6).
* Aislamiento de directorios y portabilidad (Invariante 11).
* Tipado fuerte y seguridad de tipos (Invariante 13).

### Sección 5: Puntos Clave de Inspección Humana (Checklist)
Una lista concisa de **2 a 4 líneas críticas exactas** de código donde el revisor humano debe posar su atención durante la auditoría visual (ej. límites de bucle, guards de overflow, reutilización de slices de memoria, transacciones atómicas).
