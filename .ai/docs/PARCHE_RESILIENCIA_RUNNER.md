# Parche de Resiliencia y Optimización de Memoria para `atomic_local_runner.py`

Este documento detalla el diagnóstico, las causas técnicas y las soluciones implementadas en el runner local autónomo (`atomic_local_runner.py`) para evitar caídas por saturación de memoria RAM/VRAM (**OOM silencioso**) y cortes de socket TCP (**`WinError 10054`**). 

Úsalo como guía para portar estas mejoras a cualquier otro proyecto que utilice el runner `atomic_local`.

---

## 1. Diagnóstico del Problema

### Síntoma
Durante la ejecución de tareas pesadas en el tier **Heavy** (MoE 30B como `Qwen3-Coder-30B-A3B`), el runner se interrumpió abruptamente con la siguiente traza:
```text
ConnectionResetError: [WinError 10054] An existing connection was forcibly closed by the remote host
```
En el Administrador de Tareas de Windows, el consumo de memoria se desplomó instantáneamente de **~26-28 GB a 6 GB**.

### Causa Raíz
1. **Saturación de Memoria Virtual (OOM en Windows):**
   - El modelo MoE (`Qwen3-Coder-30B-A3B-Instruct-Q4_K_M.gguf`) pesa **18.55 GB**.
   - Con `-ot "\.ffn_.*_exps\.=CPU"`, sus 128 expertos se alojan en la memoria RAM de la CPU (~14-15 GB).
   - El tier `heavy` tenía configurado un contexto de `-c 24576` (24K tokens). El KV Cache para esa ventana ocupa varios gigabytes adicionales.
   - En un sistema con 32 GB de RAM física y un archivo de paginación (`pagefile.sys`) limitado a solo 3.5 GB, la suma del Sistema Operativo (~6 GB) + Modelo (~15 GB) + KV Cache + buffers de cómputo alcanzó el techo de memoria virtual (~35 GB). Windows denegó la asignación de memoria (`bad_alloc`) y el proceso de C++ (`llama-server.exe`) terminó instantáneamente.
2. **Cierre Forzoso de Socket sin Auto-Recuperación:**
   - Al morir `llama-server.exe`, Windows envió un `TCP RST` que cerró la conexión HTTP local.
   - Python estaba leyendo el streaming con `urllib.request.urlopen`. Al no contar con un bloque de captura y recuperación para caídas del proceso, el script abortó la ejecución completa perdiendo la continuidad del lote.
3. **Sobrecarga de Timeout HTTP:**
   - En tareas complejas con prompts largos evaluados en CPU, el tiempo de evaluación de prompt (TTFT) puede superar los 360 segundos.

---

## 2. Cambios Implementados en `atomic_local_runner.py`

### Cambio 1: Optimización de Ventana de Contexto (Tier Heavy)
Los prompts más exhaustivos de tareas atómicas (con esquemas, reglas y contexto acumulado) rondan entre 7,000 y 10,200 tokens. Reducir la ventana de contexto de **24,576 a 16,384** tokens:
- **Ahorra más de 2 GB de RAM/VRAM** en el tamaño máximo del KV Cache.
- Mantiene un margen de seguridad holgado (> 6,000 tokens) para la respuesta de código.
- Limita `max_tokens` a **4096** (suficiente para cualquier archivo de código atómico y previene bucles de generación infinitos).

```python
# ANTES:
"heavy": {
    ...
    "ctx": 24576,
    "max_tokens": 8192,
    ...
}

# AHORA:
"heavy": {
    ...
    "ctx": 16384,
    "max_tokens": 4096,
    ...
}
```

---

### Cambio 2: Servidor con Registro Append y Detección de Vida (`is_alive`)
1. Se añadió el método `server.is_alive()` para comprobar rápidamente si el subproceso sigue corriendo (`poll() is None`).
2. Se configuró `ensure_tier_running(tier, log_dir=None)` para almacenar `self.last_log_dir`, permitiendo que cualquier función reinicie el tier sin requerir rutas explícitas.
3. Se cambió la apertura del archivo de log a modo append (`"a"`) con line-buffering (`buffering=1`) y separadores con marca de tiempo. Si el servidor cae, la traza anterior **no se sobreescribe ni se pierde**.

```python
class LocalLLMServer:
    def __init__(self, ...):
        ...
        self.last_log_dir = None

    def is_alive(self) -> bool:
        """Verifica si el proceso del servidor local está en ejecución."""
        return self.process is not None and self.process.poll() is None

    def ensure_tier_running(self, tier: str, log_dir: Path | None = None) -> bool:
        if log_dir is not None:
            self.last_log_dir = log_dir
        elif self.last_log_dir is not None:
            log_dir = self.last_log_dir
        else:
            log_dir = Path(".local_logs")

        if self.active_tier == tier and self.process and self.process.poll() is None:
            return True

        self.stop()
        ...
        log_path = log_dir / f"llama_server_{tier}.log"
        self.log_handle = open(log_path, "a", encoding="utf-8", buffering=1)
        self.log_handle.write(f"\n--- [SERVER START/RESTART tier={tier} time={datetime.now().isoformat()}] ---\n")
        self.log_handle.flush()
```

---

