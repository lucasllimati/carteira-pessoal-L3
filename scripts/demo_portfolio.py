"""Monta uma carteira de demonstração antiga e variada para testar o app à mão.

Pessoa sintética com quase oito anos de histórico (2019-2026): ações (com unit, ganho,
prejuízo, day trade, bonificação e desdobramento), FIIs, ETFs (inclusive de renda fixa),
BDRs, stocks (inclusive estrangeiras listadas nos EUA), ETFs no exterior, REITs,
cripto em dólar (BTC-USD, ETH-USD) e por ETF na B3, Tesouro, CDB, LCI, fundo, reserva
de emergência, proventos por cota com data com, preços teto, cadastro dos ativos
(setor, segmento, gestora), metas, objetivo, acompanhamento e um pouco de Finanças.
Nada aqui é dado real.

Só roda contra o próprio computador (127.0.0.1 ou localhost), de preferência o ambiente
de QA (`bash .claude/skills/qa-browser/scripts/qa.sh db|build|api|web`):

    uv run python scripts/demo_portfolio.py                 # web de QA em :3029
    uv run python scripts/demo_portfolio.py --base http://127.0.0.1:3000

Leva uns 10 minutos: a API aceita até 120 alterações por minuto por sessão, e o
script espera quando chega no limite. Depois, entre com o e-mail e a senha impressos
no fim. Rodar de novo com o mesmo e-mail
recusa (a carteira já existe); use `--email` para criar outra pessoa.

Na sua própria conta, como uma carteira a mais (a principal e as outras ficam intactas):

    uv run python scripts/demo_portfolio.py --minha-conta --email voce@exemplo.com \
        --base http://localhost:3000

A senha (e o código de seis dígitos, se a verificação em duas etapas estiver ligada) é
digitada no terminal, sem aparecer. O script cria a carteira "Carteira de demonstração"
e grava nela só o que é por carteira (ADR 0009): negociações, eventos, proventos,
renda fixa e outros, preço teto e metas por classe. O que é da pessoa (reserva, metas
de patrimônio e renda, objetivos, acompanhamento e Finanças) fica de fora, para não
mexer nos seus dados.

Para refazer uma carteira de demonstração que você já editou, use `--sobrescrever`: as
suas compras, vendas e eventos ficam exatamente como estão hoje, os proventos por cota
são refeitos em cima deles e entram os ativos da demonstração que ela ainda não tem. O
script lê a carteira atual, monta uma nova com nome provisório e só no fim apaga a
antiga (senha; com 2FA, um código novo) e dá à nova o mesmo nome. Se algo falhar no
meio, a antiga continua lá. Proventos e investimentos por valor da antiga não são
copiados: são refeitos pelo script.

A exceção pedida: o cadastro dos ativos (setor, segmento, gestora) e a classe Cripto de
BTC-USD e ETH-USD, que valem para a pessoa toda, só vão para os ativos sem nada
cadastrado; o que você já preencheu fica. Para apagar tudo depois, exclua a carteira em
"Gerenciar carteiras" (o cadastro preenchido continua).
"""

from __future__ import annotations

import argparse
import getpass
import json
import sys
import time
import urllib.error
import urllib.request
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from typing import Any
from urllib.parse import urlparse

PASSWORD = "senha de demonstracao longa"  # noqa: S105 - pessoa sintética de demonstração
HEADERS = {"X-Carteira-Client": "web", "Content-Type": "application/json"}
LOCAL = {"127.0.0.1", "localhost", "::1"}
TODAY = date(2026, 12, 13)
CENT = Decimal("0.01")
SATURDAY = 5  # date.weekday(): sábado e domingo não são dia útil

