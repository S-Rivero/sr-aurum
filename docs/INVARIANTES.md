# INVARIANTES DURAS DE SR-AURUM (GO 1.23)
**Contrato Inmutable de Arquitectura, Contabilidad y Seguridad Operativa**

---

> **Aviso para Desarrolladores y Modelos de IA:**  
> Las siguientes 13 reglas son **invariantes duras no negociables**. Ninguna optimización, refactorización o cambio de código que viole una sola de estas reglas puede ser aceptado, aunque todos los tests compilen o pasen. Si una invariante contable, de datos o de tipado se rompe en tiempo de ejecución o en revisión de código, el sistema dispara un `panic(...)` inmediato (HALT de emergencia) o se rechaza el commit.

---

## Índice Rápido de Invariantes

| # | Invariante | Dominio / Componente | Regla de Oro |
| :---: | :--- | :--- | :--- |
| **1** | **Sin Look-Ahead Bias** | Datos / Reglas | Toda vela usada está CERRADA. Causalidad estricta $[0..t]$. |
| **2** | **Ningún `float` Toca Dinero** | Dominio / Ledger | Precios, cantidades y saldos son enteros fijos ($10^{-8}$). |
| **3** | **Invariante Contable Exacta** | Ledger | $\text{Inicial} + \text{PnL} - \text{Fees} - \text{Funding} == \text{Actual}$ bit a bit. |
| **4** | **El Exchange es la Fuente de Verdad** | Venue / Binance | El estado de la cuenta se reconcilia contra el exchange. |
| **5** | **Idempotencia de Órdenes** | Órdenes / Red | `clientOrderId` determinístico vía hash (`crypto/sha256`). |
| **6** | **Tracking Error Cero** | Engine / Reglas | Mismo código de decisión en Backtest y Live. |
| **7** | **Mesetas, No Picos (No Overfitting)** | Sweeper / Métricas | La estrategia debe funcionar en una meseta de parámetros vecinos. |
| **8** | **Holdout Sellado** | Research / Datos | El dataset final se prueba UNA sola vez. Si falla, se descarta. |
| **9** | **Retiros Deshabilitados en API Key** | Seguridad Operativa | Whitelist de IP y retiros bloqueados en Binance. |
| **10**| **Cero Secretos ni Bases en Git** | Seguridad / CI | `.gitignore` estricto; nada de `.db`, `.env` ni claves en Git. |
| **11**| **Single Source of Truth para Rutas** | Configuración / Paths | Prohibido hardcodear rutas. Todo path es dinámico y centralizado. |
| **12**| **Blindaje de Posición (Server-Side Stops)**| Seguridad Financiera | Toda posición abierta debe tener Stop Loss en reposo en Binance. |
| **13**| **Tipado Centralizado en Domain** | Dominio / Tipado | Prohibido usar primitivos crudos. Tipos y constructores únicos en `pkg/domain`. |

---

## Especificación Detallada de Cada Invariante

### Invariante 1: Sin Look-Ahead Bias (Causalidad Temporal)
- Toda vela utilizada para alimentar indicadores o tomar decisiones debe estar **completamente cerrada**.
- Una vela con etiqueta temporal $t$ que cierra en $t + \Delta$ recién es visible y operable en $t + \Delta$.
- Ninguna serie o cálculo puede mutar valores pasados al incorporar datos futuros (invariancia por truncamiento).

### Invariante 2: Ningún `float` Toca Dinero (Fixed-Point $10^{-8}$)
- Toda magnitud financiera (precios, cantidades, saldos de caja, margen, comisiones y funding) se representa exclusivamente mediante enteros fijos escalados a $10^{-8}$ (`domain.Price`, `domain.Qty`, `domain.Amount`).
- Las multiplicaciones monetarias intermedias ($\text{Precio} \times \text{Cantidad}$) se realizan obligatoriamente en **128 bits** con `domain.MulDiv` (`math/bits`) para prevenir desbordes (*integer overflow*).
- Los números de punto flotante (`float64`) son de uso **exclusivo de la FPU** en la biblioteca de indicadores matemáticos (`pkg/indicators`).

### Invariante 3: Invariante Contable Exacta (Tolerancia Cero)
$$\text{Capital Inicial} + \text{PnL Realizado} - \text{Comisiones} - \text{Funding} == \text{Capital Actual}$$
- Se asierta por igualdad entera bit a bit después de cada evento contable en el Ledger.
- Queda prohibido el uso de tolerancias aproximadas o parches como `max(0, ...)`. Una discrepancia de 1 satoshi ($10^{-8}$) detiene el sistema de inmediato.

### Invariante 4: El Exchange es la Fuente de Verdad
- En modo en vivo, el estado del bot (saldo, margen y posiciones) se reconstruye y reconcilia periódicamente contra los endpoints de Binance.
- Nunca se asume que el estado en memoria RAM es infalible ante caídas de red o desincronizaciones. Divergencia fuera de tolerancia = HALT.

