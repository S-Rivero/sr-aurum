# SEGURIDAD OPERATIVA, RED Y ALCANCE MULTI-USUARIO (SR-AURUM GO 1.23)
**Guía Normativa de Auditoría Previa a Conectividad Externa y Escalamiento Multi-Tenant**

---

> **Propósito:**  
> Dejar asentados en la documentación oficial los controles de seguridad que deben auditarse y cumplirse de forma obligatoria antes de conectar el motor con el mundo exterior (**Fase 4: Binance REST/WebSocket** y **Fase 6: Operativa en Vivo**) y antes de habilitar soporte para **múltiples cuentas o múltiples usuarios** en el futuro.  
> Este documento complementa las **Invariantes 4, 5, 9, 10, 11 y 12** de [`INVARIANTES.md`](../INVARIANTES.md).

---

## 1. Separación Estructural de Configuración (Base Preventiva)

Para preservar integridad, reproducibilidad y aislamiento entre estrategias, cuentas y usuarios futuros, ningún archivo de configuración puede mezclar niveles de responsabilidad:

1. **Catálogo de Sistema / Exchange (Compartido, Solo Lectura Operativa):**
   - Reglas del mercado (`instruments`, `tick_size`, `step_size`, `min_notional`, `known_gaps`, costos base del exchange).
   - **Prohibido** duplicar o sobreescribir `tick_size` / `step_size` dentro de perfiles de usuario. Un cambio del exchange se actualiza en un único punto del catálogo y rige para todos.
2. **Plantillas de Estrategia (Lógica Inmutable Versionada):**
   - Definen indicadores, reglas booleanas y parámetros declarados con valores por defecto y rangos seguros (ej. `trend_ema_rsi@v1`).
   - **Prohibido** incrustar capital personal, `Leverage` de cuenta, `fees` privados o credenciales dentro de una plantilla.
   - **Inmutabilidad lógica:** retocar parámetros numéricos permitidos se hace desde el perfil o runner (override); cambiar condiciones lógicas o indicadores exige crear una nueva versión o plantilla propia (ej. `@v2`), nunca editar in-place una plantilla compartida.
3. **Perfil de Usuario / Cuenta (Aislable por Operador):**
   - Define `capital`, modo de sizing, descuentos/tier de comisiones propios, overrides numéricos de plantilla y **`credential_ref`** (identificador lógico).
   - **Prohibido** guardar claves API reales, secrets o tokens en archivos `.yaml`/`.json`/Git (**Invariante 10**). Toda credencial real se resuelve en tiempo de ejecución desde variables de entorno o un gestor de secretos.

---

## 2. Auditoría de Seguridad de Red y Conectividad con Binance (Pre-Fase 4 y Fase 6)

Antes de habilitar cualquier adaptador de red real (`REST` / `WebSocket`) hacia Binance, se debe ejecutar una auditoría de seguridad cubriendo los siguientes controles:

### 2.1 Transporte, Autenticación y Secretos
- **TLS Estricto:** Toda comunicación HTTP y WebSocket (`https://`, `wss://`) debe validar certificados X.509 completos. Queda prohibido usar `InsecureSkipVerify: true`.
- **Firmas y Ventana Temporal:**
  - Firma criptográfica HMAC-SHA256 (o Ed25519) sobre la carga canónica de la petición.
  - Uso de `recvWindow` acotado y verificación periódica de deriva de reloj (*clock skew*) contra la hora oficial del servidor de Binance antes de firmar órdenes.
- **Permisos Mínimos en Binance (Invariante 9):**
  - La API Key debe operar con **retiros terminantemente deshabilitados** y **whitelist de IP fija** del nodo de ejecución.
  - Separar credenciales de `testnet` vs `mainnet` con nombres lógicos distintos (`credential_ref`), impidiendo envíos accidentales a producción con configuración de prueba.
- **Cero Fugas en Logs y Errores:**
  - Los logs estructurados, errores envueltos (`fmt.Errorf`), reportes y snapshots de estado jamás deben imprimir API keys, secrets, headers `X-MBX-APIKEY` ni firmas.

### 2.2 Integridad de Mensajes, Red e Idempotencia
- **Validación de Entradas Externas (Zero-Trust ante Payloads):**
  - Todo mensaje recibido por REST o WebSocket (`kline`, `executionReport`, `account`, `bookTicker`) debe validarse estrictamente antes de entrar al motor: símbolo esperado, timestamp monotónico/no corrupto, conversión segura desde texto decimal a punto fijo $10^{-8}$ (`pkg/domain`) sin `float64` en montos ni `panic` no controlado por JSON malformado.
