#!/usr/bin/env python3
r"""
atomic_local_runner.py — Motor de Orquestación Local para `/atomic_local` (atomic_llm_local)

Características principales:
1. 100% Agnóstico del Proyecto (Portable a proyectos Python -> Go, Node.js, etc.).
2. Selección e invocación AUTOMÁTICA de modelo en `llama-server.exe` según la exigencia (`tier`):
   - `fast` (Baja/Media): Qwen3-8B-Q4_K_M (100% GPU en 8 GB VRAM, ~31 tok/s).
   - `heavy` (Alta / Go / Algoritmos): Qwen3-Coder-30B-A3B-Instruct-Q4_K_M (MoE con Selective Offload `-ot`, ~12.5 tok/s).
   - `cascade`: Intenta k=1 en `fast`; si falla, escala automáticamente a `heavy` para k=2..3.
3. Agrupamiento inteligente por lotes de modelo (Zero Hot-Swapping en VRAM).
4. Protocolo Régimen C (Single-Turn Reset & Inject) con N* = 3 intentos y temperatura dinámica:
   - k=1: temp 0.2 (dense) / 0.6 (moe).
   - k>1: inyecta el stderr exacto del compilador/test en un prompt Single-Turn limpio (0% contagio contextual).
          temp = 0.2 si falló compilación/sintaxis, 0.65 si falló aserción lógica/matemática.
5. Convivencia de Hardware en Windows:
   - Prioridad `BELOW_NORMAL_PRIORITY_CLASS` (0x00004000) para `llama-server.exe` y subprocesos de test.
   - Límite de 5 núcleos físicos (`-t 5` y `GOMAXPROCS=5`) dejando 1 núcleo libre para uso fluido de la PC.
"""

import argparse
import copy
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

# ==============================================================================
# 1. CONFIGURACIÓN GENERALISTA DE HARDWARE Y MODELOS LOCALES (PORTABLE)
# ==============================================================================

DEFAULT_SERVER_EXE = Path(os.environ.get("LLAMA_SERVER_EXE", r"C:\llama.cpp-win\llama-server.exe"))
DEFAULT_MODELS_DIR = Path(os.environ.get("LLM_MODELS_DIR", r"C:\LLM_Models"))
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = int(os.environ.get("LLAMA_SERVER_PORT", "8089"))
BELOW_NORMAL_PRIORITY = 0x00004000 if sys.platform == "win32" else 0

MODEL_TIERS = {
    "fast": {
        "id": "qwen3-8b-nothink",
        "name": "Qwen3 8B No-Think (Fast GPU Worker)",
        "filename": "Qwen3-8B-Q4_K_M.gguf",
        "type": "dense",
        "ngl": 99,
        "ctx": 8192,
        "max_tokens": 3072,
        "base_temp": 0.2,
        "prompt_prefix": "/no_think\n",
        "extra_args": ["--cache-reuse", "256"]
    },
    "heavy": {
        "id": "qwen3-coder-30b-moe",
        "name": "Qwen3 Coder 30B A3B MoE (Heavy Algorithm Coder)",
        "filename": "Qwen3-Coder-30B-A3B-Instruct-Q4_K_M.gguf",
        "type": "moe",
        "ngl": 99,
        "ctx": 16384,
        "max_tokens": 4096,
        "base_temp": 0.6,
        "prompt_prefix": "",
        "extra_args": ["-ot", r"\.ffn_.*_exps\.=CPU", "-ctk", "q8_0", "-ctv", "q8_0", "--cache-reuse", "256"]
    }
}


# ==============================================================================
# 2. GESTOR AUTOMÁTICO DE LLAMA-SERVER
# ==============================================================================

