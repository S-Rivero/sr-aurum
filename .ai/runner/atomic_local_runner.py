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
import difflib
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


def log_msg(msg: str = ""):
    """Imprime mensajes en consola prefijando la hora exacta en formato [HH:MM:SS], respetando indentación."""
    if not msg:
        print()
        return
    now_str = datetime.now().strftime("%H:%M:%S")
    prefix = ""
    while msg.startswith("\n"):
        prefix += "\n"
        msg = msg[1:]
    indent_len = len(msg) - len(msg.lstrip())
    indent = msg[:indent_len]
    clean = msg[indent_len:]
    try:
        print(f"{prefix}{indent}[{now_str}] {clean}")
    except UnicodeEncodeError:
        safe_clean = clean.encode(sys.stdout.encoding or "ascii", errors="replace").decode(sys.stdout.encoding or "ascii")
        print(f"{prefix}{indent}[{now_str}] {safe_clean}")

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
        "ctx": 16384,
        "max_tokens": 4096,
        "base_temp": 0.2,
        "prompt_prefix": "/no_think\n",
        "extra_args": ["-np", "1", "-ctk", "q8_0", "-ctv", "q8_0", "--cache-reuse", "256"]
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
        "extra_args": ["-np", "1", "-ot", r"\.ffn_.*_exps\.=CPU", "-ctk", "q8_0", "-ctv", "q8_0", "--cache-reuse", "256"]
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
        self.active_package = None
        self.log_handle = None
        self.last_log_dir = None

    def is_alive(self) -> bool:
        """Verifica si el proceso del servidor local está en ejecución."""
        return self.process is not None and self.process.poll() is None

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

    def ensure_tier_running(self, tier: str, log_dir: Path | None = None) -> bool:
        """Levanta o mantiene el modelo correspondiente al tier ('fast' o 'heavy') sin recargar si ya está activo."""
        if log_dir is not None:
            self.last_log_dir = log_dir
        elif self.last_log_dir is not None:
            log_dir = self.last_log_dir
        else:
            log_dir = Path(".local_logs")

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
        self.log_handle = open(log_path, "a", encoding="utf-8", buffering=1)
        self.log_handle.write(f"\n--- [SERVER START/RESTART tier={tier} time={datetime.now().isoformat()}] ---\n")
        self.log_handle.flush()

        log_msg(f"\n[SERVER] Iniciando tier '{tier}' ({cfg['name']})...")
        self.process = subprocess.Popen(
            cmd,
            stdout=self.log_handle,
            stderr=subprocess.STDOUT,
            creationflags=BELOW_NORMAL_PRIORITY
        )

        t0 = time.time()
        while time.time() - t0 < 90:
            if self.process.poll() is not None:
                log_msg(f"[ERROR] llama-server terminó inesperadamente. Ver log: {log_path}")
                return False
            try:
                req = urllib.request.Request(f"{self.base_url}/health")
                with urllib.request.urlopen(req, timeout=2) as resp:
                    if resp.status == 200:
                        data = json.loads(resp.read().decode("utf-8"))
                        if data.get("status") == "ok":
                            self.active_tier = tier
                            log_msg(f"[SERVER] '{tier}' listo en {round(time.time() - t0, 1)}s (Prioridad BelowNormal, -t 9).")
                            return True
            except Exception:
                time.sleep(1)

        log_msg(f"[ERROR] Timeout esperando /health para '{tier}'.")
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
        self.active_package = None
        self.kill_existing()


# ==============================================================================
# 3. CLIENTE DE INFERENCIA Y EXTRACCIÓN DE CÓDIGO
# ==============================================================================