# (data, código, compra/venda, quantidade, preço, moeda). Fees fixas por moeda.
TRADES: list[tuple[str, str, str, str, str, str]] = [
    # Ações: aportes desde 2019, com venda com lucro, venda com prejuízo e day trade.
    ("2019-03-12", "ITSA4", "buy", "500", "13.20", "BRL"),
    ("2019-03-12", "BBAS3", "buy", "100", "48.90", "BRL"),
    ("2019-08-07", "WEGE3", "buy", "80", "22.40", "BRL"),
    ("2019-11-20", "TAEE11", "buy", "120", "30.10", "BRL"),
    ("2020-03-18", "PETR4", "buy", "300", "14.80", "BRL"),
    ("2020-03-18", "VALE3", "buy", "100", "38.50", "BRL"),
    ("2020-06-10", "MGLU3", "buy", "200", "21.30", "BRL"),
    ("2020-11-04", "EGIE3", "buy", "60", "42.00", "BRL"),
    ("2021-02-09", "BBSE3", "buy", "150", "33.70", "BRL"),
    ("2021-05-12", "ABEV3", "buy", "300", "17.80", "BRL"),
    ("2021-08-18", "B3SA3", "buy", "200", "16.90", "BRL"),
    ("2022-01-19", "MGLU3", "buy", "300", "6.10", "BRL"),
    ("2022-06-15", "PETR4", "sell", "150", "29.40", "BRL"),
    ("2022-09-14", "ITSA4", "buy", "300", "8.90", "BRL"),
    ("2023-03-08", "MGLU3", "sell", "500", "3.20", "BRL"),
    ("2023-07-12", "BBAS3", "buy", "60", "47.50", "BRL"),
    ("2024-02-07", "WEGE3", "buy", "40", "36.80", "BRL"),
    ("2024-04-10", "PETR4", "buy", "100", "41.20", "BRL"),
    ("2024-04-10", "PETR4", "sell", "100", "42.05", "BRL"),
    ("2024-09-11", "VALE3", "sell", "50", "61.30", "BRL"),
    ("2025-03-12", "ITSA4", "buy", "200", "9.90", "BRL"),
    ("2025-10-08", "EGIE3", "buy", "40", "40.10", "BRL"),
    ("2026-05-13", "BBSE3", "sell", "50", "36.90", "BRL"),
    ("2026-11-11", "B3SA3", "buy", "100", "13.40", "BRL"),
    # FIIs (e um Fiagro), com venda.
    ("2019-05-15", "HGLG11", "buy", "20", "158.00", "BRL"),
    ("2019-05-15", "KNRI11", "buy", "25", "151.00", "BRL"),
    ("2020-04-14", "MXRF11", "buy", "1000", "9.80", "BRL"),
    ("2020-09-16", "XPML11", "buy", "40", "102.00", "BRL"),
    ("2021-03-17", "VISC11", "buy", "40", "108.00", "BRL"),
    ("2022-05-18", "BTLG11", "buy", "30", "97.50", "BRL"),
    ("2022-10-19", "HGRU11", "buy", "25", "118.00", "BRL"),
    ("2023-06-14", "KNCA11", "buy", "60", "92.00", "BRL"),
    ("2024-08-14", "VISC11", "sell", "15", "116.30", "BRL"),
    ("2025-06-11", "MXRF11", "buy", "500", "9.45", "BRL"),
    ("2026-09-16", "HGLG11", "buy", "10", "156.00", "BRL"),
    # Mais FIIs: papel, lajes, renda urbana e Fiagro.
    ("2020-02-12", "KNCR11", "buy", "40", "104.00", "BRL"),
    ("2021-10-13", "CPTS11", "buy", "300", "9.60", "BRL"),
    ("2022-07-13", "RECR11", "buy", "30", "98.00", "BRL"),
    ("2021-09-15", "HGRE11", "buy", "20", "132.00", "BRL"),
    ("2023-04-12", "ALZR11", "buy", "40", "112.00", "BRL"),
    ("2024-05-15", "VGIA11", "buy", "200", "9.40", "BRL"),
    ("2025-11-12", "KNCR11", "buy", "20", "100.50", "BRL"),
    # Mais ações.
    ("2021-11-10", "CMIG4", "buy", "200", "13.80", "BRL"),
    ("2023-10-11", "SAPR11", "buy", "100", "21.40", "BRL"),
    # ETFs da B3 (ações e renda fixa).
    ("2019-10-09", "BOVA11", "buy", "30", "100.50", "BRL"),
    ("2020-08-12", "IVVB11", "buy", "40", "185.00", "BRL"),
    ("2021-07-14", "SMAL11", "buy", "50", "135.00", "BRL"),
    ("2023-11-08", "IMAB11", "buy", "60", "86.00", "BRL"),
    ("2025-01-15", "IVVB11", "buy", "15", "330.00", "BRL"),
    # Cripto pela B3 (ETFs).
    ("2021-12-08", "HASH11", "buy", "50", "62.00", "BRL"),
    ("2024-02-14", "QBTC11", "buy", "40", "21.50", "BRL"),
    # BDRs.
    ("2021-04-14", "AAPL34", "buy", "100", "64.00", "BRL"),
    ("2022-03-16", "MSFT34", "buy", "60", "78.50", "BRL"),
    ("2023-09-13", "AMZO34", "buy", "120", "42.30", "BRL"),
    # Exterior em dólar: stocks, ETFs e REITs.
    ("2020-10-06", "AAPL", "buy", "15", "113.20", "USD"),
    ("2021-06-08", "MSFT", "buy", "8", "253.50", "USD"),
    ("2023-02-07", "NVDA", "buy", "20", "22.40", "USD"),
    ("2025-07-08", "NVDA", "sell", "8", "158.00", "USD"),
    ("2021-01-12", "VOO", "buy", "6", "347.00", "USD"),
    ("2024-03-12", "SCHD", "buy", "40", "77.80", "USD"),
    ("2022-02-08", "O", "buy", "30", "64.50", "USD"),
    ("2023-05-09", "AMT", "buy", "6", "199.00", "USD"),
    ("2021-09-14", "PLD", "buy", "10", "131.00", "USD"),
    ("2024-06-11", "VICI", "buy", "40", "28.70", "USD"),
    ("2022-11-08", "AMZN", "buy", "12", "90.10", "USD"),
    ("2023-08-08", "GOOGL", "buy", "10", "131.40", "USD"),
    ("2020-05-12", "KO", "buy", "25", "45.20", "USD"),
    ("2021-03-09", "JNJ", "buy", "8", "158.00", "USD"),
    ("2026-02-10", "KO", "sell", "10", "71.30", "USD"),
    ("2022-10-11", "TSM", "buy", "15", "64.80", "USD"),
    ("2023-01-10", "ASML", "buy", "3", "590.00", "USD"),
    ("2024-01-09", "NU", "buy", "120", "8.40", "USD"),
    ("2021-02-09", "QQQ", "buy", "5", "330.00", "USD"),
    ("2023-03-14", "VT", "buy", "15", "88.50", "USD"),
    # Cripto em dólar (a classe vira Cripto no fim).
    ("2020-11-10", "BTC-USD", "buy", "0.05", "15300.00", "USD"),
    ("2022-06-21", "BTC-USD", "buy", "0.03", "20500.00", "USD"),
    ("2021-05-25", "ETH-USD", "buy", "0.8", "2600.00", "USD"),
    ("2024-03-12", "ETH-USD", "sell", "0.3", "3950.00", "USD"),
]

CRYPTO = ("BTC-USD", "ETH-USD")  # sem classe própria automática: viram Cripto

