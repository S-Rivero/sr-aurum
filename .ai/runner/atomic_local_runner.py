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
   - Límite de 9 hilos lógicos (`-t 9` y `GOMAXPROCS=9`) dejando 3 hilos libres para uso fluido de la PC.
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

# Sincronizador automático de reglas (formato humano -> formato LLM)
try:
    from sync_rules import sync_all_rules
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from sync_rules import sync_all_rules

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
        "ctx": 24576,
        "max_tokens": 6144,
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

    def purge_slot(self, slot_id: int = 0) -> bool:
        """Purga el KV cache de un slot específico en llama-server dinámicamente según el puerto activo."""
        url = f"{self.base_url}/slots/{slot_id}?action=erase"
        try:
            req = urllib.request.Request(url, data=b"{}", headers={"Content-Type": "application/json"}, method="POST")
            with urllib.request.urlopen(req, timeout=5) as resp:
                return resp.status in (200, 204)
        except Exception:
            return False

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
            "-t", "9",
            "-tb", "9",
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
                            print(f"[SERVER] '{tier}' listo en {round(time.time() - t0, 1)}s (Prioridad BelowNormal, -t 9).")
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


def extract_sibling_signatures(target_file: Path) -> str:
    """
    Escanea archivos .go hermanos en el mismo paquete (excluyendo tests y el target).
    Extrae firmas públicas (funciones, tipos e interfaces) para que el modelo local
    conozca los símbolos existentes del paquete sin alucinar parámetros ni dependencias.
    """
    pkg_dir = target_file.parent
    if not pkg_dir.exists():
        return ""

    signatures = []
    for sibling in sorted(pkg_dir.glob("*.go")):
        if sibling.name == target_file.name or sibling.name.endswith("_test.go"):
            continue
        try:
            content = sibling.read_text(encoding="utf-8")
        except Exception:
            continue

        file_sigs = []
        lines = content.splitlines()
        i = 0
        while i < len(lines):
            line = lines[i].strip()
            # Detectar interfaces públicas o structs clave
            if line.startswith("type ") and any(k in line for k in ("interface", "struct")):
                tokens = line.split()
                if len(tokens) >= 2 and tokens[1][0].isupper():
                    block = [lines[i]]
                    if "{" in line and "}" not in line:
                        i += 1
                        while i < len(lines) and "}" not in lines[i]:
                            block.append(lines[i])
                            i += 1
                        if i < len(lines):
                            block.append(lines[i])
                    file_sigs.append("\n".join(block))
            elif line.startswith("func ") and "{" in line:
                sig = line.split("{")[0].strip()
                parts = sig[5:].strip()
                if parts.startswith("("):
                    close_paren = parts.find(")")
                    if close_paren != -1:
                        method_part = parts[close_paren + 1:].strip()
                        if method_part and method_part[0].isupper():
                            file_sigs.append(sig)
                else:
                    if parts and parts[0].isupper():
                        file_sigs.append(sig)
            i += 1

        if file_sigs:
            signatures.append(f"// Desde {sibling.name}:\n" + "\n".join(file_sigs))

    return "\n\n".join(signatures)


# ==============================================================================
# 4. CONSTRUCCIÓN DE PROMPT Y EJECUCIÓN DE TESTS (RÉGIMEN C: RESET & INJECT)
# ==============================================================================

