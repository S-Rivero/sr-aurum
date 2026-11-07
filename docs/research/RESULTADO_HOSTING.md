# Dónde hostear un bot de trading 24/7 (Binance, con IP whitelist) — Informe

> **Nota metodológica.** Cada dato numérico lleva fuente y fecha (de la fuente o de la consulta, sep-2026). Se distingue **[LEÍDO: fuente, fecha]** (confirmado en documentación/página de precios), **[DEDUCIDO]** (inferencia razonada) y **[NO VERIFICADO]** (no se pudo confirmar; no se estima). Para la IP estática de cada opción se indica explícitamente si la documentación **dice** que la IP de salida es fija o si es deducción.

---

## TL;DR
- **Para producción (USD 1.000–3.000): un VPS pago barato con IPv4 estática dedicada incluida es la opción más sólida.** Concretamente **Contabo** (IPv4 estática dedicada incluida sin cargo) o **Hetzner** línea CX (IPv4 +€0,50/mes) si hay stock. Oracle Cloud Always Free es viable y da IP pública reservada **gratis**, pero tiene riesgo real de reclamo de instancia inactiva y de cierre de cuenta sin aviso — no ideal para dinero real sin plan B.
- **La restricción dura (IP whitelist de Binance, solo IPv4) descarta:** tiers gratuitos con IP compartida/rotativa, plataformas serverless (Heroku/Render/Railway/Fly.io por defecto), regiones cloud de EE.UU. (Binance bloquea EE.UU.), y **la conexión hogareña argentina si sale por CGNAT** (Telecentro residencial, Personal/Claro HFC). **El DNS dinámico NO resuelve esto**: Binance filtra la IP de salida numérica, no un nombre.
- **Canario (6 semanas, USD 100 reales):** el mismo lugar que vas a usar en producción, para no tener que re-whitelistear después. Un VPS pago mensual barato (Contabo/Hetzner/Vultr) o la instancia Oracle Always Free ARM. Configurá systemd (`Restart=always`) + un healthcheck externo desde el día 1.

## Key Findings

- **Binance acepta whitelist SOLO por IPv4.** El soporte de IPv6 lleva años pedido en el foro oficial de desarrolladores sin implementarse. Por lo tanto necesitás una **IPv4 estática de salida (egress)**. Cualquier opción "solo IPv6" (Lightsail nano IPv6-only, ciertas configs de GCP) NO sirve para el whitelist.
- **El costo importa:** un VPS de USD 4/mes = USD 48/año = **2,4% anual sobre USD 2.000**, más que las comisiones de trading. Es el costo fijo mayor del proyecto. Pero pagar por IP fija confiable + uptime se justifica frente al riesgo de perder una posición abierta.
- **Argentina NO está restringida por Binance.** Binance tiene entidad registrada localmente: *"Binance Services Latinoamérica S.A. de C.V. - Proveedor de Servicios de Activos Virtuales (PSAV) inscripto bajo el N°76 de fecha 11 de septiembre de 2024 en el Registro de Proveedores de Servicios de Activos Virtuales de CNV"* [LEÍDO: aviso oficial de Binance Argentina, 2024]. El acceso desde IP argentina (pública o CGNAT) funciona. **El problema hogareño no es geobloqueo: es el CGNAT** (IP de salida compartida/no fija).
- **CGNAT hogareño en AMBA:** Telecentro residencial predomina en CGNAT; Personal fibra da IP pública **dinámica** (PPPoE) pero su HFC/coaxial usa CGNAT; Claro fibra reportado con CGNAT (rango 100.64). La IP fija es producto "Negocios" (con CUIT). [LEÍDO: foros 3dgames.com.ar, 2024-2026 — evidencia de usuarios, no oficial].

## Details

### 1. La restricción dura: IP estática para el whitelist de Binance

