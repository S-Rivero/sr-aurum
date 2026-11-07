---
name: skill-create-sqlite-repo
description: >-
  Scaffolding de persistencia SQLite para una nueva entidad de datos en `internal/storage/sqlite`.
  Genera el DDL de tabla con índices compuestos (`venue, symbol, ts_ms`), interfaz en `storage.go`,
  métodos de inserción idempotentes por lotes (`BEGIN IMMEDIATE / COMMIT`), lectura con streams `iter.Seq2` (Go 1.23)
  y tests deterministas en memoria (`:memory:`).
---

# `skill-create-sqlite-repo` — Scaffolding de Persistencia SQLite y Streams

> **Invariantes Relacionados:**
> - **Invariante 10 (Zero `.db` en Git):** Cero archivos `.db` en el repositorio. Todo test usa base en memoria (`:memory:`) o carpetas temporales bajo `AURUM_DATA_DIR`.
> - **Invariante 11 (Rutas Dinámicas):** Respetar siempre `internal/config/paths.go` (`AURUM_DATA_DIR`).
> - **Invariante 13 (Tipeado Fuerte):** Escanear columnas SQL directamente hacia tipos de dominio (`domain.Price`, `domain.VenueType`, etc.) usando sus constructores de frontera.

---

## 1. ¿Cuándo se utiliza esta Skill?
* **Momento:** Cuando el sistema necesita guardar en disco una nueva entidad que deba sobrevivir a reinicios del bot (ej. `Candles`, `Funding`, `Trades`, `Orders`, `Positions`, `Ledger`).
* **Frecuencia:** 1 o 2 veces por módulo de almacenamiento (~4 a 6 veces en todo el ciclo de vida de `sr-aurum`).
* **Problema que previene:** Previene bloqueos de base de datos (`database is locked`), saturación de memoria RAM al leer millones de registros sin cursores, y discrepancias de nombres entre columnas SQL y campos de structs Go.

---

## 2. Componentes Obligatorios de un Repositorio en `sr-aurum`

Todo repositorio de persistencia debe componerse de 4 piezas estándar:

### A. DDL de Tabla e Índices (en `conn.go` o migración)
```sql
CREATE TABLE IF NOT EXISTS <tabla> (
    venue TEXT NOT NULL,
    symbol TEXT NOT NULL,
    ts_ms INTEGER NOT NULL,
    -- campos numéricos en int64 crudo (1e-8)
    campo_price INTEGER NOT NULL,
    campo_qty INTEGER NOT NULL,
    created_at_ms INTEGER NOT NULL,
    PRIMARY KEY (venue, symbol, ts_ms)
) WITHOUT ROWID;

CREATE INDEX IF NOT EXISTS idx_<tabla>_range 
ON <tabla> (venue, symbol, ts_ms ASC);
```

### B. Contrato / Interfaz en `internal/storage/storage.go`
Definir la interfaz de lectura (`Reader`), escritura (`Writer`) o repositorio completo (`Repository`):
```go
type <Entidad>Reader interface {
    Load<Entidad>(ctx context.Context, venue domain.VenueType, symbol domain.Symbol, fromTsMs, toTsMs int64) ([]domain.<Entidad>, error)
    Stream<Entidad>(ctx context.Context, venue domain.VenueType, symbol domain.Symbol, fromTsMs, toTsMs int64) iter.Seq2[domain.<Entidad>, error]
}
```

### C. Inserción Idempotente por Lotes (`InsertBatch`)
* **Transacciones:** Usar siempre `tx, err := r.db.BeginTx(ctx, &sql.TxOptions{})` con `defer tx.Rollback()`.
* **Idempotencia:** `INSERT OR REPLACE` o `INSERT OR IGNORE` según si se admite actualización.
* **Batching:** Lotes de 1.000 a 5.000 registros para maximizar I/O y no superar límites de parámetros SQL.
* **Guard de Modo:** `if r.readOnly { return errors.New("operación denegada: MarketRepo en modo solo lectura") }`.

### D. Lectura en Memoria y Stream con `iter.Seq2` (Go 1.23)
* Para rangos acotados: Pre-alocar capacidad exacta (`cap := (toTsMs - fromTsMs) / stepMs`).
* Para rangos masivos: Implementar `Stream` devolviendo `iter.Seq2[domain.<Entidad>, error]` cerrando `rows` en `defer`.

---

## 3. Protocolo de Ejecución Paso a Paso

1. **Definir la Entidad en Dominio:** Asegurar que `domain.<Entidad>` existe con sus tipos fuertes.
2. **Actualizar el DDL en `internal/storage/sqlite/conn.go`:** Añadir la sentencia `CREATE TABLE` en `InitSchema`.
3. **Declarar la Interfaz en `internal/storage/storage.go`:** Métodos de lectura y persistencia.
4. **Implementar Métodos en `internal/storage/sqlite/<entidad>_repo.go`:**
   - Prealocación de memoria.
   - Conversión de strings de BD mediante `domain.NewVenueType()` y `domain.NewSymbol()`.
   - Conversión de enteros de BD mediante `domain.PriceFromRaw()`, `domain.QtyFromRaw()`, etc.
5. **Crear Test de Integración con `:memory:` en `internal/storage/sqlite/<entidad>_repo_test.go`:**
   - Testear inserción y lectura de rango.
   - Testear idempotencia (insertar duplicados no debe fallar ni duplicar).
   - Testear bloqueo de escritura en modo `readOnly = true`.
