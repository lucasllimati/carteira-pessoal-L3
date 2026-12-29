"""Subcategorias prontas: a organização que o app sugere, para a pessoa criar o que quiser.

Cada uma pode ter palavras que a reconhecem no nome de quem recebeu ("BARBEARIA" em Cabeleireiro
e barbeiro). As palavras só valem dentro da categoria: nunca trocam a categoria de ninguém.
"""

import re
from dataclasses import dataclass
from typing import NamedTuple

from carteira.domain.finance.categories import BROKER_CATEGORY, LOAN_CATEGORY, CategoryKind
from carteira.domain.finance.guess import payee
from carteira.domain.finance.nature import Nature


@dataclass(frozen=True, slots=True)
class Starter:
    kind: CategoryKind
    category: str
    name: str
    words: re.Pattern[str] | None = None
    nature: Nature | None = None  # nulo = a da categoria
    is_fixed: bool = False


class _Item(NamedTuple):
    name: str
    words: str = ""
    nature: Nature | None = None
    is_fixed: bool = False


_LIFE, _BASE, _FEES = Nature.LIFESTYLE, Nature.ESSENTIAL, Nature.FEES

# (nome, palavras, natureza se for diferente da categoria, gasto fixo). A ordem decide: do mais
# específico para o mais geral.
_EXPENSES: dict[str, tuple[_Item, ...]] = {
    "Moradia": (
        _Item("Aluguel", "ALUGUEL|QUINTOANDAR|IMOBILIARIA", is_fixed=True),
        _Item("Condomínio", "CONDOMINIO", is_fixed=True),
        _Item("Financiamento", "FINANCIAMENTO|HABITACIONAL", is_fixed=True),
        _Item("Manutenção e reforma", r"LEROY|TELHANORTE|MATERIAIS|MATERIAL DE CONSTRUCAO|TINTAS"),
        _Item("Móveis e eletros", r"MOVEIS|MOBLY|TOK ?STOK|COLCHOES", _LIFE),
        _Item("Faxina e serviços", "FAXINA|DIARISTA|LIMPEZA"),
    ),
    "Contas da casa": (
        _Item(
            "Luz",
            "ENEL|CPFL|CEMIG|COPEL|LIGHT|NEOENERGIA|EQUATORIAL|ENERGISA|ENERGIA",
            is_fixed=True,
        ),
        _Item("Água", "SABESP|SANEPAR|COPASA|CEDAE|SANEAMENTO", is_fixed=True),
        _Item("Gás", "COMGAS|ULTRAGAZ|LIQUIGAS"),
        _Item(
            "Internet e celular", r"VIVO|CLARO|TIM|TELECOM\w*|TELEFONICA|INTERNET", is_fixed=True
        ),
    ),
    "Alimentação": (
        _Item("Delivery", "IFOOD|RAPPI"),
        _Item("Padaria e café", "PADARIA|PANIFICADORA|CONFEITARIA|CAFETERIA|STARBUCKS"),
        _Item(
            "Lanches e doces",
            "LANCHONETE|HAMBURGUERIA|BURGER|MCDONALDS|MC DONALDS|SUBWAY|SORVETERIA|ACAI|PASTELARIA",
        ),
        _Item("Restaurante", "RESTAURANTE|PIZZARIA|CHURRASCARIA|SUSHI"),
        _Item("Bar", "BAR E|BAR"),
    ),
    "Mercado": (
        _Item("Feira e hortifruti", "HORTIFRUTI|SACOLAO|FEIRA"),
        _Item("Açougue", "ACOUGUE|CASA DE CARNES"),
        _Item("Atacado", "ATACADAO|ATACADISTA|ASSAI|SAMS CLUB"),
        _Item(
            "Supermercado", r"SUPERMERCADOS?|HIPERMERCADO|CARREFOUR|PAO DE ACUCAR|EXTRA|DIA BRASIL"
        ),
    ),
    "Transporte": (
        _Item("Aplicativo e táxi", r"UBER|99 ?APP|99 ?POP|99 ?TAXI|CABIFY"),
        _Item("Combustível", r"AUTO ?POSTO|POSTO|COMBUSTIVE(?:L|IS)|IPIRANGA|SHELL"),
        _Item("Estacionamento e pedágio", "ESTACIONAMENTO|SEM PARAR|CONECTCAR|VELOE|PEDAGIO"),
        _Item("Ônibus e metrô", "METRO|CPTM|BILHETE UNICO"),
        _Item("Manutenção do veículo", r"OFICINA|LAVA ?RAPIDO|AUTO ?PECAS|PNEUS"),
        _Item("Financiamento do veículo", "", is_fixed=True),
    ),
    "Saúde": (
        _Item("Farmácia", "DROGARIA|DROGASIL|DROGA RAIA|RAIA|FARMACIA|PAGUE MENOS"),
        _Item("Plano de saúde", "UNIMED|AMIL|HAPVIDA", is_fixed=True),
        _Item("Dentista", r"ODONTO\w*|DENTISTA"),
        _Item("Terapia", r"PSICOLOG\w*|FISIOTERAPIA|TERAPIA"),
        _Item("Exames", "LABORATORIO|DIAGNOSTICOS"),
        _Item("Consultas", "CLINICA|HOSPITAL|MEDICO"),
        _Item("Óculos e lentes", "OTICA|OTICAS"),
    ),
    "Cuidados pessoais": (
        _Item("Cabeleireiro e barbeiro", r"BARBE(?:ARIA|IRO|IRA)|SALAO|CABELEIREIR\w*"),
        _Item("Unhas e estética", "MANICURE|ESTETICA|ESMALTERIA|DEPILACAO", _LIFE),
        _Item("Academia e esporte", r"ACADEMIA|SMART ?FIT|BLUEFIT|CROSSFIT|PILATES", is_fixed=True),
        _Item("Perfume e maquiagem", "BOTICARIO|SEPHORA|PERFUMARIA|NATURA|AVON", _LIFE),
        _Item("Higiene", "HIGIENE"),
    ),
    "Educação": (
        _Item("Escola e faculdade", "ESCOLA|COLEGIO|FACULDADE|UNIVERSIDADE", is_fixed=True),
        _Item("Cursos", "CURSOS?|UDEMY|ALURA"),
        _Item("Livros e material", "LIVRARIA|PAPELARIA"),
        _Item("Idiomas", "IDIOMAS|INGLES|WIZARD|CCAA"),
    ),
    "Lazer": (
        _Item("Cinema, shows e eventos", r"CINEMA|CINEMARK|INGRESSO\w*|SYMPLA|EVENTIM|TEATRO"),
        _Item("Jogos", r"STEAM\w*|PLAYSTATION|XBOX|NINTENDO"),
        _Item("Festas e saídas", ""),
        _Item("Hobbies", ""),
    ),
    "Compras": (
        _Item("Roupas e calçados", "RENNER|RIACHUELO|C&A|SHEIN|ZARA|CALCADOS|NETSHOES"),
        _Item("Eletrônicos", "KABUM|FAST SHOP|SAMSUNG"),
        _Item("Casa e decoração", "CAMICADO|CASAS BAHIA|HAVAN"),
        _Item(
            "Compras pela internet",
            r"MERCADO ?LIVRE|MERCADOLIVRE|AMAZON(?! PRIME)|SHOPEE|ALIEXPRESS|MAGALU",
        ),
    ),
    "Assinaturas": (
        _Item(
            "Vídeo e música",
            "NETFLIX|SPOTIFY|AMAZON PRIME|PRIME VIDEO|DISNEY|HBO|GLOBOPLAY|YOUTUBE|DEEZER",
            is_fixed=True,
        ),
        _Item(
            "Aplicativos e nuvem",
            "ICLOUD|APPLE COM|GOOGLE ONE|OPENAI|CHATGPT|MICROSOFT|ADOBE|CANVA",
            is_fixed=True,
        ),
        _Item("Clubes e revistas", "", is_fixed=True),
    ),
    "Viagem": (
        _Item("Passagens", "LATAM|GOL LINHAS|AZUL LINHAS|123 ?MILHAS|CLICKBUS|BUSER"),
        _Item("Hospedagem", "AIRBNB|BOOKING|HOTEL|POUSADA"),
        _Item("Passeios", ""),
        _Item("Comida na viagem", ""),
        _Item("Transporte na viagem", "LOCALIZA|MOVIDA|UNIDAS"),
    ),
    "Pets": (
        _Item("Veterinário", r"VETERINARI\w*"),
        _Item("Ração e produtos", r"PETZ|COBASI|RACAO|RACOES"),
        _Item("Banho e tosa", "BANHO|TOSA"),
    ),
    "Presentes e doações": (
        _Item("Presentes", ""),
        _Item("Doações", "DOACAO|DOACOES"),
        _Item("Igreja e dízimo", "IGREJA|DIZIMO|PAROQUIA"),
        _Item("Ajuda à família", ""),
    ),
    "Impostos e taxas": (
        _Item("IPVA e licenciamento", "IPVA|LICENCIAMENTO|DETRAN"),
        _Item("IPTU", "IPTU"),
        _Item("Imposto de renda", "DARF|RECEITA FEDERAL"),
        _Item("Tarifas do banco", "TARIFA|IOF"),
        _Item("Anuidade do cartão", "ANUIDADE"),
        _Item("Multas", "MULTAS?"),
        _Item("Juros", "JUROS|ENCARGOS"),
    ),
    "Seguros": (
        _Item("Seguro do carro", "", is_fixed=True),
        _Item("Seguro de vida", "SEGURO DE VIDA", is_fixed=True),
        _Item("Seguro da casa", "SEGURO RESIDENCIAL", is_fixed=True),
        _Item("Seguro do celular", "", is_fixed=True),
    ),
    # Categorias que não vêm de início: só entram se a pessoa escolher.
    "Filhos": (
        _Item("Escola e creche", "CRECHE|BERCARIO", _BASE, is_fixed=True),
        _Item("Roupas e brinquedos", "RI HAPPY|BRINQUEDOS", _BASE),
        _Item("Atividades", "", _BASE),
        _Item("Mesada", "", _BASE, is_fixed=True),
        _Item("Pensão alimentícia", "", _BASE, is_fixed=True),
    ),
    "Dívidas e empréstimos": (
        _Item("Empréstimo", "EMPRESTIMO", _FEES, is_fixed=True),
        _Item("Consórcio", "CONSORCIO", _FEES, is_fixed=True),
        _Item("Acordos e atrasados", "SERASA|ACORDO", _FEES),
    ),
    "Trabalho": (
        _Item("Contador", "CONTABILIDADE|CONTADOR", Nature.GROWTH, is_fixed=True),
        _Item("Ferramentas e equipamentos", "", Nature.GROWTH),
        _Item("Impostos da empresa", "SIMPLES NACIONAL", _FEES),
        _Item("Transporte e refeição do trabalho", "", _BASE),
    ),
    "Custos de investimentos": (
        _Item("Corretagem e custódia", "CORRETAGEM|CUSTODIA|EMOLUMENTOS", _FEES),
        _Item("Taxa do aluguel de ações", "BTC", _FEES),
        _Item("Câmbio e remessa", "CAMBIO|REMESSA|IOF", _FEES),
        _Item("Análises e relatórios", "", Nature.GROWTH),
        _Item("Custos do imóvel alugado", "", _FEES),
        _Item("Juros da corretora", "JUROS|MULTA", _FEES),
    ),
    BROKER_CATEGORY: (
        _Item("Subscrição", "SUBSCRICAO"),
        _Item("Compra e venda de ativos", ""),
        _Item("Dinheiro que entrou ou saiu", ""),
    ),
    LOAN_CATEGORY: (_Item("Devolvi o que peguei"),),
}
_INCOMES: dict[str, tuple[_Item, ...]] = {
    "Salário": (
        _Item("Adiantamento", "ADIANTAMENTO"),
        _Item("Horas extras", ""),
        _Item("Vale e benefícios", ""),
    ),
    "Freelas e serviços": (
        _Item("Projetos", ""),
        _Item("Aulas", ""),
        _Item("Comissões", "COMISSAO"),
    ),
    "13º, férias e bônus": (
        _Item("13º salário", ""),
        _Item("Férias", "FERIAS"),
        _Item("Bônus e PLR", "PLR"),
    ),
    "Rendimentos": (
        _Item("Rendimentos de FII", r"RENDIMENTOS? (?:DE CLIENTES? )?[A-Z]{4}11"),
        _Item("Dividendos", "DIVIDENDOS?"),
        _Item("JCP", r"JCP|JUROS (?:S/|SOBRE)(?: O)? ?CAPITAL"),
        _Item("Aluguel de ações", "BTC"),
        _Item("Reembolso de ação alugada", "REEMBOLSO DE EVENTO"),
        _Item("Renda fixa e Tesouro", "TESOURO|CDB|LCI|LCA|DEBENTURES?"),
        _Item("Proventos do exterior", ""),
        _Item("Conta e caixinha", "RENDIMENTOS?"),
        _Item("Juros recebidos", "JUROS"),
    ),
    "Aluguéis recebidos": (
        _Item("Temporada", "AIRBNB|BOOKING"),
        _Item("Imóvel residencial", ""),
        _Item("Imóvel comercial", ""),
        _Item("Garagem e outros", ""),
    ),
    "Venda de bens": (_Item("Veículo", ""), _Item("Coisas usadas", "OLX|ENJOEI")),
    "Aposentadoria e pensão": (_Item("INSS", "INSS"), _Item("Pensão", "PENSAO")),
    BROKER_CATEGORY: (
        _Item("Compra e venda de ativos", ""),
        _Item("Dinheiro que entrou ou saiu", ""),
        _Item("Amortização e resgate", "AMORTIZACAO|RESGATE"),
    ),
    LOAN_CATEGORY: (_Item("De uma pessoa"), _Item("De banco ou financeira", "EMPRESTIMO")),
}


def _starter(kind: CategoryKind, category: str, item: _Item) -> Starter:
    words = rf"(?<![A-Z0-9])(?:{item.words})(?![A-Z0-9])" if item.words else None
    return Starter(
        kind=kind,
        category=category,
        name=item.name,
        words=re.compile(words) if words else None,
        nature=item.nature,
        is_fixed=item.is_fixed,
    )


STARTERS: tuple[Starter, ...] = tuple(
    _starter(kind, category, item)
    for kind, groups in ((CategoryKind.EXPENSE, _EXPENSES), (CategoryKind.INCOME, _INCOMES))
    for category, items in groups.items()
    for item in items
)


def by_words(kind: CategoryKind, category: str, text: str) -> str | None:
    """O nome da subcategoria que o texto (já normalizado) lembra, dentro da categoria."""
    name = payee(text)
    return next(
        (
            item.name
            for item in STARTERS
            if item.kind is kind
            and item.category == category
            and item.words is not None
            and item.words.search(name)
        ),
        None,
    )