class LocalLLMServer:
    def __init__(self, server_exe: Path = DEFAULT_SERVER_EXE, models_dir: Path = DEFAULT_MODELS_DIR, host: str = DEFAULT_HOST, port: int = DEFAULT_PORT):
        self.server_exe = server_exe
        self.models_dir = models_dir
        self.host = host
        self.port = port
        self.base_url = f"http://{host}:{port}"
        self.process = None
        self.active_tier = None
        self.log_handle = None

    def kill_existing(self):
        if sys.platform == "win32":
            subprocess.run(["taskkill", "/F", "/IM", "llama-server.exe"], capture_output=True, text=True)
        else:
            subprocess.run(["pkill", "-f", "llama-server"], capture_output=True, text=True)
        time.sleep(1)

    def ensure_tier_running(self, tier: str, log_dir: Path) -> bool:
        """Levanta o mantiene el modelo correspondiente al tier ('fast' o 'heavy') sin recargar si ya está activo."""
        if self.active_tier == tier and self.process and self.process.poll() is None:
            return True

        self.stop()
        cfg = MODEL_TIERS[tier]
        model_path = self.models_dir / cfg["filename"]
        if not model_path.exists():
            print(f"[ERROR] No se encontró el archivo GGUF en: {model_path}")
            return False

        cmd = [
            str(self.server_exe),
            "-m", str(model_path),
            "-ngl", str(cfg["ngl"]),
            "-c", str(cfg["ctx"]),
            "--flash-attn", "on",
            "-t", "5",
            "--port", str(self.port),
            "--host", self.host,
            "--no-webui",
            *cfg["extra_args"]
        ]

        log_dir.mkdir(parents=True, exist_ok=True)
        log_path = log_dir / f"llama_server_{tier}.log"
        self.log_handle = open(log_path, "w", encoding="utf-8")

        print(f"\n[SERVER] Iniciando tier '{tier}' ({cfg['name']})...")
        self.process = subprocess.Popen(
            cmd,
            stdout=self.log_handle,
            stderr=subprocess.STDOUT,
            creationflags=BELOW_NORMAL_PRIORITY
        )

        t0 = time.time()
        while time.time() - t0 < 90:
            if self.process.poll() is not None:
                print(f"[ERROR] llama-server terminó inesperadamente. Ver log: {log_path}")
                return False
            try:
                req = urllib.request.Request(f"{self.base_url}/health")
                with urllib.request.urlopen(req, timeout=2) as resp:
                    if resp.status == 200:
                        data = json.loads(resp.read().decode("utf-8"))
                        if data.get("status") == "ok":
                            self.active_tier = tier
                            print(f"[SERVER] '{tier}' listo en {round(time.time() - t0, 1)}s (Prioridad BelowNormal, -t 5).")
                            return True
            except Exception:
                time.sleep(1)

        print(f"[ERROR] Timeout esperando /health para '{tier}'.")
        self.stop()
        return False

    def stop(self):
        if self.process:
            try:
                self.process.terminate()
                self.process.wait(timeout=5)
            except Exception:
                try:
                    self.process.kill()
                except Exception:
                    pass
            self.process = None
        if self.log_handle:
            try:
                self.log_handle.close()
            except Exception:
                pass
            self.log_handle = None
        self.active_tier = None
        self.kill_existing()


# ==============================================================================
# 3. CLIENTE DE INFERENCIA Y EXTRACCIÓN DE CÓDIGO
# ==============================================================================

