#!/usr/bin/env python3
"""Auditor determinista de docstrings Go estilo V3 para sr-aurum.

Verifica que todo símbolo exportado (type, func, método, const/var) en archivos
Go de producción (excluyendo *_test.go) cuente con un comentario GoDoc inmediato
(sin línea en blanco intermedia) que respete la convención de inicio con el
nombre del símbolo.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

RE_FUNC = re.compile(r"^func\s+(?:\([^)]+\)\s+)?([A-Za-z0-9_]+)\s*(?:\[|\()")
RE_TYPE = re.compile(r"^type\s+([A-Za-z0-9_]+)\b")
RE_CONST_SINGLE = re.compile(r"^const\s+([A-Za-z0-9_]+)\b")
RE_CONST_BLOCK = re.compile(r"^const\s*\(")
RE_VAR_SINGLE = re.compile(r"^var\s+([A-Za-z0-9_]+)\b")
RE_VAR_BLOCK = re.compile(r"^var\s*\(")
RE_BLOCK_ITEM = re.compile(r"^\s*([A-Z][A-Za-z0-9_]*)\b")
PLACEHOLDER_PREFIXES = ("// bloque :", "// funcion :", "// [v3:", "// todo", "// fixme")


@dataclass
class Issue:
    path: Path
    line: int
    symbol: str
    reason: str


def extract_comment_block(lines: list[str], decl_idx: int) -> list[str]:
    """Retorna las líneas del bloque // inmediatamente pegado sobre decl_idx."""
    comments: list[str] = []
    i = decl_idx - 1
    while i >= 0:
        stripped = lines[i].strip()
        if stripped.startswith("//"):
            comments.append(stripped)
            i -= 1
            continue
        break
    comments.reverse()
    return comments


def is_valid_comment_block(comments: list[str], symbol: str | None) -> str | None:
    """Retorna None si el bloque es válido, o la descripción del error."""
    if not comments:
        return "falta docstring GoDoc inmediatamente encima de la declaración"

    first = comments[0]
    lower = first.lower()
    for bad in PLACEHOLDER_PREFIXES:
        if lower.startswith(bad):
            return f"comentario placeholder detectado ({first})"

    text = first[2:].strip()
    if not text:
        return "docstring vacío"

    if symbol is not None:
        # En GoDoc estándar la primera palabra debe ser exactamente el nombre del símbolo
        if not (text == symbol or re.match(rf"^{re.escape(symbol)}(?:\s|[,.:;(]|$)", text)):
            return f"el docstring debe iniciar con '{symbol} ...' (actual: '{first}')"

    return None


def block_has_exported_ident(lines: list[str], start_idx: int) -> str | None:
    """Retorna el primer identificador exportado dentro de const (...) o var (...), o None."""
    for j in range(start_idx + 1, len(lines)):
        raw = lines[j]
        stripped = raw.strip()
        if stripped.startswith(")"):
            return None
        if not stripped or stripped.startswith("//"):
            continue
        m = RE_BLOCK_ITEM.match(raw)
        if m:
            return m.group(1)
    return None


def check_file(path: Path) -> list[Issue]:
    issues: list[Issue] = []
    try:
        content = path.read_text(encoding="utf-8")
    except Exception as exc:
        return [Issue(path, 1, "<file>", f"no se pudo leer: {exc}")]

    lines = content.splitlines()
    if lines and lines[0].startswith("// Code generated"):
        return issues

    in_block_comment = False
    for idx, line in enumerate(lines):
        stripped = line.strip()
        if "/*" in stripped and "*/" not in stripped:
            in_block_comment = True
            continue
        if in_block_comment:
            if "*/" in stripped:
                in_block_comment = False
            continue

        # Ignorar líneas indentadas (no son declaraciones de nivel de paquete)
        if line.startswith((" ", "\t")):
            continue

        if m := RE_FUNC.match(line):
            sym = m.group(1)
            if sym[0].isupper():
                err = is_valid_comment_block(extract_comment_block(lines, idx), sym)
                if err:
                    issues.append(Issue(path, idx + 1, sym, err))
            continue

        if m := RE_TYPE.match(line):
            sym = m.group(1)
            if sym[0].isupper():
                err = is_valid_comment_block(extract_comment_block(lines, idx), sym)
                if err:
                    issues.append(Issue(path, idx + 1, sym, err))
            continue

        if RE_CONST_BLOCK.match(line):
            first_exported = block_has_exported_ident(lines, idx)
            if first_exported:
                err = is_valid_comment_block(extract_comment_block(lines, idx), None)
                if err:
                    issues.append(Issue(path, idx + 1, f"const({first_exported}...)", err))
            continue

        if m := RE_CONST_SINGLE.match(line):
            sym = m.group(1)
            if sym[0].isupper():
                err = is_valid_comment_block(extract_comment_block(lines, idx), sym)
                if err:
                    issues.append(Issue(path, idx + 1, sym, err))
            continue

        if RE_VAR_BLOCK.match(line):
            first_exported = block_has_exported_ident(lines, idx)
            if first_exported:
                err = is_valid_comment_block(extract_comment_block(lines, idx), None)
                if err:
                    issues.append(Issue(path, idx + 1, f"var({first_exported}...)", err))
            continue

        if m := RE_VAR_SINGLE.match(line):
            sym = m.group(1)
            if sym[0].isupper():
                err = is_valid_comment_block(extract_comment_block(lines, idx), sym)
                if err:
                    issues.append(Issue(path, idx + 1, sym, err))
            continue

    return issues