# Cadastro completo, com os nomes que o preenchimento automático traz (consultados em
# 17/12/2026): B3 nas ações, Yahoo em BDRs, stocks e REITs, a lista do app em FIIs, ETFs e
# cripto, e gestora e administrador dos fundos pela CVM. Completa só o que falta em cada
# ativo: o que a pessoa já escreveu fica.
PROFILES: dict[str, dict[str, str]] = {
    "ITSA4": {
        "sector": "Financeiro",
        "segment": "Holdings Diversificadas",
    },
    "BBAS3": {
        "sector": "Financeiro",
        "segment": "Bancos",
    },
    "WEGE3": {
        "sector": "Bens Industriais",
        "segment": "Motores, Compressores e Outros",
    },
    "TAEE11": {
        "sector": "Utilidade Pública",
        "segment": "Energia Elétrica",
    },
    "PETR4": {
        "sector": "Petróleo, Gás e Biocombustíveis",
        "segment": "Exploração, Refino e Distribuição",
    },
    "VALE3": {
        "sector": "Materiais Básicos",
        "segment": "Minerais Metálicos",
    },
    "MGLU3": {
        "sector": "Consumo Cíclico",
        "segment": "Eletrodomésticos",
    },
    "EGIE3": {
        "sector": "Utilidade Pública",
        "segment": "Energia Elétrica",
    },
    "BBSE3": {
        "sector": "Financeiro",
        "segment": "Seguradoras",
    },
    "ABEV3": {
        "sector": "Consumo não Cíclico",
        "segment": "Cervejas e Refrigerantes",
    },
    "B3SA3": {
        "sector": "Financeiro",
        "segment": "Serviços Financeiros Diversos",
    },
    "CMIG4": {
        "sector": "Utilidade Pública",
        "segment": "Energia Elétrica",
    },
    "SAPR11": {
        "sector": "Utilidade Pública",
        "segment": "Água e Saneamento",
    },
    "HGLG11": {
        "sector": "Tijolo",
        "segment": "Logística",
        "manager": "Patria Investimentos Ltda",
        "administrator": "Genial Investimentos Corretora de Valores Mobiliários S.A.",
    },
    "KNRI11": {
        "sector": "Tijolo",
        "segment": "Híbrido",
        "manager": "Kinea Investimentos Ltda.",
        "administrator": "Intrag DTVM Ltda.",
    },
    "MXRF11": {
        "sector": "Papel",
        "segment": "Recebíveis (CRI)",
        "manager": "XP Vista Asset Management Ltda.",
        "administrator": "BTG Pactual Serviços Financeiros S/A DTVM",
    },
    "XPML11": {
        "sector": "Tijolo",
        "segment": "Shoppings",
        "manager": "XP Vista Asset Management Ltda.",
        "administrator": "XP Investimentos CCTVM S.A.",
    },
    "VISC11": {
        "sector": "Tijolo",
        "segment": "Shoppings",
        "manager": "Vinci Real Estate Gestora de Recursos Ltda",
        "administrator": "Apex Group Distribuidora de Títulos e Valores Mobiliários S.A.",
    },
    "BTLG11": {
        "sector": "Tijolo",
        "segment": "Logística",
        "manager": "BTG Pactual Gestora de Recursos Ltda",
        "administrator": "BTG Pactual Serviços Financeiros S/A DTVM",
    },
    "HGRU11": {
        "sector": "Tijolo",
        "segment": "Renda urbana",
        "manager": "Patria Investimentos Ltda",
        "administrator": "Genial Investimentos Corretora de Valores Mobiliários S.A.",
    },
    "KNCA11": {
        "sector": "Fiagro",
        "segment": "Recebíveis do agro (CRA)",
        "manager": "Kinea Investimentos Ltda.",
        "administrator": "Intrag DTVM Ltda.",
    },
    "KNCR11": {
        "sector": "Papel",
        "segment": "Recebíveis (CRI)",
        "manager": "Kinea Investimentos Ltda.",
        "administrator": "Intrag DTVM Ltda.",
    },
    "CPTS11": {
        "sector": "Papel",
        "segment": "Recebíveis (CRI)",
        "manager": "Capitânia Invest S/A",
        "administrator": "BTG Pactual Serviços Financeiros S/A DTVM",
    },
    "RECR11": {
        "sector": "Papel",
        "segment": "Recebíveis (CRI)",
        "manager": "Apex Group Distribuidora de Títulos e Valores Mobiliários S.A.",
        "administrator": "Apex Group Distribuidora de Títulos e Valores Mobiliários S.A.",
    },
    "HGRE11": {
        "sector": "Tijolo",
        "segment": "Lajes corporativas",
        "manager": "Patria Investimentos Ltda",
        "administrator": "Genial Investimentos Corretora de Valores Mobiliários S.A.",
    },
    "ALZR11": {
        "sector": "Tijolo",
        "segment": "Híbrido",
        "manager": "Alianza Gestão de Recursos Ltda",
        "administrator": "BTG Pactual Serviços Financeiros S/A DTVM",
    },
    "VGIA11": {
        "sector": "Fiagro",
        "segment": "Recebíveis do agro (CRA)",
        "manager": "Valora Imobiliário e Infraestrutura Ltda.",
        "administrator": "BTG Pactual Serviços Financeiros S/A DTVM",
    },
    "BOVA11": {
        "sector": "Ações Brasil",
        "segment": "Ibovespa",
        "manager": "Blackrock Brasil Gestora de Investimentos Ltda",
        "administrator": "Banco BNP Paribas Brasil S/A",
    },
    "IVVB11": {
        "sector": "Ações Estados Unidos",
        "segment": "S&P 500",
        "manager": "Blackrock Brasil Gestora de Investimentos Ltda",
        "administrator": "Banco BNP Paribas Brasil S/A",
        "region": "internacional",
    },
    "SMAL11": {
        "sector": "Ações Brasil",
        "segment": "Small caps",
        "manager": "Blackrock Brasil Gestora de Investimentos Ltda",
        "administrator": "Banco BNP Paribas Brasil S/A",
    },
    "IMAB11": {
        "sector": "Renda fixa",
        "segment": "IMA-B (Tesouro IPCA+)",
        "manager": "Itau Unibanco Asset Management Ltda",
        "administrator": "Itau Unibanco S.A.",
    },
    "HASH11": {
        "sector": "Criptoativos",
        "segment": "Cesta de criptoativos",
        "manager": "Hashdex Gestora de Recursos Ltda",
        "administrator": "Genial Investimentos Corretora de Valores Mobiliários S.A.",
    },
    "QBTC11": {
        "sector": "Criptoativos",
        "segment": "Bitcoin",
        "manager": "QR Asset Gestora de Recursos Ltda.",
        "administrator": "Vortx Distribuidora de Titulos e Valores Mobiliarios Ltda.",
    },
    "AAPL34": {
        "sector": "Tecnologia da Informação",
        "segment": "Eletrônicos de Consumo",
    },
    "MSFT34": {
        "sector": "Tecnologia da Informação",
        "segment": "Programas e Serviços",
    },
    "AMZO34": {
        "sector": "Consumo Cíclico",
        "segment": "Comércio Eletrônico",
    },
    "AAPL": {
        "sector": "Tecnologia da Informação",
        "segment": "Eletrônicos de Consumo",
    },
    "MSFT": {
        "sector": "Tecnologia da Informação",
        "segment": "Programas e Serviços",
    },
    "NVDA": {
        "sector": "Tecnologia da Informação",
        "segment": "Semicondutores",
    },
    "AMZN": {
        "sector": "Consumo Cíclico",
        "segment": "Comércio Eletrônico",
    },
    "GOOGL": {
        "sector": "Comunicações",
        "segment": "Internet",
    },
    "KO": {
        "sector": "Consumo não Cíclico",
        "segment": "Bebidas não Alcoólicas",
    },
    "JNJ": {
        "sector": "Saúde",
        "segment": "Medicamentos",
    },
    "TSM": {
        "sector": "Tecnologia da Informação",
        "segment": "Semicondutores",
    },
    "ASML": {
        "sector": "Tecnologia da Informação",
        "segment": "Equipamentos para Semicondutores",
    },
    "NU": {
        "sector": "Financeiro",
        "segment": "Bancos",
    },
    "VOO": {
        "sector": "Ações Estados Unidos",
        "segment": "S&P 500",
        "manager": "Vanguard",
    },
    "SCHD": {
        "sector": "Ações Estados Unidos",
        "segment": "Dividendos",
        "manager": "Charles Schwab",
    },
    "QQQ": {
        "sector": "Ações Estados Unidos",
        "segment": "Nasdaq-100",
        "manager": "Invesco",
    },
    "VT": {
        "sector": "Ações globais",
        "segment": "Mundo",
        "manager": "Vanguard",
    },
    "O": {
        "sector": "Imobiliário",
        "segment": "Varejo",
    },
    "AMT": {
        "sector": "Imobiliário",
        "segment": "Infraestrutura e Torres",
    },
    "PLD": {
        "sector": "Imobiliário",
        "segment": "Logística",
    },
    "VICI": {
        "sector": "Imobiliário",
        "segment": "Diversificado",
    },
    "BTC-USD": {
        "sector": "Criptoativos",
        "segment": "Bitcoin",
    },
    "ETH-USD": {
        "sector": "Criptoativos",
        "segment": "Ethereum",
    },
}

