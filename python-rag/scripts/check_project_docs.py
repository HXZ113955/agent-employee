"""Check current project document links and generated interface version without writing."""

import json
import re
from pathlib import Path

import yaml


def main() -> int:
    root = Path(__file__).resolve().parents[2]
    files = sorted((root / "docs").rglob("*.md")) + [
        root / "README.md",
        root / "contracts/README.md",
        root / "java-api/README.md",
        root / "java-api/ARCHITECTURE.md",
        root / "python-rag/README.md",
        root / "frontend/README.md",
    ]
    issues: list[dict[str, str]] = []
    checked = 0
    for file in files:
        if not file.is_file():
            issues.append({"code": "missing_document", "file": str(file.relative_to(root))})
            continue
        text = file.read_text(encoding="utf-8")
        for match in re.finditer(r"\[[^\]]+\]\(([^)]+)\)", text):
            target = match.group(1)
            if "://" in target or target.startswith("#"):
                continue
            target = target.split("#")[0].strip("<>")
            if target:
                checked += 1
                if not (file.parent / target).exists():
                    issues.append(
                        {"code": "broken_local_link", "file": str(file.relative_to(root))}
                    )
    specification = yaml.safe_load(
        (root / "contracts/openapi/java-api.yaml").read_text(encoding="utf-8")
    )
    runtime = json.loads((root / "frontend/src/api/contract.json").read_text(encoding="utf-8"))
    current = (root / "docs/接口同步确认清单.md").read_text(encoding="utf-8")
    if runtime["version"] != specification["info"]["version"] or (
        f"**{runtime['version']}**" not in current
    ):
        issues.append({"code": "document_contract_version_drift"})
    print(
        json.dumps(
            {
                "passed": not issues,
                "markdown_files": len(files),
                "links_checked": checked,
                "issues": issues,
            },
            ensure_ascii=False,
        )
    )
    return int(bool(issues))


if __name__ == "__main__":
    raise SystemExit(main())