def collect_changed_go_files() -> list[Path]:
    proc = subprocess.run(
        ["git", "status", "--porcelain"],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        print(f"Error ejecutando git status: {proc.stderr}", file=sys.stderr)
        sys.exit(2)

    files: list[Path] = []
    for raw_line in proc.stdout.splitlines():
        if len(raw_line) < 4:
            continue
        status = raw_line[:2]
        if "D" in status:
            continue
        rel = raw_line[3:].strip()
        if " -> " in rel:
            rel = rel.split(" -> ", 1)[1].strip()
        rel = rel.strip('"')
        p = Path(rel)
        if p.suffix == ".go" and not p.name.endswith("_test.go") and p.exists():
            files.append(p)
    return sorted(set(files))


def format_go_files(staged_only: bool) -> None:
    """Ejecuta gofmt -w automáticamente sobre los archivos .go (incluyendo *_test.go) y re-stagea en pre-commit."""
    if staged_only:
        proc = subprocess.run(
            ["git", "diff", "--cached", "--name-only", "--diff-filter=ACMR"],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            return
        staged_go = [
            raw.strip().strip('"')
            for raw in proc.stdout.splitlines()
            if raw.strip().strip('"').endswith(".go") and Path(raw.strip().strip('"')).exists()
        ]
        if staged_go:
            subprocess.run(["gofmt", "-w", *staged_go], check=False)
            subprocess.run(["git", "add", *staged_go], check=False)
    else:
        dirs = [d for d in ("pkg", "internal", "cmd") if Path(d).exists()]
        if dirs:
            subprocess.run(["gofmt", "-w", *dirs], check=False)


def collect_staged_go_files() -> list[Path]:
    proc = subprocess.run(
        ["git", "diff", "--cached", "--name-only", "--diff-filter=ACMR"],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        print(f"Error ejecutando git diff --cached: {proc.stderr}", file=sys.stderr)
        sys.exit(2)

    files: list[Path] = []
    for raw_line in proc.stdout.splitlines():
        p = Path(raw_line.strip().strip('"'))
        if p.suffix == ".go" and not p.name.endswith("_test.go") and p.exists():
            files.append(p)
    return sorted(set(files))


def collect_go_files(targets: list[str]) -> list[Path]:
    files: list[Path] = []
    for target in targets:
        p = Path(target)
        if not p.exists():
            print(f"[WARN] Ruta inexistente: {target}", file=sys.stderr)
            continue
        if p.is_file():
            if p.suffix == ".go" and not p.name.endswith("_test.go"):
                files.append(p)
        else:
            for gf in sorted(p.rglob("*.go")):
                if not gf.name.endswith("_test.go"):
                    files.append(gf)
    return sorted(set(files))


def main() -> int:
    parser = argparse.ArgumentParser(description="Valida docstrings Go V3 en símbolos exportados.")
    parser.add_argument("paths", nargs="*", help="Archivos o directorios Go a auditar")
    parser.add_argument("--changed", action="store_true", help="Auditar archivos .go modificados/untracked según git status")
    parser.add_argument("--staged", action="store_true", help="Auditar únicamente archivos .go staged (ideal para hook pre-commit)")
    parser.add_argument("--all", action="store_true", help="Auditar todo pkg/ e internal/")
    args = parser.parse_args()

    files: list[Path] = []
    if args.changed:
        files.extend(collect_changed_go_files())
    if args.staged:
        files.extend(collect_staged_go_files())
    if args.all:
        files.extend(collect_go_files(["pkg", "internal"]))
    if args.paths:
        files.extend(collect_go_files(args.paths))

    if not args.changed and not args.staged and not args.all and not args.paths:
        parser.print_help()
        return 2

    format_go_files(staged_only=args.staged)

    files = sorted(set(files))
    if not files:
        print("OK: sin archivos .go de producción para auditar.")
        return 0

    all_issues: list[Issue] = []
    for f in files:
        all_issues.extend(check_file(f))

    if all_issues:
        print(f"FAIL: {len(all_issues)} símbolo(s) exportado(s) sin docstring V3 válido en {len(files)} archivo(s):")
        for iss in all_issues:
            print(f"  {iss.path.as_posix()}:{iss.line}: [{iss.symbol}] {iss.reason}")
        return 1

    print(f"OK: {len(files)} archivo(s) auditado(s), 0 símbolos exportados sin docstring V3.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
