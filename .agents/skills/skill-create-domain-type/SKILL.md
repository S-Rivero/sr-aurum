---
name: skill-create-domain-type
description: >-
  Scaffolding atómico de un nuevo Value Object en `pkg/domain/types.go` y sincronización en `.ai/rules/human/tipos_dominio.md`.
  Genera el tipo fuerte en Go (punto fijo 1e-8 o string tipado), constructor canónico simétrico `New<Type>()`,
  métodos auxiliares (`Raw()`, `ToFloat()`, `String()`, `IsValid()`), serialización segura y tabla de tests unitarios en `types_test.go`.
---

# `skill-create-domain-type` — Factory de Value Objects y Simetría de Dominio

> **Invariantes Relacionados:**
> - **Invariante 2 (Aritmética de Punto Fijo):** Cero `float64` en dinero, precios o cantidades en almacenamiento y lógica central. Escala base: $10^{-8}$ (`int64`).
> - **Invariante 13 (Tipeado Fuerte de Dominio):** Prohibido el uso de primitivos sueltos (`string`, `float64`, `int64` genéricos) en interfaces de negocio. Todo dato externo debe cruzar una frontera tipada.

---

## 1. ¿Cuándo se utiliza esta Skill?
* **Momento:** Durante la fase de diseño (Chat 1) o cuando surge una nueva entidad conceptual en el negocio (ej. `FeeRate`, `Leverage`, `OrderType`, `Side`, `Position`, `MarginType`).
* **Frecuencia:** Entre 4 y 8 veces por fase de arquitectura.
* **Problema que previene:** Evita la **asimetría de API**. Si un tipo tiene constructor `NewX()` pero otro es un alias directo sin validación, los modelos LLM alucinan constructores inexistentes o generan código con primitivos inseguros.

---

## 2. Reglas de Simetría Obligatorias

Todo tipo de dominio en `sr-aurum` DEBE cumplir las siguientes propiedades según su naturaleza:

### A. Tipos Numéricos / Monetarios (Base `int64` a $10^{-8}$)
Ejemplos: `Price`, `Qty`, `Amount`, `Rate`, `FeeRate`.
1. **Definición:** `type <Nombre> int64`
2. **Constructor desde Float (con redondeo estricto):**
   ```go
   func New<Nombre>(f float64) <Nombre> {
       return <Nombre>(math.Round(f * scaleFloat))
   }
   ```
3. **Constructor desde Raw (satoshis directos):**
   ```go
   func <Nombre>FromRaw(raw int64) <Nombre> {
       return <Nombre>(raw)
   }
   ```
4. **Métodos de Extracción:**
   - `.Raw() int64`: Retorna el entero de 64 bits sin alterar.
   - `.ToFloat() float64`: Retorna `float64(val) / scaleFloat`.
   - `.String() string`: Formateo con 8 decimales (`"%.8f"`).

### B. Tipos Identificadores / Enums (Base `string`)
Ejemplos: `VenueType`, `Symbol`, `OrderType`, `Side`.
1. **Definición:** `type <Nombre> string`
2. **Constantes canónicas (si aplica enum):**
   ```go
   const (
       <Nombre>OptionA <Nombre> = "val_a"
       <Nombre>OptionB <Nombre> = "val_b"
   )
   ```
3. **Constructor Canónico con Normalización y Validación:**
   ```go
   func New<Nombre>(s string) (<Nombre>, error) {
       v := <Nombre>(strings.ToLower(strings.TrimSpace(s)))
       if !v.IsValid() {
           return "", fmt.Errorf("<nombre> inválido: '%s'", s)
       }
       return v, nil
   }
   ```
4. **Validador:**
   ```go
   func (v <Nombre>) IsValid() bool {
       return v == <Nombre>OptionA || v == <Nombre>OptionB
   }
   ```
5. **Stringer:**
   ```go
   func (v <Nombre>) String() string {
       return string(v)
   }
   ```

---

## 3. Protocolo de Ejecución Paso a Paso

1. **Editar `pkg/domain/types.go`:**
   - Incorporar la definición, constantes y constructor en las secciones correspondientes.
2. **Editar `pkg/domain/types_test.go`:**
   - Añadir test unitario table-driven validando:
     - Casos válidos esperados.
     - Casos límite (cadenas vacías, mayúsculas/minúsculas, espacios en blanco).
     - Casos de error (debe retornar error o valor inválido).
3. **Ejecutar suite de tests:**
   ```powershell
   go test -v ./pkg/domain -run "TestExtendedTypes"
   ```
4. **Actualizar Catálogo de Tipos en `.ai/rules/human/tipos_dominio.md`:**
   - Agregar la fila en la tabla de tipos canónicos con la firma de su constructor para que los LLMs locales lo lean inmediatamente en sus prompts.