def call_llm_single_turn(base_url: str, prompt: str, temperature: float, max_tokens: int, prefill: str = "", top_p: float = 0.90, repetition_penalty: float = 1.05) -> dict:
    url = f"{base_url}/v1/chat/completions"
    messages = [{"role": "user", "content": prompt}]
    if prefill:
        messages.append({"role": "assistant", "content": prefill, "prefix": True})

    payload = {
        "messages": messages,
        "temperature": temperature,
        "top_p": top_p,
        "repeat_penalty": repetition_penalty,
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

    with urllib.request.urlopen(req, timeout=600) as resp:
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
    if m:
        code = m.group(1).strip()
    else:
        code = text.strip()
        code = re.sub(r"^```[a-zA-Z0-9_-]*\s*\n", "", code).strip()
        code = re.sub(r"\n?```\s*$", "", code).strip()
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
            elif line.startswith("func "):
                # Soportar funciones multilínea acumulando líneas hasta '{'
                func_block = [lines[i]]
                if "{" not in line:
                    j = i + 1
                    while j < len(lines):
                        func_block.append(lines[j])
                        if "{" in lines[j] or lines[j].strip().startswith("func "):
                            break
                        j += 1
                    if j < len(lines) and "{" in lines[j]:
                        i = j
                    else:
                        func_block = [lines[i]]
                full_sig = " ".join(l.strip() for l in func_block).split("{")[0].strip()
                full_sig = re.sub(r"\s+", " ", full_sig)
                parts = full_sig[5:].strip()
                if parts.startswith("("):
                    close_paren = parts.find(")")
                    if close_paren != -1:
                        method_part = parts[close_paren + 1:].strip()
                        if method_part and method_part[0].isupper():
                            file_sigs.append(full_sig)
                else:
                    if parts and parts[0].isupper():
                        file_sigs.append(full_sig)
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

    # =========================================================================
    # 1. BLOQUE ESTÁTICO DE PAQUETE (Prefix Caching en llama.cpp)
    #    Este bloque es 100% IDÉNTICO para todas las tareas del mismo paquete.
    #    Permite reusar el Radix Tree sin re-evaluar 3.000+ tokens en CPU.
    # =========================================================================
    parts = [
        "# Protocolo de Implementación y Reglas de Arquitectura Go",
        f"## Contexto de Paquete Go: `package {target_pkg}`",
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
        try:
            domain_types = json.loads(types_content) if types_content else {}
        except Exception:
            domain_types = {}

        deps_json = llm_rules_dir / "dependencias.json"
        deps_content = deps_json.read_text(encoding="utf-8") if deps_json.exists() else "{}"

        comp_md = llm_rules_dir / "reglas_compilacion.md"
        comp_content = comp_md.read_text(encoding="utf-8") if comp_md.exists() else ""

        err_rules_json = llm_rules_dir / "reglas_errores.json"
        try:
            err_rules = json.loads(err_rules_json.read_text(encoding="utf-8")) if err_rules_json.exists() else {}
        except Exception:
            err_rules = {}

        parts.append(
            f"\n## Catálogo de Tipos Fuertes de Dominio (JSON):\n```json\n{types_content}\n```\n\n"
            f"### Regla de Alcance Obligatoria para este archivo:\n{scope_inst}\n\n"
            f"## Diccionario de Dependencias Autorizadas (JSON):\n```json\n{deps_content}\n```\n\n"
            f"### Reglas Proactivas de Diseño y Compilación Go (Markdown):\n{comp_content}"
        )

        sibling_sigs = extract_sibling_signatures(root_dir / target_path)
        if sibling_sigs:
            parts.append(
                f"\n## Símbolos y Firmas ya declarados en el paquete local (`package {target_pkg}`):\n"
                f"Las siguientes funciones, interfaces y structs ya existen en otros archivos de este mismo paquete. "
                f"Usalas directamente (sin prefijo de paquete) y NO las redeclares:\n"
                f"```go\n{sibling_sigs}\n```"
            )

    # =========================================================================
    # 2. BLOQUE DINÁMICO DE TAREA (Específico de la tarea actual)
    # =========================================================================
    parts.append(
        f"\n## Tarea Específica a Implementar:\n"
        f"### Archivo Destino: `{task['target_file']}` (package {target_pkg})\n"
        f"### Contrato y Requerimientos de la Tarea:\n{task['spec']}"
    )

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
        # Emparejar patrones de error reactivos desde reglas_errores.json (soporta regex y substrings)
        matched_recipes = []
        for pattern, data in err_rules.items():
            matched = False
            try:
                if re.search(pattern, prev_error, re.IGNORECASE):
                    matched = True
            except re.error:
                if pattern.lower() in prev_error.lower():
                    matched = True
            if matched:
                matched_recipes.append(f"* **[{data.get('nombre', 'ERROR')}]:** {data.get('procedimiento', '')}")

        # Detección contextual inteligente de tipos de dominio involucrados en el error
        matched_types = []
        for type_name, type_info in domain_types.items():
            if isinstance(type_info, dict) and type_name.lower() in prev_error.lower():
                constructores = type_info.get("constructores", "")
                regla = type_info.get("regla_uso", "")
                base = type_info.get("base", "")
                matched_types.append(
                    f"* **Tipo de Dominio `{type_name}`** ({base}):\n"
                    f"  - Métodos/Constructores: {constructores}\n"
                    f"  - Regla Crítica: {regla}"
                )

        error_block = [
            "\n### ⚠️ Tu intento previo falló con el siguiente error de compilación/test:\n",
            f"```text\n{prev_error[-1500:]}\n```\n"
        ]

        if matched_recipes:
            error_block.append("### 🛠️ PROCEDIMIENTOS ESTÁNDAR DE CORRECCIÓN DETECTADOS (Seguir obligatoriamente):\n")
            for r in matched_recipes:
                error_block.append(f"{r}\n")

        if matched_types:
            error_block.append("\n### 💡 CONTEXTO Y MÉTODOS DEL TIPO DE DOMINIO INVOLUCRADO EN EL ERROR:\n")
            for t in matched_types:
                error_block.append(f"{t}\n")

        if matched_recipes or matched_types:
            error_block.append("\nINSTRUCCIONES GENERALES:\n- Mantené el tipado fuerte y no redeclares símbolos existentes en el paquete.\n")
        else:
            error_block.append(
                "INSTRUCCIONES DE CORRECCIÓN:\n"
                "1. Si el error es `undefined: X`: Comentá la llamada que falla con `// REPORT: X undefined...`, declará una variable de ejemplo y completá el resto.\n"
                "2. Si el error es `declared and not used: V`: descartala con `_ = V`.\n"
                "3. Si el error es `\"X\" imported and not used`: eliminalo del `import (...)`.\n"
                "4. Mantené el tipado fuerte y no redeclares símbolos existentes en el paquete.\n"
            )

        parts.append("".join(error_block))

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
        for kw in [
            "[build failed]",
            "syntax error",
            "undefined:",
            "cannot use",
            "imported and not used",
            "declared and not used",
            "assignment mismatch",
            "not enough arguments",
            "too many arguments",
            "has no field or method",
            "cannot call non-function"
        ]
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

    # 3. Método inexistente .Neg() en tipos numéricos de dominio (Amount, Price, Qty, Rate)
    if "has no field or method Neg" in error_text:
        new_code, n = re.subn(
            r'\b([a-zA-Z_][a-zA-Z0-9_]*(?:\.[a-zA-Z_][a-zA-Z0-9_]*)*)\.Neg\(\)',
            r'(-\1)',
            code,
        )
        if n > 0:
            code = new_code
            modified = True

    # 4. Métodos inexistentes .Add() / .Sub() en domain.Price (type Price int64)
    price_op_lines = re.findall(
        r':(\d+):\d+:\s*([a-zA-Z_][a-zA-Z0-9_]*(?:\.[a-zA-Z_][a-zA-Z0-9_]*)*)\.(Add|Sub) undefined \(type domain\.Price',
        error_text,
    )
    if price_op_lines:
        lines = code.splitlines(keepends=True)
        lines_changed = False
        for line_str, recv, op in price_op_lines:
            idx = int(line_str) - 1
            if 0 <= idx < len(lines):
                sym = "+" if op == "Add" else "-"
                patched = re.sub(
                    rf'\b{re.escape(recv)}\.{op}\(([^()]+)\)',
                    rf'({recv} {sym} \1)',
                    lines[idx],
                )
                if patched != lines[idx]:
                    lines[idx] = patched
                    lines_changed = True
        if lines_changed:
            code = "".join(lines)
            modified = True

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


def run_plan(plan_path: Path, max_attempts: int = 3, auto_commit: bool = False, task_id_filter: str = None, force_dual: bool = False, phase: str = None):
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

    phase_name = phase or plan_data.get("phase") or project_cfg.get("phase")
    if not phase_name:
        for part in reversed(plan_path.parts):
            if "fase" in part.lower():
                phase_name = part.lower()
                break
    if not phase_name:
        phase_name = "fase_2"
    project_cfg["phase"] = phase_name

    protected = {Path(p).as_posix() for p in project_cfg.get("protected_files", [])}
    tasks = plan_data.get("tasks", [])
    for t in tasks:
        t["_phase"] = phase_name

    log_dir = plan_path.resolve().parent / ".local_logs"
    status_path = plan_path.resolve().parent / "local_run_status.json"

    # Clasificar tareas pendientes para agrupar por modelo (evitar hot-swap en VRAM)
    pending_fast = []
    pending_heavy = []
    target_to_task = {Path(t["target_file"]).as_posix(): t for t in tasks}

    for t in tasks:
        if task_id_filter and t.get("id") != task_id_filter:
            continue
        if t.get("status") == "PASSED":
            continue
        if t.get("dual_fast_done"):
            log_msg(f"  [RESUME CHECKPOINT] `{t['id']}` ya ejecutó tier 'fast' previamente. Saltando Fast y encolando directo a 'heavy'...")
            t["_resolved_mode"] = "heavy"
            pending_heavy.append(t)
            continue
        mode = resolve_initial_tier(t)
        t["_resolved_mode"] = mode
        if mode in ("fast", "cascade"):
            # Verificar si depende de alguna tarea previa aún no aprobada (PASSED)
            has_unpassed_dep = False
            for cf in t.get("context_files", []):
                cf_posix = Path(cf).as_posix()
                if cf_posix in target_to_task:
                    dep_task = target_to_task[cf_posix]
                    if dep_task["id"] != t["id"] and dep_task.get("status") != "PASSED":
                        has_unpassed_dep = True
                        log_msg(f"  [DEP DEFER] `{t['id']}` depende de `{dep_task['id']}` (`{cf_posix}`) que aún no está PASSED -> diferida a 'heavy'...")
                        break
            if has_unpassed_dep:
                t["_resolved_mode"] = "heavy"
                pending_heavy.append(t)
            else:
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
                is_dual = task.get("dual_sample", False) or force_dual
                if not is_dual:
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
                        log_msg(f"  [CASCADE] `{task['id']}` falló k=1 en 'fast' -> Escalando automáticamente a 'heavy' (Qwen3-Coder-30B)...")
                        task["_prev_error"] = res["last_error"]
                        fallbacks_to_heavy.append(task)
                    else:
                        results_summary.append(res)
                        save_progress(plan_path, plan_data, status_path, results_summary)
                else:
                    # Modo Dual-Sample en Fast (Strict y Free corren en 8B)
                    done, res = execute_dual_task_fast(
                        server=server,
                        task=task,
                        project_cfg=project_cfg,
                        root_dir=root_dir,
                        protected=protected,
                        auto_commit=auto_commit
                    )
                    if not done and task.get("_resolved_mode") == "cascade":
                        log_msg(f"  [CASCADE DUAL] `{task['id']}` tiene candidatos pendientes en 'fast' -> Escalando a 'heavy' (Qwen3-Coder-30B)...")
                        task["dual_fast_done"] = True
                        save_progress(plan_path, plan_data, status_path, results_summary)
                        fallbacks_to_heavy.append(task)
                    else:
                        results_summary.append(res)
                        save_progress(plan_path, plan_data, status_path, results_summary)

        # FASE B: Lote Heavy (tareas nativas Heavy + escaladas por Cascade) en Qwen3-Coder-30B-A3B
        # Ordenar heavy_queue respetando estrictamente el orden original de tareas en plan_data["tasks"]
        task_order = {t["id"]: idx for idx, t in enumerate(tasks)}
        combined_heavy = []
        seen_ids = set()
        for t in fallbacks_to_heavy + pending_heavy:
            if t["id"] not in seen_ids:
                seen_ids.add(t["id"])
                combined_heavy.append(t)
        heavy_queue = sorted(combined_heavy, key=lambda t: task_order.get(t["id"], 9999))
        if heavy_queue:
            if not server.ensure_tier_running("heavy", log_dir):
                sys.exit(1)
            for task in heavy_queue:
                is_dual = task.get("dual_sample", False) or force_dual
                if not is_dual:
                    start_k = 1  # En cascada, Heavy recibe sus 3 intentos completos (k=1..3)
                    is_fallback = task in fallbacks_to_heavy
                    init_err = task.get("_prev_error", "") if is_fallback else ""
                    res = execute_single_task(
                        server=server,
                        tier="heavy",
                        task=task,
                        project_cfg=project_cfg,
                        root_dir=root_dir,
                        protected=protected,
                        max_attempts=max_attempts,
                        start_attempt=start_k,
                        initial_error=init_err,
                        auto_commit=auto_commit
                    )
                    results_summary.append(res)
                    save_progress(plan_path, plan_data, status_path, results_summary)
                else:
                    # Modo Dual-Sample en Heavy (resuelve o completa candidatos pendientes)
                    res = execute_dual_task_heavy(
                        server=server,
                        task=task,
                        project_cfg=project_cfg,
                        root_dir=root_dir,
                        protected=protected,
                        max_attempts=max_attempts,
                        auto_commit=auto_commit
                    )
                    results_summary.append(res)
                    save_progress(plan_path, plan_data, status_path, results_summary)

    finally:
        server.stop()

    # Resumen Final Compacto (ideal para que el Orquestador Nube lea < 20 líneas)
    passed_count = sum(1 for r in results_summary if r["passed"])
    failed_count = len(results_summary) - passed_count
    log_msg("\n" + "=" * 72)
    log_msg(f"RESUMEN FINAL ATOMIC_LOCAL: {passed_count}/{len(results_summary)} tareas APROBADAS")
    for r in results_summary:
        icon = "✅ PASS" if r["passed"] else "❌ CIRCUIT_BREAKER"
        log_msg(f"  - {icon} | {r['task_id']} ({r['target_file']}) | Modelo: {r['model_tier']} | Intento k={r['attempts_used']} | {r['total_sec']}s")
    log_msg("=" * 72)

    if failed_count > 0:
        sys.exit(2)


def run_attempt_loop(
    server: LocalLLMServer,
    tier: str,
    task: dict,
    project_cfg: dict,
    root_dir: Path,
    target_abs: Path,
    target_rel: str,
    prefill: str,
    cfg: dict,
    max_attempts: int,
    start_attempt: int,
    initial_error: str,
    base_temp: float,
    stagnation_temp: float,
    top_p: float = 0.90,
    repetition_penalty: float = 1.05,
    candidate_label: str = ""
) -> dict:
    prev_error = initial_error
    prev_was_compile_err = True
    total_sec = 0.0
    last_code = ""
    status_str = "PENDING"
    label_prefix = f"[{candidate_label}] " if candidate_label else ""

    for k in range(start_attempt, max_attempts + 1):
        if k == 1:
            temp = base_temp
        else:
            temp = 0.2 if prev_was_compile_err else stagnation_temp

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

        code = extract_code_block(infer["raw_text"], prefill=prefill)
        last_code = code
        target_abs.write_text(code, encoding="utf-8")

        val = run_validation_command(task["test_cmd"], cwd=root_dir)
        if not val["passed"] and val["is_compile_err"] and target_rel.endswith(".go"):
            sanitized_code, modified = auto_sanitize_go_source(code, val["output"])
            if modified:
                log_msg(f"  {label_prefix}[AUTO-SANITIZADOR GO] Corrigiendo imports o variables huérfanas...")
                target_abs.write_text(sanitized_code, encoding="utf-8")
                val = run_validation_command(task["test_cmd"], cwd=root_dir)
                code = sanitized_code
                last_code = code

        step_sec = round(infer["duration_sec"] + val["duration_sec"], 2)
        total_sec = round(total_sec + step_sec, 2)

        status_str = "PASS" if val["passed"] else ("COMPILE_ERR" if val["is_compile_err"] else "TEST_FAIL")
        log_msg(f"  {label_prefix}Intento k={k}: {status_str} | TTFT={infer['ttft_ms']}ms | {infer['tps']} tok/s | Test={val['duration_sec']}s")

        if not val["passed"]:
            save_error_candidate(
                root_dir=root_dir,
                phase_name=project_cfg.get("phase") or task.get("_phase") or "fase_2",
                task=task,
                target_rel=target_rel,
                tier=tier,
                candidate_label=candidate_label,
                k=k,
                code=code,
                val_output=val["output"],
                status_str=status_str,
                duration_sec=step_sec,
                temp=temp,
                infer_meta={
                    "ttft_ms": infer.get("ttft_ms", 0.0),
                    "tps": infer.get("tps", 0.0),
                    "tokens": infer.get("tokens", 0)
                }
            )

        if val["passed"]:
            if target_rel.endswith(".go"):
                subprocess.run(["gofmt", "-w", str(target_abs)], cwd=str(root_dir), capture_output=True)
                code = target_abs.read_text(encoding="utf-8")
            return {
                "passed": True,
                "code": code,
                "attempts": k,
                "duration_sec": total_sec,
                "last_error": "",
                "status_str": status_str
            }

        if not val["passed"] and prev_error and val["output"].strip() == prev_error.strip():
            if k < max_attempts:
                log_msg(f"  {label_prefix}[ESTANCAMIENTO DETECTADO en k={k}] Mismo error previo. Elevando temperatura a {stagnation_temp} para intento k={k+1}...")
                prev_was_compile_err = False
                prev_error = val["output"]
                continue
            else:
                log_msg(f"  {label_prefix}[ESTANCAMIENTO DETECTADO en k={k}] Error repetido y alcanzado max_intentos ({max_attempts}). Cortando reintentos.")
                prev_error = val["output"]
                prev_was_compile_err = val["is_compile_err"]
                break

        prev_error = val["output"]
        prev_was_compile_err = val["is_compile_err"]

    return {
        "passed": False,
        "code": last_code,
        "attempts": max_attempts,
        "duration_sec": total_sec,
        "last_error": prev_error,
        "status_str": status_str
    }


def save_error_candidate(
    root_dir: Path,
    phase_name: str,
    task: dict,
    target_rel: str,
    tier: str,
    candidate_label: str,
    k: int,
    code: str,
    val_output: str,
    status_str: str,
    duration_sec: float,
    temp: float,
    infer_meta: dict = None
) -> Path:
    """
    Preserva los códigos que fallaron en validación para inspección forense y rescate de ideas:
    Se guardan en .ai/candidates/<phase_name>/<task_id>/ con prefijo de tier y variant (ej. error_fast_strict_k1.go, error_heavy_free_k2.go).
    """
    phase = phase_name or task.get("_phase") or "fase_2"
    cand_dir = root_dir / ".ai" / "candidates" / phase / task["id"]
    cand_dir.mkdir(parents=True, exist_ok=True)

    if candidate_label:
        clean_label = candidate_label.lower().replace("-", "_").strip()
    else:
        clean_label = tier.lower().strip()

    ext = Path(target_rel).suffix or ".go"
    err_src_file = cand_dir / f"error_{clean_label}_k{k}{ext}"
    err_meta_file = cand_dir / f"error_{clean_label}_k{k}.json"
    err_txt_file = cand_dir / f"error_{clean_label}_k{k}.err.txt"

    comment_pfx = "// " if ext in (".go", ".js", ".ts", ".java", ".c", ".cpp") else "# "
    indented_err = "\n".join(comment_pfx + line for line in val_output.strip().splitlines()[:30])
    divider = comment_pfx + "=" * 76
    header = (
        f"{divider}\n"
        f"{comment_pfx}[FAILED ATTEMPT] Tier: {tier} | Variant: {candidate_label or tier} | Attempt: k={k}\n"
        f"{comment_pfx}Status: {status_str} | Duration: {duration_sec}s | Temp: {temp}\n"
        f"{comment_pfx}Timestamp: {datetime.now().isoformat()}\n"
        f"{comment_pfx}Task: {task.get('id', '')} -> {target_rel}\n"
        f"{comment_pfx}Error:\n"
        f"{indented_err}\n"
        f"{divider}\n\n"
    )

    err_src_file.write_text(header + code, encoding="utf-8")
    err_txt_file.write_text(val_output, encoding="utf-8")

    meta_payload = {
        "task_id": task.get("id", ""),
        "target_file": target_rel,
        "phase": phase,
        "tier": tier,
        "variant": candidate_label or tier,
        "attempt": k,
        "status": status_str,
        "temperature": temp,
        "duration_sec": duration_sec,
        "timestamp": datetime.now().isoformat(),
        "error": val_output,
        "infer_meta": infer_meta or {}
    }
    err_meta_file.write_text(json.dumps(meta_payload, indent=2, ensure_ascii=False), encoding="utf-8")

    label_msg = f"[{candidate_label}] " if candidate_label else ""
    log_msg(f"  {label_msg}[PRESERVED ERROR] Código con error guardado en `{err_src_file.relative_to(root_dir)}` ({status_str})")
    return err_src_file


def save_dual_candidates(
    root_dir: Path,
    task: dict,
    target_rel: str,
    strict_res: dict,
    free_res: dict,
    phase_name: str = ""
) -> tuple[Path, int]:
    phase = phase_name or task.get("_phase") or "fase_2"
    cand_dir = root_dir / ".ai" / "candidates" / phase / task["id"]
    cand_dir.mkdir(parents=True, exist_ok=True)

    ext = Path(target_rel).suffix or ".go"
    strict_file = cand_dir / f"candidate_strict{ext}"
    free_file = cand_dir / f"candidate_free{ext}"
    diff_file = cand_dir / "diff.patch"
    comp_file = cand_dir / "comparison.json"

    strict_code = strict_res.get("code", "")
    free_code = free_res.get("code", "")
    strict_file.write_text(strict_code, encoding="utf-8")
    free_file.write_text(free_code, encoding="utf-8")

    (cand_dir / "strict_meta.json").write_text(json.dumps({
        "passed": strict_res.get("passed", False),
        "attempts": strict_res.get("attempts", 0),
        "tier": strict_res.get("tier", "unknown"),
        "duration_sec": strict_res.get("duration_sec", 0.0),
        "last_error": strict_res.get("last_error", "")
    }, indent=2, ensure_ascii=False), encoding="utf-8")

    (cand_dir / "free_meta.json").write_text(json.dumps({
        "passed": free_res.get("passed", False),
        "attempts": free_res.get("attempts", 0),
        "tier": free_res.get("tier", "unknown"),
        "duration_sec": free_res.get("duration_sec", 0.0),
        "last_error": free_res.get("last_error", "")
    }, indent=2, ensure_ascii=False), encoding="utf-8")

    strict_lines = strict_code.splitlines(keepends=True)
    free_lines = free_code.splitlines(keepends=True)
    diff = list(difflib.unified_diff(
        strict_lines, free_lines,
        fromfile="candidate_strict",
        tofile="candidate_free",
        lineterm=""
    ))
    diff_file.write_text("".join(diff), encoding="utf-8")

    comp_file.write_text(json.dumps({
        "task_id": task["id"],
        "target_file": target_rel,
        "phase": phase,
        "strict": {
            "passed": strict_res.get("passed", False),
            "tier": strict_res.get("tier", "unknown"),
            "attempts": strict_res.get("attempts", 0),
            "duration_sec": strict_res.get("duration_sec", 0.0)
        },
        "free": {
            "passed": free_res.get("passed", False),
            "tier": free_res.get("tier", "unknown"),
            "attempts": free_res.get("attempts", 0),
            "duration_sec": free_res.get("duration_sec", 0.0)
        },
        "diff_lines": len(diff),
        "timestamp": datetime.now().isoformat()
    }, indent=2, ensure_ascii=False), encoding="utf-8")

    log_msg(f"  [DUAL PERSIST] Candidatos y diff guardados en `{cand_dir.relative_to(root_dir)}` (diff: {len(diff)} líneas)")
    return cand_dir, len(diff)


def resolve_dual_workspace(
    task: dict,
    target_abs: Path,
    target_rel: str,
    strict_res: dict,
    free_res: dict,
    backup_content: str | None,
    tier_desc: str,
    auto_commit: bool,
    root_dir: Path
) -> dict:
    total_sec = round(strict_res.get("duration_sec", 0.0) + free_res.get("duration_sec", 0.0), 2)
    strict_passed = strict_res.get("passed", False)
    free_passed = free_res.get("passed", False)
    strict_code = strict_res.get("code", "")
    free_code = free_res.get("code", "")

    if strict_passed and free_passed:
        target_abs.write_text(strict_code, encoding="utf-8")
        task["status"] = "PASSED"
        task["last_attempt"] = strict_res.get("attempts", 1)
        task["model_used"] = f"{tier_desc} (dual: strict & free passed)"
        log_msg(f"  [DUAL RESOLUTION] Ambos candidatos APROBADOS. 'strict' desplegado en workspace listo para auditoría.")
        res = {
            "task_id": task["id"],
            "target_file": target_rel,
            "passed": True,
            "model_tier": tier_desc,
            "attempts_used": strict_res.get("attempts", 1),
            "total_sec": total_sec,
            "last_error": ""
        }
    elif strict_passed:
        target_abs.write_text(strict_code, encoding="utf-8")
        task["status"] = "PASSED"
        task["last_attempt"] = strict_res.get("attempts", 1)
        task["model_used"] = f"{tier_desc} (dual: strict passed)"
        log_msg(f"  [DUAL RESOLUTION] Candidato 'strict' APROBADO (free falló). 'strict' desplegado en workspace.")
        res = {
            "task_id": task["id"],
            "target_file": target_rel,
            "passed": True,
            "model_tier": tier_desc,
            "attempts_used": strict_res.get("attempts", 1),
            "total_sec": total_sec,
            "last_error": ""
        }
    elif free_passed:
        target_abs.write_text(free_code, encoding="utf-8")
        task["status"] = "PASSED"
        task["last_attempt"] = free_res.get("attempts", 1)
        task["model_used"] = f"{tier_desc} (dual: free passed)"
        log_msg(f"  [DUAL RESOLUTION] Candidato 'free' APROBADO (strict falló). 'free' desplegado en workspace.")
        res = {
            "task_id": task["id"],
            "target_file": target_rel,
            "passed": True,
            "model_tier": tier_desc,
            "attempts_used": free_res.get("attempts", 1),
            "total_sec": total_sec,
            "last_error": ""
        }
    else:
        skeleton = task.get("skeleton")
        if skeleton:
            target_abs.write_text(skeleton, encoding="utf-8")
        elif backup_content is not None:
            target_abs.write_text(backup_content, encoding="utf-8")
        if target_rel.endswith(".go"):
            subprocess.run(["gofmt", "-w", str(target_abs)], cwd=str(root_dir), capture_output=True)

        task["status"] = "CIRCUIT_BREAKER"
        task["last_attempt"] = max(strict_res.get("attempts", 1), free_res.get("attempts", 1))
        task["model_used"] = f"{tier_desc} (dual: both failed)"
        log_msg(f"  [DUAL RESOLUTION] Ningún candidato aprobó. Esqueleto restaurado. Ambos preservados en .ai/candidates/ para auditoría.")
        res = {
            "task_id": task["id"],
            "target_file": target_rel,
            "passed": False,
            "model_tier": tier_desc,
            "attempts_used": task["last_attempt"],
            "total_sec": total_sec,
            "last_error": strict_res.get("last_error", "")[-1500:] or free_res.get("last_error", "")[-1500:]
        }

    if res["passed"] and auto_commit and task.get("commit_msg"):
        subprocess.run(["git", "add", target_rel], cwd=str(root_dir), capture_output=True)
        subprocess.run(["git", "commit", "-m", task["commit_msg"]], cwd=str(root_dir), capture_output=True)

    return res


def execute_dual_task_fast(
    server: LocalLLMServer,
    task: dict,
    project_cfg: dict,
    root_dir: Path,
    protected: set,
    auto_commit: bool = False
) -> tuple[bool, dict]:
    """
    Fase A (Fast Tier / Qwen3-8B):
    Ejecuta k=1 para Strict (T=0.20) y Free (T=0.60) secuencialmente.
    Aprovecha el KV Cache en slot 0 entre ambos candidatos.
    Si ambos pasan (o si la tarea no es cascade y al menos uno pasa):
      resuelve el workspace y retorna (True, res).
    Si uno o ambos fallan en modo cascade:
      guarda el estado preliminar y retorna (False, None) para escalar a Heavy.
    """
    tier = "fast"
    cfg = MODEL_TIERS[tier]
    target_rel = Path(task["target_file"]).as_posix()
    if target_rel in protected:
        raise RuntimeError(f"VIOLACIÓN DE SEGURIDAD: `{target_rel}` está en protected_files.")

    target_abs = root_dir / target_rel
    target_abs.parent.mkdir(parents=True, exist_ok=True)
    backup_content = target_abs.read_text(encoding="utf-8") if target_abs.exists() else None
    prefill = task.get("prefill", "")

    # Detección de paquete
    if "pkg/domain" in target_rel:
        target_pkg = "domain"
    elif "internal/storage/sqlite" in target_rel:
        target_pkg = "sqlite"
    elif "internal/storage" in target_rel:
        target_pkg = "storage"
    elif "internal/config" in target_rel:
        target_pkg = "config"
    else:
        target_pkg = Path(target_rel).parent.name

    log_msg(f"\n[TASK DUAL FAST] {task['id']} -> `{target_rel}` (Qwen3-8B)")
    if server.active_package != target_pkg:
        log_msg(f"  [KV CACHE] Cambio de paquete ('{server.active_package}' -> '{target_pkg}'). Purgando slot 0...")
        server.purge_slot(0)
        server.active_package = target_pkg
    else:
        log_msg(f"  [KV CACHE REUSE] Reutilizando prefijo estático para package '{target_pkg}'...")

    # 1. Candidato Strict (k=1)
    log_msg(f"  --> [FAST] Candidato A [STRICT] (k=1, T=0.20, Top-P=0.90)...")
    strict_res = run_attempt_loop(
        server=server, tier=tier, task=task, project_cfg=project_cfg,
        root_dir=root_dir, target_abs=target_abs, target_rel=target_rel,
        prefill=prefill, cfg=cfg, max_attempts=1,
        start_attempt=1, initial_error="",
        base_temp=0.20, stagnation_temp=0.40,
        top_p=0.90, repetition_penalty=1.05,
        candidate_label="FAST-STRICT"
    )
    strict_res["tier"] = "fast"

    # 2. Candidato Free (k=1) - Cache Hit!
    log_msg(f"  --> [FAST] Candidato B [FREE] (k=1, T=0.60, Top-P=0.95) [Prefix Cache Hit]...")
    free_res = run_attempt_loop(
        server=server, tier=tier, task=task, project_cfg=project_cfg,
        root_dir=root_dir, target_abs=target_abs, target_rel=target_rel,
        prefill=prefill, cfg=cfg, max_attempts=1,
        start_attempt=1, initial_error="",
        base_temp=0.60, stagnation_temp=0.80,
        top_p=0.95, repetition_penalty=1.10,
        candidate_label="FAST-FREE"
    )
    free_res["tier"] = "fast"

    task["_dual_strict_res"] = strict_res
    task["_dual_free_res"] = free_res

    # Si ambos pasaron en Fast -> Tarea resuelta al 100% sin tocar 30B MoE!
    if strict_res["passed"] and free_res["passed"]:
        log_msg(f"  [DUAL CASCADE WIN] Ambos candidatos APROBADOS en Fast (8B). No se requiere MoE 30B.")
        save_dual_candidates(root_dir, task, target_rel, strict_res, free_res)
        res = resolve_dual_workspace(
            task=task, target_abs=target_abs, target_rel=target_rel,
            strict_res=strict_res, free_res=free_res,
            backup_content=backup_content, tier_desc="fast (8B dual)",
            auto_commit=auto_commit, root_dir=root_dir
        )
        return True, res

    # Si la tarea no era cascada (era puramente fast)
    if task.get("_resolved_mode") != "cascade":
        save_dual_candidates(root_dir, task, target_rel, strict_res, free_res)
        res = resolve_dual_workspace(
            task=task, target_abs=target_abs, target_rel=target_rel,
            strict_res=strict_res, free_res=free_res,
            backup_content=backup_content, tier_desc="fast (8B dual)",
            auto_commit=auto_commit, root_dir=root_dir
        )
        return True, res

    # Modo cascada y al menos uno falló -> Escalar a Heavy
    strict_status = "PASS" if strict_res["passed"] else "FAIL"
    free_status = "PASS" if free_res["passed"] else "FAIL"
    log_msg(f"  [DUAL CASCADE ESCALATE] Strict={strict_status}, Free={free_status}. Escalando candidatos pendientes a Heavy...")
    skeleton = task.get("skeleton")
    if skeleton:
        target_abs.write_text(skeleton, encoding="utf-8")
    elif backup_content is not None:
        target_abs.write_text(backup_content, encoding="utf-8")
    if target_rel.endswith(".go"):
        subprocess.run(["gofmt", "-w", str(target_abs)], cwd=str(root_dir), capture_output=True)
    return False, None


def execute_dual_task_heavy(
    server: LocalLLMServer,
    task: dict,
    project_cfg: dict,
    root_dir: Path,
    protected: set,
    max_attempts: int = 3,
    auto_commit: bool = False
) -> dict:
    """
    Fase B (Heavy Tier / Qwen3-Coder-30B MoE):
    Ejecuta candidatos pendientes o nativos Heavy en modo Dual-Sample.
    Si un candidato ya pasó en Fast, NO se re-ejecuta.
    """
    tier = "heavy"
    cfg = MODEL_TIERS[tier]
    target_rel = Path(task["target_file"]).as_posix()
    if target_rel in protected:
        raise RuntimeError(f"VIOLACIÓN DE SEGURIDAD: `{target_rel}` está en protected_files.")

    target_abs = root_dir / target_rel
    target_abs.parent.mkdir(parents=True, exist_ok=True)
    backup_content = target_abs.read_text(encoding="utf-8") if target_abs.exists() else None
    prefill = task.get("prefill", "")

    # Detección de paquete
    if "pkg/domain" in target_rel:
        target_pkg = "domain"
    elif "internal/storage/sqlite" in target_rel:
        target_pkg = "sqlite"
    elif "internal/storage" in target_rel:
        target_pkg = "storage"
    elif "internal/config" in target_rel:
        target_pkg = "config"
    else:
        target_pkg = Path(target_rel).parent.name

    log_msg(f"\n[TASK DUAL HEAVY] {task['id']} -> `{target_rel}` (Qwen3-Coder-30B MoE)")
    if server.active_package != target_pkg:
        log_msg(f"  [KV CACHE] Cambio de paquete ('{server.active_package}' -> '{target_pkg}'). Purgando slot 0...")
        server.purge_slot(0)
        server.active_package = target_pkg
    else:
        log_msg(f"  [KV CACHE REUSE] Reutilizando prefijo estático para package '{target_pkg}'...")

    # Recuperar resultados previos si vinieron de Fast
    prev_strict = task.get("_dual_strict_res")
    prev_free = task.get("_dual_free_res")

    # 1. Candidato Strict
    if prev_strict and prev_strict.get("passed"):
        log_msg(f"  --> [HEAVY SKIP] Candidato A [STRICT] ya fue APROBADO en 'fast'. Manteniendo solución 8B.")
        strict_res = prev_strict
    else:
        init_err = prev_strict.get("last_error", "") if prev_strict else ""
        if init_err:
            log_msg(f"  --> [HEAVY] Candidato A [STRICT] (k=1..{max_attempts}, T=0.20, con feedback de Fast)...")
        else:
            log_msg(f"  --> [HEAVY] Candidato A [STRICT] (k=1..{max_attempts}, T=0.20, Top-P=0.90)...")

        strict_res = run_attempt_loop(
            server=server, tier=tier, task=task, project_cfg=project_cfg,
            root_dir=root_dir, target_abs=target_abs, target_rel=target_rel,
            prefill=prefill, cfg=cfg, max_attempts=max_attempts,
            start_attempt=1, initial_error=init_err,
            base_temp=0.20, stagnation_temp=0.40,
            top_p=0.90, repetition_penalty=1.05,
            candidate_label="HEAVY-STRICT"
        )
        strict_res["tier"] = "heavy"

    # 2. Candidato Free
    if prev_free and prev_free.get("passed"):
        log_msg(f"  --> [HEAVY SKIP] Candidato B [FREE] ya fue APROBADO en 'fast'. Manteniendo solución 8B.")
        free_res = prev_free
    else:
        init_err = prev_free.get("last_error", "") if prev_free else ""
        if init_err:
            log_msg(f"  --> [HEAVY] Candidato B [FREE] (k=1..{max_attempts}, T=0.60, con feedback de Fast) [Prefix Cache Hit]...")
        else:
            log_msg(f"  --> [HEAVY] Candidato B [FREE] (k=1..{max_attempts}, T=0.60, Top-P=0.95) [Prefix Cache Hit]...")

        free_res = run_attempt_loop(
            server=server, tier=tier, task=task, project_cfg=project_cfg,
            root_dir=root_dir, target_abs=target_abs, target_rel=target_rel,
            prefill=prefill, cfg=cfg, max_attempts=max_attempts,
            start_attempt=1, initial_error=init_err,
            base_temp=0.60, stagnation_temp=0.80,
            top_p=0.95, repetition_penalty=1.10,
            candidate_label="HEAVY-FREE"
        )
        free_res["tier"] = "heavy"

    # Persistir ambos candidatos y generar diff unificado
    save_dual_candidates(root_dir, task, target_rel, strict_res, free_res)

    s_tier = strict_res.get("tier", "heavy")
    f_tier = free_res.get("tier", "heavy")
    tier_desc = f"{s_tier}/{f_tier} (dual)"

    # Resolver workspace
    res = resolve_dual_workspace(
        task=task, target_abs=target_abs, target_rel=target_rel,
        strict_res=strict_res, free_res=free_res,
        backup_content=backup_content, tier_desc=tier_desc,
        auto_commit=auto_commit, root_dir=root_dir
    )
    return res


def archive_phase_candidates(root_dir: Path, phase_name: str) -> Path:
    """
    Mueve o copia los candidatos generados de .ai/candidates/ a .ai/candidates/<phase_name>/
    para archivo histórico local sin ensuciar el control de versiones en Git.
    """
    import shutil
    cand_dir = root_dir / ".ai" / "candidates"
    dest_dir = root_dir / ".ai" / "candidates" / phase_name
    if not cand_dir.exists():
        log_msg(f"[ARCHIVE] No hay carpeta .ai/candidates para archivar.")
        return dest_dir

    dest_dir.mkdir(parents=True, exist_ok=True)
    for item in cand_dir.iterdir():
        if item.is_dir() and item.name != phase_name and not item.name.startswith("."):
            target_sub = dest_dir / item.name
            if target_sub.exists():
                shutil.rmtree(target_sub)
            shutil.copytree(item, target_sub)
    log_msg(f"[ARCHIVE] Candidatos archivados exitosamente en `{dest_dir.relative_to(root_dir)}`")
    return dest_dir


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
    auto_commit: bool = False,
    force_dual: bool = False
) -> dict:
    is_dual = task.get("dual_sample", False) or force_dual
    if is_dual:
        if tier == "fast":
            done, res = execute_dual_task_fast(server, task, project_cfg, root_dir, protected, auto_commit=auto_commit)
            if done:
                return res
        return execute_dual_task_heavy(server, task, project_cfg, root_dir, protected, max_attempts=max_attempts, auto_commit=auto_commit)

    cfg = MODEL_TIERS[tier]
    target_rel = Path(task["target_file"]).as_posix()
    if target_rel in protected:
        raise RuntimeError(f"VIOLACIÓN DE SEGURIDAD: `{target_rel}` está en protected_files.")

    target_abs = root_dir / target_rel
    target_abs.parent.mkdir(parents=True, exist_ok=True)
    backup_content = target_abs.read_text(encoding="utf-8") if target_abs.exists() else None
    prefill = task.get("prefill", "")

    # Detección de paquete para gestión de KV Cache
    if "pkg/domain" in target_rel:
        target_pkg = "domain"
    elif "internal/storage/sqlite" in target_rel:
        target_pkg = "sqlite"
    elif "internal/storage" in target_rel:
        target_pkg = "storage"
    elif "internal/config" in target_rel:
        target_pkg = "config"
    else:
        target_pkg = Path(target_rel).parent.name

    log_msg(f"\n[TASK] {task['id']} -> `{target_rel}` (Tier: {tier}, intentos {start_attempt}..{max_attempts})")
    if initial_error:
        log_msg(f"  [CASCADE FEEDBACK] Feedback inyectado del fallo previo en 'fast'.")

    # Gestión de Prefix Caching por paquete (Radix Tree retention)
    if server.active_package != target_pkg:
        log_msg(f"  [KV CACHE] Cambio de paquete ('{server.active_package}' -> '{target_pkg}'). Purgando slot 0...")
        server.purge_slot(0)
        server.active_package = target_pkg
    else:
        log_msg(f"  [KV CACHE REUSE] Reutilizando prefijo estático de KV Cache para package '{target_pkg}' (Prefix Caching activo)...")

    res = run_attempt_loop(
        server=server, tier=tier, task=task, project_cfg=project_cfg,
        root_dir=root_dir, target_abs=target_abs, target_rel=target_rel,
        prefill=prefill, cfg=cfg, max_attempts=max_attempts,
        start_attempt=start_attempt, initial_error=initial_error,
        base_temp=cfg["base_temp"], stagnation_temp=0.65,
        top_p=0.90, repetition_penalty=1.05
    )

    if res["passed"]:
        task["status"] = "PASSED"
        task["last_attempt"] = res["attempts"]
        task["model_used"] = cfg["id"]
        if auto_commit and task.get("commit_msg"):
            subprocess.run(["git", "add", target_rel], cwd=str(root_dir), capture_output=True)
            subprocess.run(["git", "commit", "-m", task["commit_msg"]], cwd=str(root_dir), capture_output=True)
        return {
            "task_id": task["id"],
            "target_file": target_rel,
            "passed": True,
            "model_tier": tier,
            "attempts_used": res["attempts"],
            "total_sec": res["duration_sec"],
            "last_error": ""
        }
    else:
        skeleton = task.get("skeleton")
        if skeleton:
            target_abs.write_text(skeleton, encoding="utf-8")
        elif backup_content is not None:
            target_abs.write_text(backup_content, encoding="utf-8")
        if target_rel.endswith(".go"):
            subprocess.run(["gofmt", "-w", str(target_abs)], cwd=str(root_dir), capture_output=True)

        if max_attempts >= 3 or task.get("_resolved_mode") != "cascade":
            task["status"] = "CIRCUIT_BREAKER"
            task["last_attempt"] = max_attempts
            task["model_used"] = cfg["id"]
            task["last_error"] = res["last_error"][-1500:]

        return {
            "task_id": task["id"],
            "target_file": target_rel,
            "passed": False,
            "model_tier": tier,
            "attempts_used": max_attempts,
            "total_sec": res["duration_sec"],
            "last_error": res["last_error"][-1500:]
        }


def save_progress(plan_path: Path, plan_data: dict, status_path: Path, results_summary: list):
    clean_data = copy.deepcopy(plan_data)
    for k_clean in clean_data.get("tasks", []):
        k_clean.pop("_resolved_mode", None)
        k_clean.pop("_prev_error", None)
        k_clean.pop("_dual_strict_res", None)
        k_clean.pop("_dual_free_res", None)
        k_clean.pop("_phase", None)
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
    parser.add_argument("--phase", default=None, help="Nombre de fase (ej. fase_2) para organizar .ai/candidates/<fase>/")
    parser.add_argument("--task", default=None, help="Filtrar por ID de tarea específica (ej. T5_storage_gaps)")
    parser.add_argument("--dual", action="store_true", help="Forzar modo dual_sample (Strict vs Free) para las tareas ejecutadas")
    parser.add_argument("--max-attempts", type=int, default=3, help="Intentos máximos por tarea (default N*=3)")
    parser.add_argument("--auto-commit", action="store_true", help="Hacer git commit automático de cada tarea aprobada")
    parser.add_argument("--archive-candidates", default=None, help="Nombre de fase para archivar candidatos en .ai/tasks/<fase>/candidates/")
    parser.add_argument("--comparator", action="store_true", help="Generar/actualizar comparador_tripartito.html nivelado por función")
    args = parser.parse_args()

    plan_path = Path(args.plan).resolve()
    run_plan(plan_path, max_attempts=args.max_attempts, auto_commit=args.auto_commit, task_id_filter=args.task, force_dual=args.dual, phase=args.phase)

    if args.dual or args.comparator:
        try:
            sys.path.insert(0, str(Path(__file__).parent.resolve()))
            from generate_comparator_ui import build_comparator_from_plan
            out_p = plan_path.parent / "comparador_tripartito.html"
            build_comparator_from_plan(plan_path, [out_p])
            log_msg(f"[COMPARATOR] Visualizador tripartito generado con éxito en: `{out_p}`")
        except Exception as e:
            log_msg(f"[WARN] No se pudo generar el comparador tripartito: {e}")

    if args.archive_candidates:
        plan_data = json.loads(plan_path.read_text(encoding="utf-8"))
        p_cfg = plan_data.get("project_config", {})
        r_dir = Path(p_cfg.get("root_dir", plan_path.parent.parent.parent)).resolve()
        if not (r_dir / ".git").exists() and (Path.cwd() / ".git").exists():
            r_dir = Path.cwd().resolve()
        archive_phase_candidates(r_dir, args.archive_candidates)