- **Idempotencia y Reconciliación (Invariantes 4 y 5):**
  - Toda orden saliente lleva `clientOrderId` determinístico (`crypto/sha256`).
  - Ante timeout de red o desconexión `5xx`, consultar el estado real en Binance antes de reintentar para evitar duplicación o desincronización de posición.
- **Rate Limiting, Timeouts y Protección de Posición (Invariante 12):**
  - Todo cliente HTTP/WS debe definir timeouts explícitos (`Dial`, `TLSHandshake`, `ResponseHeader`, `Read/Write`), manejo de `HTTP 429` / `418` con backoff exponencial y circuit breaker que dispare apagado seguro (HALT) sin dejar posiciones sin `Stop Loss` en reposo en el servidor de Binance.

### 2.3 Higiene de Dependencias y Artefactos Go
- Mantener mínima la superficie de dependencias externas en `go.mod`.
- Antes de cerrar Fase 4 y Fase 6, ejecutar auditoría determinista de vulnerabilidades e integridad:
  - `go mod verify`
  - `govulncheck ./...`
  - Revisión de `.gitignore` y escaneo de historial para garantizar cero secretos ni bases `.db` commiteados (**Invariante 10**).

---

## 3. Auditoría de Validación y Verificación de Alcance Multi-Usuario (Futuro)

Si el sistema evoluciona de operador único local a un servicio o daemon compartido con múltiples usuarios o cuentas, ninguna ejecución podrá operar sin cumplir esta matriz de aislamiento:

### 3.1 Autenticación y Autorización por Alcance (*Scope Enforcement*)
- **Regla *Deny-by-Default*:** Ningún endpoint, job programado ni comando multi-tenant puede operar sin un `UserContext` autenticado y verificado.
- **Verificación de Propiedad en cada Operación (Anti-IDOR):**
  - Toda consulta o mutación sobre perfiles, balances, órdenes, `Ledger`, backtests o métricas debe verificar explícitamente que el `user_id` del sujeto autenticado sea dueño del recurso solicitado (`resource.OwnerUserID == ctx.UserID`).
  - Prohibido confiar únicamente en un ID enviado por el cliente/CLI sin validar contra la sesión o identidad autorizada.

### 3.2 Aislamiento de Secretos, Rutas y Contabilidad
- **Aislamiento Estricto de `credential_ref`:**
  - Un usuario `A` nunca debe poder referenciar, listar ni resolver una `credential_ref` perteneciente a un usuario `B`. El namespace o tabla de resolución de credenciales debe exigir coincidencia de `(user_id, account_id, credential_ref)`.
- **Prevención de *Path Traversal* en Configs y Plantillas:**
  - Toda resolución de nombres de archivo a partir de IDs (`profile_id`, `template_id`, `user_id`) debe validarse mediante lista blanca de caracteres (ej. slug estricto) y `filepath.Clean` + verificación estricta de que la ruta resuelta permanece dentro de `Paths.ConfigDir` (o subdirectorio asignado al usuario).
- **Aislamiento de Ejecución y Estado (Extensión de Invariante 3):**
  - Cada `(user_id, account_id, sleeve_id)` ejecuta con su propio `Ledger`, su propia instancia de `TradingLoop` y su propio registro de auditoría, sin compartir caja, margen ni límites de rate-limit globales sin cuotas por usuario.
- **Trazabilidad Completa (Audit Trail):**
  - Cada orden y corrida debe registrar en disco (`ledger` / log de auditoría): `user_id`, `account_id`, `profile_id`, `template_id@version`, hash de parámetros efectivos y `clientOrderId`.

---

## 4. Checklist de Compuerta (Gates por Etapa)

| Etapa | Gate de Seguridad Obligatorio |
| :--- | :--- |
| **Bloque 2.B (Config & Plantillas)** | Separación estricta Sistema / Plantilla Inmutable / Perfil; uso exclusivo de `credential_ref`; validación anti-traversal en carga de archivos; sin secretos en Git. |
| **Fase 4 (Conexión Binance)** | Auditoría TLS, firma HMAC + `recvWindow` + clock skew, `govulncheck ./...`, whitelist IP + retiros OFF, timeouts, manejo de `429/418`, idempotencia y Server-Side SL. |
| **Pre-Multi-Usuario** | AuthN/AuthZ en todas las rutas/comandos, verificación explícita de ownership por `user_id`, aislamiento de `credential_ref` y cuotas/Ledgers aislados por tenant. |
