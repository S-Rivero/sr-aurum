import json
from pathlib import Path

def main():
    root_dir = Path(__file__).resolve().parent.parent.parent
    plan_path = root_dir / ".ai" / "tasks" / "fase_1_datos" / "local_tasks.json"

    with open(plan_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    tasks = data.get("tasks", [])
    print(f"[REPLAY PREP] Reseteando {len(tasks)} tareas a sus esqueletos iniciales...")

    t4_skeleton = (
        "package config\n\n"
        "type Paths struct {\n"
        "\tDataDir   string\n"
        "\tConfigDir string\n"
        "\tLegacyDir string\n"
        "}\n\n"
        "func ResolvePaths() Paths {\n"
        "\treturn Paths{}\n"
        "}\n\n"
        "func (p Paths) MarketDBPath() string {\n"
        "\treturn \"\"\n"
        "}\n\n"
        "func (p Paths) LegacyMarketDBPath() string {\n"
        "\treturn \"\"\n"
        "}\n\n"
        "func (p Paths) BinanceFixturesDir() string {\n"
        "\treturn \"\"\n"
        "}\n\n"
        "func (p Paths) KnownGapsPath() string {\n"
        "\treturn \"\"\n"
        "}\n"
    )

    for t in tasks:
        t_id = t["id"]
        if t_id == "T4_config_paths":
            t["skeleton"] = t4_skeleton
        target_file = root_dir / t["target_file"]
        skeleton = t.get("skeleton", "")

        # 1. Reset status in task plan
        t["status"] = "PENDING"
        t["last_attempt"] = 0
        t["last_error"] = ""
        t["model_used"] = ""

        # 2. Write skeleton back to source file
        if skeleton:
            target_file.parent.mkdir(parents=True, exist_ok=True)
            target_file.write_text(skeleton, encoding="utf-8")
            print(f"  - {t_id} -> Reestablecido esqueleto en {t['target_file']}")

    with open(plan_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

    print("\n[OK] Todas las tareas estan en estado PENDING y los archivos fuente estan limpios en sus esqueletos.")
    print("Ya podes ejecutar el runner local SIN auto-commit:")
    print("  python .ai/runner/atomic_local_runner.py --plan .ai/tasks/fase_1_datos/local_tasks.json")

if __name__ == "__main__":
    main()