# Eventos societários (quantidade recebida).
EVENTS: list[dict[str, str]] = [
    {
        "event_date": "2023-12-20",
        "ticker": "ITSA4",
        "kind": "bonus",
        "quantity": "80",
        "unit_cost": "9.40",
    },
    {"event_date": "2021-04-20", "ticker": "WEGE3", "kind": "split", "quantity": "80"},
]

# Proventos por cota: (código, tipo, valor por cota, meses do ano, moeda).
INCOME_RULES = [
    ("HGLG11", "rendimento", "1.10", range(1, 13), "BRL"),
    ("KNRI11", "rendimento", "0.95", range(1, 13), "BRL"),
    ("MXRF11", "rendimento", "0.09", range(1, 13), "BRL"),
    ("XPML11", "rendimento", "0.82", range(1, 13), "BRL"),
    ("VISC11", "rendimento", "0.78", range(1, 13), "BRL"),
    ("BTLG11", "rendimento", "0.76", range(1, 13), "BRL"),
    ("HGRU11", "rendimento", "0.85", range(1, 13), "BRL"),
    ("KNCA11", "rendimento", "1.05", range(1, 13), "BRL"),
    ("KNCR11", "rendimento", "1.00", range(1, 13), "BRL"),
    ("CPTS11", "rendimento", "0.08", range(1, 13), "BRL"),
    ("RECR11", "rendimento", "0.92", range(1, 13), "BRL"),
    ("HGRE11", "rendimento", "0.60", range(1, 13), "BRL"),
    ("ALZR11", "rendimento", "0.75", range(1, 13), "BRL"),
    ("VGIA11", "rendimento", "0.12", range(1, 13), "BRL"),
    ("CMIG4", "dividendo", "0.70", (6, 12), "BRL"),
    ("SAPR11", "jcp", "0.45", (6, 12), "BRL"),
    ("ITSA4", "jcp", "0.02", range(1, 13), "BRL"),
    ("ITSA4", "dividendo", "0.15", (3, 8), "BRL"),
    ("BBAS3", "dividendo", "0.55", (3, 6, 9, 12), "BRL"),
    ("BBAS3", "jcp", "0.40", (3, 9), "BRL"),
    ("TAEE11", "dividendo", "1.20", (5, 8, 11), "BRL"),
    ("PETR4", "dividendo", "1.10", (2, 5, 8, 11), "BRL"),
    ("VALE3", "dividendo", "2.10", (3, 9), "BRL"),
    ("EGIE3", "dividendo", "0.90", (4, 10), "BRL"),
    ("BBSE3", "dividendo", "1.60", (2, 8), "BRL"),
    ("WEGE3", "jcp", "0.12", (3, 6, 9, 12), "BRL"),
    ("ABEV3", "dividendo", "0.25", (1, 12), "BRL"),
    ("AAPL", "dividendo", "0.24", (2, 5, 8, 11), "USD"),
    ("MSFT", "dividendo", "0.75", (3, 6, 9, 12), "USD"),
    ("SCHD", "dividendo", "0.65", (3, 6, 9, 12), "USD"),
    ("VOO", "dividendo", "1.70", (3, 6, 9, 12), "USD"),
    ("O", "dividendo", "0.26", range(1, 13), "USD"),
    ("AMT", "dividendo", "1.60", (1, 4, 7, 10), "USD"),
    ("PLD", "dividendo", "0.87", (3, 6, 9, 12), "USD"),
    ("VICI", "dividendo", "0.40", (1, 4, 7, 10), "USD"),
    ("KO", "dividendo", "0.46", (4, 7, 10, 12), "USD"),
    ("JNJ", "dividendo", "1.19", (3, 6, 9, 12), "USD"),
    ("TSM", "dividendo", "0.45", (1, 4, 7, 10), "USD"),
    ("ASML", "dividendo", "1.50", (2, 5, 8, 11), "USD"),
    ("QQQ", "dividendo", "0.60", (3, 6, 9, 12), "USD"),
    ("VT", "dividendo", "0.55", (3, 6, 9, 12), "USD"),
]

