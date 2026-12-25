"""De qual aparelho veio o login, em poucas palavras ("Chrome no Windows").

Só rótulos de uma lista fixa: o `User-Agent` inteiro identifica demais e é texto que quem
chama escolhe, então nunca é guardado nem mostrado. É um apoio para a pessoa reconhecer os
próprios aparelhos, não uma prova (o cabeçalho pode ser forjado).
"""

# A ordem importa: o Edge e o Opera também dizem "Chrome", e o Chrome também diz "Safari".
_BROWSERS = (
    ("Edg", "Edge"),
    ("OPR/", "Opera"),
    ("SamsungBrowser/", "Samsung Internet"),
    ("Firefox/", "Firefox"),
    ("FxiOS/", "Firefox"),
    ("CriOS/", "Chrome"),
    ("Chrome/", "Chrome"),
    ("Safari/", "Safari"),
)
_SYSTEMS = (
    ("iPhone", "iPhone"),
    ("iPad", "iPad"),
    ("Android", "Android"),
    ("Windows", "Windows"),
    ("Macintosh", "Mac"),
    ("CrOS", "ChromeOS"),
    ("Linux", "Linux"),
)


def _first(user_agent: str, options: tuple[tuple[str, str], ...]) -> str | None:
    return next((label for mark, label in options if mark in user_agent), None)


def describe(user_agent: str | None) -> str | None:
    """ "Chrome no Windows", só o que der para saber, ou `None`."""
    if not user_agent:
        return None
    browser, system = _first(user_agent, _BROWSERS), _first(user_agent, _SYSTEMS)
    if browser and system:
        return f"{browser} no {system}"
    return browser or system
