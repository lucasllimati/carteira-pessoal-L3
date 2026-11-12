"""Audita as dependências Python travadas no uv.lock com pip-audit.

Exporta o lockfile para um requirements temporário (sem os pacotes do
workspace, que são código local editável) e roda o pip-audit em modo
estrito sobre ele. Fonte única usada pelo pre-commit, pelo CI e pelo
comando /security-check.

Uso: uv run python scripts/pip_audit_lock.py
"""

import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        requirements = Path(tmp) / "requirements-audit.txt"
        export = [
            "uv",
            "export",
            "--frozen",
            "--all-groups",
            "--no-emit-workspace",
            "--format",
            "requirements-txt",
            "--quiet",
            "-o",
            str(requirements),
        ]
        subprocess.run(export, cwd=ROOT, check=True)
        audit = [
            sys.executable,
            "-m",
            "pip_audit",
            "-r",
            str(requirements),
            "--disable-pip",
            "--strict",
            "--progress-spinner",
            "off",
        ]
        return subprocess.run(audit, cwd=ROOT, check=False).returncode


if __name__ == "__main__":
    sys.exit(main())