CEILINGS = {
    "ITSA4": "11.50",
    "BBAS3": "30.00",
    "TAEE11": "38.00",
    "WEGE3": "40.00",
    "PETR4": "35.00",
    "EGIE3": "45.00",
    "BBSE3": "38.00",
    "HGLG11": "165.00",
    "MXRF11": "10.20",
    "KNRI11": "150.00",
    "XPML11": "110.00",
    "BTLG11": "105.00",
    "KNCR11": "106.00",
    "CPTS11": "8.80",
    "CMIG4": "12.50",
    "SAPR11": "26.00",
}

HOLDINGS: list[dict[str, Any]] = [
    {
        "name": "Tesouro Selic 2029",
        "asset_class": "tesouro",
        "maturity_date": "2029-03-01",
        "treasury": {"bond": "selic", "quantity": "1.50"},
        "first_entry": {"entry_date": "2020-02-10", "kind": "deposit", "amount": "15000.00"},
    },
    {
        "name": "Tesouro IPCA+ 2035",
        "asset_class": "tesouro",
        "maturity_date": "2035-05-15",
        "indexer": {"kind": "ipca", "rate": "5.80"},
        "first_entry": {"entry_date": "2021-09-14", "kind": "deposit", "amount": "10000.00"},
    },
    {
        "name": "CDB Banco Exemplo 110% CDI",
        "asset_class": "renda_fixa",
        "institution": "Banco Exemplo",
        "maturity_date": "2027-02-20",
        "indexer": {"kind": "cdi", "rate": "110"},
        "rate_label": "110% do CDI",
        "first_entry": {"entry_date": "2024-02-20", "kind": "deposit", "amount": "20000.00"},
    },
    {
        "name": "LCI Exemplo 95% CDI",
        "asset_class": "renda_fixa",
        "institution": "Banco Exemplo",
        "maturity_date": "2027-01-10",
        "indexer": {"kind": "cdi", "rate": "95"},
        "rate_label": "95% do CDI",
        "first_entry": {"entry_date": "2025-01-10", "kind": "deposit", "amount": "8000.00"},
    },
    {
        "name": "Fundo Multimercado Exemplo",
        "asset_class": "fundos",
        "first_entry": {"entry_date": "2022-04-05", "kind": "deposit", "amount": "6000.00"},
    },
    {
        "name": "Bitcoin",
        "asset_class": "cripto",
        "first_entry": {"entry_date": "2021-11-03", "kind": "deposit", "amount": "3000.00"},
    },
    {
        "name": "Conta remunerada (reserva)",
        "asset_class": "caixa",
        "is_emergency_reserve": True,
        "first_entry": {"entry_date": "2019-01-05", "kind": "deposit", "amount": "18000.00"},
    },
    {
        "name": "Saldo na corretora americana",
        "asset_class": "caixa",
        "currency": "USD",
        "first_entry": {"entry_date": "2021-01-05", "kind": "deposit", "amount": "350.00"},
    },
]

# Movimento depois do primeiro: (nome do investimento, data, tipo, valor).
ENTRIES = [
    ("Fundo Multimercado Exemplo", "2023-04-05", "balance", "6420.00"),
    ("Fundo Multimercado Exemplo", "2024-04-05", "balance", "6890.00"),
    ("Fundo Multimercado Exemplo", "2025-04-05", "balance", "6610.00"),
    ("Fundo Multimercado Exemplo", "2026-11-28", "balance", "7340.00"),
    ("Bitcoin", "2022-06-30", "balance", "1400.00"),
    ("Bitcoin", "2024-03-31", "balance", "6900.00"),
    ("Bitcoin", "2026-11-28", "balance", "9800.00"),
    ("Conta remunerada (reserva)", "2023-06-01", "deposit", "4000.00"),
    ("Conta remunerada (reserva)", "2026-11-30", "balance", "27150.00"),
    ("Saldo na corretora americana", "2026-11-30", "balance", "412.30"),
]


