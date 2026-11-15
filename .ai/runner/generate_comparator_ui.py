import argparse
import difflib
import html
import json
import re
import sys
from pathlib import Path


def parse_blocks_from_text(content: str) -> list[tuple[str, str, list[str]]]:
    """
    Descompone código Go en bloques de primer nivel (header, types, consts, vars, funcs).
    Retorna una lista de tuplas: (key, title, lines)
    """
    lines = content.splitlines()
    blocks = []
    current_key = "header"
    current_title = "Package & Imports"
    current_lines = []

    const_idx = 0
    for line in lines:
        if re.match(r"^(func\s+|type\s+|var\s+|const\s+)", line):
            if current_lines:
                blocks.append((current_key, current_title, current_lines))
                current_lines = []
            m = re.search(r"func\s+(?:\([^)]*?([A-Za-z0-9_]+)\)\s+)?([A-Za-z0-9_]+)", line)
            if m:
                recv, name = m.group(1), m.group(2)
                if recv:
                    current_key = f"func:{recv}.{name}"
                    current_title = f"({recv}) {name}()"
                else:
                    current_key = "func:" + name
                    current_title = name + "()"
            else:
                m2 = re.search(r"type\s+([A-Za-z0-9_]+)", line)
                if m2:
                    current_key = "type:" + m2.group(1)
                    current_title = "type " + m2.group(1)
                else:
                    const_idx += 1
                    current_key = f"{line[:25].strip()}#{const_idx}"
                    current_title = line[:25].strip()
        current_lines.append(line)

    if current_lines:
        blocks.append((current_key, current_title, current_lines))

    return blocks


def parse_blocks_structured(filepath: Path) -> list[tuple[str, str, list[str]]]:
    if not filepath or not filepath.exists():
        return [("header", "Package & Imports", ["// Archivo no disponible"])]
    return parse_blocks_from_text(filepath.read_text(encoding="utf-8"))


def align_all_blocks(b_blocks, c_blocks, s_blocks, f_blocks):
    """
    Alinea todos los bloques horizontalmente para 4 fuentes:
    - aligned_base: list of (line_text, is_spacer, block_key)
    - aligned_curr: list of (line_text, is_spacer, block_key)
    - aligned_strict: list of (line_text, is_spacer, block_key)
    - aligned_free: list of (line_text, is_spacer, block_key)
    - block_meta: list of { id, title, start_line, line_count, raw_lines_* }
    """
    dict_b = {k: (title, lines) for k, title, lines in b_blocks}
    dict_c = {k: (title, lines) for k, title, lines in c_blocks}
    dict_s = {k: (title, lines) for k, title, lines in s_blocks}
    dict_f = {k: (title, lines) for k, title, lines in f_blocks}

    # Unión ordenada de claves priorizando Consolidado > Strict > Free > Baseline
    all_keys = []
    seen = set()
    for bl in [c_blocks, s_blocks, f_blocks, b_blocks]:
        for k, _, _ in bl:
            if k not in seen:
                all_keys.append(k)
                seen.add(k)

    aligned_b, aligned_c, aligned_s, aligned_f = [], [], [], []
    block_meta = []
    current_start = 0

    for k in all_keys:
        tb, lb = dict_b.get(k, ("", []))
        tc, lc = dict_c.get(k, ("", []))
        ts, ls = dict_s.get(k, ("", []))
        tf, lf = dict_f.get(k, ("", []))
        title = tc or ts or tf or tb or k

        max_len = max(len(lb), len(lc), len(ls), len(lf))

        items_b = [(line, False, k) for line in lb] + [("", True, k)] * (max_len - len(lb))
        items_c = [(line, False, k) for line in lc] + [("", True, k)] * (max_len - len(lc))
        items_s = [(line, False, k) for line in ls] + [("", True, k)] * (max_len - len(ls))
        items_f = [(line, False, k) for line in lf] + [("", True, k)] * (max_len - len(lf))

        aligned_b.extend(items_b)
        aligned_c.extend(items_c)
        aligned_s.extend(items_s)
        aligned_f.extend(items_f)

        block_meta.append({
            "id": k,
            "title": title,
            "start_line": current_start,
            "line_count": max_len,
            "raw_lines_base": len(lb),
            "raw_lines_curr": len(lc),
            "raw_lines_strict": len(ls),
            "raw_lines_free": len(lf)
        })

        current_start += max_len

    return aligned_b, aligned_c, aligned_s, aligned_f, block_meta


def make_diff_html(text_a: str, text_b: str, name_a: str, name_b: str) -> str:
    lines_a = text_a.splitlines(keepends=True)
    lines_b = text_b.splitlines(keepends=True)
    diff = list(difflib.unified_diff(lines_a, lines_b, fromfile=name_a, tofile=name_b))
    if not diff:
        return "<div class='p-8 text-center text-slate-400 font-mono'>Los archivos son 100% idénticos (0 diferencias).</div>"

    html_lines = []
    for line in diff:
        escaped = html.escape(line.rstrip("\r\n"))
        if line.startswith("+++") or line.startswith("---"):
            html_lines.append(f"<div class='bg-slate-800 text-slate-300 font-bold px-2 py-0.5'>{escaped}</div>")
        elif line.startswith("@@"):
            html_lines.append(f"<div class='bg-indigo-950/60 text-indigo-300 font-mono px-2 py-0.5 border-y border-indigo-800/40'>{escaped}</div>")
        elif line.startswith("+"):
            html_lines.append(f"<div class='bg-emerald-950/40 text-emerald-300 font-mono px-2 py-0.5 border-l-2 border-emerald-500'>{escaped}</div>")
        elif line.startswith("-"):
            html_lines.append(f"<div class='bg-rose-950/40 text-rose-300 font-mono px-2 py-0.5 border-l-2 border-rose-500'>{escaped}</div>")
        else:
            html_lines.append(f"<div class='text-slate-300 font-mono px-2 py-0.5 hover:bg-slate-800/40'>{escaped}</div>")
    return "\n".join(html_lines)