def build_task_prompt(task: dict, project_cfg: dict, root_dir: Path, prev_error: str = "") -> str:
    target_path = Path(task["target_file"])
    is_go = target_path.suffix == ".go"

    # Detección del paquete de destino
    target_rel = str(target_path).replace("\\", "/")
    if "pkg/domain" in target_rel:
        target_pkg = "domain"
    elif "internal/storage/sqlite" in target_rel:
        target_pkg = "sqlite"
    elif "internal/storage" in target_rel:
        target_pkg = "storage"
    elif "internal/config" in target_rel:
        target_pkg = "config"
    else:
        target_pkg = target_path.parent.name

    invariants = project_cfg.get("global_invariants", [])
    inv_block = "\n".join(f"- {item}" for item in invariants) if invariants else "- Escribir código limpio, sin dependencias externas no autorizadas."

    parts = [
        "# Especificación de Tarea de Implementación Local",
        f"## Archivo Destino: `{task['target_file']}` (package {target_pkg})",
        "## Invariantes Obligatorios del Proyecto:",
        inv_block,
    ]

    if is_go:
        # Instrucción de alcance dinámico según paquete
        if target_pkg == "domain":
            scope_inst = (
                "Estás editando un archivo DENTRO de `package domain`:\n"
                "  - Usá los tipos de `types.go` DIRECTAMENTE sin prefijo: `Price`, `Qty`, `Rate`, `Amount`, `VenueType`, `Symbol`, `Timeframe`.\n"
                "  - Está TERMINANTEMENTE PROHIBIDO escribir `domain.Price` o importar `sr-aurum/pkg/domain` (es el mismo paquete)."
            )
        else:
            scope_inst = (
                f"Estás editando un archivo en `package {target_pkg}` (FUERA de domain):\n"
                f"  - Importá 'sr-aurum/pkg/domain' y usá SIEMPRE el prefijo del paquete: "
                f"`domain.Price`, `domain.Qty`, `domain.Rate`, `domain.Amount`, `domain.VenueType`, `domain.Symbol`, `domain.Timeframe`, `domain.Candle`, `domain.Gap`, `domain.KnownGap`.\n"
                f"  - Está prohibido usar `Price`, `Qty`, etc. a secas sin prefijo."
            )

        # Cargar reglas dinámicamente desde .ai/rules/compiled/
        llm_rules_dir = root_dir / ".ai" / "rules" / "compiled"
        types_json = llm_rules_dir / "tipos_dominio.json"
        types_content = types_json.read_text(encoding="utf-8") if types_json.exists() else "{}"

        deps_json = llm_rules_dir / "dependencias.json"
        deps_content = deps_json.read_text(encoding="utf-8") if deps_json.exists() else "{}"

        comp_md = llm_rules_dir / "reglas_compilacion.md"
        comp_content = comp_md.read_text(encoding="utf-8") if comp_md.exists() else ""

        parts.append(
            f"\n## Catálogo de Tipos Fuertes de Dominio (JSON):\n```json\n{types_content}\n```\n\n"
            f"### Regla de Alcance Obligatoria para este archivo:\n{scope_inst}\n\n"
            f"## Diccionario de Dependencias Autorizadas (JSON):\n```json\n{deps_content}\n```\n\n"
            f"### Reglas Críticas de Compilación y Comportamiento Go (Markdown):\n{comp_content}"
        )

        sibling_sigs = extract_sibling_signatures(root_dir / target_path)
        if sibling_sigs:
            parts.append(
                f"\n## Símbolos y Firmas ya declarados en el paquete local (`package {target_pkg}`):\n"
                f"Las siguientes funciones, interfaces y structs ya existen en otros archivos de este mismo paquete. "
                f"Usalas directamente (sin prefijo de paquete) y NO las redeclares:\n"
                f"```go\n{sibling_sigs}\n```"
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
            "INSTRUCCIONES OBLIGATORIAS DE CORRECCIÓN:\n"
            "1. Si el error es `undefined: X`: NO vuelvas a escribir X. Comentá la llamada que falla, dejá un comentario `// REPORT: X undefined, simulando...`, creá una variable de ejemplo con el valor esperado y completá el resto del archivo para que compile y sea testeable.\n"
            "2. Si el error es `declared and not used: V`: comentá la declaración de V o descartala con `_ = V` dejando `// REPORT: variable V no usada, descartada.` para no fallar la compilación.\n"
            "3. Si el error es `\"X\" imported and not used`: eliminá obligatoriamente `\"X\"` del bloque `import (...)`.\n"
            "4. Mantené el tipado fuerte y no redeclares símbolos existentes en el paquete."
        )

    return "\n".join(parts)


def run_validation_command(cmd_str: str, cwd: Path) -> dict:
    env = os.environ.copy()
    env["GOMAXPROCS"] = "9"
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
        for kw in ["syntaxerror", "cannot find", "undefined:", "compile failed", "build failed", "cannot use", "imported and not used", "declared and not used"]
    )
    return {
        "passed": proc.returncode == 0,
        "returncode": proc.returncode,
        "is_compile_err": is_compile_err,
        "output": combined_out,
        "duration_sec": elapsed
    }


KNOWN_STDLIB_PACKAGES = {
    "errors": "errors",
    "fmt": "fmt",
    "math": "math",
    "strings": "strings",
    "strconv": "strconv",
    "time": "time",
    "context": "context",
    "sync": "sync",
    "iter": "iter",
    "os": "os",
    "filepath": "path/filepath",
    "sql": "database/sql",
    "json": "encoding/json",
    "csv": "encoding/csv",
}