REFUSED = object()  # a API recusou (422) e quem chamou aceita seguir


class RateLimitedError(Exception):
    """A API pediu para esperar (429)."""


class Api:
    """Cliente mínimo da API pelo proxy do web, com o cookie de sessão guardado à mão."""

    def __init__(self, base: str) -> None:
        self.base = base.rstrip("/") + "/api"
        self.cookies: dict[str, str] = {}
        self.portfolio: str | None = None  # carteira ativa (header da ADR 0009)

    def call(self, method: str, path: str, data: object = None, *, refused_ok: bool = False) -> Any:  # noqa: ANN401 - JSON da API
        """Chama a API; no limite de alterações por minuto (429), espera e tenta de novo.
        Com `refused_ok`, uma recusa de validação (422) devolve `REFUSED` em vez de parar."""
        for _ in range(5):
            try:
                return self._call(method, path, data, refused_ok=refused_ok)
            except RateLimitedError:
                print("  limite de alterações por minuto: esperando 61 s...")
                time.sleep(61)
        raise SystemExit(f"{method} {path}: continua no limite depois de 5 tentativas")

    def _call(self, method: str, path: str, data: object, *, refused_ok: bool) -> Any:  # noqa: ANN401 - JSON da API
        body = None if data is None else json.dumps(data).encode()
        headers = dict(HEADERS)
        if self.portfolio:
            headers["X-Carteira-Portfolio"] = self.portfolio
        if self.cookies:
            headers["Cookie"] = "; ".join(f"{k}={v}" for k, v in self.cookies.items())
        request = urllib.request.Request(  # noqa: S310 - só loopback, conferido em main()
            self.base + path, data=body, method=method, headers=headers
        )
        try:
            with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310
                for raw in response.headers.get_all("Set-Cookie") or []:
                    name, _, rest = raw.partition("=")
                    self.cookies[name.strip()] = rest.split(";", 1)[0]
                text = response.read().decode()
        except urllib.error.HTTPError as error:
            if error.code == 429:  # noqa: PLR2004 - "Too Many Requests"
                raise RateLimitedError from None
            if error.code == 422 and refused_ok:  # noqa: PLR2004 - recusa de validação
                return REFUSED
            detail = error.read().decode()[:200]
            raise SystemExit(f"{method} {path}: {error.code} {detail}") from None
        except urllib.error.URLError as error:
            raise SystemExit(
                f"Sem resposta em {self.base}: o app está ligado (API e web)? ({error.reason})"
            ) from None
        return json.loads(text) if text else None


def script_trades() -> list[dict[str, str]]:
    """As negociações da demonstração no formato da API (taxa fixa por moeda)."""
    return [
        {
            "trade_date": when,
            "ticker": ticker,
            "side": side,
            "quantity": quantity,
            "unit_price": price,
            "fees": "4.90" if currency == "BRL" else "0.00",
            "currency": currency,
        }
        for when, ticker, side, quantity, price, currency in TRADES
    ]


def held_on(
    ticker: str, day: date, trades: list[dict[str, str]], events: list[dict[str, str]]
) -> Decimal:
    """Quantidade do ativo no fim do dia (compras, vendas e eventos até a data). Só para
    não pedir provento sem cotas; quem decide a quantidade é a API."""
    total = Decimal(0)
    for trade in trades:
        if trade["ticker"] == ticker and date.fromisoformat(trade["trade_date"]) <= day:
            quantity = Decimal(trade["quantity"])
            total += quantity if trade["side"] == "buy" else -quantity
    for event in events:
        if event["ticker"] == ticker and date.fromisoformat(event["event_date"]) <= day:
            quantity = Decimal(event["quantity"])
            total += -quantity if event["kind"] == "reverse_split" else quantity
    return total


def ex_date_for(pay: date) -> date:
    """Data com fictícia: último dia útil (seg. a sex.) do mês anterior ao pagamento."""
    day = pay.replace(day=1) - timedelta(days=1)
    while day.weekday() >= SATURDAY:
        day -= timedelta(days=1)
    return day


def income_events(
    trades: list[dict[str, str]], events: list[dict[str, str]]
) -> list[dict[str, str]]:
    """Proventos por cota (ADR 0023): a API acha a quantidade na data com e o total, e
    os refaz se você corrigir uma compra antiga. Só onde havia cotas na data com."""
    out: list[dict[str, str]] = []
    for ticker, kind, per_unit, months, currency in INCOME_RULES:
        for year in range(2019, 2027):
            for month in months:
                pay = date(year, month, 15)
                if pay > TODAY.replace(day=28):
                    continue
                ex_date = ex_date_for(pay)
                quantity = held_on(ticker, ex_date, trades, events)
                if quantity <= 0 or (quantity * Decimal(per_unit)).quantize(CENT) <= 0:
                    continue
                out.append(
                    {
                        "pay_date": pay.isoformat(),
                        "ex_date": ex_date.isoformat(),
                        "ticker": ticker,
                        "kind": kind,
                        "per_share": per_unit,
                        "currency": currency,
                    }
                )
    return out


FIELDS = ("sector", "segment", "manager", "administrator")


def completed(current: dict[str, Any], wanted: dict[str, str]) -> dict[str, Any] | None:
    """O cadastro atual com os campos vazios completados; `None` se nada muda."""
    item: dict[str, Any] = {k: current.get(k) or wanted.get(k) for k in FIELDS}
    auto = current.get("region_auto", True)
    item["region"] = wanted.get("region") if auto else current.get("region")
    changed = any(item[k] != current.get(k) for k in FIELDS) or (auto and item["region"])
    return {"ticker": current["ticker"], **item} if changed else None


