# Prompt de investigacion: universo de instrumentos e historia disponible

Copiar el bloque de abajo en una conversacion nueva. Pedir que use busqueda web
y que cite fuente y fecha en cada dato, porque varios cambian seguido.

El resultado vuelve a `docs/research/RESULTADO_UNIVERSO.md` y recien entonces se
fija el universo en el roadmap.

---

Necesito que investigues y me recomiendes un universo de instrumentos para un
sistema de trading algoritmico. Usa busqueda web y cita fuente y fecha para cada
dato numerico: varios de estos valores cambian y no quiero trabajar sobre datos
viejos.

## Contexto del sistema

Es un bot de trading automatico, un solo operador, supervision minima.
Capital de produccion entre USD 1.000 y 3.000. Antes hay una corrida canario de
USD 100 en dinero real.

El objetivo formal es maximizar CAGR sujeto a una restriccion de drawdown
maximo. El drawdown es la restriccion que hace que el problema este bien
planteado: sin ella, cualquier estrategia con edge positivo se "mejora" subiendo
apalancamiento hasta reventar.

Hay dos sleeves que comparten motor e infraestructura:

**Conservador.** Trend following clasico. Horizonte de dias a meses, objetivo de
diseno de una operacion por semana o menos, movimientos objetivo del 5% o mas.
Long en spot. Short en perpetuo cuando corresponda.

**Agresivo.** Horizonte intradiario a diario, varias operaciones por dia.
Tiene un piso duro: el movimiento esperado debe ser al menos diez veces el costo
de ida y vuelta, lo que con las comisiones actuales da alrededor de 0,8%. Toda
senal por debajo de ese piso se rechaza antes de convertirse en orden.

Venue: Binance. La eleccion de spot contra perpetuo la determina el tiempo de
tenencia, no la preferencia: la ventaja de comision del perpetuo son unos 0,11
puntos porcentuales por ida y vuelta, y el funding cuesta del orden de 0,03% por
dia, asi que arriba de unos cuatro dias de tenencia spot gana.

## Restricciones que acotan la respuesta

1. **Operable desde Argentina en Binance.** Descarta lo que no este disponible.
2. **Los perpetuos de TradFi de Binance (XAUUSDT, XAGUSDT, XPT, XPD, COPPER) los
   ofrece Nest Exchange Limited, una entidad distinta regulada por la FSRA del
   ADGM en Abu Dabi, con onboarding propio.** Necesito que verifiques si un
   residente argentino puede acceder, y que documentes que hace falta.
3. **PAXG esta descartado.** XAUUSDT trackea oro real en vez de un token de
   Paxos, tiene mas liquidez y entra en la promocion de 0% maker. Si encontras
   evidencia de que esto cambio, decilo.
4. **El tamano de orden es chico**, del orden de USD 100 a 200. Eso hace que los
   minimos de cantidad y de nocional sean una restriccion real, no un detalle.
5. **No entran equities ni trading por noticias.** Es discrecional y
   event-driven, no se valida con este marco.

## Lo que necesito que me devuelvas

### 1. Universo recomendado para operar

Propone entre 5 y 12 instrumentos, cada uno con:

- Simbolo exacto en Binance, y si aplica a spot, a perpetuo USDⓈ-M, o a los dos.
- Por que entra, y a cual sleeve sirve.
- Volumen diario tipico y spread tipico en puntos basicos.
- **Cantidad minima de orden y nocional minimo.** Esto es critico: con una sleeve
  de USD 100 quiero saber en cuales instrumentos siquiera puedo abrir posicion.
  Decime explicitamente cuales quedan fuera de alcance por minimos.
- Para perpetuos: rango tipico de la tasa de funding, cada cuantas horas se cobra
  (ojo que no siempre son 8), y como se comporta el funding en episodios de
  estres.

Incluime cripto (Bitcoin, Ethereum y majors) y metales. Si crees que hay otras
categorias que valen la pena dentro de Binance, proponelas con fundamento.

### 2. Historia disponible y profundidad recomendada, por instrumento

Para cada uno:

- Desde cuando hay velas de 1 minuto disponibles en Binance, para spot y para
  perpetuo por separado. Son series distintas.
- Desde cuando hay historico de funding.
- **Cuantos anios recomendas usar, y por que.** No me des el maximo disponible
  por default. Bitcoin puede soportar ocho anios, Solana quizas tres, y un
  instrumento listado hace un ano probablemente no sirva para validar nada.
- Advertime sobre rupturas estructurales: cambios de reglas del contrato, de
  intervalo de funding, de tamano de tick, splits o redenominaciones.

### 3. Estructura de correlacion

- Correlacion aproximada entre los candidatos, en ventanas de 1 y 3 anios.
- **Cuales son apuestas efectivamente redundantes.** Bitcoin y Ethereum
  correlacionan alrededor de 0,85: tratarlos como independientes duplica la
  exposicion real sin que se note en el sizing.
- Que subconjunto da diversificacion de verdad.

### 4. Set de validacion cruzada

Necesito entre 15 y 20 instrumentos que **no voy a operar**, solo para validar.
El principio es este: la misma regla con los mismos parametros funcionando sobre
20 instrumentos que nunca voy a tocar es muchisima mas evidencia que la mejor
regla optimizada sobre oro solo. Lo primero captura algo estructural, lo segundo
aprendio la historia del oro.

Para ese set:

- Petroleo, cobre, indices, bonos, divisas. Datos diarios alcanzan.
- **De donde bajar cada serie gratis**, con la fuente concreta.
- Desde cuando hay datos.
- Cuales tienen gaps o particularidades de calendario que haya que tratar.

### 5. Velas sinteticas de fin de semana

Los perpetuos de metales cotizan 24/7 pero el subyacente opera 24/5. Binance usa
un indice congelado con precio marca tipo EWMA y restricciones de mas o menos 3%.
**Las velas de fin de semana son sinteticas.**

Necesito saber:

- Exactamente en que ventana horaria pasa esto, en UTC.
- Como se construye el precio en esa ventana.
- Si se puede detectar programaticamente cuales velas son sinteticas, y como.
- Que recomendas: filtrarlas, marcarlas y no generar senales ahi, o alguna otra
  cosa.

## Formato

Tablas para los datos. Una recomendacion clara al final con el universo que
elegirias y por que, incluyendo cuales descartarias y el motivo.

Si algo no lo pudiste verificar, decilo explicitamente como no verificado en vez
de estimarlo. Prefiero un hueco marcado a un numero inventado.
