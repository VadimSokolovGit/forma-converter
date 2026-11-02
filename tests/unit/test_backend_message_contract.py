"""Every literal backend message identity must be understood by the frontend decoder."""

import ast
import re
from pathlib import Path


def test_backend_message_codes_are_declared_by_frontend():
    root = Path(__file__).resolve().parents[2]
    decoder = (root / "src/frontend/shared/server-errors.js").read_text(encoding="utf-8")
    known = set(re.findall(r"^\s+([a-z][a-z0-9_]*):", decoder, re.MULTILINE))
    codes = set()
    for folder in ("app", "forma_desktop", "domain", "infrastructure", "services", "api", "desktop"):
        for path in (root / "src/backend" / folder).rglob("*.py"):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Call):
                    for keyword in node.keywords:
                        if keyword.arg == "code" and isinstance(keyword.value, ast.Constant):
                            if isinstance(keyword.value.value, str):
                                codes.add(keyword.value.value)
                elif isinstance(node, ast.Dict):
                    for key, value in zip(node.keys, node.values):
                        if isinstance(key, ast.Constant) and key.value == "code":
                            if isinstance(value, ast.Constant) and isinstance(value.value, str):
                                codes.add(value.value)
    assert codes
    assert not codes - known, f"Backend message codes missing from frontend: {sorted(codes - known)}"