### Cambio 3: Bucle de Auto-Sanación y Reintento Transparente (`Self-Healing`)
En `run_attempt_loop`, la llamada a la inferencia (`call_llm_single_turn`) se encapsuló en un bloque de reintento (`for infer_try in range(2)`):
- Si ocurre una desconexión de red (`ConnectionResetError`, `URLError`, crash del binario):
  1. Verifica `not server.is_alive()`.
  2. Si el servidor murió, llama a `server.ensure_tier_running(tier)` para levantarlo nuevamente de forma automática.
  3. Ejecuta `server.purge_slot(0)` para limpiar residuos del KV Cache.
  4. Espera 2 segundos y reintenta la inferencia para ese mismo intento $k$.
- Si tras los reintentos no se logra conexión, el runner registra el error y pasa al siguiente intento sin abortar el script ni detener las demás tareas.

```python
# En run_attempt_loop():
full_prompt = cfg["prompt_prefix"] + build_task_prompt(task, project_cfg, root_dir, prev_error=prev_error)
infer = None
for infer_try in range(2):
    try:
        infer = call_llm_single_turn(
            base_url=server.base_url,
            prompt=full_prompt,
            temperature=temp,
            max_tokens=cfg["max_tokens"],
            prefill=prefill,
            top_p=top_p,
            repetition_penalty=repetition_penalty
        )
        break
    except Exception as e:
        log_msg(f"  {label_prefix}[WARN] Fallo de conexión o crash de llama-server (intento {infer_try + 1}/2): {e}")
        if not server.is_alive():
            log_msg(f"  {label_prefix}[SERVER RECOVERY] Proceso llama-server terminado inesperadamente. Reiniciando tier '{tier}'...")
            if not server.ensure_tier_running(tier):
                log_msg(f"  {label_prefix}[SERVER RECOVERY] Falló el reinicio de tier '{tier}'.")
                break
            server.purge_slot(0)
        else:
            log_msg(f"  {label_prefix}[SERVER RECOVERY] Socket reseteado. Purgando slot 0...")
            server.purge_slot(0)
        time.sleep(2)

if infer is None:
    log_msg(f"  {label_prefix}[ERROR] No se pudo obtener respuesta de llama-server para intento k={k}. Continuando...")
    prev_error = "Error de comunicación o caída del servidor local llama-server."
    prev_was_compile_err = False
    continue
```

---

### Cambio 4: Ampliación de Timeout de Socket HTTP
En `call_llm_single_turn`, se incrementó el timeout del socket de `360` a `600` segundos (10 minutos) para absorber picos de evaluación de prompt (TTFT) en modelos MoE pesados cuando la CPU está al 100%.

```python
with urllib.request.urlopen(req, timeout=600) as resp:
```

---

### Cambio 5: Checkpointing y Persistencia de Fase Fast (`dual_fast_done`)
Cuando una tarea en modo `cascade` ejecuta su pasada rápida en Fast (8B) y no aprueba ambos candidatos, escala a Heavy (MoE 30B). 
Anteriormente, este escalamiento solo vivía en la memoria RAM del proceso Python. Si el runner se interrumpía o sufría un reinicio durante la fase Heavy, volvía a clasificar la tarea como `cascade` e intentaba correr el tier Fast de nuevo.
Ahora, al escalar a Heavy, el runner guarda inmediatamente en disco:
```python
task["dual_fast_done"] = True
save_progress(plan_path, plan_data, status_path, results_summary)
```
Y al reanudar `run_plan`:
```python
if t.get("dual_fast_done"):
    log_msg(f"  [RESUME CHECKPOINT] `{t['id']}` ya ejecutó tier 'fast' previamente. Saltando Fast y encolando directo a 'heavy'...")
    t["_resolved_mode"] = "heavy"
    pending_heavy.append(t)
    continue
```
Esto garantiza que el runner **nunca repita la pasada Fast en tareas que ya escalaron a Heavy**, ahorrando decenas de minutos en reanudaciones.

---

## 3. Recomendación del Sistema Operativo (Windows Pagefile)

Para equipos con 32 GB de RAM que ejecutan modelos MoE de 30B (híbrido CPU/GPU):
1. **Ampliar el archivo de paginación:**
   - Ir a: *Configuración del sistema avanzada* -> *Rendimiento (Opciones)* -> *Opciones avanzadas* -> *Memoria virtual (Cambiar)*.
   - Desmarcar "Tamaño administrado automáticamente" si está restringido.
   - Asignar al disco `C:` un tamaño inicial de **16384 MB** (16 GB) y máximo de **32768 MB** (32 GB).
   - Esto actúa como colchón elástico para evitar que cualquier pico transitorio provoque un `bad_alloc` en C++.

---

## 4. Cómo Portar este Parche a Otro Proyecto

Tienes dos formas directas de replicar esto en tu otro proyecto:

### Opción A (Recomendada: Reemplazo directo)
Copia el archivo ya probado y sincronizado:
```powershell
Copy-Item .ai/runner/atomic_local_runner.py <ruta_del_otro_proyecto>/.ai/runner/atomic_local_runner.py -Force
```

### Opción B (Si tienes modificaciones locales en el otro proyecto)
1. Busca `MODEL_TIERS["heavy"]` y cambia `"ctx": 24576` a `"ctx": 16384` y `"max_tokens": 8192` a `"max_tokens": 4096`.
2. Añade `self.last_log_dir = None` y `is_alive(self)` a la clase `LocalLLMServer`.
3. Ajusta `ensure_tier_running(self, tier: str, log_dir: Path | None = None)`.
4. En `call_llm_single_turn`, cambia `timeout=360` a `timeout=600`.
5. En `run_attempt_loop`, envuelve la llamada a `call_llm_single_turn` con el bucle `for infer_try in range(2)` y el bloque `[SERVER RECOVERY]`.