def assets(api: Api) -> None:
    """Cripto em dólar vira Cripto e o cadastro completa só o que falta em cada ativo."""
    profiles = api.call("GET", "/assets/profiles")
    current = {item["ticker"]: item for item in profiles} if isinstance(profiles, list) else {}
    for ticker in CRYPTO:
        if current.get(ticker, {}).get("asset_class") == "stocks":  # a automática do dólar
            api.call("PUT", f"/assets/{ticker}", {"asset_class": "cripto"})
    items = [
        item
        for ticker, fields in PROFILES.items()
        if ticker in current and (item := completed(current[ticker], fields))
    ]
    if items:
        api.call("PUT", "/assets/profiles", {"items": items})
    print(f"cadastro: {len(items)} ativos completados, {len(PROFILES) - len(items)} já completos")


def finance(api: Api) -> None:
    account = api.call(
        "POST",
        "/finance/accounts",
        {
            "name": "Conta corrente",
            "institution": "inter",
            "opening_date": "2026-09-01",
            "opening_balance": "5200.00",
        },
    )
    account_id = account["id"] if isinstance(account, dict) else account
    lines: dict[str, list[tuple[str, str, str]]] = defaultdict(list)
    for month in ("2026-09", "2026-10", "2026-11", "2026-12"):
        lines[month] += [
            ("01", "7800.00", "Salário"),
            ("03", "-2100.00", "Aluguel"),
            ("06", "-640.25", "Supermercado"),
            ("10", "-119.90", "Internet e celular"),
            ("14", "-230.00", "Farmácia"),
            ("20", "-1500.00", "Aporte na corretora"),
        ]
    for month, items in lines.items():
        for day, amount, description in items:
            posted = f"{month}-{day}"
            if date.fromisoformat(posted) > TODAY:
                continue
            api.call(
                "POST",
                "/finance/transactions",
                {
                    "account_id": account_id,
                    "posted_on": posted,
                    "amount": amount,
                    "description": description,
                },
            )


def secret(prompt: str) -> str:
    """Pede um segredo sem eco no terminal; com a entrada redirecionada, lê uma linha dela."""
    if sys.stdin.isatty():
        return getpass.getpass(prompt)
    return sys.stdin.readline().rstrip("\r\n")


@dataclass
class Account:
    """A conta da pessoa: o que o fim do `--sobrescrever` precisa para apagar a antiga."""

    password: str
    two_factor: bool
    new_id: str
    old_id: str | None = None
    trades: list[dict[str, str]] = field(default_factory=list)
    events: list[dict[str, str]] = field(default_factory=list)


def copied_ledger(api: Api, portfolio_id: str) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    """Negociações e eventos da carteira como estão hoje, no formato de lançar de novo."""
    api.portfolio = portfolio_id
    trades = [
        {
            key: str(item[key])
            for key in (
                "trade_date",
                "ticker",
                "side",
                "quantity",
                "unit_price",
                "fees",
                "currency",
            )
        }
        for item in api.call("GET", "/trades")
    ]
    # Por data, compras antes das vendas do mesmo dia: a posição nunca fica negativa.
    trades.sort(key=lambda trade: (trade["trade_date"], trade["side"] != "buy"))
    events = []
    for item in api.call("GET", "/corporate-events"):
        event = {k: str(item[k]) for k in ("event_date", "ticker", "kind", "quantity", "currency")}
        if item.get("unit_cost") is not None:
            event["unit_cost"] = str(item["unit_cost"])
        events.append(event)
    events.sort(key=lambda event: event["event_date"])
    return trades, events


def into_account(api: Api, email: str, name: str, *, overwrite: bool) -> Account:
    """Entra na conta da pessoa e ativa uma carteira nova, vazia, só para a demonstração.
    Com `overwrite`, copia os lançamentos da carteira de mesmo nome e cria a nova com um
    nome provisório; a troca acontece em `finish_overwrite`, depois de tudo lançado."""
    password = secret(f"Senha de {email}: ")
    answer = api.call("POST", "/auth/login", {"email": email, "password": password})
    two_factor = isinstance(answer, dict) and bool(answer.get("two_factor_required"))
    if two_factor:
        code = secret("Código de seis dígitos (ou de recuperação): ")
        api.call("POST", "/auth/login/2fa", {"code": code.strip()})
    existing = [item for item in api.call("GET", "/portfolios") if item["name"] == name]
    if existing and not overwrite:
        raise SystemExit(f'Já existe a carteira "{name}". Apague-a, use --nome ou --sobrescrever.')
    if not existing:
        created = api.call("POST", "/portfolios", {"name": name})
        api.portfolio = created["id"]
        print(f'carteira "{name}" criada; lançando compras e vendas...')
        return Account(password, two_factor, created["id"])
    old = existing[0]
    if old["is_main"]:
        raise SystemExit(f'"{name}" é a sua carteira principal: o script não a sobrescreve.')
    trades, events = copied_ledger(api, old["id"])
    created = api.call("POST", "/portfolios", {"name": f"{name} nova"})
    api.portfolio = created["id"]
    print(
        f'copiados {len(trades)} lançamentos e {len(events)} eventos de "{name}"; '
        "montando a nova..."
    )
    return Account(password, two_factor, created["id"], old["id"], trades, events)


def with_missing_assets(
    trades: list[dict[str, str]], events: list[dict[str, str]]
) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    """Os lançamentos de hoje, intocados, mais os ativos da demonstração que a carteira
    ainda não tem (cripto, stocks, REITs, FIIs...): mais tipos para testar."""
    held = {trade["ticker"] for trade in trades}
    extra = [trade for trade in script_trades() if trade["ticker"] not in held]
    merged = sorted([*trades, *extra], key=lambda t: (t["trade_date"], t["side"] != "buy"))
    new_events = [event for event in EVENTS if event["ticker"] not in held]
    added = len({trade["ticker"] for trade in extra})
    print(f"  + {added} ativos da demonstração que ainda não estavam na carteira")
    return merged, sorted([*events, *new_events], key=lambda e: e["event_date"])


