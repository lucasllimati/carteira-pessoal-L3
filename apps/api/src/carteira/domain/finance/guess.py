"""A categoria que um lançamento parece ter: sugestão para a pessoa confirmar.

- **Costume:** outro lançamento com o mesmo texto (sem os números) já tem categoria.
- **Sempre:** o costume que nunca mudou, com duas escolhas ou mais. Só esse o app aplica sozinho,
  com a marca "automático" (`application/finance/automatic.py`).
- **Palavra:** o nome de quem recebeu ou pagou traz uma palavra conhecida ("farmácia").

Só o nome é olhado: o texto do Pix também traz o banco ("MERCADO PAGO"), que não diz nada da
compra. Pessoa comum não tem palavra conhecida, e aí o app não chuta.
"""

import re
from collections import Counter, defaultdict
from collections.abc import Iterable
from decimal import Decimal
from typing import Literal

from carteira.domain.finance.categories import CategoryKind

type Source = Literal["history", "word"]

_PREFIX = re.compile(
    r"^(?:TRANSFERENCIA (?:RECEBIDA|ENVIADA)(?: PELO PIX)?|PAGAMENTO DE BOLETO EFETUADO"
    r"|PIX (?:RECEBIDO|ENVIADO)|COMPRA NO (?:DEBITO|CREDITO)) ?- "
)

MIN_ALWAYS = 2
# "PIX ENVIADO" sem o nome serve para qualquer um: não prova costume nenhum.
GENERIC_WORDS = frozenset(
    re.findall(
        r"\w+",
        "A AO BANCARIA BOLETO CARTAO COM COMPRA CONTA CREDITO DA DE DEBITO DO DOC EFETUADA EFETUADO"
        " EM ENVIADA ENVIADO LANCAMENTO NA NO PAGAMENTO PAGO PARCELA PELO PIX POR QR CODE RECEBIDA"
        " RECEBIDO SAQUE TED TRANSFERENCIA TRANSF VIA",
    )
)

