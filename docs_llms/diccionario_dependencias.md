# DICCIONARIO_DEPENDENCIAS (Go 1.23)
Invariantes 7 y 12: Cero dependencias externas innecesarias. Prioridad absoluta a la biblioteca estándar de Go.

## 1. Tabla Canónica de Paquetes Autorizados por Propósito

| Propósito | Paquete Oficial Autorizado | Cuándo Usar | Paquetes PROHIBIDOS |
|:---|:---|:---|:---|
| **Errores Estáticos** | `"errors"` | Errores centinela constantes (`errors.New("...")`) | No usar `fmt.Errorf` si el mensaje no tiene variables |
| **Errores con Formato** | `"fmt"` | Errores dinámicos con `%w`, `%s`, `%d` (`fmt.Errorf`) | `github.com/pkg/errors` |
| **Aritmética y Números** | `"math"`, `"math/bits"` | Constantes (`math.MaxInt64`), registros de 128 bits | Paquetes matemáticos de floats externos |
| **Strings y Conversión** | `"strings"`, `"strconv"` | Normalización (`ToLower`, `TrimSpace`), enteros a string | Regex (`regexp`) en el hot-path |
| **Fechas y Tiempos** | `"time"` | Pausas, duraciones (`time.Duration`), ticks | Paquetes de fechas externos (`jinzhu/now`, etc.) |
| **Concurrencia y Control** | `"context"`, `"sync"` | Cancelación de queries (`ctx`), mutexes | Canales sin buffer en bucles de alto throughput |
| **Base de Datos** | `"database/sql"` | Conexiones, queries, transacciones | ORMs (`gorm`, `sqlx`, `ent`) |
| **Driver SQLite** | `_ "github.com/mattn/go-sqlite3"` | Registro CGO del driver (SÓLO en `conn.go`) | Importar drivers directos en repositorios |
| **Streams (Go 1.23)** | `"iter"` | Iteradores secuenciales de bajo consumo de RAM (`iter.Seq2`) | Canales Go para streaming de base de datos |
| **Serialización YAML** | `"gopkg.in/yaml.v3"` | Lectura de archivos `.yaml` de configuración | `"gopkg.in/yaml.v2"`, paquetes no oficiales |
| **Serialización JSON** | `"encoding/json"` | Payloads JSON de exchanges | `"github.com/json-iterator/go"` |
| **Testing y Rutas** | `"testing"`, `"os"`, `"path/filepath"` | Suites unitarias y resolución portable de paths | Suites externas pesadas (`testify`, `gocheck`) |

## 2. Reglas Críticas de Compilación e Imports
1. **Cero Import Especulativo:** Importar ÚNICAMENTE paquetes que tengan al menos una llamada activa en el código. En Go, un import sin usar aborta la compilación (`imported and not used`).
2. **Higiene de Errores:** Si el archivo solo devuelve errores fijos predefinidos (como `ErrVolumeOverflow`), importar solo `"errors"` y NO importar `"fmt"`.
3. **Cierre de Cursores SQL:** Siempre cerrar los cursores con `defer rows.Close()` inmediatamente después de validar el error de `db.Query` o `db.QueryContext`.