- **Solo IPv4.** El foro oficial de desarrolladores de Binance tiene pedidos abiertos de soporte IPv6 para whitelist sin resolver, y usuarios reportan no poder whitelistear IPv6. [LEÍDO: dev.binance.vision, hilos "IPv6 support" y "Cannot whitelist IPv6 addresses", consultados sep-2026]. **Conclusión firme: hay que tener IPv4 estática de salida.**
- **¿CIDR o IP individual?** Documentación de terceros afirma que Binance acepta notación CIDR además de IPs individuales [LEÍDO: darkbot.io, 2025-2026], pero otro blog técnico (QuotaGuard) afirma que solo acepta IPs individuales. **[NO VERIFICADO con doc oficial de Binance]** — asumir "IP individual" es lo seguro.
- **DNS dinámico NO resuelve el problema.** Binance filtra la IP de salida numérica, no un hostname. Un DDNS mapea nombre→IP para tráfico **entrante**; no le da a Binance una IP fija de **salida**. Es un error conceptual común: hay que evitarlo.
- **Serverless/PaaS descartados por defecto.** Heroku, Render, Railway y Fly.io (config por defecto) no dan IP de salida fija; cada redeploy/reinicio la cambia. [LEÍDO: quotaguard.com, 2025-2026]. Solo servirían agregando un proxy de IP fija (costo extra).

### 2. Oracle Cloud Always Free

- **Recorte a la mitad del ARM Ampere A1:** *"Oracle has reduced the Always Free Ampere A1 Compute allowance... from 4 OCPUs and 24 GB of RAM to 2 OCPUs and 12 GB of RAM. The change took effect on June 15, 2026. Oracle did not publish a blog post, send customer notifications, or make any public announcement... The previous allowance of 3,000 OCPU hours and 18,000 GB hours per month... halves that capacity"* a **1.500 OCPU-h / 9.000 GB-h** [LEÍDO: InfoQ, jul-2026]. Instancias por encima del límite se terminan desde el 18-ago-2026 [LEÍDO: fullmetalbrackets.com, 2026]. Aun así, 2 OCPU/12 GB ARM sobra para este bot (RAM en régimen <1 GB).
- **IP pública estática GRATIS.** Oracle permite reservar hasta 2 "Reserved Public IP" IPv4 sin cargo en tenancy free; la Reserved Public IP persiste ante reboot/stop/terminación del instance. **[LEÍDO — la doc oficial dice explícitamente que la IP reservada es persistente/fija]:** docs.oracle.com "Public IP Addresses"; blogs.oracle.com; rackupit.com corrobora *"up to 2 Reserved Public IPv4 addresses at $0 monthly cost"* (2025-2026). **CRÍTICO:** la IP *ephemeral* por defecto NO persiste; hay que **convertirla a reservada** explícitamente.
- **Riesgos reales (no del SLA comercial):**
  - **Reclamo de instancia inactiva:** *"Idle Always Free compute instances may be reclaimed by Oracle. Oracle will deem virtual machine and bare metal compute instances as idle if, during a 7-day period, the following are true: CPU utilization for the 95th percentile is less than 20%; Network utilization is less than 20%; Memory utilization is less than 20% (applies to A1 shapes only)"* [LEÍDO: docs.oracle.com, "Always Free Resources", sep-2026]. **Un bot que duerme entre velas de 1 minuto puede caer bajo el umbral.** Mitigación: generar carga ligera periódica (cron que consuma CPU/red unos minutos) para no ser marcado inactivo.
  - **Capacidad ARM:** puede no haber capacidad A1 en la región de tu tenancy [LEÍDO: space-node.net, 2026].
  - **Cierres de cuenta sin explicación:** hay relatos de terminación de cuenta sin aviso previo, incluso a clientes pagos [LEÍDO: dev.to "Beware of Oracle Cloud: My Experience with Unexplained Account Termination"]. Riesgo material con dinero real.
- **Requisitos de cuenta:** teléfono móvil y **tarjeta de crédito** para registrarse (no se cobra salvo upgrade) [LEÍDO: oracle.com/cloud/free/faq].
- **Región y Binance:** elegir home region donde Binance NO esté bloqueado. **No usar regiones de EE.UU.** (Binance.com bloquea tráfico de EE.UU.). Regiones de Asia/Sudamérica son preferibles.

### 3. Google Cloud, AWS y Azure (tiers gratuitos/chicos)