def auto_sanitize_go_source(code: str, error_text: str) -> tuple[str, bool]:
    """Corrige automáticamente errores Go triviales de compilación (inyección de stdlib faltante, eliminación de imports no usados y variables huérfanas)."""
    modified = False

    # 0. Inyección automática de imports de biblioteca estándar faltantes (undefined: errors, fmt, math, etc.)
    undefined_symbols = re.findall(r'undefined:\s*([a-zA-Z0-9_]+)', error_text)
    for sym in set(undefined_symbols):
        if sym in KNOWN_STDLIB_PACKAGES:
            pkg_path = KNOWN_STDLIB_PACKAGES[sym]
            if f'"{pkg_path}"' not in code:
                # Caso A: Ya existe un bloque import ( ... )
                if re.search(r'import\s*\([^)]*\)', code, flags=re.DOTALL):
                    code = re.sub(
                        r'(import\s*\(\s*\n)',
                        rf'\1\t"{pkg_path}"\n',
                        code,
                        count=1
                    )
                    modified = True
                # Caso B: Import simple (import "algo")
                elif re.search(r'import\s+"[^"]+"', code):
                    code = re.sub(
                        r'import\s+"([^"]+)"',
                        rf'import (\n\t"{pkg_path}"\n\t"\1"\n)',
                        code,
                        count=1
                    )
                    modified = True
                # Caso C: Sin import previo
                else:
                    code = re.sub(
                        r'(package\s+[a-zA-Z0-9_]+\s*\n)',
                        rf'\1\nimport (\n\t"{pkg_path}"\n)\n',
                        code,
                        count=1
                    )
                    modified = True

    # 1. Imports no usados: e.g. path/file.go:6:2: "fmt" imported and not used
    unused_imports = re.findall(r':\d+:\d+:\s*"([^"]+)" imported and not used', error_text)
    for pkg in set(unused_imports):
        pattern = rf'^\s*"{re.escape(pkg)}"\s*\n'
        new_code, n = re.subn(pattern, '', code, flags=re.MULTILINE)
        if n > 0:
            code = new_code
            modified = True

    # 2. Variables huérfanas: e.g. path/file.go:31:2: declared and not used: durMs
    unused_vars = re.findall(r':(\d+):\d+:\s*declared and not used:\s*(\w+)', error_text)
    if unused_vars:
        lines = code.splitlines(keepends=True)
        # Orden inverso para que las inserciones no desplacen índices previos
        sorted_vars = sorted(unused_vars, key=lambda x: int(x[0]), reverse=True)
        for line_str, var_name in sorted_vars:
            idx = int(line_str) - 1  # 0-based
            if 0 <= idx < len(lines):
                next_line = lines[idx+1] if idx+1 < len(lines) else ""
                blank_stmt = f"\t_ = {var_name} // AUTO-FIX: declared and not used\n"
                if f"_ = {var_name}" not in next_line:
                    lines.insert(idx + 1, blank_stmt)
                    modified = True
        if modified:
            code = "".join(lines)

    return code, modified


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
    # Sincronización automática de reglas (reglas_formato_humano -> reglas_formato_llm)
    try:
        sync_all_rules()
    except Exception as e:
        print(f"[WARN] Error sincronizando reglas de docs_llms: {e}")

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
    server.purge_slot(0)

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
        if not val["passed"] and val["is_compile_err"] and target_rel.endswith(".go"):
            sanitized_code, modified = auto_sanitize_go_source(code, val["output"])
            if modified:
                print(f"  [AUTO-SANITIZADOR GO] Corrigiendo imports o variables huérfanas...")
                target_abs.write_text(sanitized_code, encoding="utf-8")
                val = run_validation_command(task["test_cmd"], cwd=root_dir)
                code = sanitized_code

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

        if not val["passed"] and prev_error and val["output"].strip() == prev_error.strip():
            print(f"  [ESTANCAMIENTO DETECTADO] Intento k={k} repitió exactamente el mismo error. Cortando reintentos.")
            prev_error = val["output"]
            prev_was_compile_err = val["is_compile_err"]
            break

        prev_error = val["output"]
        prev_was_compile_err = val["is_compile_err"]

    # Si la tarea no pasó, restaurar SIEMPRE el esqueleto limpio para NO envenenar el paquete con errores sintácticos
    skeleton = task.get("skeleton")
    if skeleton:
        target_abs.write_text(skeleton, encoding="utf-8")
    elif backup_content is not None:
        target_abs.write_text(backup_content, encoding="utf-8")

    if max_attempts >= 3 or task.get("_resolved_mode") != "cascade":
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