def finish_overwrite(api: Api, account: Account, name: str) -> None:
    """Tudo lançado: apaga a antiga e dá à nova o nome dela."""
    body: dict[str, str] = {"password": account.password}
    if account.two_factor:
        body["code"] = secret("Código de seis dígitos para apagar a carteira antiga: ").strip()
    api.call("DELETE", f"/portfolios/{account.old_id}", body)
    api.call("PATCH", f"/portfolios/{account.new_id}", {"name": name})
    print(f'carteira antiga apagada; a nova agora se chama "{name}"')


def per_person(api: Api) -> None:
    """O que é da pessoa, não da carteira: só na pessoa de demonstração."""
    api.call("PUT", "/reserve/goal/BRL", {"monthly_cost": "4800.00", "months": 6})
    api.call("PUT", "/goals/net_worth", {"target": "1000000.00", "target_month": "2040-12"})
    api.call("PUT", "/goals/passive_income", {"target": "5000.00", "target_month": None})
    api.call(
        "POST",
        "/objectives",
        {
            "name": "Troca do carro",
            "target": "60000.00",
            "saved": "18500.00",
            "target_month": "2028-06",
            "account_id": None,
        },
    )
    for ticker, currency in (("KLBN11", "BRL"), ("RBRF11", "BRL"), ("GOOGL", "USD")):
        api.call("PUT", f"/watchlist/{ticker}", {"currency": currency})
    print("Finanças...")
    finance(api)


def per_portfolio(
    api: Api,
    *,
    own_account: bool,
    trades: list[dict[str, str]],
    events: list[dict[str, str]],
) -> None:
    """O que é da carteira ativa: negociações, eventos, proventos, investimentos, teto e metas."""
    for trade in trades:
        api.call("POST", "/trades", trade)
    for event in events:
        api.call("POST", "/corporate-events", event)
    incomes = income_events(trades, events)
    print(
        f"{len(trades)} negociações e {len(events)} eventos; lançando {len(incomes)} proventos..."
    )
    refused = sum(api.call("POST", "/income", item, refused_ok=True) is REFUSED for item in incomes)
    if refused:
        print(f"  {refused} proventos pulados: sem cotas na data com")
    print("renda fixa, fundo, cripto e reserva...")
    ids: dict[str, str] = {}
    for holding in HOLDINGS:
        body = {"currency": "BRL", **holding}
        if own_account:  # a reserva é só da carteira principal (ADR 0009)
            body["is_emergency_reserve"] = False
        created = api.call("POST", "/holdings", body)
        ids[holding["name"]] = created["id"] if isinstance(created, dict) else str(created)
    for name, when, kind, amount in ENTRIES:
        api.call(
            "POST",
            f"/holdings/{ids[name]}/entries",
            {"entry_date": when, "kind": kind, "amount": amount},
        )
    for ticker, price in CEILINGS.items():
        api.call("PUT", f"/assets/{ticker}/ceiling", {"price": price})
    api.call(
        "PUT",
        "/allocation/targets",
        {
            "currency": "BRL",
            "targets": {
                "acoes": "30",
                "fiis": "25",
                "etfs": "10",
                "bdrs": "5",
                "renda_fixa": "15",
                "tesouro": "10",
                "fundos": "3",
                "cripto": "2",
            },
        },
    )
    assets(api)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--base", default="http://127.0.0.1:3029", help="endereço do web (só loopback)"
    )
    parser.add_argument("--email", default="demo@exemplo.com")
    parser.add_argument(
        "--minha-conta",
        action="store_true",
        help="entra na conta do --email (senha pedida no terminal) e cria uma carteira nova",
    )
    parser.add_argument("--nome", default="Carteira de demonstração", help="nome da carteira")
    parser.add_argument(
        "--sobrescrever",
        action="store_true",
        help="com --minha-conta: refaz a carteira de mesmo nome com os lançamentos de hoje",
    )
    args = parser.parse_args()
    if urlparse(args.base).hostname not in LOCAL:
        print("Recusado: este script só roda contra 127.0.0.1 ou localhost.", file=sys.stderr)
        return 2
    if args.minha_conta and ("@" not in args.email or args.email == "demo@exemplo.com"):
        print("Com --minha-conta, informe o seu e-mail em --email.", file=sys.stderr)
        return 2
    if args.sobrescrever and not args.minha_conta:
        print("--sobrescrever só vale com --minha-conta.", file=sys.stderr)
        return 2

    api = Api(args.base)
    trades, events = script_trades(), EVENTS
    account = None
    if args.minha_conta:
        account = into_account(api, args.email, args.nome, overwrite=args.sobrescrever)
        if account.old_id:
            trades, events = with_missing_assets(account.trades, account.events)
    else:
        api.call("POST", "/auth/register", {"email": args.email, "password": PASSWORD})
        print("pessoa criada; lançando compras e vendas...")
    per_portfolio(api, own_account=args.minha_conta, trades=trades, events=events)
    if account and account.old_id:
        finish_overwrite(api, account, args.nome)
    if args.minha_conta:
        print(f'\nPronto. Em {args.base}, troque para a carteira "{args.nome}" no topo.')
        print("Reserva, metas de patrimônio e renda, objetivos e Finanças não foram tocados.")
    else:
        per_person(api)
        print(f"\nPronto. Entre em {args.base} com:\n  e-mail: {args.email}\n  senha:  {PASSWORD}")
    print("Ligue as cotações para ver valor de mercado, variação e oportunidades.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