def call_llm_single_turn(base_url: str, prompt: str, temperature: float, max_tokens: int, prefill: str = "") -> dict:
    url = f"{base_url}/v1/chat/completions"
    messages = [{"role": "user", "content": prompt}]
    if prefill:
        messages.append({"role": "assistant", "content": prefill, "prefix": True})

    payload = {
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": True,
        "stream_options": {"include_usage": True}
    }

    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})

    t0 = time.perf_counter()
    first_token_time = None
    chunks = []
    usage = {}
    timings = {}

    with urllib.request.urlopen(req, timeout=360) as resp:
        for raw_line in resp:
            line = raw_line.decode("utf-8", errors="replace").strip()
            if not line or line.startswith(":"):
                continue
            if line == "data: [DONE]":
                break
            if line.startswith("data: "):
                try:
                    chunk = json.loads(line[6:].strip())
                    if chunk.get("usage"):
                        usage = chunk["usage"]
                    if chunk.get("timings"):
                        timings = chunk["timings"]
                    choices = chunk.get("choices", [])
                    if choices:
                        delta = choices[0].get("delta", {})
                        content = delta.get("content", "") or ""
                        if content:
                            if first_token_time is None:
                                first_token_time = time.perf_counter()
                            chunks.append(content)
                except json.JSONDecodeError:
                    continue

    t_end = time.perf_counter()
    duration = t_end - t0
    ttft_ms = (first_token_time - t0) * 1000.0 if first_token_time else duration * 1000.0
    raw_text = "".join(chunks)
    comp_tokens = usage.get("completion_tokens", max(1, len(raw_text) // 4))
    gen_sec = (t_end - first_token_time) if first_token_time else duration
    tps = float(timings.get("predicted_per_second") or (comp_tokens / gen_sec if gen_sec > 0.05 else 0.0))

    return {
        "raw_text": raw_text,
        "ttft_ms": round(ttft_ms, 1),
        "tps": round(tps, 2),
        "duration_sec": round(duration, 2),
        "prompt_tokens": usage.get("prompt_tokens", 0),
        "completion_tokens": comp_tokens
    }


def extract_code_block(raw_text: str, prefill: str = "") -> str:
    text = re.sub(r"(?s)<think>.*?</think>", "", raw_text).strip()
    m = re.search(r"```[a-zA-Z0-9_-]*\s*\n(.*?)```", text, re.DOTALL)
    code = m.group(1).strip() if m else text.strip()
    if prefill and not code.startswith(prefill.strip()):
        code = prefill + code
    return code.strip() + "\n"


# ==============================================================================
# 4. CONSTRUCCIÓN DE PROMPT Y EJECUCIÓN DE TESTS (RÉGIMEN C: RESET & INJECT)
# ==============================================================================

def build_task_prompt(task: dict, project_cfg: dict, root_dir: Path, prev_error: str = "") -> str:
    target_path = Path(task["target_file"])
    is_go = target_path.suffix == ".go"

    invariants = project_cfg.get("global_invariants", [])
    inv_block = "\n".join(f"- {item}" for item in invariants) if invariants else "- Escribir código limpio, sin dependencias externas no autorizadas."

    parts = [
        "# Especificación de Tarea de Implementación Local",
        f"## Archivo Destino: `{task['target_file']}`",
        "## Invariantes Obligatorios del Proyecto:",
        inv_block,
    ]

    if is_go:
        parts.append(
            "\n## Reglas Críticas de Compilación y Tipado Go:\n"
            "1. **Scope de Paquete:** Estás editando un archivo que convive con otros en el mismo paquete. "
            "Está ESTRICTAMENTE PROHIBIDO redeclarar constantes (ej. `scaleFloat`), structs o tipos que ya existan en el paquete o en los archivos de contexto.\n"
            "2. **Tipado Fuerte de Dominio (Cero Primitivos Desnudos):** Usá SIEMPRE los tipos formalmente declarados en el dominio (`VenueType`, `Symbol`, `Price`, `Qty`, `Rate`, `Timestamp`, `Timeframe`). "
            "Está estrictamente prohibido usar strings o floats primitivos desnudos para representar conceptos que posean un tipo formal en `types.go`.\n"
            "3. **Fidelidad Absoluta al Skeleton:** Respetá los nombres exactos de campos, firmas de funciones y métodos del Skeleton proporcionado. No alteres ni relajes los tipos.\n"
            "4. **Imports Mínimos:** Importá ÚNICAMENTE los paquetes estándar o del proyecto necesarios. En Go, cualquier import no usado genera un error de compilación inmediato."
        )

    parts.append(f"\n## Contrato y Requerimientos de la Tarea:\n{task['spec']}")

    context_files = task.get("context_files", [])
    go_contexts = [f for f in context_files if f.endswith(".go")]
    other_contexts = [f for f in context_files if not f.endswith(".go")]

    if go_contexts:
        parts.append("\n## Contratos Go de Referencia (Tipos e Interfaces del Proyecto - Usar directamente, NO re-declarar):")
        for ref_str in go_contexts:
            ref_path = root_dir / ref_str
            if ref_path.exists():
                content = ref_path.read_text(encoding="utf-8")
                parts.append(f"### `{ref_str}`:\n```go\n{content}\n```")

    if other_contexts:
        parts.append("\n## Referencia de Lógica de Negocio (Código Legacy Python - Traducir a Go idiomático según el Skeleton y el Contrato):")
        for ref_str in other_contexts:
            ref_path = root_dir / ref_str
            if ref_path.exists():
                content = ref_path.read_text(encoding="utf-8")
                parts.append(f"### `{ref_str}` (Traducir a Go idiomático según el Skeleton y el Contrato):\n```python\n{content}\n```")

    if task.get("skeleton"):
        parts.append(f"\n## Skeleton / Firmas Exactas a Implementar:\n```go\n{task['skeleton']}\n```")

    parts.append(
        "\n## Instrucción de Salida:\n"
        f"Devolvé ÚNICAMENTE el código Go completo y válido de `{task['target_file']}` dentro de un único bloque de código markdown (```go ... ```), sin explicaciones ni texto introductorio."
    )

    if prev_error:
        parts.append(
            "\n### ⚠️ Tu intento previo falló con el siguiente error de compilación/test:\n"
            f"```text\n{prev_error[-1500:]}\n```\n"
            "Corregí el código resolviendo ese error exacto, manteniendo el tipado fuerte y sin redeclarar símbolos existentes en el paquete."
        )

    return "\n".join(parts)


def run_validation_command(cmd_str: str, cwd: Path) -> dict:
    env = os.environ.copy()
    env["GOMAXPROCS"] = "5"
    t0 = time.perf_counter()
    proc = subprocess.run(
        ["powershell", "-NoProfile", "-Command", cmd_str] if sys.platform == "win32" else cmd_str,
        cwd=str(cwd),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=BELOW_NORMAL_PRIORITY,
        shell=(sys.platform != "win32")
    )
    elapsed = round(time.perf_counter() - t0, 2)
    combined_out = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()
    is_compile_err = any(
        kw in combined_out.lower()
        for kw in ["syntaxerror", "cannot find", "undefined:", "compile failed", "build failed", "cannot use", "imported and not used"]
    )
    return {
        "passed": proc.returncode == 0,
        "returncode": proc.returncode,
        "is_compile_err": is_compile_err,
        "output": combined_out,
        "duration_sec": elapsed
    }


# ==============================================================================
# 5. ORQUESTADOR DE COLA DE TAREAS (`local_tasks.json`)
# ==============================================================================

def resolve_initial_tier(task: dict) -> str:
    tier = task.get("tier", "auto").lower()
    if tier in ("fast", "heavy", "cascade"):
        return tier
    # Auto-heurística basada en el Benchmark v2:
    # Go, series temporales, algoritmos matemáticos -> 'heavy' (Qwen3-Coder-30B-A3B MoE)
    # JS/JSX/utilitarios/formateadores -> 'fast' (Qwen3-8B No-Think)
    target = task.get("target_file", "").lower()
    if target.endswith(".go") or task.get("complexity", "").lower() == "high":
        return "heavy"
    return "fast"


def run_plan(plan_path: Path, max_attempts: int = 3, auto_commit: bool = False):
    plan_data = json.loads(plan_path.read_text(encoding="utf-8"))
    project_cfg = plan_data.get("project_config", {})
    root_dir = Path(project_cfg.get("root_dir", plan_path.resolve().parent.parent.parent)).resolve()
    if not (root_dir / ".git").exists() and (Path.cwd() / ".git").exists():
        root_dir = Path.cwd().resolve()

    protected = {Path(p).as_posix() for p in project_cfg.get("protected_files", [])}
    tasks = plan_data.get("tasks", [])
    log_dir = plan_path.resolve().parent / ".local_logs"
    status_path = plan_path.resolve().parent / "local_run_status.json"

    # Clasificar tareas pendientes para agrupar por modelo (evitar hot-swap en VRAM)
    pending_fast = []
    pending_heavy = []
    for t in tasks:
        if t.get("status") == "PASSED":
            continue
        mode = resolve_initial_tier(t)
        t["_resolved_mode"] = mode
        if mode in ("fast", "cascade"):
            pending_fast.append(t)
        else:
            pending_heavy.append(t)

    server = LocalLLMServer()
    results_summary = []

    try:
        # FASE A: Lote Fast (y primer intento de Cascade) en Qwen3-8B
        fallbacks_to_heavy = []
        if pending_fast:
            if not server.ensure_tier_running("fast", log_dir):
                sys.exit(1)
            for task in pending_fast:
                res = execute_single_task(
                    server=server,
                    tier="fast",
                    task=task,
                    project_cfg=project_cfg,
                    root_dir=root_dir,
                    protected=protected,
                    max_attempts=1 if task.get("_resolved_mode") == "cascade" else max_attempts,
                    auto_commit=auto_commit
                )
                if not res["passed"] and task.get("_resolved_mode") == "cascade":
                    print(f"  [CASCADE] `{task['id']}` falló k=1 en 'fast' -> Escalando automáticamente a 'heavy' (Qwen3-Coder-30B)...")
                    task["_prev_error"] = res["last_error"]
                    fallbacks_to_heavy.append(task)
                else:
                    results_summary.append(res)
                    save_progress(plan_path, plan_data, status_path, results_summary)

        # FASE B: Lote Heavy (tareas nativas Heavy + escaladas por Cascade) en Qwen3-Coder-30B-A3B
        heavy_queue = fallbacks_to_heavy + pending_heavy
        if heavy_queue:
            if not server.ensure_tier_running("heavy", log_dir):
                sys.exit(1)
            for task in heavy_queue:
                start_k = 2 if task in fallbacks_to_heavy else 1
                res = execute_single_task(
                    server=server,
                    tier="heavy",
                    task=task,
                    project_cfg=project_cfg,
                    root_dir=root_dir,
                    protected=protected,
                    max_attempts=max_attempts,
                    start_attempt=start_k,
                    initial_error=task.get("_prev_error", ""),
                    auto_commit=auto_commit
                )
                results_summary.append(res)
                save_progress(plan_path, plan_data, status_path, results_summary)

    finally:
        server.stop()

    # Resumen Final Compacto (ideal para que el Orquestador Nube lea < 20 líneas)
    passed_count = sum(1 for r in results_summary if r["passed"])
    failed_count = len(results_summary) - passed_count
    print("\n" + "=" * 72)
    print(f"RESUMEN FINAL ATOMIC_LOCAL: {passed_count}/{len(results_summary)} tareas APROBADAS")
    for r in results_summary:
        icon = "✅ PASS" if r["passed"] else "❌ CIRCUIT_BREAKER"
        print(f"  - {icon} | {r['task_id']} ({r['target_file']}) | Modelo: {r['model_tier']} | Intento k={r['attempts_used']} | {r['total_sec']}s")
    print("=" * 72)

    if failed_count > 0:
        sys.exit(2)


def execute_single_task(
    server: LocalLLMServer,
    tier: str,
    task: dict,
    project_cfg: dict,
    root_dir: Path,
    protected: set,
    max_attempts: int = 3,
    start_attempt: int = 1,
    initial_error: str = "",
    auto_commit: bool = False
) -> dict:
    cfg = MODEL_TIERS[tier]
    target_rel = Path(task["target_file"]).as_posix()
    if target_rel in protected:
        raise RuntimeError(f"VIOLACIÓN DE SEGURIDAD: `{target_rel}` está en protected_files.")

    target_abs = root_dir / target_rel
    target_abs.parent.mkdir(parents=True, exist_ok=True)
    backup_content = target_abs.read_text(encoding="utf-8") if target_abs.exists() else None

    prev_error = initial_error
    prev_was_compile_err = True
    total_sec = 0.0
    prefill = task.get("prefill", "")

    print(f"\n[TASK] {task['id']} -> `{target_rel}` (Tier: {tier}, intentos {start_attempt}..{max_attempts})")

    for k in range(start_attempt, max_attempts + 1):
        # Temperatura dinámica comprobada en Benchmark v2 (Régimen C)
        if k == 1:
            temp = cfg["base_temp"]
        else:
            temp = 0.2 if prev_was_compile_err else 0.65

        full_prompt = cfg["prompt_prefix"] + build_task_prompt(task, project_cfg, root_dir, prev_error=prev_error)
        infer = call_llm_single_turn(
            base_url=server.base_url,
            prompt=full_prompt,
            temperature=temp,
            max_tokens=cfg["max_tokens"],
            prefill=prefill
        )
        code = extract_code_block(infer["raw_text"], prefill=prefill)
        target_abs.write_text(code, encoding="utf-8")

        val = run_validation_command(task["test_cmd"], cwd=root_dir)
        step_sec = round(infer["duration_sec"] + val["duration_sec"], 2)
        total_sec = round(total_sec + step_sec, 2)

        status_str = "PASS" if val["passed"] else ("COMPILE_ERR" if val["is_compile_err"] else "TEST_FAIL")
        print(f"  Intento k={k}: {status_str} | TTFT={infer['ttft_ms']}ms | {infer['tps']} tok/s | Test={val['duration_sec']}s")

        if val["passed"]:
            task["status"] = "PASSED"
            task["last_attempt"] = k
            task["model_used"] = cfg["id"]
            if auto_commit and task.get("commit_msg"):
                subprocess.run(["git", "add", target_rel], cwd=str(root_dir), capture_output=True)
                subprocess.run(["git", "commit", "-m", task["commit_msg"]], cwd=str(root_dir), capture_output=True)
            return {
                "task_id": task["id"],
                "target_file": target_rel,
                "passed": True,
                "model_tier": tier,
                "attempts_used": k,
                "total_sec": total_sec,
                "last_error": ""
            }

        prev_error = val["output"]
        prev_was_compile_err = val["is_compile_err"]

    # Si agotó los intentos (y no es un paso intermedio de cascade), restaurar estado limpio o marcar CIRCUIT_BREAKER
    if max_attempts >= 3:
        if backup_content is not None:
            target_abs.write_text(backup_content, encoding="utf-8")
        task["status"] = "CIRCUIT_BREAKER"
        task["last_error"] = prev_error[-800:]

    return {
        "task_id": task["id"],
        "target_file": target_rel,
        "passed": False,
        "model_tier": tier,
        "attempts_used": max_attempts,
        "total_sec": total_sec,
        "last_error": prev_error[-800:]
    }


def save_progress(plan_path: Path, plan_data: dict, status_path: Path, results_summary: list):
    clean_data = copy.deepcopy(plan_data)
    for k_clean in clean_data.get("tasks", []):
        k_clean.pop("_resolved_mode", None)
        k_clean.pop("_prev_error", None)
    plan_path.write_text(json.dumps(clean_data, indent=2, ensure_ascii=False), encoding="utf-8")
    status_payload = {
        "updated_at": datetime.now().isoformat(),
        "plan_file": str(plan_path),
        "results": results_summary
    }
    status_path.write_text(json.dumps(status_payload, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Motor de ejecución local para /atomic_local (Régimen C, N*=3)")
    parser.add_argument("--plan", required=True, help="Ruta al archivo local_tasks.json del plan")
    parser.add_argument("--max-attempts", type=int, default=3, help="Intentos máximos por tarea (default N*=3)")
    parser.add_argument("--auto-commit", action="store_true", help="Hacer git commit automático de cada tarea aprobada")
    args = parser.parse_args()

    run_plan(Path(args.plan).resolve(), max_attempts=args.max_attempts, auto_commit=args.auto_commit)
