# Prompt de investigacion: donde hostear el bot 24/7

Copiar el bloque de abajo en una conversacion nueva. Pedir que use busqueda web
y que cite fuente y fecha de cada precio, porque cambian seguido.

El resultado vuelve a `docs/research/RESULTADO_HOSTING.md`.

---

Necesito elegir donde correr un bot de trading 24/7. Usa busqueda web y cita
fuente y fecha de cada precio o limite que menciones.

## Que hay que correr

Un proceso Python 3.13, monolito modular, un solo proceso. Sin framework web, sin
base de datos externa: SQLite local para el estado y archivos Parquet para datos
historicos de mercado.

Carga de trabajo real:

- Un bucle que despierta cuando cierra cada vela de 1 minuto, evalua unas pocas
  reglas sobre DataFrames de pandas de algunos miles de filas, y a veces manda
  una orden por API REST a Binance.
- El consumo de CPU en regimen es bajo. Los picos son al arrancar (carga de
  warmup) y cuando se corre un backtest o un sweep, que puede ser intensivo pero
  **no tiene por que correr en el mismo lugar**. El research puede correr en mi
  PC.
- RAM estimada en regimen: menos de 1 GB. A confirmar.
- Disco: del orden de 5 a 20 GB. Velas de 1 minuto de varios simbolos mas el
  historico de funding. Puede crecer si mas adelante sumo datos de operaciones
  tick a tick, que hoy esta diferido.
- Red: poco volumen, pero **continuo y sensible a cortes**. Un corte con
  posiciones abiertas es el escenario a evitar.

## Restricciones duras

### 1. IP estatica, y esto es lo mas importante

La API key de Binance va a tener **IP whitelist activa**. Es el control de
seguridad principal del proyecto. Eso exige una **IP publica de salida fija**.

Muchas opciones baratas y varios tiers gratuitos dan IP dinamica o IP compartida
que rota. **Esas quedan descartadas**, y necesito que lo verifiques
explicitamente para cada opcion, no que lo asumas. Si una opcion ofrece IP
estatica como extra pago, incluí ese costo.

### 2. El costo importa mas de lo que parece

El capital gestionado va a ser de USD 1.000 a 3.000. Un VPS de USD 4 por mes son
USD 48 al ano, o sea **2,4% anual sobre USD 2.000: mas que las comisiones de
trading**. Es el costo fijo mas grande del proyecto.

Por eso quiero que evalues en serio:

- Oracle Cloud Always Free, si sigue existiendo y con que limites reales.
- Otros tiers gratuitos permanentes que den IP estatica.
- Hardware propio: Raspberry Pi u otra placa, corriendo en casa.
- VPS pagos baratos, como piso de comparacion.

### 3. Disponibilidad

Objetivo 24/7. Necesito saber de cada opcion:

- Uptime real esperable, no el del SLA comercial.
- Que pasa en un reinicio: arranca solo el servicio o hay que entrar a mano.
- Como se detecta que se cayo. Un bot muerto con posiciones abiertas y sin aviso
  es el peor escenario del proyecto.

### 4. Ubicacion y latencia

Los endpoints de Binance estan principalmente en Asia. Yo estoy en Argentina.

- La estrategia decide sobre velas de 1 minuto cerradas, asi que **la latencia no
  es critica**. No estoy compitiendo por microsegundos.
- Pero la region afecta estabilidad de conexion y tasa de errores de red.
- Tambien me importa si la region tiene algun problema de acceso a Binance.

### 5. Seguridad

La maquina va a tener credenciales de una cuenta con dinero real, en un archivo
de entorno o en credenciales de systemd.

- Que endurecimiento minimo hace falta: SSH con clave, firewall, actualizaciones.
- Riesgos especificos de cada opcion. Un tier gratuito compartido no es lo mismo
  que una maquina propia.
- Si corre en casa: que implica exponer o no exponer la maquina, y como se
  maneja el acceso remoto.

## Comparacion que necesito

Una tabla con: costo mensual y anual, costo anual como porcentaje sobre USD
2.000, si da IP estatica y como, especificaciones, uptime esperable, esfuerzo de
puesta en marcha y de mantenimiento, y riesgos.

Cubrime al menos estas familias:

1. Oracle Cloud Always Free.
2. Google Cloud, AWS y Azure en sus tiers gratuitos o mas chicos.
3. VPS baratos: Hetzner, Contabo, DigitalOcean, Vultr, Linode y los que sumes.
4. Raspberry Pi 4 o 5 en casa, o un mini PC. Incluí costo de hardware
   amortizado, consumo electrico y que pasa ante un corte de luz o de internet.
5. Cualquier opcion que no se me haya ocurrido.

## El caso de correrlo en casa

Lo voy a probar primero en mi PC, asi que quiero esto evaluado en serio y no
descartado de arranque:

- Que necesito para que sea confiable: UPS, internet de respaldo, IP fija del
  proveedor o DNS dinamico. Aclarame que **DNS dinamico no resuelve el problema
  de la whitelist**, porque lo que Binance filtra es la IP de salida, no un
  nombre.
- Como consigo IP fija de salida desde una conexion hogarena en Argentina. Si la
  salida tipica es CGNAT, decilo, porque cambia todo el analisis.
- Si un tunel o VPN con IP fija de salida es una solucion razonable, cual, cuanto
  cuesta y que confiabilidad tiene.

## Lo que quiero al final

Una recomendacion concreta y ordenada:

1. Que usaria para el canario, que son 6 semanas con USD 100 reales.
2. Que usaria para produccion con USD 1.000 a 3.000.
3. Si conviene que sean el mismo lugar o no.
4. El camino de migracion si empiezo en un lado y me muevo al otro.

Si algo no lo pudiste verificar, marcalo como no verificado en vez de estimarlo.
