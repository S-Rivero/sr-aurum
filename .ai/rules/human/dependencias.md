---
llm_export:
  target: "dependencias.json"
  tipo: "tabla"
  clave: "Paquete Oficial Autorizado"
  valores:
    proposito: "Propósito"
    cuando_usar: "Cuándo Usar"
    prohibido: "Paquetes PROHIBIDOS"
---

# DICCIONARIO UNIVERSAL DE DEPENDENCIAS (Go 1.23)
Invariantes 7 y 12: Cero dependencias externas innecesarias. Prioridad absoluta a la biblioteca estándar de Go.

Este documento es la fuente canónica de paquetes permitidos en el proyecto `sr-aurum`. Cualquier biblioteca no listada aquí está estrictamente prohibida a menos que sea registrada mediante el protocolo Append-Only.

---

## 1. Tabla Canónica de Paquetes Autorizados por Propósito

| Propósito | Paquete Oficial Autorizado | Cuándo Usar | Paquetes PROHIBIDOS |
|:---|:---|:---|:---|
| **Errores Estáticos** | `"errors"` | Errores centinela constantes (`errors.New("...")`) | No usar `fmt.Errorf` si el mensaje no tiene variables |
| **Errores con Formato** | `"fmt"` | Errores dinámicos con `%w`, `%s`, `%d` (`fmt.Errorf`) | `github.com/pkg/errors` |
| **Aritmética y Números** | `"math"`, `"math/bits"` | Constantes (`math.MaxInt64`), registros de 128 bits | Paquetes matemáticos de floats externos |
| **Strings y Conversión** | `"strings"`, `"strconv"` | Normalización (`ToLower`, `TrimSpace`), enteros a string | Regex (`regexp`) en el hot-path |
| **Fechas y Tiempos** | `"time"` | Pausas, duraciones (`time.Duration`), ticks | Paquetes de fechas externos (`jinzhu/now`, etc.) |
| **Concurrencia y Control** | `"context"`, `"sync"`, `"sync/atomic"` | Cancelación de queries (`ctx`), mutexes y contadores atómicos lock-free | Canales sin buffer en bucles de alto throughput |
| **Base de Datos** | `"database/sql"` | Conexiones, queries, transacciones | ORMs (`gorm`, `sqlx`, `ent`) |
| **Driver SQLite** | `_ "modernc.org/sqlite"` | Registro Pure Go (`CGO_ENABLED=0`) del driver SQLite (SÓLO en `conn.go`, Refuerzo R4) | Importar drivers directos en repositorios o `github.com/mattn/go-sqlite3` |
| **Estructuras y Ordenamiento** | `"container/list"`, `"sort"` | Lista doblemente enlazada LRU (`FeatureCache`) y búsqueda binaria/ordenamiento determinista | Librerías externas de caché LRU o colecciones genéricas pesadas |
| **CLI y Flags** | `"flag"` | Parseo de argumentos en comandos oficiales (`cmd/sweep`, etc.) | Frameworks CLI pesados (`cobra`, `urfave/cli`) |
| **Streams (Go 1.23)** | `"iter"` | Iteradores secuenciales de bajo consumo de RAM (`iter.Seq2`) | Canales Go para streaming de base de datos |
| **Serialización YAML** | `"gopkg.in/yaml.v3"` | Lectura de archivos `.yaml` de configuración (`KnownFields(true)`) | `"gopkg.in/yaml.v2"`, paquetes no oficiales |
| **Serialización JSON** | `"encoding/json"` | Payloads JSON de exchanges y hashes canónicos | `"github.com/json-iterator/go"` |
| **Hashing y Trazabilidad** | `"crypto/sha256"`, `"encoding/hex"` | `TemplateSHA256`, `EffectiveParamsSHA256` y `clientOrderId` | MD5, SHA1, paquetes de hash externos |
| **Validación IDs (Load-Time)** | `"regexp"`, `"bytes"` | Validación anti-path-traversal en load-time y normalización CRLF->LF | Usar `regexp` dentro del hot-path |
| **Testing y Rutas** | `"testing"`, `"os"`, `"path/filepath"` | Suites unitarias y resolución portable de paths | Suites externas pesadas (`testify`, `gocheck`) |

---

## 2. Política de Registro Append-Only
Si una tarea de una fase futura requiere un paquete nuevo (ej. compresión zstd, conectores websocket, matrices BLAS):
1. **No se improvisa en el código:** Se registra primero en esta sección en modo append con su propósito y justificación.
2. **Revisión de Invariante 12:** Debe verificarse que la biblioteca no añada dependencias transitivas en C ni cree alocaciones en el hot path.

### Paquetes Nuevos Autorizados (Append Mode):
- **`gopkg.in/yaml.v3` (`v3.0.1`)** *(Fase 2.B, 2026-11-15)*: Pure Go sin CGO ni dependencias transitivas en C. Uso restringido exclusivamente al arranque/load-time en `internal/config` con `KnownFields(true)` y validación estricta de `yaml.Node` (`!!str`), cero alocaciones en el hot-path.
- **`modernc.org/sqlite` (Pure Go, `CGO_ENABLED=0`)** *(Fase 3 / Refuerzo R4, 2026-11-21)*: Reemplaza la referencia legada CGO (`mattn/go-sqlite3`) en la tabla canónica; registro unificado exclusivamente en `internal/storage/sqlite/conn.go` (`OpenMarketReadOnly` y `OpenSQLiteReadWrite`).
- **Stdlib Go 1.23 Fase 3 (`"container/list"`, `"sync/atomic"`, `"flag"`, `"sort"`)** *(Fase 3 / M1, 2026-11-21)*: Biblioteca estándar sin dependencias externas para LRU acotado en bytes, métricas atómicas de caché, ordenamiento/búsqueda binaria y CLI `cmd/sweep`.