def build_comparator_from_plan(
    plan_path: Path,
    output_html_paths: list[Path] = None
) -> Path:
    plan_path = plan_path.resolve()
    plan_data = json.loads(plan_path.read_text(encoding="utf-8"))
    p_cfg = plan_data.get("project_config", {})
    root_dir = Path(p_cfg.get("root_dir", plan_path.parent.parent.parent)).resolve()
    if not (root_dir / ".git").exists() and (Path.cwd() / ".git").exists():
        root_dir = Path.cwd().resolve()

    phase_dir = plan_path.parent
    phase_name = phase_dir.name
    tasks = plan_data.get("tasks", [])
    tasks_data = []

    for t in tasks:
        t_id = t["id"]
        target_rel = t["target_file"]
        file_name = Path(target_rel).name
        ext = Path(target_rel).suffix or ".go"

        # 1. Localizar Baseline o Esqueleto
        base_path = None
        has_baseline = False
        possible_baselines = [
            phase_dir / "baseline" / file_name,
            phase_dir / "baseline_v4" / file_name,
            phase_dir / "candidates" / t_id / f"baseline{ext}",
        ]
        for pb in possible_baselines:
            if pb.exists():
                base_path = pb
                has_baseline = True
                break

        # 2. Localizar Código Actual en Workspace (Consolidado)
        curr_path = root_dir / target_rel
        has_curr = curr_path.exists()

        # 3. Localizar Candidatos y Variante V3 (si existe)
        cand_dir = root_dir / ".ai" / "candidates" / phase_name / t_id
        if not cand_dir.exists():
            cand_dir = root_dir / ".ai" / "candidates" / t_id
        v3_path = cand_dir / f"candidate_v3{ext}"
        if v3_path.exists():
            curr_path = v3_path
            has_curr = True
        strict_path = cand_dir / f"candidate_strict{ext}"
        free_path = cand_dir / f"candidate_free{ext}"

        base_raw = base_path.read_text(encoding="utf-8") if (base_path and base_path.exists()) else t.get("skeleton", "// Esqueleto")
        curr_raw = curr_path.read_text(encoding="utf-8") if has_curr else base_raw
        strict_raw = strict_path.read_text(encoding="utf-8") if strict_path.exists() else base_raw
        free_raw = free_path.read_text(encoding="utf-8") if free_path.exists() else base_raw

        # Metadatos
        strict_meta = {}
        free_meta = {}
        if (cand_dir / "strict_meta.json").exists():
            try:
                strict_meta = json.loads((cand_dir / "strict_meta.json").read_text(encoding="utf-8"))
            except Exception:
                pass
        if (cand_dir / "free_meta.json").exists():
            try:
                free_meta = json.loads((cand_dir / "free_meta.json").read_text(encoding="utf-8"))
            except Exception:
                pass

        strict_pass = strict_meta.get("passed", t.get("status") == "PASSED")
        free_pass = free_meta.get("passed", False)
        strict_tier = strict_meta.get("tier", "fast/heavy").capitalize()
        free_tier = free_meta.get("tier", "fast/heavy").capitalize()

        if strict_pass and free_pass:
            decision = "Dual Win (Ambos Aprobados)"
        elif strict_pass:
            decision = "Strict Desplegado (Free falló)"
        elif free_pass:
            decision = "Free Desplegado (Strict falló)"
        elif v3_path.exists() or t.get("status") == "PASSED":
            decision = "Rescatado / Consolidado V3 (Aprobado en Repo)"
        else:
            decision = "Pendiente / Sin Resolver"

        # 4. Descomposición y Nivelación Continua (4 fuentes)
        b_blocks = parse_blocks_structured(base_path) if base_path else parse_blocks_from_text(base_raw)
        c_blocks = parse_blocks_structured(curr_path) if has_curr else b_blocks
        s_blocks = parse_blocks_structured(strict_path) if strict_path.exists() else b_blocks
        f_blocks = parse_blocks_structured(free_path) if free_path.exists() else b_blocks

        al_b, al_c, al_s, al_f, block_meta = align_all_blocks(b_blocks, c_blocks, s_blocks, f_blocks)

        # 5. Diffs Cruzados
        diff_curr_strict = make_diff_html(curr_raw, strict_raw, "Consolidado_Final", "Candidate_Strict")
        diff_curr_free = make_diff_html(curr_raw, free_raw, "Consolidado_Final", "Candidate_Free")
        diff_curr_base = make_diff_html(base_raw, curr_raw, "Baseline", "Consolidado_Final")
        diff_strict_free = make_diff_html(strict_raw, free_raw, "Candidate_Strict", "Candidate_Free")
        diff_base_strict = make_diff_html(base_raw, strict_raw, "Baseline", "Candidate_Strict")
        diff_base_free = make_diff_html(base_raw, free_raw, "Baseline", "Candidate_Free")

        notes = t.get("spec", "")[:180] + ("..." if len(t.get("spec", "")) > 180 else "")

        tasks_data.append({
            "id": t_id,
            "name": t_id.replace("_", " "),
            "file": target_rel,
            "strict_status": "PASS" if strict_pass else "FAIL",
            "strict_tier": strict_tier,
            "free_status": "PASS" if free_pass else "FAIL",
            "free_tier": free_tier,
            "decision": decision,
            "has_baseline": bool(has_baseline),
            "notes": notes,
            # Líneas alineadas continuas (4 fuentes)
            "aligned_base": al_b,
            "aligned_curr": al_c,
            "aligned_strict": al_s,
            "aligned_free": al_f,
            # Metadatos de bloques para la columna de auditoría
            "block_meta": block_meta,
            # Diffs
            "diff_curr_strict": diff_curr_strict,
            "diff_curr_free": diff_curr_free,
            "diff_curr_base": diff_curr_base,
            "diff_strict_free": diff_strict_free,
            "diff_base_strict": diff_base_strict,
            "diff_base_free": diff_base_free,
        })

    tasks_json = json.dumps(tasks_data, ensure_ascii=False)

    html_content = f"""<!DOCTYPE html>
<html lang="es" class="dark">
<head>
  <meta charset="UTF-8">
  <title>Comparador Tripartito - {phase_name}</title>
  <script src="https://www.gstatic.com/antigravity/web/dev/tailwindcss.min.js"></script>
  <style>
    .code-pane {{
      font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", "Courier New", monospace;
      font-size: 12.5px;
      line-height: 19px;
    }}
    .code-row {{
      display: flex;
      align-items: center;
      height: 19px;
      line-height: 19px;
      flex-shrink: 0;
      box-sizing: border-box;
      border-left: 2px solid transparent;
    }}
    .code-row:hover {{
      background-color: rgba(51, 65, 85, 0.4);
    }}
    .code-num {{
      width: 42px;
      text-align: right;
      padding-right: 10px;
      color: #64748b;
      user-select: none;
      flex-shrink: 0;
      font-size: 11px;
    }}
    .code-text {{
      white-space: pre;
      flex-grow: 1;
    }}
    .spacer-row {{
      background-color: rgba(15, 23, 42, 0.85);
      color: #334155 !important;
    }}
    .spacer-row .code-num.spacer {{
      color: #1e293b;
    }}
    .spacer-row .code-text {{
      color: #334155;
    }}
    .diff-mod-strict {{
      background-color: rgba(16, 185, 129, 0.12);
      border-left-color: #10b981;
    }}
    .diff-new-strict {{
      background-color: rgba(16, 185, 129, 0.06);
    }}
    .diff-mod-free {{
      background-color: rgba(168, 85, 247, 0.12);
      border-left-color: #a855f7;
    }}
    .diff-new-free {{
      background-color: rgba(168, 85, 247, 0.06);
    }}
    .diff-mod-curr {{
      background-color: rgba(20, 184, 166, 0.12);
      border-left-color: #14b8a6;
    }}
    .diff-mod-base {{
      background-color: rgba(100, 116, 139, 0.10);
      border-left-color: #64748b;
    }}
    .audit-block-card {{
      box-sizing: border-box;
      display: flex;
      flex-direction: column;
      justify-content: flex-start;
      flex-shrink: 0;
      overflow-y: auto;
      overflow-x: hidden;
      border-bottom: 1px dashed rgba(51, 65, 85, 0.4);
      padding: 2px 6px;
      transition: background-color 0.15s ease;
    }}
    .audit-block-card:hover {{
      background-color: rgba(30, 41, 59, 0.5);
    }}
  </style>
</head>
<body class="bg-slate-950 text-slate-100 min-h-screen flex flex-col font-sans antialiased select-none">

  <!-- TOPBAR -->
  <header class="bg-slate-900 border-b border-slate-800 px-6 py-3 flex items-center justify-between shadow-md flex-shrink-0">
    <div class="flex items-center gap-3">
      <div class="w-8 h-8 rounded-lg bg-gradient-to-tr from-teal-500 via-indigo-500 to-purple-500 flex items-center justify-center font-bold text-white shadow">
        3W
      </div>
      <div>
        <h1 class="text-sm font-bold tracking-tight text-white flex items-center gap-2">
          Comparador Tripartito: <span class="text-indigo-400">{phase_name}</span>
          <span id="global-badge" class="text-[11px] font-mono px-2 py-0.5 rounded-full bg-emerald-950 text-emerald-400 border border-emerald-800/60 font-semibold">
            {len(tasks)} Tareas
          </span>
        </h1>
        <p class="text-[11px] text-slate-400">
          Nivelación continua por función | Consolidado Final vs. Strict vs. Free | Auditoría y Diffs
        </p>
      </div>
    </div>

    <!-- ACCIONES DE CABECERA -->
    <div class="flex items-center gap-2">
      <button onclick="toggleModalGuide(true)" class="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs text-amber-300 font-medium border border-slate-700/80 flex items-center gap-1.5 shadow-sm transition">
        <span>📘</span> Guía de Comparación
      </button>

      <button id="btn-copy-summary" onclick="copyAuditSummary()" class="px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-xs text-white font-medium shadow flex items-center gap-1.5 transition">
        <span>📋</span> Copiar Resumen para Chat
      </button>

      <div class="h-4 w-px bg-slate-800 mx-1"></div>

      <!-- Métricas Rápidas -->
      <div id="stats-pill" class="text-xs font-mono bg-slate-800/80 px-2.5 py-1 rounded-lg text-slate-300 border border-slate-700/50">
        Funcs: <span id="decided-funcs-count" class="text-indigo-300 font-bold">0</span>/<span id="total-funcs-count">0</span>
        <span class="text-slate-600 mx-1">|</span>
        Tareas: <span id="decided-tasks-count" class="text-emerald-400 font-bold">0</span>/{len(tasks)}
      </div>

      <!-- Selector Posición Auditoría -->
      <div class="flex items-center bg-slate-800 rounded-lg p-0.5 border border-slate-700/60 text-xs">
        <button id="btn-pos-left" onclick="setAuditPosition('left')" class="px-2 py-1 rounded bg-indigo-600 text-white font-medium" title="Columna de Auditoría a la izquierda">
          Audit Izq
        </button>
        <button id="btn-pos-right" onclick="setAuditPosition('right')" class="px-2 py-1 rounded text-slate-400 hover:text-white" title="Columna de Auditoría a la derecha">
          Audit Der
        </button>
      </div>

      <!-- Selector de Modo de Vista -->
      <div class="flex items-center bg-slate-800 rounded-lg p-0.5 border border-slate-700/60 text-xs">
        <button id="btn-mode-3col" onclick="setViewMode('3col')" class="px-2.5 py-1 rounded bg-indigo-600 text-white font-medium" title="Ver 3 Columnas de Código">
          3 Col
        </button>
        <button id="btn-mode-2col" onclick="setViewMode('2col')" class="px-2.5 py-1 rounded text-slate-400 hover:text-white" title="Ver 2 Columnas (Strict vs Free)">
          2 Col
        </button>
        <button id="btn-mode-diff" onclick="setViewMode('diff')" class="px-2.5 py-1 rounded text-slate-400 hover:text-white" title="Ver Diff Unificado">
          Diff
        </button>
      </div>
    </div>
  </header>

  <!-- SUBHEADER: TAREAS COMO PESTAÑAS -->
  <nav class="bg-slate-900/90 border-b border-slate-800 px-6 py-2 flex items-center gap-2 overflow-x-auto flex-shrink-0">
    <span class="text-xs text-slate-400 font-bold uppercase tracking-wider mr-2">TAREAS:</span>
    <div id="task-tabs" class="flex items-center gap-2">
      <!-- Generado dinámicamente por JS -->
    </div>
  </nav>

  <!-- META TASK INFO -->
  <div class="bg-slate-950 border-b border-slate-900 px-6 py-1.5 flex items-center justify-between text-xs text-slate-400 flex-shrink-0">
    <div class="flex items-center gap-4">
      <span class="font-mono text-slate-300">Archivo: <span id="current-file" class="text-indigo-300 font-bold px-1.5 py-0.5 rounded bg-indigo-950/60 border border-indigo-800/50"></span></span>
      <span>Decisión Runner: <span id="runner-decision" class="font-bold text-emerald-400"></span></span>
      <span class="text-slate-500">|</span>
      <span>Métricas: <span id="metric-lines" class="font-mono text-slate-300"></span></span>
    </div>
    <div id="task-notes-preview" class="text-slate-400 text-[11px] truncate max-w-xl italic"></div>
  </div>

  <!-- MAIN CONTAINER CON 4 COLUMNAS CONTINUAS -->
  <main class="flex-1 flex overflow-hidden p-3 gap-3">

    <!-- CONTENEDOR 4 COLUMNAS CONTINUAS (VISTA COLUMNAS) -->
    <div id="view-columns" class="flex-1 flex overflow-hidden gap-3">

      <!-- COLUMNA AUDITORÍA (POR DEFECTO A LA IZQUIERDA, ORDER-1) -->
      <div id="col-audit" class="w-80 min-w-[320px] max-w-[360px] bg-slate-900/95 border border-indigo-950/80 rounded-xl flex flex-col overflow-hidden shadow-xl order-1">
        <div class="bg-indigo-950/60 border-b border-indigo-900/50 px-3 py-2 flex items-center justify-between flex-shrink-0">
          <div class="flex items-center gap-2">
            <span class="w-2.5 h-2.5 rounded-full bg-amber-400 animate-pulse"></span>
            <span class="font-bold text-xs text-amber-200">Veredicto x Función</span>
          </div>
          <span id="audit-progress" class="text-[11px] px-2 py-0.5 rounded bg-indigo-900/70 text-indigo-300 font-mono">0/0</span>
        </div>
        <div id="pane-audit" class="flex-1 overflow-auto py-2 px-1 bg-slate-950/50" onscroll="handleScroll(this, 'audit')">
          <!-- Renderizado dinámicamente con alturas exactas por bloque -->
        </div>
      </div>

      <!-- COLUMNA 1: BASELINE O CONSOLIDADO FINAL -->
      <div id="col-base" class="flex-1 min-w-[280px] bg-slate-900/90 border border-slate-700/60 rounded-xl flex flex-col overflow-hidden shadow-lg order-2">
        <div class="bg-slate-800/80 border-b border-slate-700/80 px-3 py-2 flex items-center justify-between flex-shrink-0">
          <div class="flex items-center gap-2">
            <span id="dot-base" class="w-2.5 h-2.5 rounded-full bg-teal-400"></span>
            <span id="title-col-1" class="font-bold text-xs text-teal-300">1. Consolidado Final (Actual)</span>
          </div>
          <div class="flex items-center gap-1.5">
            <button id="btn-toggle-col1-source" onclick="toggleCol1Source()" class="text-[10px] px-2 py-0.5 rounded bg-teal-900/60 text-teal-300 hover:bg-teal-800 font-mono border border-teal-700/50 transition" title="Alternar entre Código Consolidado Final y Baseline v4">
              Ver: Baseline
            </button>
            <span id="badge-base" class="text-[11px] px-2 py-0.5 rounded bg-teal-950 text-teal-300 font-mono border border-teal-700/60">Desplegado</span>
          </div>
        </div>
        <div id="code-pane-base" class="code-pane flex-1 overflow-auto p-2 text-slate-200 bg-slate-950/70" onscroll="handleScroll(this, 'base')"></div>
      </div>

      <!-- COLUMNA 2: CANDIDATO STRICT -->
      <div id="col-strict" class="flex-1 min-w-[280px] bg-slate-900/90 border border-emerald-900/60 rounded-xl flex flex-col overflow-hidden shadow-lg order-3">
        <div class="bg-emerald-950/70 border-b border-emerald-800/60 px-3 py-2 flex items-center justify-between flex-shrink-0">
          <div class="flex items-center gap-2">
            <span id="dot-strict" class="w-2.5 h-2.5 rounded-full bg-emerald-400"></span>
            <span class="font-bold text-xs text-emerald-300">2. Candidato Strict (T=0.20)</span>
          </div>
          <span id="badge-strict" class="text-[11px] px-2 py-0.5 rounded bg-emerald-950 text-emerald-300 font-mono border border-emerald-800/50">PASS</span>
        </div>
        <div id="code-pane-strict" class="code-pane flex-1 overflow-auto p-2 text-slate-200 bg-slate-950/70" onscroll="handleScroll(this, 'strict')"></div>
      </div>

      <!-- COLUMNA 3: CANDIDATO FREE -->
      <div id="col-free" class="flex-1 min-w-[280px] bg-slate-900/90 border border-purple-900/60 rounded-xl flex flex-col overflow-hidden shadow-lg order-4">
        <div class="bg-purple-950/70 border-b border-purple-800/60 px-3 py-2 flex items-center justify-between flex-shrink-0">
          <div class="flex items-center gap-2">
            <span id="dot-free" class="w-2.5 h-2.5 rounded-full bg-purple-400"></span>
            <span class="font-bold text-xs text-purple-300">3. Candidato Free (T=0.60)</span>
          </div>
          <span id="badge-free" class="text-[11px] px-2 py-0.5 rounded bg-purple-950 text-purple-300 font-mono border border-purple-800/50">PASS</span>
        </div>
        <div id="code-pane-free" class="code-pane flex-1 overflow-auto p-2 text-slate-200 bg-slate-950/70" onscroll="handleScroll(this, 'free')"></div>
      </div>

    </div>

    <!-- VISTA 2: DIFF UNIFICADO -->
    <div id="view-diff" class="flex-1 hidden flex-col bg-slate-900 border border-slate-800 rounded-xl overflow-hidden shadow-xl">
      <div class="bg-slate-800/90 border-b border-slate-700 px-4 py-2 flex items-center justify-between gap-4 flex-shrink-0">
        <div class="flex items-center gap-2 text-xs flex-wrap">
          <span class="text-slate-400 font-medium">Comparar:</span>
          <button id="btn-diff-cs" onclick="setDiffPair('cs')" class="px-2.5 py-1 rounded bg-teal-600 text-white font-medium shadow">
            ✨ Consolidado vs. Strict
          </button>
          <button id="btn-diff-cf" onclick="setDiffPair('cf')" class="px-2.5 py-1 rounded bg-slate-700 text-slate-300 hover:text-white font-medium">
            ✨ Consolidado vs. Free
          </button>
          <button id="btn-diff-cb" onclick="setDiffPair('cb')" class="px-2.5 py-1 rounded bg-slate-700 text-slate-300 hover:text-white font-medium">
            ✨ Consolidado vs. Base
          </button>
          <button id="btn-diff-sf" onclick="setDiffPair('sf')" class="px-2.5 py-1 rounded bg-slate-700 text-slate-300 hover:text-white font-medium">
            Strict vs. Free
          </button>
          <button id="btn-diff-bs" onclick="setDiffPair('bs')" class="px-2.5 py-1 rounded bg-slate-700 text-slate-300 hover:text-white font-medium">
            Baseline vs. Strict
          </button>
          <button id="btn-diff-bf" onclick="setDiffPair('bf')" class="px-2.5 py-1 rounded bg-slate-700 text-slate-300 hover:text-white font-medium">
            Baseline vs. Free
          </button>
        </div>
        <div class="text-[11px] text-slate-400 font-mono flex-shrink-0">
          <span class="text-emerald-400">+ Añadido</span> | <span class="text-rose-400">- Removido</span>
        </div>
      </div>
      <div id="diff-container" class="flex-1 overflow-auto p-3 text-xs font-mono bg-slate-950"></div>
    </div>

  </main>

  <!-- MODAL DE GUÍA: LOS 4 FILTROS -->
  <div id="modal-guide" class="fixed inset-0 bg-slate-950/80 backdrop-blur-sm z-50 flex items-center justify-center p-4 hidden">
    <div class="bg-slate-900 border border-slate-700 rounded-2xl max-w-2xl w-full p-6 shadow-2xl flex flex-col gap-4">
      <div class="flex items-center justify-between border-b border-slate-800 pb-3">
        <h3 class="text-base font-bold text-white flex items-center gap-2">
          <span>📘</span> Guía Rápida: Los 4 Filtros para Comparar Funciones
        </h3>
        <button onclick="toggleModalGuide(false)" class="text-slate-400 hover:text-white text-lg font-mono">✕</button>
      </div>

      <div class="space-y-3 text-xs text-slate-300 leading-relaxed">
        <div class="p-3 rounded-xl bg-slate-800/60 border border-slate-700/50">
          <h4 class="font-bold text-amber-300 flex items-center gap-1.5 mb-1">
            <span>1.</span> Casos Borde y Defensividad (Nil / Cero / Vacío)
          </h4>
          <p>Mira las primeras 2 líneas de la función: ¿Valida si el puntero o slice recibido es <code>nil</code> o vacío antes de acceder? ¿Protege contra división por cero o números negativos? La variante que protege primero y retorna seguro suele ser la mejor.</p>
        </div>

        <div class="p-3 rounded-xl bg-slate-800/60 border border-slate-700/50">
          <h4 class="font-bold text-emerald-300 flex items-center gap-1.5 mb-1">
            <span>2.</span> Invariante Zero-Alloc (Memoria en el Heap)
          </h4>
          <p>¿Crea un <code>make([]T)</code> innecesario dentro de un bucle? ¿Usa variables por valor o retorna punteros que disparan el Garbage Collector? En trading de alta frecuencia, gana la variante que reutiliza buffers existentes y tiene 0 alocaciones.</p>
        </div>

        <div class="p-3 rounded-xl bg-slate-800/60 border border-slate-700/50">
          <h4 class="font-bold text-indigo-300 flex items-center gap-1.5 mb-1">
            <span>3.</span> Simplicidad Idiomática vs. Sobre-ingeniería
          </h4>
          <p>Menos líneas no siempre es mejor si se vuelve críptico o comprime lógica compleja en un solo renglón. Prefiere el código claro, con nombres descriptivos que cualquier desarrollador entienda sin esfuerzo dentro de 6 meses.</p>
        </div>

        <div class="p-3 rounded-xl bg-slate-800/60 border border-slate-700/50">
          <h4 class="font-bold text-rose-300 flex items-center gap-1.5 mb-1">
            <span>4.</span> Aprobación en Tests
          </h4>
          <p>Verifica el badge superior: si uno de los candidatos falló los tests (rojo), revisa qué test no pasó. Generalmente el candidato en verde contiene la lógica canónica correcta.</p>
        </div>
      </div>

      <div class="pt-3 border-t border-slate-800 flex justify-end">
        <button onclick="toggleModalGuide(false)" class="px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-xs text-white font-medium shadow transition">
          Entendido
        </button>
      </div>
    </div>
  </div>

  <!-- SCRIPT LÓGICA Y RENDER -->
  <script>
    function escapeHtml(s) {{
      if (s === undefined || s === null) return '';
      return String(s)
        .replaceAll('&', '&amp;')
        .replaceAll('<', '&lt;')
        .replaceAll('>', '&gt;')
        .replaceAll('"', '&quot;')
        .replaceAll("'", '&#039;');
    }}

    const tasks = {tasks_json};
    let currentTaskIdx = 0;
    let currentViewMode = '3col';
    let currentDiffPair = 'cs';
    let col1Source = 'curr'; // 'curr' (Consolidado) o 'base' (Baseline v4)
    let auditPosition = 'left';
    let isSyncingScroll = false;

    const PREFS_STORAGE_KEY = 'aurum_{phase_name}_ui_prefs';
    try {{
      const savedPrefs = localStorage.getItem(PREFS_STORAGE_KEY);
      if (savedPrefs) {{
        const p = JSON.parse(savedPrefs);
        if (p.viewMode === '3col' || p.viewMode === '2col' || p.viewMode === 'diff') currentViewMode = p.viewMode;
        if (['cs', 'cf', 'cb', 'sf', 'bs', 'bf'].includes(p.diffPair)) currentDiffPair = p.diffPair;
        if (p.col1Source === 'curr' || p.col1Source === 'base') col1Source = p.col1Source;
        if (p.auditPosition === 'left' || p.auditPosition === 'right') auditPosition = p.auditPosition;
        if (Number.isInteger(p.taskIdx) && p.taskIdx >= 0 && p.taskIdx < tasks.length) currentTaskIdx = p.taskIdx;
      }}
    }} catch (e) {{}}

    function saveUIPrefs() {{
      try {{
        localStorage.setItem(PREFS_STORAGE_KEY, JSON.stringify({{
          viewMode: currentViewMode,
          diffPair: currentDiffPair,
          col1Source: col1Source,
          auditPosition: auditPosition,
          taskIdx: currentTaskIdx,
        }}));
      }} catch (e) {{}}
    }}

    // Estado persistente de decisiones en localStorage (aislado por fase)
    const taskIdSet = new Set(tasks.map(t => t.id));
    const STORAGE_KEY = 'aurum_{phase_name}_audit_decisions';
    let auditDecisions = {{}};

    try {{
      const saved = localStorage.getItem(STORAGE_KEY);
      if (saved) {{
        auditDecisions = JSON.parse(saved);
      }} else {{
        const legacy = localStorage.getItem('aurum_phase1_audit_decisions');
        if (legacy) {{
          const parsedLegacy = JSON.parse(legacy);
          Object.keys(parsedLegacy).forEach(k => {{
            const tId = k.split('::')[0];
            if (taskIdSet.has(tId)) auditDecisions[k] = parsedLegacy[k];
          }});
          if (Object.keys(auditDecisions).length > 0) {{
            localStorage.setItem(STORAGE_KEY, JSON.stringify(auditDecisions));
          }}
        }}
      }}
    }} catch (e) {{
      auditDecisions = {{}};
    }}

    // Estado persistente de notas/observaciones humanas por bloque (aislado por fase)
    const NOTES_STORAGE_KEY = 'aurum_{phase_name}_audit_notes';
    let auditNotes = {{}};

    try {{
      const savedNotes = localStorage.getItem(NOTES_STORAGE_KEY);
      if (savedNotes) {{
        auditNotes = JSON.parse(savedNotes);
      }} else {{
        const legacyNotes = localStorage.getItem('aurum_phase1_audit_notes');
        if (legacyNotes) {{
          const parsedLegacyNotes = JSON.parse(legacyNotes);
          Object.keys(parsedLegacyNotes).forEach(k => {{
            const tId = k.split('::')[0];
            if (taskIdSet.has(tId)) auditNotes[k] = parsedLegacyNotes[k];
          }});
          if (Object.keys(auditNotes).length > 0) {{
            localStorage.setItem(NOTES_STORAGE_KEY, JSON.stringify(auditNotes));
          }}
        }}
      }}
    }} catch (e) {{
      auditNotes = {{}};
    }}

    function isAuditableBlock(bm) {{
      return !(bm.line_count < 3 && !bm.id.startsWith('func:'));
    }}

    function toggleCol1Source() {{
      col1Source = (col1Source === 'curr') ? 'base' : 'curr';
      saveUIPrefs();
      updateCol1Header();
      renderAllCodePanes(tasks[currentTaskIdx], false);
    }}

    function updateCol1Header() {{
      const titleEl = document.getElementById('title-col-1');
      const badgeEl = document.getElementById('badge-base');
      const dotEl = document.getElementById('dot-base');
      const btnToggle = document.getElementById('btn-toggle-col1-source');

      if (col1Source === 'curr') {{
        if (titleEl) titleEl.innerHTML = '<span class="text-teal-300">1. Consolidado Final (Actual)</span>';
        if (badgeEl) {{
          badgeEl.textContent = 'Desplegado';
          badgeEl.className = 'text-[11px] px-2 py-0.5 rounded bg-teal-950 text-teal-300 font-mono border border-teal-700/60';
        }}
        if (dotEl) dotEl.className = 'w-2.5 h-2.5 rounded-full bg-teal-400';
        if (btnToggle) btnToggle.textContent = 'Ver: Baseline';
      }} else {{
        if (titleEl) titleEl.innerHTML = '<span class="text-slate-300">1. Baseline v4 (Original)</span>';
        if (badgeEl) {{
          badgeEl.textContent = 'Original';
          badgeEl.className = 'text-[11px] px-2 py-0.5 rounded bg-slate-800 text-slate-300 font-mono border border-slate-700';
        }}
        if (dotEl) dotEl.className = 'w-2.5 h-2.5 rounded-full bg-slate-400';
        if (btnToggle) btnToggle.textContent = 'Ver: Consolidado';
      }}
    }}

    function saveDecisions() {{
      try {{
        localStorage.setItem(STORAGE_KEY, JSON.stringify(auditDecisions));
      }} catch (e) {{
        console.error("Error guardando decisiones en localStorage", e);
      }}
    }}

    function saveNotes() {{
      try {{
        localStorage.setItem(NOTES_STORAGE_KEY, JSON.stringify(auditNotes));
      }} catch (e) {{
        console.error("Error guardando notas en localStorage", e);
      }}
    }}

    function updateNote(blockKey, text) {{
      if (!text || text.trim() === '') {{
        delete auditNotes[blockKey];
      }} else {{
        auditNotes[blockKey] = text.trim();
      }}
      saveNotes();
    }}

    function setDecision(blockKey, verdict) {{
      const pane = document.getElementById('pane-audit');
      const savedTop = pane ? pane.scrollTop : 0;

      if (auditDecisions[blockKey] === verdict) {{
        delete auditDecisions[blockKey];
      }} else {{
        auditDecisions[blockKey] = verdict;
      }}
      saveDecisions();

      renderAuditPane(tasks[currentTaskIdx], false);
      updateGlobalProgress();

      if (pane) pane.scrollTop = savedTop;
    }}

    function setAuditPosition(pos) {{
      auditPosition = pos;
      saveUIPrefs();
      const colAudit = document.getElementById('col-audit');
      const btnLeft = document.getElementById('btn-pos-left');
      const btnRight = document.getElementById('btn-pos-right');

      if (pos === 'left') {{
        colAudit.style.order = '1';
        btnLeft.className = 'px-2 py-1 rounded bg-indigo-600 text-white font-medium';
        btnRight.className = 'px-2 py-1 rounded text-slate-400 hover:text-white';
      }} else {{
        colAudit.style.order = '5';
        btnRight.className = 'px-2 py-1 rounded bg-indigo-600 text-white font-medium';
        btnLeft.className = 'px-2 py-1 rounded text-slate-400 hover:text-white';
      }}
    }}

    function setViewMode(mode) {{
      currentViewMode = mode;
      saveUIPrefs();
      const viewCols = document.getElementById('view-columns');
      const viewDiff = document.getElementById('view-diff');
      const colBase = document.getElementById('col-base');

      if (mode === 'diff') {{
        viewCols.classList.add('hidden');
        viewDiff.classList.remove('hidden');
        viewDiff.classList.add('flex');
        renderDiff();
      }} else if (mode === '2col') {{
        viewCols.classList.remove('hidden');
        viewDiff.classList.add('hidden');
        viewDiff.classList.remove('flex');
        colBase.classList.add('hidden');
      }} else {{
        viewCols.classList.remove('hidden');
        viewDiff.classList.add('hidden');
        viewDiff.classList.remove('flex');
        colBase.classList.remove('hidden');
      }}

      updateViewModeButtons();
      renderAuditPane(tasks[currentTaskIdx], false);
    }}

    function updateViewModeButtons() {{
      const b3 = document.getElementById('btn-mode-3col');
      const b2 = document.getElementById('btn-mode-2col');
      const bd = document.getElementById('btn-mode-diff');

      [b3, b2, bd].forEach(b => {{
        if (b) b.className = 'px-2.5 py-1 rounded text-slate-400 hover:text-white';
      }});

      if (currentViewMode === '3col' && b3) b3.className = 'px-2.5 py-1 rounded bg-indigo-600 text-white font-medium';
      if (currentViewMode === '2col' && b2) b2.className = 'px-2.5 py-1 rounded bg-indigo-600 text-white font-medium';
      if (currentViewMode === 'diff' && bd) bd.className = 'px-2.5 py-1 rounded bg-indigo-600 text-white font-medium';
    }}

    function renderTaskTabs() {{
      const tabsEl = document.getElementById('task-tabs');
      tabsEl.innerHTML = '';

      tasks.forEach((t, idx) => {{
        const btn = document.createElement('button');
        const isActive = (idx === currentTaskIdx);

        let decCount = 0;
        const auditableBlocks = t.block_meta.filter(isAuditableBlock);
        auditableBlocks.forEach(bm => {{
          if (auditDecisions[`${{t.id}}::${{bm.id}}`]) decCount++;
        }});
        const isComplete = (decCount === auditableBlocks.length) && (auditableBlocks.length > 0);

        let dotColor = 'bg-slate-500';
        if (isComplete) dotColor = 'bg-emerald-400';
        else if (decCount > 0) dotColor = 'bg-amber-400';

        btn.className = `px-3 py-1.5 rounded-lg text-xs font-medium flex items-center gap-2 border transition ${{
          isActive 
            ? 'bg-indigo-600 text-white border-indigo-500 shadow-md font-bold' 
            : 'bg-slate-800 text-slate-300 border-slate-700/60 hover:bg-slate-700 hover:text-white'
        }}`;

        btn.innerHTML = `
          <span class="w-2 h-2 rounded-full ${{dotColor}}"></span>
          <span>${{escapeHtml(t.name)}}</span>
        `;
        btn.onclick = () => selectTask(idx);
        tabsEl.appendChild(btn);
      }});
    }}

    function selectTask(idx) {{
      currentTaskIdx = idx;
      saveUIPrefs();
      renderTaskTabs();
      loadTaskData(tasks[idx], true);
    }}

    function loadTaskData(t, resetScroll = true) {{
      document.getElementById('current-file').textContent = t.file;
      document.getElementById('runner-decision').textContent = t.decision;
      document.getElementById('task-notes-preview').textContent = t.notes || '';

      const baseLen = t.aligned_base.filter(x => !x[1]).length;
      const currLen = t.aligned_curr.filter(x => !x[1]).length;
      const strictLen = t.aligned_strict.filter(x => !x[1]).length;
      const freeLen = t.aligned_free.filter(x => !x[1]).length;

      document.getElementById('metric-lines').textContent = 
        `${{t.block_meta.length}} Bloques | Base: ${{baseLen}}L | Consolidado: ${{currLen}}L | Strict: ${{strictLen}}L | Free: ${{freeLen}}L`;

      document.getElementById('badge-strict').textContent = t.strict_status;
      document.getElementById('badge-free').textContent = t.free_status;

      updateCol1Header();

      const viewCols = document.getElementById('view-columns');
      const viewDiff = document.getElementById('view-diff');
      const colBase = document.getElementById('col-base');

      if (currentViewMode === 'diff') {{
        if (viewCols) viewCols.classList.add('hidden');
        if (viewDiff) {{
          viewDiff.classList.remove('hidden');
          viewDiff.classList.add('flex');
        }}
      }} else {{
        if (viewCols) viewCols.classList.remove('hidden');
        if (viewDiff) {{
          viewDiff.classList.add('hidden');
          viewDiff.classList.remove('flex');
        }}
        if (colBase) {{
          if (currentViewMode === '2col') colBase.classList.add('hidden');
          else colBase.classList.remove('hidden');
        }}
      }}

      updateViewModeButtons();

      renderAuditPane(t, resetScroll);
      renderAllCodePanes(t, resetScroll);
      renderDiff();
      updateGlobalProgress();
    }}

    function renderAuditPane(t, resetScroll = true) {{
      const pane = document.getElementById('pane-audit');
      let htmlCards = [];
      const showBaseBtn = t.has_baseline && (currentViewMode === '3col');

      const ROW_H = 19;
      t.block_meta.forEach((bm) => {{
        const blockKey = `${{t.id}}::${{bm.id}}`;
        const dec = auditDecisions[blockKey] || '';
        const heightPx = bm.line_count * ROW_H;

        if (bm.line_count < 3 && !bm.id.startsWith('func:')) {{
          htmlCards.push(`
            <div class="audit-block-card" style="height: ${{heightPx}}px; justify-content: center;">
              <div class="px-2 py-0.5 rounded bg-slate-900/50 border border-slate-800/80 flex items-center justify-between text-[10px] text-slate-500">
                <span class="truncate font-mono">${{escapeHtml(bm.title)}}</span>
                <span class="text-[9px] text-slate-600 font-mono">esq</span>
              </div>
            </div>
          `);
          return;
        }}

        let badgeStr = '';
        if (dec === 'strict') badgeStr = '<span class="text-[9.5px] px-1 py-0.2 rounded bg-emerald-950 text-emerald-300 font-bold border border-emerald-700/60 whitespace-nowrap shrink-0">Strict</span>';
        else if (dec === 'free') badgeStr = '<span class="text-[9.5px] px-1 py-0.2 rounded bg-purple-950 text-purple-300 font-bold border border-purple-700/60 whitespace-nowrap shrink-0">Free</span>';
        else if (dec === 'baseline') badgeStr = '<span class="text-[9.5px] px-1 py-0.2 rounded bg-slate-800 text-slate-300 font-bold border border-slate-600 whitespace-nowrap shrink-0">Base</span>';
        else if (dec === 'discuss') badgeStr = '<span class="text-[9.5px] px-1 py-0.2 rounded bg-amber-950 text-amber-300 font-bold border border-amber-600 animate-pulse whitespace-nowrap shrink-0">💬 Discutir</span>';

        const gridCols = showBaseBtn ? 'grid-cols-4' : 'grid-cols-3';

        const baseBtnHtml = showBaseBtn ? `
          <button onclick="setDecision('${{blockKey}}', 'baseline')" class="py-0.5 rounded border transition ${{
            dec === 'baseline' ? 'bg-slate-600 text-white border-slate-400 font-bold' : 'border-slate-700/60 text-slate-400 hover:text-white hover:bg-slate-800'
          }}" title="Elegir Baseline">Base</button>
        ` : '';

        const note = auditNotes[blockKey] || '';
        const showNoteInput = (heightPx >= 95) || (dec === 'discuss') || (note.length > 0);

        let noteInputHtml = '';
        if (showNoteInput) {{
          noteInputHtml = `
            <div class="mt-1 pt-1 border-t border-slate-800/80 flex flex-col gap-0.5">
              <input type="text" 
                     placeholder="💡 Observación / sugerencia..." 
                     value="${{escapeHtml(note)}}"
                     onchange="updateNote('${{blockKey}}', this.value)"
                     class="w-full bg-slate-900/90 border border-slate-800 text-slate-300 text-[10px] px-1.5 py-0.5 rounded focus:outline-none focus:border-amber-500/80 placeholder:text-slate-600 font-sans" />
            </div>
          `;
        }}

        htmlCards.push(`
          <div class="audit-block-card" style="height: ${{heightPx}}px;">
            <div class="flex items-center justify-between gap-1 text-xs font-mono text-slate-300 mb-0.5">
              <span class="truncate font-semibold text-indigo-300" title="${{escapeHtml(bm.title)}}">${{escapeHtml(bm.title)}}</span>
              ${{badgeStr}}
            </div>
            <div class="grid ${{gridCols}} gap-1 text-[10px] font-sans">
              ${{baseBtnHtml}}
              <button onclick="setDecision('${{blockKey}}', 'strict')" class="py-0.5 rounded border transition ${{
                dec === 'strict' ? 'bg-emerald-600 text-white border-emerald-400 font-bold shadow' : 'border-emerald-900/60 text-emerald-400 hover:text-white hover:bg-emerald-950'
              }}">Strict</button>
              <button onclick="setDecision('${{blockKey}}', 'free')" class="py-0.5 rounded border transition ${{
                dec === 'free' ? 'bg-purple-600 text-white border-purple-400 font-bold shadow' : 'border-purple-900/60 text-purple-400 hover:text-white hover:bg-purple-950'
              }}">Free</button>
              <button onclick="setDecision('${{blockKey}}', 'discuss')" class="py-0.5 rounded border transition ${{
                dec === 'discuss' ? 'bg-amber-600 text-white border-amber-400 font-bold shadow' : 'border-amber-900/60 text-amber-400 hover:text-white hover:bg-amber-950'
              }}" title="Marcar para discutir">💬</button>
            </div>
            ${{noteInputHtml}}
          </div>
        `);
      }});

      pane.innerHTML = htmlCards.join('');

      let decCount = 0;
      const auditable = t.block_meta.filter(isAuditableBlock);
      auditable.forEach(bm => {{
        if (auditDecisions[`${{t.id}}::${{bm.id}}`]) decCount++;
      }});
      document.getElementById('audit-progress').textContent = `${{decCount}}/${{auditable.length}}`;

      if (resetScroll) pane.scrollTop = 0;
    }}

    function renderAllCodePanes(t, resetScroll = true) {{
      const baseLines = (col1Source === 'curr') ? (t.aligned_curr || t.aligned_base) : t.aligned_base;
      const strictLines = t.aligned_strict;
      const freeLines = t.aligned_free;
      const totalRows = t.block_meta.reduce((acc, bm) => acc + bm.line_count, 0);

      let rowsBase = [];
      let rowsStrict = [];
      let rowsFree = [];

      let lineBase = 1;
      let lineStrict = 1;
      let lineFree = 1;

      for (let i = 0; i < totalRows; i++) {{
        const [textB, isSpacerB] = baseLines[i] || ['', true];
        const [textS, isSpacerS] = strictLines[i] || ['', true];
        const [textF, isSpacerF] = freeLines[i] || ['', true];

        if (!isSpacerB) lineBase++;
        if (!isSpacerS) lineStrict++;
        if (!isSpacerF) lineFree++;

        const hasTextB = textB.trim() !== '';
        const hasTextS = textS.trim() !== '';
        const hasTextF = textF.trim() !== '';
        const isDiffSF = (textS.trim() !== textF.trim()) || ((hasTextS || hasTextF) && (isSpacerS !== isSpacerF));
        const isDiffSB = ((textS.trim() !== textB.trim()) || ((hasTextS || hasTextB) && (isSpacerS !== isSpacerB)));
        const isDiffFB = ((textF.trim() !== textB.trim()) || ((hasTextF || hasTextB) && (isSpacerF !== isSpacerB)));

        // Formato para Columna 1
        let rowClassB = 'code-row';
        let numClassB = 'code-num';
        if (isSpacerB) {{
          rowClassB += ' spacer-row';
          numClassB += ' spacer';
        }} else if (col1Source === 'curr') {{
          if (hasTextB && isDiffSB && isDiffFB) {{
            rowClassB += ' diff-mod-curr';
            numClassB += ' text-teal-400 font-semibold';
          }}
        }} else if (hasTextB && isDiffSB && isDiffFB) {{
          rowClassB += ' diff-mod-base';
          numClassB += ' text-slate-400 font-semibold';
        }}

        // Formato para Strict
        let rowClassS = 'code-row';
        let numClassS = 'code-num';
        if (isSpacerS) {{
          rowClassS += ' spacer-row';
          numClassS += ' spacer';
        }} else if (hasTextS && isDiffSF) {{
          rowClassS += ' diff-mod-strict';
          numClassS += ' text-emerald-400 font-bold';
        }} else if (hasTextS && isDiffSB) {{
          rowClassS += ' diff-new-strict';
          numClassS += ' text-emerald-300/80';
        }}

        // Formato para Free
        let rowClassF = 'code-row';
        let numClassF = 'code-num';
        if (isSpacerF) {{
          rowClassF += ' spacer-row';
          numClassF += ' spacer';
        }} else if (hasTextF && isDiffSF) {{
          rowClassF += ' diff-mod-free';
          numClassF += ' text-purple-400 font-bold';
        }} else if (hasTextF && isDiffFB) {{
          rowClassF += ' diff-new-free';
          numClassF += ' text-purple-300/80';
        }}

        function formatGo(txt, isSpacer) {{
          if (isSpacer || !txt) return escapeHtml(txt) || '&nbsp;';
          let esc = escapeHtml(txt);
          esc = esc.replace(/&quot;(.*?)&quot;/g, '<span class="text-emerald-300">&quot;$1&quot;</span>');
          esc = esc.replace(/`([^`]+)`/g, '<span class="text-emerald-300">`$1`</span>');
          esc = esc.replace(/\\b(func|return|if|else|for|range|type|struct|var|const|package|import|switch|case|default|break|continue)\\b/g, '<span class="text-indigo-400 font-semibold">$1</span>');
          esc = esc.replace(/\\b(int|int64|int32|string|bool|error|float64|byte)\\b/g, '<span class="text-teal-400">$1</span>');
          esc = esc.replace(/(\\/\\/.*$)/g, '<span class="text-slate-500 italic">$1</span>');
          return esc;
        }}

        rowsBase.push(`
          <div class="${{rowClassB}}">
            <span class="${{numClassB}}">${{isSpacerB ? '·' : (lineBase - 1)}}</span>
            <span class="code-text">${{formatGo(textB, isSpacerB)}}</span>
          </div>
        `);

        rowsStrict.push(`
          <div class="${{rowClassS}}">
            <span class="${{numClassS}}">${{isSpacerS ? '·' : (lineStrict - 1)}}</span>
            <span class="code-text">${{formatGo(textS, isSpacerS)}}</span>
          </div>
        `);

        rowsFree.push(`
          <div class="${{rowClassF}}">
            <span class="${{numClassF}}">${{isSpacerF ? '·' : (lineFree - 1)}}</span>
            <span class="code-text">${{formatGo(textF, isSpacerF)}}</span>
          </div>
        `);
      }}

      const paneB = document.getElementById('code-pane-base');
      const paneS = document.getElementById('code-pane-strict');
      const paneF = document.getElementById('code-pane-free');

      paneB.innerHTML = rowsBase.join('');
      paneS.innerHTML = rowsStrict.join('');
      paneF.innerHTML = rowsFree.join('');

      if (resetScroll) {{
        paneB.scrollTop = 0;
        paneS.scrollTop = 0;
        paneF.scrollTop = 0;
      }}
    }}

    function setDiffPair(pair) {{
      currentDiffPair = pair;
      saveUIPrefs();
      updateDiffPairButtons();
      renderDiff();
    }}

    function updateDiffPairButtons() {{
      ['cs', 'cf', 'cb', 'sf', 'bs', 'bf'].forEach(p => {{
        const b = document.getElementById(`btn-diff-${{p}}`);
        if (b) {{
          b.className = (p === currentDiffPair) 
            ? 'px-2.5 py-1 rounded bg-teal-600 text-white font-medium shadow' 
            : 'px-2.5 py-1 rounded bg-slate-700 text-slate-300 hover:text-white font-medium';
        }}
      }});
    }}

    function renderDiff() {{
      const t = tasks[currentTaskIdx];
      const container = document.getElementById('diff-container');
      if (currentDiffPair === 'cs') {{
        container.innerHTML = t.diff_curr_strict || '<div class="p-8 text-center text-slate-400 font-mono">Sin diferencias entre Consolidado y Strict.</div>';
      }} else if (currentDiffPair === 'cf') {{
        container.innerHTML = t.diff_curr_free || '<div class="p-8 text-center text-slate-400 font-mono">Sin diferencias entre Consolidado y Free.</div>';
      }} else if (currentDiffPair === 'cb') {{
        container.innerHTML = t.diff_curr_base || '<div class="p-8 text-center text-slate-400 font-mono">Sin diferencias entre Consolidado y Baseline.</div>';
      }} else if (currentDiffPair === 'sf') {{
        container.innerHTML = t.diff_strict_free;
      }} else if (currentDiffPair === 'bs') {{
        container.innerHTML = t.diff_base_strict;
      }} else {{
        container.innerHTML = t.diff_base_free;
      }}
    }}

    // Scroll Sincronizado en las 4 columnas
    function handleScroll(scrolledEl, paneName) {{
      if (isSyncingScroll) return;
      isSyncingScroll = true;

      const top = scrolledEl.scrollTop;
      const auditEl = document.getElementById('pane-audit');
      const baseEl = document.getElementById('code-pane-base');
      const strictEl = document.getElementById('code-pane-strict');
      const freeEl = document.getElementById('code-pane-free');

      if (paneName !== 'audit' && auditEl) auditEl.scrollTop = top;
      if (paneName !== 'base' && baseEl) baseEl.scrollTop = top;
      if (paneName !== 'strict' && strictEl) strictEl.scrollTop = top;
      if (paneName !== 'free' && freeEl) freeEl.scrollTop = top;

      setTimeout(() => {{
        isSyncingScroll = false;
      }}, 10);
    }}

    function toggleModalGuide(show) {{
      const modal = document.getElementById('modal-guide');
      if (show) modal.classList.remove('hidden');
      else modal.classList.add('hidden');
    }}

    function updateGlobalProgress() {{
      let decidedFuncs = 0;
      let totalFuncs = 0;
      let decidedTasks = 0;

      tasks.forEach(t => {{
        const auditable = t.block_meta.filter(isAuditableBlock);
        let taskDecided = 0;
        auditable.forEach(bm => {{
          if (auditDecisions[`${{t.id}}::${{bm.id}}`]) taskDecided++;
        }});
        if (auditable.length > 0 && taskDecided === auditable.length) {{
          decidedTasks++;
        }}

        t.block_meta.forEach(bm => {{
          if (bm.id.startsWith('func:')) {{
            totalFuncs++;
            if (auditDecisions[`${{t.id}}::${{bm.id}}`]) decidedFuncs++;
          }}
        }});
      }});

      const fDecEl = document.getElementById('decided-funcs-count');
      const fTotEl = document.getElementById('total-funcs-count');
      const tDecEl = document.getElementById('decided-tasks-count');
      if (fDecEl) fDecEl.textContent = decidedFuncs;
      if (fTotEl) fTotEl.textContent = totalFuncs;
      if (tDecEl) tDecEl.textContent = decidedTasks;
    }}

    function copyAuditSummary() {{
      let md = `### 📋 Decisiones de Auditoría Humana ({phase_name})\\n\\n`;
      let total = 0;
      let discuss = 0;

      tasks.forEach(t => {{
        let taskDecs = [];
        t.block_meta.forEach(bm => {{
          const k = `${{t.id}}::${{bm.id}}`;
          const d = auditDecisions[k];
          const note = auditNotes[k];

          if (d) {{
            total++;
            let label = d.toUpperCase();
            if (d === 'strict') label = '✅ STRICT';
            if (d === 'free') label = '🟣 FREE';
            if (d === 'baseline') label = '🏛️ BASELINE';
            if (d === 'discuss') {{ label = '💬 DISCUTIR EN CONJUNTO'; discuss++; }}

            let line = '  - `' + bm.title + '`: **' + label + '**';
            if (note) {{
              line += `\\n    > 💡 *Sugerencia/Observación:* ${{note}}`;
            }}
            taskDecs.push(line);
          }}
        }});

        if (taskDecs.length > 0) {{
          md += `#### ${{t.name}} (${{t.file}})\\n${{taskDecs.join('\\n')}}\\n\\n`;
        }}
      }});

      md += `*Total bloques evaluados: ${{total}} | Para discutir: ${{discuss}}*\\n`;

      navigator.clipboard.writeText(md).then(() => {{
        const btn = document.getElementById('btn-copy-summary');
        const orig = btn.innerHTML;
        btn.innerHTML = '<span>✅</span> ¡Copiado al Portapapeles!';
        btn.classList.replace('bg-indigo-600', 'bg-emerald-600');
        setTimeout(() => {{
          btn.innerHTML = orig;
          btn.classList.replace('bg-emerald-600', 'bg-indigo-600');
        }}, 2000);
      }}).catch(err => {{
        alert('No se pudo copiar automáticamente. Revisa permisos de portapapeles.');
      }});
    }}

    // Inicializar estado guardado al cargar
    window.addEventListener('DOMContentLoaded', () => {{
      setAuditPosition(auditPosition);
      updateDiffPairButtons();
      renderTaskTabs();
      if (tasks.length > 0) {{
        loadTaskData(tasks[currentTaskIdx] || tasks[0], true);
      }}
    }});
  </script>
</body>
</html>
"""

    if output_html_paths is None:
        output_html_paths = [
            phase_dir / "comparador_tripartito.html"
        ]

    for out_p in output_html_paths:
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(html_content, encoding="utf-8")
        print(f"[COMPARATOR GENERATED] -> {out_p}")

    return output_html_paths[0]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generador del Comparador Tripartito Interactivo")
    parser.add_argument("--plan", type=str, default=".ai/tasks/fase_1_datos/local_tasks.json", help="Ruta al local_tasks.json de la fase")
    parser.add_argument("--out", type=str, nargs="*", default=None, help="Rutas de destino del HTML")

    args = parser.parse_args()
    plan_path = Path(args.plan)
    if not plan_path.exists():
        print(f"[ERROR] No existe el plan: {plan_path}")
        sys.exit(1)

    out_paths = [Path(p) for p in args.out] if args.out else [
        plan_path.parent / "comparador_tripartito.html",
        Path("C:/Users/santi/.gemini/antigravity/brain/bf0efd1f-0d8c-4a26-b6a9-759e48870078/comparador_tripartito.html")
    ]

    build_comparator_from_plan(plan_path, out_paths)
