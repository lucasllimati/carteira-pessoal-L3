"""Audita as dependências Python travadas no uv.lock com pip-audit.

Exporta o lockfile para um requirements temporário (sem os pacotes do
workspace, que são código local editável) e roda o pip-audit em modo
estrito sobre ele. Fonte única usada pelo pre-commit, pelo CI e pelo
comando /security-check.

Aviso sem correção que não alcança o código pode ser aceito por tempo limitado em
`ACCEPTED` (motivo e data); passada a data, ele volta a falhar.

Uso: uv run python scripts/pip_audit_lock.py
"""

import subprocess
import sys
import tempfile
from datetime import UTC, date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Avisos conhecidos aceitos por tempo limitado: id do aviso -> (motivo, válido até).
# Cada um precisa de motivo e de data. Passada a data, o aviso volta a derrubar a
# auditoria e alguém reavalia (já saiu a correção? o código ainda não alcança?).
ACCEPTED: dict[str, tuple[str, date]] = {
    "CVE-2026-137940": (
        "pillow (vem do pdfplumber): ImageMath com TIFF forjado. O código só extrai texto de "
        "PDF: não usa ImageMath, to_image nem TIFF. Sem versão "
        "corrigida em 2026-12-27 (a última é a 13.0.0).",
        date(2027, 1, 21),
    ),
}


def active_ignores(today: date) -> list[str]:
    """Os avisos aceitos que ainda estão no prazo, em ordem."""
    return sorted(vuln for vuln, (_reason, until) in ACCEPTED.items() if today <= until)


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
        today = datetime.now(tz=UTC).date()
        for vuln in active_ignores(today):
            reason, until = ACCEPTED[vuln]
            print(f"Aviso aceito até {until:%d/%m/%Y}: {vuln}. {reason}")
            audit += ["--ignore-vuln", vuln]
        return subprocess.run(audit, cwd=ROOT, check=False).returncode


if __name__ == "__main__":
    sys.exit(main())
