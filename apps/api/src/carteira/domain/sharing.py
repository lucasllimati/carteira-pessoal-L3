"""Visão da família: limites e a forma curta do e-mail que vai para a auditoria."""

MAX_SHARES = 10  # quantos acessos uma pessoa pode manter dados ao mesmo tempo
MAX_GRANTS_PER_DAY = 10  # acessos dados em 24 horas, contando os já retirados
MAX_VIEWS_PER_DAY = 500  # aberturas somadas dos acessos dados, em 24 horas
MAX_VIEWS_PER_SHARE = 100  # de um acesso só: uma pessoa não gasta o teto das outras
MAX_FINANCE_MONTHS = 12  # o mês atual e os 11 antes dele: é o que o dono aceita mostrar
_SHOWN = 2


def mask_email(email: str) -> str:
    """ "ana.maria@example.com" → "an***@example.com": dá para reconhecer sem repetir."""
    local, at, domain = email.partition("@")
    if not at:
        return "***"
    shown = local[:_SHOWN] if len(local) > _SHOWN else local[:1]
    return f"{shown}***@{domain}"
