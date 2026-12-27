"""O backup que a API faz sozinha uma vez por dia, com a pasta e a chave configuradas.

Usa as regras do comando `admin backup` e do botão da Administração (cifra, assinatura,
retenção e segunda cópia). Um de cada vez no processo (`RUNNING`, a mesma trava do botão).
Desligar e ligar o app não repete: quem decide é a data do arquivo mais novo da pasta.
"""

from collections.abc import Callable
from datetime import datetime, timedelta
from threading import Lock

EVERY = timedelta(hours=20)  # menos que um dia: ligar o computador mais cedo não pula o dia
RUNNING = Lock()


def is_due(last: datetime | None, now: datetime) -> bool:
    return last is None or now - last >= EVERY


def run_if_due(last: datetime | None, now: datetime, backup: Callable[[], object]) -> bool:
    """Faz o backup se passou da hora e nenhum outro está rodando. Diz se fez."""
    if not is_due(last, now) or not RUNNING.acquire(blocking=False):
        return False
    try:
        backup()
    finally:
        RUNNING.release()
    return True