### Invariante 5: Idempotencia por `clientOrderId` Determinístico
- Cada orden enviada a Binance debe llevar un identificador de cliente único derivado determinísticamente mediante hash SHA-256 (combinando estrategia, símbolo y timestamp de la vela).
- Ante una desconexión o timeout de red, un reintento con el mismo `clientOrderId` jamás duplicará la orden en el exchange.

### Invariante 6: Tracking Error Cero entre Backtest y Live
- El backtest y la operativa en vivo comparten de forma obligatoria las mismas interfaces y structs de decisión (`pkg/rules` y `internal/engine`).
- Queda terminantemente prohibido mantener bifurcaciones condicionales de tipo `if isBacktest { ... } else { ... }` dentro de la lógica de evaluación de señales.

### Invariante 7: Mesetas, No Picos (Verificación de Robustez)
- La optimización de estrategias no selecciona parámetros buscando el pico máximo de Sharpe o CAGR.
- Un set de parámetros es válido únicamente si sus combinaciones vecinas inmediatas (meseta) mantienen un rendimiento positivo y estable. Un pico aislado es considerado sobreajuste (accidente estadístico) y se descarta.

### Invariante 8: El Holdout se Mira UNA Sola Vez
- El dataset histórico de reserva (Holdout) está sellado criptográficamente.
- Solo se ejecuta sobre el Holdout la estrategia final que superó las etapas de descubrimiento y verificación en meseta. Si falla en el Holdout, la estrategia queda descartada para siempre; no se permite re-optimizar para ese dataset.

### Invariante 9: Retiros Deshabilitados en la API Key
- En el panel de Binance, la API Key utilizada por el sistema debe tener los permisos de retiro de fondos **terminantemente deshabilitados** y estar restringida a la IP fija del servidor operativo.
- Es el control de seguridad perimetral más crítico del sistema.

### Invariante 10: Cero Secretos ni Bases de Datos en Git
- Ningún archivo `.env`, clave privada, secreto de API ni archivo de base de datos (`.db`, `.db-wal`, `.db-shm`) puede ser commiteado al repositorio.
- El archivo `.gitignore` y los linters de CI auditan activamente este cumplimiento.

### Invariante 11: Single Source of Truth para Rutas y Configuración
- Queda estrictamente prohibido hardcodear rutas absolutas o relativas en el código fuente (`"../../data/market.db"` o `"./config/strategies.yaml"`).
- Toda ruta a archivos de datos, bases de datos o directorios de trabajo se resuelve de forma dinámica y centralizada desde el módulo de configuración (`internal/config`) mediante variables de entorno (ej. `AURUM_DATA_DIR`, por defecto `./data`).
- Cualquier cambio en la estructura de almacenamiento se actualiza en un único archivo de configuración y se propaga automáticamente a todo el sistema.

### Invariante 12: Blindaje de Posición en Exchange (Server-Side Stop Loss)
- Ninguna posición abierta puede existir en el exchange sin que su correspondiente orden de Stop Loss (y Take Profit si aplica) esté **registrada y activa del lado del servidor de Binance (`STOP_MARKET` / `STOP_LOSS_LIMIT`) en reposo**.
- Si el proceso local en Go sufre un pánico, un corte de energía o una desconexión total, el capital **nunca queda desprotegido**: el motor de matching de Binance ejecutará el Stop Loss en el exchange automáticamente.

### Invariante 13: Tipado Centralizado en Domain y Abstracción Dinámica
- **Single Source of Truth para Tipos:** Todos los tipos numéricos y entidades de negocio (`Price`, `Qty`, `Amount`, `Timestamp`, `OrderID`, `TradeID`) deben definirse **exclusivamente en `pkg/domain/types.go`**.
- **Prohibido el uso de primitivos crudos desparramados:** Ningún módulo (`ledger`, `venue`, `storage`, `engine`) puede declarar variables de dinero o precios usando `int64`, `float64` o `string` sueltos. Debe utilizar siempre los tipos de dominio definidos.
- **Constructores y Primitivas Universales Obligatorios:** Toda instanciación y conversión debe realizarse mediante constructores estándar (`NewPrice`, `PriceFromRaw`, `p.ToFloat()`, `p.Raw()`).
- **Encapsulamiento y Restricción Funcional:** Los identificadores opacos (`OrderID`, `TradeID`) no permiten operaciones aritméticas. Las operaciones matemáticas de dinero se restringen a métodos seguros (`Mul()`, `Add()`, `Sub()`, `MulRate()`).
- **Propagación Dinámica:** Si en el futuro se altera la representación interna (por ejemplo, migrar `OrderID` de `int64` a UUID `string`, cambiar `Amount` de `int64` a un nuevo tipo, o ajustar la escala base), **la modificación se realiza en un único archivo de origen (`pkg/domain/types.go`) y se propaga automáticamente a todo el sistema sin refactorizaciones colaterales**.
