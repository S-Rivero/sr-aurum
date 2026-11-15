import re
import json
from pathlib import Path

import yaml

def parse_frontmatter(content: str) -> tuple[dict, str]:
    """Extrae el frontmatter YAML inicial delimitado por --- y retorna (metadata_dict, body)."""
    match = re.match(r'^---\s*\n(.*?)\n---\s*\n(.*)$', content, flags=re.DOTALL)
    if not match:
        return {}, content

    fm_raw = match.group(1)
    body = match.group(2)

    try:
        meta = yaml.safe_load(fm_raw) or {}
    except Exception as e:
        print(f"[WARN] Error parseando frontmatter YAML: {e}")
        meta = {}

    return meta, body


def clean_markdown_cell(val: str) -> str:
    """Limpia envolturas de formato markdown (**bold**, `code`, "quotes") preservando asteriscos regex internos como .*"""
    val = val.strip()
    if val.startswith("**") and val.endswith("**") and len(val) >= 4:
        val = val[2:-2].strip()
    elif val.startswith("*") and val.endswith("*") and len(val) >= 2:
        val = val[1:-1].strip()
    if val.startswith("`") and val.endswith("`") and len(val) >= 2:
        val = val[1:-1].strip()
    if val.startswith('"') and val.endswith('"') and len(val) >= 2:
        val = val[1:-1].strip()
    return val


def sync_table_to_output(body: str, export_cfg: dict, dst_path: Path):
    clave_col = export_cfg.get("clave", "").strip().lower()
    valor_col = export_cfg.get("valor", "")
    valores_map = export_cfg.get("valores", {})

    lines = body.splitlines()
    in_table = False
    headers = []
    key_idx = -1
    val_indices = {}
    result = {}

    # Si hay mapeo de múltiples columnas (valores:)
    is_multi_column = isinstance(valores_map, dict) and len(valores_map) > 0

    for line in lines:
        stripped = line.strip()
        if not stripped.startswith("|"):
            if in_table:
                break
            continue

        cols = [c.strip() for c in stripped.split("|")[1:-1]]
        if not cols:
            continue

        if not in_table:
            clean_headers = [re.sub(r'[*_`]', '', c).strip().lower() for c in cols]
            for idx, h in enumerate(clean_headers):
                if clave_col and clave_col in h:
                    key_idx = idx
                if not is_multi_column and valor_col and valor_col.strip().lower() in h:
                    val_indices["_single"] = idx
                if is_multi_column:
                    for field_name, col_name in valores_map.items():
                        if col_name.strip().lower() in h:
                            val_indices[field_name] = idx

            if key_idx != -1 and len(val_indices) > 0:
                in_table = True
                headers = clean_headers
            continue

        # Saltar fila separadora |:---|:---|
        if any("---" in c for c in cols):
            continue

        max_req_idx = max([key_idx] + list(val_indices.values()))
        if len(cols) > max_req_idx:
            k_val = clean_markdown_cell(cols[key_idx])
            if not k_val:
                continue

            if is_multi_column:
                row_obj = {}
                for field_name, col_idx in val_indices.items():
                    val_raw = cols[col_idx].strip()
                    row_obj[field_name] = clean_markdown_cell(val_raw)
                result[k_val] = row_obj
            else:
                s_idx = val_indices.get("_single")
                v_val = clean_markdown_cell(cols[s_idx]) if s_idx is not None else ""
                result[k_val] = v_val

    if dst_path.suffix == ".json":
        dst_path.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    else:
        out_lines = []
        for k, v in result.items():
            if isinstance(v, dict):
                sub_desc = ", ".join([f"{fk}: {fv}" for fk, fv in v.items()])
                out_lines.append(f"- **{k}**: {sub_desc}")
            else:
                out_lines.append(f"- **{k}**: {v}")
        dst_path.write_text("\n".join(out_lines) + "\n", encoding="utf-8", newline="\n")

    mode_str = "objeto enriquecido" if is_multi_column else "clave-valor"
    print(f"  [SYNC TABLA ({mode_str})] {len(result)} entradas -> {dst_path.name}")


def sync_section_to_output(body: str, export_cfg: dict, dst_path: Path):
    target_sec = export_cfg.get("seccion", "").strip().lower()
    lines = body.splitlines()
    capturing = False
    captured_lines = []

    for line in lines:
        stripped = line.strip()
        if stripped.lower().startswith(target_sec):
            capturing = True
            continue

        if capturing:
            if re.match(r'^#{1,3}\s+', stripped):
                break
            captured_lines.append(line)

    text_out = "\n".join(captured_lines).strip() + "\n"
    dst_path.write_text(text_out, encoding="utf-8", newline="\n")
    print(f"  [SYNC SECCION] {len(captured_lines)} líneas -> {dst_path.name}")


def sync_all_rules():
    root_dir = Path(__file__).resolve().parent.parent.parent
    # Soporta estructura .ai/rules/human -> .ai/rules/compiled
    src_dir = root_dir / ".ai" / "rules" / "human"
    dst_dir = root_dir / ".ai" / "rules" / "compiled"

    # Fallback de compatibilidad durante migración
    if not src_dir.exists():
        src_dir = root_dir / "docs_llms" / "reglas_formato_humano"
        dst_dir = root_dir / "docs_llms" / "reglas_formato_llm"

    if not src_dir.exists():
        print(f"[WARN] Directorio fuente no existe: {src_dir}")
        return

    dst_dir.mkdir(parents=True, exist_ok=True)
    print("=" * 70)
    print(f"[SINCRONIZADOR DE REGLAS DETERMINISTA] {src_dir.relative_to(root_dir)} -> {dst_dir.relative_to(root_dir)}")
    print("=" * 70)

    for md_file in sorted(src_dir.glob("*.md")):
        content = md_file.read_text(encoding="utf-8")
        meta, body = parse_frontmatter(content)
        export_cfg = meta.get("llm_export")
        if not export_cfg:
            continue

        target_name = export_cfg.get("target")
        if not target_name:
            continue

        dst_path = dst_dir / target_name
        tipo = export_cfg.get("tipo", "seccion").lower()

        if tipo == "tabla":
            sync_table_to_output(body, export_cfg, dst_path)
        elif tipo == "seccion":
            sync_section_to_output(body, export_cfg, dst_path)
        elif tipo == "bloque":
            match = re.search(r'<!--\s*LLM_START\s*-->(.*?)<!--\s*LLM_END\s*-->', body, flags=re.DOTALL)
            if match:
                dst_path.write_text(match.group(1).strip() + "\n", encoding="utf-8", newline="\n")
                print(f"  [SYNC BLOQUE] -> {dst_path.name}")

    print("=" * 70)
    print("[SINCRONIZACION COMPLETADA CON EXITO]\n")


if __name__ == "__main__":
    sync_all_rules()