_E, _I = CategoryKind.EXPENSE, CategoryKind.INCOME
# A ordem decide: do mais específico para o mais geral ("MERCADO LIVRE" antes de "MERCADO").
_WORDS: tuple[tuple[CategoryKind, str, str], ...] = (
    (_E, "Compras", r"MERCADO ?LIVRE|MERCADOLIVRE|AMAZON(?! PRIME)|SHOPEE|SHEIN|ALIEXPRESS|MAGALU|"
     r"MAGAZINE LUIZA|CASAS BAHIA|AMERICANAS|RENNER|RIACHUELO|C&A|HAVAN|LEROY|KABUM"),
    (_E, "Assinaturas", r"NETFLIX|SPOTIFY|AMAZON PRIME|PRIME VIDEO|DISNEY|HBO|GLOBOPLAY|YOUTUBE|"
     r"DEEZER|ICLOUD|APPLE COM|GOOGLE ONE|OPENAI|CHATGPT|MICROSOFT|ADOBE|CANVA"),
    (_E, "Alimentação", r"IFOOD|RAPPI|RESTAURANTE|LANCHONETE|PIZZARIA|HAMBURGUERIA|PADARIA|"
     r"PANIFICADORA|CONFEITARIA|SORVETERIA|CHURRASCARIA|CAFETERIA|ACAI|SUSHI|BURGER|MCDONALDS|"
     r"MC DONALDS|SUBWAY|STARBUCKS|BAR E|PASTELARIA"),
    (_E, "Transporte", r"UBER|99 ?APP|99 ?POP|99 ?TAXI|CABIFY|POSTO|COMBUSTIVE(?:L|IS)|IPIRANGA|"
     r"SHELL|ESTACIONAMENTO|SEM PARAR|CONECTCAR|VELOE|PEDAGIO|METRO|CPTM|BILHETE UNICO|"
     r"AUTO ?POSTO|OFICINA|LAVA ?RAPIDO"),
    (_E, "Saúde", r"DROGARIA|DROGASIL|DROGA RAIA|RAIA|FARMACIA|PAGUE MENOS|HOSPITAL|CLINICA|"
     r"LABORATORIO|ODONTO\w*|DENTISTA|UNIMED|AMIL|HAPVIDA|PSICOLOG\w*|FISIOTERAPIA"),
    (_E, "Cuidados pessoais", r"BARBE(?:ARIA|IRO|IRA)|SALAO|CABELEIREIR\w*|MANICURE|ESTETICA|"
     r"ACADEMIA|SMART ?FIT|BLUEFIT|BOTICARIO|SEPHORA|PERFUMARIA"),
    (_E, "Seguros", r"SEGURADORA|SEGUROS?|PORTO SEGURO|AZUL SEGUROS"),
    (_E, "Pets", r"PET ?SHOP|PETZ|COBASI|VETERINARI\w*"),
    (_E, "Educação", r"ESCOLA|COLEGIO|FACULDADE|UNIVERSIDADE|CURSOS?|UDEMY|ALURA|LIVRARIA"),
    (_E, "Viagem", r"AIRBNB|BOOKING|DECOLAR|HOTEL|POUSADA|LATAM|GOL LINHAS|AZUL LINHAS|123 ?MILHAS|"
     r"CLICKBUS|BUSER"),
    (_E, "Lazer", r"CINEMA|CINEMARK|INGRESSO\w*|SYMPLA|EVENTIM|TEATRO|STEAM\w*|PLAYSTATION|XBOX"),
    (_E, "Impostos e taxas", r"RECEITA FEDERAL|SECRETARIA DA FAZENDA|SEFAZ|DETRAN|PREFEITURA|"
     r"DARF|IPVA|IPTU|LICENCIAMENTO|TARIFA|ANUIDADE|IOF"),
    (_E, "Contas da casa", r"ENEL|CPFL|CEMIG|COPEL|LIGHT|NEOENERGIA|EQUATORIAL|ENERGISA|SABESP|"
     r"SANEPAR|COPASA|CEDAE|COMGAS|ULTRAGAZ|LIQUIGAS|VIVO|CLARO|TIM|TELECOM\w*|TELEFONICA|"
     r"INTERNET|ENERGIA|SANEAMENTO"),
    (_E, "Moradia", r"ALUGUEL|CONDOMINIO|IMOBILIARIA|QUINTOANDAR"),
    (_E, "Mercado", r"SUPERMERCADOS?|HIPERMERCADO|MERCADO|MERCEARIA|HORTIFRUTI|SACOLAO|ACOUGUE|"
     r"ATACADAO|ATACADISTA|ASSAI|CARREFOUR|PAO DE ACUCAR|EXTRA|FEIRA|SAMS CLUB|DIA BRASIL"),
    (_I, "Salário", r"SALARIO|FOLHA DE PAGAMENTO|PROVENTOS DE SALARIO"),
    (_I, "Pró-labore", r"PRO ?-? ?LABORE"),
    (_I, "Restituição de IR", r"RESTITUICAO"),
    (_I, "Cashback e prêmios", r"CASHBACK"),
    (_I, "Rendimentos", r"RENDIMENTOS?|JUROS SOBRE"),
)  # fmt: skip
_KNOWN = tuple(
    (kind, name, re.compile(rf"(?<![A-Z0-9])(?:{words})(?![A-Z0-9])"))
    for kind, name, words in _WORDS
)
# Só destas uma sugestão pode criar a categoria que falta.
KNOWN_NAMES = frozenset((kind, name) for kind, name, _ in _WORDS)


def payee(text: str) -> str:
    """Quem recebeu ou pagou (`text` já normalizado); sem o formato conhecido, o texto todo."""
    short = _PREFIX.sub("", text)
    return text if short == text else short.split(" - ")[0]


def _side(amount: Decimal) -> CategoryKind:
    return CategoryKind.EXPENSE if amount < 0 else CategoryKind.INCOME


def by_word(text: str, amount: Decimal) -> str | None:
    """O nome da categoria pela palavra conhecida."""
    name = payee(text)
    return next(
        (label for kind, label, words in _KNOWN if kind is _side(amount) and words.search(name)),
        None,
    )


class History[T]:
    """A categoria que cada texto costuma ter, por sentido (entrada ou saída)."""

    def __init__(self, seen: Iterable[tuple[str, Decimal, T]]) -> None:
        """`seen`: (texto sem números, valor, categoria), do mais antigo para o mais novo."""
        self._counts: dict[tuple[str, CategoryKind], Counter[T]] = defaultdict(Counter)
        self._last: dict[tuple[str, CategoryKind], T] = {}
        for text, amount, category in seen:
            key = (text, _side(amount))
            self._counts[key][category] += 1
            self._last[key] = category

    def always(self, text: str, amount: Decimal) -> T | None:
        """A única usada até hoje, pelo menos duas vezes, num texto que diz de quem é."""
        counts = self._counts.get((text, _side(amount)))
        if not counts or len(counts) > 1 or set(re.findall(r"[A-Z0-9]+", text)) <= GENERIC_WORDS:
            return None
        [(category, times)] = counts.items()
        return category if times >= MIN_ALWAYS else None

    def pick(self, text: str, amount: Decimal) -> T | None:
        """A mais usada; no empate, a última escolhida."""
        key = (text, _side(amount))
        counts = self._counts.get(key)
        if not text or not counts:
            return None
        last = self._last[key]
        return max(counts, key=lambda category: (counts[category], category == last))
