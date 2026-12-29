"""Quando usar cada categoria e subcategoria: o texto da tela e de `docs/categorias.md`.

Toda categoria padrão ou pronta tem o seu; os testes falham se faltar um. As que a pessoa criou
com outro nome ficam sem texto.
"""

from typing import NamedTuple

from carteira.domain.finance.categories import (
    BROKER_CATEGORY,
    LOAN_CATEGORY,
    OWED_CATEGORY,
    REIMBURSED_CATEGORY,
    CategoryKind,
)
from carteira.domain.finance.text import normalize


class Help(NamedTuple):
    use: str
    subcategories: dict[str, str]


_EXPENSES: dict[str, Help] = {
    "Moradia": Help(
        "O custo de morar: aluguel que você paga, condomínio, financiamento e reparos.",
        {
            "Aluguel": "O aluguel da casa onde você mora. O que você recebe é Aluguéis recebidos.",
            "Condomínio": "A taxa do prédio ou do conjunto.",
            "Financiamento": "A parcela do imóvel financiado.",
            "Manutenção e reforma": "Material, pedreiro, encanador, pintura.",
            "Móveis e eletros": "Sofá, cama, geladeira, fogão.",
            "Faxina e serviços": "Diarista, jardineiro, dedetização.",
        },
    ),
    "Contas da casa": Help(
        "As contas que chegam todo mês para a casa funcionar.",
        {
            "Luz": "Conta de energia.",
            "Água": "Conta de água e esgoto.",
            "Gás": "Gás encanado ou botijão.",
            "Internet e celular": "Internet, telefone, TV e recarga.",
        },
    ),
    "Alimentação": Help(
        "Comida pronta: o que você come fora ou pede. A compra para cozinhar é Mercado.",
        {
            "Delivery": "Pedido por aplicativo ou telefone.",
            "Padaria e café": "Padaria, café da manhã, cafeteria.",
            "Lanches e doces": "Lanchonete, hambúrguer, sorvete, açaí.",
            "Restaurante": "Almoço ou jantar fora.",
            "Bar": "Bar e bebidas fora de casa.",
        },
    ),
    "Mercado": Help(
        "Comida e limpeza para casa, inclusive a compra pequena, como uma batata.",
        {
            "Feira e hortifruti": "Frutas, verduras e legumes.",
            "Açougue": "Carnes e peixes.",
            "Atacado": "A compra grande no atacadista.",
            "Supermercado": "A compra normal do mercado.",
        },
    ),
    "Transporte": Help(
        "O que você gasta para se locomover no dia a dia. Em viagem, use Viagem.",
        {
            "Aplicativo e táxi": "Uber, 99, táxi.",
            "Combustível": "Gasolina, etanol, diesel, recarga elétrica.",
            "Estacionamento e pedágio": "Estacionamento, zona azul, tag e pedágio.",
            "Ônibus e metrô": "Passagem e recarga do cartão de transporte.",
            "Manutenção do veículo": "Oficina, pneus, óleo, lavagem.",
            "Financiamento do veículo": "A parcela do carro ou da moto.",
        },
    ),
    "Saúde": Help(
        "Remédio, consulta, exame e plano.",
        {
            "Farmácia": "Remédio e o que você compra na farmácia.",
            "Plano de saúde": "Mensalidade e coparticipação.",
            "Dentista": "Consulta, aparelho, tratamento.",
            "Terapia": "Psicólogo, fisioterapia e afins.",
            "Exames": "Laboratório e imagem.",
            "Consultas": "Médico, clínica e hospital.",
            "Óculos e lentes": "Armação, lentes e lentes de contato.",
        },
    ),
    "Cuidados pessoais": Help(
        "Aparência, higiene e exercício.",
        {
            "Cabeleireiro e barbeiro": "Corte, barba, coloração.",
            "Unhas e estética": "Manicure, depilação, estética.",
            "Academia e esporte": "Mensalidade, personal, aula de esporte.",
            "Perfume e maquiagem": "Perfume, maquiagem, cosmético.",
            "Higiene": "Sabonete, xampu, fralda, absorvente.",
        },
    ),
    "Educação": Help(
        "O que você paga para aprender.",
        {
            "Escola e faculdade": "Mensalidade e matrícula.",
            "Cursos": "Curso livre, online ou de carreira.",
            "Livros e material": "Livro, apostila, papelaria.",
            "Idiomas": "Curso ou aula de idioma.",
        },
    ),
    "Lazer": Help(
        "Diversão. Se é cobrada todo mês, use Assinaturas; se é viagem, use Viagem.",
        {
            "Cinema, shows e eventos": "Ingresso de cinema, show, teatro, jogo.",
            "Jogos": "Jogo de videogame, computador ou celular.",
            "Festas e saídas": "Festa, balada, churrasco.",
            "Hobbies": "Material e aula do seu hobby.",
        },
    ),
    "Compras": Help(
        "Coisas que você compra e guarda, quando não há categoria melhor.",
        {
            "Roupas e calçados": "Roupa, sapato, bolsa, acessório.",
            "Eletrônicos": "Celular, computador, fone.",
            "Casa e decoração": "Utensílio, cama e banho, enfeite.",
            "Compras pela internet": "Compra em site quando você não quer detalhar o que foi.",
        },
    ),
    "Assinaturas": Help(
        "O que é cobrado sozinho, todo mês ou todo ano, até você cancelar.",
        {
            "Vídeo e música": "Streaming de filme, série e música.",
            "Aplicativos e nuvem": "Aplicativo, armazenamento, inteligência artificial.",
            "Clubes e revistas": "Clube de livro, vinho, jornal, revista.",
        },
    ),
    "Viagem": Help(
        "Tudo de uma viagem junto, para saber quanto ela custou.",
        {
            "Passagens": "Avião, ônibus, trem.",
            "Hospedagem": "Hotel, pousada, casa alugada.",
            "Passeios": "Ingresso, guia, excursão.",
            "Comida na viagem": "Restaurante e mercado durante a viagem.",
            "Transporte na viagem": "Aluguel de carro, táxi, metrô de lá.",
        },
    ),
    "Pets": Help(
        "O custo do seu animal.",
        {
            "Veterinário": "Consulta, vacina, cirurgia, remédio.",
            "Ração e produtos": "Ração, areia, brinquedo.",
            "Banho e tosa": "Banho, tosa, hotel.",
        },
    ),
    "Presentes e doações": Help(
        "Dinheiro ou coisa que você deu e não espera de volta.",
        {
            "Presentes": "Aniversário, casamento, Natal.",
            "Doações": "Causa, instituição, vaquinha.",
            "Igreja e dízimo": "Dízimo e oferta.",
            "Ajuda à família": "Dinheiro dado a parente. Se ele vai devolver, use A receber.",
        },
    ),
    "Impostos e taxas": Help(
        "O que você paga ao governo e as tarifas do banco e do cartão.",
        {
            "IPVA e licenciamento": "IPVA, licenciamento, documento do veículo.",
            "IPTU": "O imposto do imóvel.",
            "Imposto de renda": "DARF e parcela do IR, inclusive o da venda de ações e FIIs.",
            "Tarifas do banco": "Pacote de serviços, saque, IOF.",
            "Anuidade do cartão": "Anuidade, mesmo parcelada.",
            "Multas": "Multa de trânsito e outras.",
            "Juros": "Juros de atraso, do cartão e do cheque especial.",
        },
    ),
    "Seguros": Help(
        "Seguro que você paga. O plano de saúde fica em Saúde.",
        {
            "Seguro do carro": "Carro ou moto.",
            "Seguro de vida": "Vida e acidentes pessoais.",
            "Seguro da casa": "Residencial ou do inquilino.",
            "Seguro do celular": "Aparelho e proteção de compra.",
        },
    ),
    OWED_CATEGORY: Help(
        "Um gasto que é 100% de outra pessoa e que ela vai devolver, sem dizer quem é. Prefira "
        "Paguei por alguém ou dividi, no lançamento: guarda o nome e lembra de cobrar.",
        {},
    ),
    "Outros": Help("Só o que não cabe em nenhuma. Se crescer, crie uma categoria.", {}),
    "Filhos": Help(
        "O que é dos filhos, para ver o custo separado do seu.",
        {
            "Escola e creche": "Mensalidade, matrícula, transporte escolar.",
            "Roupas e brinquedos": "Roupa, brinquedo, enxoval.",
            "Atividades": "Esporte, música, passeio.",
            "Mesada": "O dinheiro que você dá a eles.",
            "Pensão alimentícia": "A pensão que você paga.",
        },
    ),
    "Dívidas e empréstimos": Help(
        "A parcela de um empréstimo de banco ou financeira. Se alguém comprou algo para você, "
        "use a categoria da compra e marque Paguei o que eu devia.",
        {
            "Empréstimo": "A parcela do empréstimo pessoal ou consignado.",
            "Consórcio": "A parcela do consórcio.",
            "Acordos e atrasados": "Acordo e renegociação de dívida atrasada.",
        },
    ),
    "Trabalho": Help(
        "O que você gasta para trabalhar, com ou sem empresa.",
        {
            "Contador": "Contabilidade e abertura de empresa.",
            "Ferramentas e equipamentos": "Programa, computador, material de trabalho.",
            "Impostos da empresa": "DAS, Simples Nacional, taxas da empresa.",
            "Transporte e refeição do trabalho": "Quando não é reembolsado.",
        },
    ),
    "Custos de investimentos": Help(
        "O que você paga para investir e que não compra nada. O dinheiro investido não é gasto.",
        {
            "Corretagem e custódia": "Taxa cobrada à parte, na conta. A que já veio na nota de "
            "corretagem entra no custo do ativo: não lance de novo.",
            "Taxa do aluguel de ações": "Quando você é quem pega a ação alugada e paga por ela.",
            "Câmbio e remessa": "Tarifa e IOF para mandar dinheiro para investir fora.",
            "Análises e relatórios": "Assinatura de casa de análise, planilha, ferramenta.",
            "Custos do imóvel alugado": "Administradora, reparo e taxa do imóvel que você aluga "
            "para alguém.",
            "Juros da corretora": "Saldo negativo, multa e conta margem.",
        },
    ),
    BROKER_CATEGORY: Help(
        "Dinheiro que anda dentro da corretora. Não conta como gasto.",
        {
            "Compra e venda de ativos": "O pagamento das compras de ações, FIIs e outros.",
            "Dinheiro que entrou ou saiu": "O que você tirou da corretora para a sua conta.",
            "Subscrição": "O que você pagou para receber novas cotas ou ações: é investimento. "
            "Registre também a compra em Compras e vendas.",
        },
    ),
    LOAN_CATEGORY: Help(
        "Quando você devolve o dinheiro que alguém te emprestou. Não conta como gasto.",
        {"Devolvi o que peguei": "Só o valor emprestado. Os juros são Impostos e taxas."},
    ),
}