- **GCP e2-micro Always Free:** 1 e2-micro (2 vCPU shared, 1 GB RAM), 30 GB disco estándar, **solo en us-west1 / us-central1 / us-east1** [LEÍDO: cloud.google.com/free/docs/compute-getting-started, 2026]. **Descartada para Binance:** las 3 regiones free son de EE.UU. → Binance.com bloquea EE.UU. Además solo 1 GB de egress/mes gratis desde Norteamérica, y las regiones con free tier no coinciden con las que dan configuraciones IPv6. **[DEDUCIDO:** la IP externa del e2-micro no está garantizada como fija; reservar IP estática puede generar cargo].
- **AWS EC2:** desde 1-feb-2024 cobra por cada IPv4 pública. Cita oficial (Jeff Barr, AWS): *"Effective February 1, 2024 there will be a charge of $0.005 per IP per hour for all public IPv4 addresses, whether attached to a service or not"* ≈ **USD 3,60–3,65/mes (~USD 43,80/año)** [LEÍDO: aws.amazon.com News Blog; doit.com]. El nuevo free plan (cuentas creadas después del 15-jul-2025) es de 6 meses con crédito, no 12 meses, y la cuenta se cierra al agotar el crédito [LEÍDO: dev.to AWS builders, 2025].
- **AWS Lightsail:** plan más barato con IPv4 pública = **USD 5/mes** (512 MB RAM / 2 vCPU / 20 GB SSD / 1 TB transfer); el de USD 3,50 es IPv6-only (NO sirve para whitelist) [LEÍDO: kuberns.com, cloudburn.io, marzo 2026]. **[LEÍDO — Lightsail incluye una IP estática mientras la instancia está corriendo]:** docs.aws.amazon.com; si la IP queda suelta >1 h se cobra USD 0,005/h. Cuidar región vs. Binance.
- **Azure:** las IP públicas son dinámicas por defecto; para fija hay que reservar (Reserved/Static IP) [LEÍDO: learn.microsoft.com]. No tiene VM gratis permanente comparable. **[NO VERIFICADO: precio exacto actual de IP estática en Azure]**.

### 4. VPS pagos baratos (piso de comparación)

| Proveedor | Plan / precio (sep-2026) | ¿IPv4 estática? — etiqueta |
|---|---|---|
| **Contabo** | Cloud VPS desde ~USD 5,28/mes (contrato 1 año); config 4 vCPU/8 GB desde €4,50/mes [LEÍDO: cybernews.com, afftank.com, 2026] | **IPv4 estática dedicada INCLUIDA sin cargo.** *"Dedicated IPv4 and IPv6 addresses come with every plan"* [LEÍDO: contabo.com/en-us/vps/] y *"Every Contabo VPS and VDS comes with a static public IPv4 address included at no extra cost... will remain the same for the lifetime of your server"* [LEÍDO: help.contabo.com, 2026]. **[LEÍDO — persiste ante reinicio]** |
| **Hetzner** | CX22 histórico €3,79/mes (2 vCPU/4 GB/40 GB); en sep-2026 toda la línea CX/CAX figuraba "not available", CPX12 €11,99/mes orderable. IPv4 primaria **+€0,50/mes** [LEÍDO: agentdeals.dev, hetzner.com, 2026-09-04] | **[LEÍDO]** IPv4 dedicada incluida (+€0,50/mes); planes CX incluyen "1 IPv4 address" [hetzner.com/pressroom] |
| **DigitalOcean** | Droplet desde USD 4/mes (512 MB/1 vCPU/10 GB) [LEÍDO: saaspricepulse.com, 2026] | **[LEÍDO/DEDUCIDO]** IP fija dedicada del droplet, descrita como "cloud VM with a static IP" |
| **Vultr** | desde USD 5/mes con IPv4 (el de USD 2,50 es IPv6-only, no sirve) [LEÍDO: valebyte.com, 2026] | **[DEDUCIDO]** IPv4 incluida en planes con IP |
| **Linode/Akamai** | Nanode USD 5/mes (1 GB/1 vCPU/25 GB/1 TB) [LEÍDO: kuberns.com, 2026] | **[DEDUCIDO]** IPv4 incluida |

**Contabo es el mejor equilibrio costo/IP-fija** porque la IPv4 estática dedicada viene incluida, sin cargo, y persiste toda la vida del servidor (salvo reinstalación en otra región/DC). IP adicional: €3,50/mes según su help center [LEÍDO: help.contabo.com]; su blog cita €2/mes — **[discrepancia NO RESUELTA]**, pero para este caso alcanza con la IP incluida. Contras de Contabo: overcommit agresivo, soporte lento (24-72 h), reciclado de IPs "sucias" que puede suspender un VPS nuevo [LEÍDO: learnwithhasan.com, 2026]. **Elegí un datacenter fuera de EE.UU./Canadá/UE-restringida por Binance** (p. ej. Singapur/Asia).

### 5. Correrlo en casa (Raspberry Pi / mini PC en AMBA)

