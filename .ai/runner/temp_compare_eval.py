import json
import subprocess
from pathlib import Path

def get_git_file_content(ref: str, rel_path: str) -> str:
    res = subprocess.run(
        ["git", "show", f"{ref}:{rel_path}"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace"
    )
    return res.stdout if res.returncode == 0 else ""

def main():
    root_dir = Path(__file__).resolve().parent.parent.parent
    plan_path = root_dir / ".ai" / "tasks" / "fase_1_datos" / "local_tasks.json"

    with open(plan_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    tasks = data.get("tasks", [])
    print("=" * 80)
    print("REPORTE DE EVALUACIÓN: BASELINE OFICIAL (fase-1-datos-baseline) VS NUEVA PASADA")
    print("=" * 80)
    print(f"{'Tarea':<22} | {'Estado':<10} | {'Intento':<7} | {'Modelo':<15} | {'Archivo Objetivo'}")
    print("-" * 80)

    for t in tasks:
        t_id = t["id"]
        status = t.get("status", "UNKNOWN")
        attempt = t.get("last_attempt", 0)
        model = t.get("model_used", "-") or "-"
        target = t["target_file"]
        print(f"{t_id:<22} | {status:<10} | {attempt:<7} | {model:<15} | {target}")

    print("=" * 80)
    print("Para auditoría cualitativa de código línea por línea:")
    print("  git diff")
    print("=" * 80)

if __name__ == "__main__":
    main()