_INCOMES: dict[str, Help] = {
    "Salário": Help(
        "O salário que cai do emprego.",
        {
            "Adiantamento": "O vale do meio do mês.",
            "Horas extras": "Quando vêm separadas.",
            "Vale e benefícios": "Alimentação, transporte ou auxílio pagos em dinheiro.",
        },
    ),
    "Pró-labore": Help("O que a sua empresa paga pelo seu trabalho nela.", {}),
    "Lucros e dividendos da empresa": Help(
        "O lucro que você tira da sua própria empresa. Dividendo de ação é Rendimentos.", {}
    ),
    "Freelas e serviços": Help(
        "Trabalho por fora do salário.",
        {
            "Projetos": "Trabalho fechado, com começo e fim.",
            "Aulas": "Aula particular, curso, mentoria.",
            "Comissões": "Comissão de venda ou indicação.",
        },
    ),
    "13º, férias e bônus": Help(
        "O que não vem todo mês, para não inflar o seu salário.",
        {
            "13º salário": "As duas parcelas.",
            "Férias": "O adicional de férias.",
            "Bônus e PLR": "Bônus, prêmio e participação nos lucros.",
        },
    ),
    "Rendimentos": Help(
        "O que os seus investimentos pagam. Conta quando cai na corretora, não quando você saca.",
        {
            "Rendimentos de FII": "O que o fundo imobiliário paga por cota.",
            "Dividendos": "A parte do lucro que a ação paga.",
            "JCP": "Juros sobre capital próprio, já sem o imposto.",
            "Aluguel de ações": "O que você ganha por deixar a ação ou cota alugada.",
            "Reembolso de ação alugada": "O provento que veio de quem está com a sua ação.",
            "Renda fixa e Tesouro": "Só os juros do CDB, LCI ou Tesouro. O valor investido que "
            "volta não é renda.",
            "Proventos do exterior": "Dividendo de ação, ETF ou REIT de fora.",
            "Conta e caixinha": "O rendimento da conta ou da caixinha.",
            "Juros recebidos": "Outros juros a seu favor.",
        },
    ),
    "Aluguéis recebidos": Help(
        "O aluguel de um imóvel seu. Aluguel de ações é Rendimentos.",
        {
            "Imóvel residencial": "Casa ou apartamento.",
            "Imóvel comercial": "Sala, loja, galpão.",
            "Temporada": "Airbnb e aluguel por dia.",
            "Garagem e outros": "Vaga, terreno, equipamento.",
        },
    ),
    "Venda de bens": Help(
        "Dinheiro de algo seu que você vendeu. Venda de ações e FIIs é Movimento da corretora.",
        {
            "Veículo": "Carro ou moto.",
            "Coisas usadas": "Roupa, móvel, eletrônico.",
        },
    ),
    "Presentes recebidos": Help("Dinheiro que você ganhou e não vai devolver.", {}),
    "Dívidas recebidas": Help(
        "Alguém pagou o que te devia e você nunca lançou o empréstimo no app. Se está em A "
        "receber ou o gasto está lançado, ligue ao gasto: aí não conta como renda.",
        {},
    ),
    "Restituição de IR": Help("A devolução do Imposto de Renda.", {}),
    "Cashback e prêmios": Help("Cashback, pontos trocados por dinheiro, sorteio.", {}),
    REIMBURSED_CATEGORY: Help(
        "Um dinheiro que voltou e que você ainda não ligou ao gasto. Ligue assim que puder: "
        "enquanto fica aqui, conta como renda.",
        {},
    ),
    "Outras receitas": Help("Só o que não cabe em nenhuma outra.", {}),
    "Aposentadoria e pensão": Help(
        "Benefício mensal.",
        {
            "INSS": "Aposentadoria, auxílio ou BPC.",
            "Pensão": "Pensão por morte ou alimentícia que você recebe.",
        },
    ),
    BROKER_CATEGORY: Help(
        "Dinheiro que anda dentro da corretora. Não conta como renda.",
        {
            "Compra e venda de ativos": "O valor que entrou de uma venda, inclusive de direitos "
            "de subscrição.",
            "Dinheiro que entrou ou saiu": "O que você mandou da sua conta para a corretora.",
            "Amortização e resgate": "O fundo ou título devolveu parte do que você investiu.",
        },
    ),
    LOAN_CATEGORY: Help(
        "Dinheiro que você pegou emprestado e vai devolver. Não conta como renda.",
        {
            "De uma pessoa": "Parente ou amigo.",
            "De banco ou financeira": "O valor que caiu. As parcelas são Dívidas e empréstimos.",
        },
    ),
}

GUIDE: dict[CategoryKind, dict[str, Help]] = {
    CategoryKind.EXPENSE: _EXPENSES,
    CategoryKind.INCOME: _INCOMES,
}
_USES = {
    (kind, normalize(name)): (
        found.use,
        {normalize(sub): text for sub, text in found.subcategories.items()},
    )
    for kind, groups in GUIDE.items()
    for name, found in groups.items()
}


def category_help(kind: CategoryKind, name: str) -> str | None:
    """Quando usar; `None` na que a pessoa criou com outro nome."""
    found = _USES.get((kind, normalize(name)))
    return found[0] if found else None


def subcategory_help(kind: CategoryKind, category: str, name: str) -> str | None:
    found = _USES.get((kind, normalize(category)))
    return found[1].get(normalize(name)) if found else None