- **Consumo eléctrico:** Raspberry Pi 5 *"At idle... consumes around 2.7 Watts... Under stress, we hit 86.7°C (7 Watts)"* y *"in standby the Raspberry Pi 5 can consume 1.29 Watts"* [LEÍDO: Tom's Hardware, "Raspberry Pi 5 Review"]; en producción real hasta 8-10 W con periféricos/NVMe [LEÍDO: poepi.net, 2026]. A 24/7 ≈ 24-26 kWh/año.
- **Costo eléctrico AMBA:** tarifa media Edesur ~$112,924/kWh y Edenor ~$118,429/kWh (feb-2025) [LEÍDO: ámbito.com, perfil.com, feb-2025]; cuadros actualizados vigentes ene-2026 (Res. ENRE 21/2026 y 22/2026) y sep-2026 [LEÍDO: infobae, edesur.com.ar]. ~25 kWh/año × ~$115/kWh ≈ **$2.875/año** (unos pocos USD). **El costo eléctrico es marginal; no es el factor decisivo.**
- **El problema real es la IP fija de salida, no el hardware ni la luz:**
  - **CGNAT en AMBA:** Telecentro residencial predomina en CGNAT (IP compartida, no fija); Personal fibra da IP pública **dinámica** (PPPoE), Personal HFC/coaxial usa CGNAT; Claro fibra reportado con CGNAT rango 100.64 [LEÍDO: foros 3dgames.com.ar, 2024-2026, reportes de usuarios, no oficial]. **Movistar Argentina hogareño: [NO VERIFICADO]** (las fuentes halladas son de España/Chile, no aplican).
  - **La IP pública dinámica tampoco alcanza:** aunque Personal fibra dé IP pública, es dinámica → cambia (p. ej. al reiniciar el router) y rompe el whitelist. Y **el DNS dinámico no lo resuelve** (Binance filtra la IP de salida).
  - **IP fija residencial = producto "Negocios" con CUIT.** Telecentro Negocios ofrece IP fija: *"¿Qué es IP Fija y para qué le sirve a mi negocio? El servicio dedicado tiene asegurado el 100% del ancho de banda, además de un acuerdo de servicio (SLA)"* [LEÍDO: telecentro.com.ar/negocios, 2025-2026]. **Costo mensual exacto en ARS: [NO VERIFICADO oficialmente]** — un agregador comercial (no oficial) menciona $3.000–$8.000/mes según proveedor [cuantomecuesta.com, abril 2026].
- **Túnel/VPN con IP fija de salida (solución razonable):** montar un VPS chico (Hetzner/Contabo/Oracle) como **exit node de Tailscale** o proxy WireGuard, y rutear la salida del bot casero por esa IP fija. Tailscale documenta exactamente este caso: *"Provide a static IP egress address to a regulated environment"* para allowlists [LEÍDO: tailscale.com/docs, 2025-2026]. **Pero si ya pagás un VPS para la IP fija, es más simple y confiable correr el bot directamente en ese VPS** en vez de en casa + túnel. La casa solo tiene sentido si insistís en hardware propio y usás el VPS únicamente como salida.
- **Corte de luz/internet:** requiere **UPS** (para el Pi/mini PC y el router/ONT) + **internet de respaldo 4G** para acercarse a 24/7. Un corte con posición abierta es el peor escenario del proyecto y en AMBA la conexión hogareña suele ser el eslabón más débil.

### 6. Seguridad (aplica a todas las opciones)

- **Endurecimiento mínimo:** SSH solo con clave (deshabilitar login por password), firewall (ufw/nftables) que cierre todo salvo SSH, actualizaciones automáticas de seguridad.
- **API key de Binance:** SIN permiso de retiro (solo lectura + spot/margin trading), whitelist de IP activa, 2FA en la cuenta. Binance no guarda una key con retiro habilitado sin whitelist de IPv4 [LEÍDO: darkbot.io, 2025-2026].
- **Credenciales:** en archivo de entorno con permisos 600 o en systemd con `LoadCredential`; nunca en texto plano en repos.
- **Riesgo por opción:** tier gratuito compartido → menor aislamiento que un VPS dedicado o máquina propia. Casa → no exponer puertos entrantes (paradójicamente el CGNAT ayuda al aislamiento); acceso remoto por Tailscale/WireGuard, nunca por port-forwarding.

### 7. Disponibilidad y monitoreo

- **Uptime real esperable:** VPS serios (Hetzner, Contabo, DO, Vultr, Linode) rondan ~99,9% real. Oracle free: sin SLA y con riesgo adicional de reclamo/cierre. Casa: depende de luz+internet, típicamente el punto más débil en Argentina. **[Cifras de uptime específicas por proveedor: NO VERIFICADAS con mediciones independientes recientes].**
- **Qué pasa en un reinicio:** configurar el bot como **servicio systemd con `Restart=always` y `WantedBy=multi-user.target`** para que arranque solo tras un reboot. Sin esto, un reinicio deja el bot muerto y hay que entrar a mano.
- **Cómo detectar que se cayó:** "dead man's switch" externo — el bot pinguea un healthcheck cada minuto; si falta el ping, salta alerta por Telegram/email. Usar un servicio EXTERNO (p. ej. healthchecks.io) para que la alerta no dependa de la misma máquina que se cayó. Un bot muerto con posición abierta y sin aviso es el peor escenario.

## Recommendations

1. **Canario (6 semanas, USD 100 reales):** VPS pago mensual barato — **Contabo** (IPv4 estática dedicada incluida, sin cargo) o **Hetzner CX** si hay stock (IPv4 +€0,50/mes). Alternativa a costo cero: **Oracle Always Free ARM** con **Reserved Public IP** (convertí la efímera a reservada), aceptando el riesgo de reclamo/cierre. En todos los casos: datacenter/región fuera de EE.UU./UE; systemd `Restart=always` + healthcheck externo desde el día 1; API key sin retiro + whitelist + 2FA.
2. **Producción (USD 1.000–3.000):** **VPS pago con IPv4 estática dedicada incluida** — recomendado **Contabo** o **Hetzner**. Costo ~USD 48–72/año (2,4–3,6% sobre USD 2.000). Sí, es el costo fijo mayor, pero comprar IP fija confiable + uptime + soporte lo justifica frente al riesgo de perder una posición abierta. Oracle Always Free solo si tolerás el riesgo y tenés plan B armado.
3. **¿Mismo lugar canario y producción?** **Sí — mismo proveedor y misma IP.** Cambiar de lugar obliga a re-whitelistear la IP en Binance y re-desplegar. El research/backtest sí corre aparte (tu PC), tal como planeás.
4. **Camino de migración** (si empezás en un lado y te movés): (a) levantá la nueva máquina; (b) instalá y probá el bot en paralelo, sin operar; (c) agregá la nueva IP al whitelist de Binance (Binance admite varias IPs, así conviven un rato); (d) cerrá posiciones y frená el bot viejo; (e) arrancá el nuevo; (f) quitá la IP vieja del whitelist. **Hacé la migración con posiciones planas.**

**Umbrales que cambian la recomendación:**
- Si Oracle reclama tu instancia aunque sea 1 vez, o cierra la cuenta → pasá a VPS pago de inmediato.
- Si el capital sube por encima de USD 3.000, el % de costo del VPS deja de importar → priorizá redundancia (dos proveedores / failover).
- Si conseguís IP fija residencial **confirmada y barata** de tu ISP + UPS + backup 4G, la casa se vuelve viable para el hardware propio; hasta entonces, no.

## Caveats
- Precios de VPS y de IPv4 cambian seguido; verificados a fecha de consulta **sep-2026** con las fuentes citadas. Revisar antes de contratar.
- Hetzner: toda la línea CX/CAX figuraba **"not available"** el 2026-09-04 [agentdeals.dev]; verificar stock al momento de contratar.
- **Costos de IP fija residencial de ISPs argentinos: NO VERIFICADOS oficialmente.** El único número ($3.000–$8.000/mes) es de un agregador comercial, no de los ISPs.
- El estado **CGNAT** de cada ISP proviene de **foros de usuarios (no documentación oficial)** y varía por zona y tecnología (fibra vs. HFC).
- **Movistar Argentina CGNAT hogareño: NO VERIFICADO.**
- Si Binance acepta **CIDR o solo IP individual** en el whitelist: **NO VERIFICADO** con doc oficial (asumir IP individual).
- Discrepancia en el precio de IP adicional de Contabo (€3,50/mes help center vs. €2/mes blog): **NO RESUELTA**.
- Reglas de reclamo de instancias inactivas y política de cierres de Oracle **pueden cambiar sin aviso** (el recorte de jun-2026 se hizo sin anuncio).
- Cifras de uptime real por proveedor: **NO VERIFICADAS** con mediciones independientes; son estimaciones cualitativas.