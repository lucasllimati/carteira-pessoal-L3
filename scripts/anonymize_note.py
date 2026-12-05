# /// script
# requires-python = ">=3.12"
# dependencies = ["pdfplumber>=0.11,<1"]
# ///
"""Anonimiza notas em PDF **na máquina da pessoa**, para servirem de modelo de leitura.

Uso: uv run scripts/anonymize_note.py "C:\\caminho\\da\\pasta-com-pdfs"

Grava um `.txt` por PDF em `<pasta>/anonimizado/`, com o desenho da página preservado.
A regra é de lista permitida: só ficam as palavras de rótulo de nota (`ALLOWED`) e as
letras C, V e D. Toda outra palavra vira `X`, todo dígito é sorteado e toda data vira uma
data fixa; por isso os totais deixam de fechar. Senha de PDF é pedida no terminal, sem
eco, fica só em memória e nunca é gravada. Nada é enviado a lugar nenhum.
"""

import getpass
import random
import re
import sys
import unicodedata
from collections.abc import Callable
from pathlib import Path

FAKE_DATE = "15/01/2030"
OUTPUT = "anonimizado"
ATTEMPTS = 3
_LABELS = """
    A AGENCIA AJUSTE ALUGUEL ANUAL AS ATIVO ATIVOS BANCO BASE BDR BOLSA BOVESPA BRUTO CCTVM
    CI CLEARING CLIENTE CNPJ CODIGO COFINS COM COMISSAO COMPRA COMPRAS CONTA CONTRATO
    CONTRATOS CORRETAGEM CORRETORA COTACAO CPF CUSTOS DA DAS DATA DE DEBENTURES DESPESAS
    DIAS DO DOADOR DOS DRN E ED EJ EM EMOLUMENTO EMOLUMENTOS EMPRESTIMO ER ESPECIFICACAO
    ESPECIFICACOES ETF FII FIM FINANCEIRO FOLHA FRACIONARIO IMPOSTOS INICIO INVESTIMENTOS
    IR IRRF ISS LIQ LIQUIDACAO LIQUIDO MERCADO MOBILIARIOS NA NEGOCIACAO NEGOCIO NEGOCIOS
    NM NO NOTA NR O OBS ON OPCOES OPERACAO OPERACIONAIS OPERACOES OS OUTRAS OUTROS PAPEL
    PARA PERIODO PIS PN PNA PNB POR PRAZO PREGAO PRECO PUBLICOS QUANTIDADE REALIZADOS
    REEMBOLSO REGISTRO REMUNERACAO RENDIMENTO RESUMO RICO SA SEM SOBRE SOMA SUBTOTAL TAXA
    TAXAS TERMO TIPO TITULO TITULOS TOMADOR TOTAL TRANSFERENCIA UNT VALOR VALORES VENCIMENTO
    VENDA VENDAS VISTA XP
    CARTEIRA CBLC CORRET CUSTODIA DEVOLUCAO DIVERSAS EMISSAO EMOL EXECUCAO IOF LIQUIDANTE
    LIQUIDAR NEGOCIADO NOMINAL OBSERVACOES OPER OPERACIONAL PUBL QTD QUANT REG REMUN
    REVERSIVEL REVERSOR TRANSF
    ABERTURA ANTECIPACAO ANTECIPADA ANTECIPADO ATUAL AUTO AUTOMATICA CARENCIA LADO MODALIDADE
    NAO NEUTRO NUMERO ORIGINAL REF REFERENCIA RENOVACAO SALDO SIM
"""
ALLOWED = frozenset(_LABELS.split())
# Letra solta só C, V e D: um nome com as letras espaçadas não passa.
_SINGLE = frozenset("CVD")
# "label": siglas pontuadas das taxas e "s/", só na forma exata (a nota de empréstimo escreve
# o IRRF sem o último ponto).
_TOKEN = re.compile(
    r"(?P<label>\b(?:I\.R\.R\.F\.?(?![^\W\d_])|A\.N\.A\.|C\.B\.L\.C\.|s/(?= )))"
    r"|(?P<date>\b\d{2}/\d{2}/\d{4}\b)|(?P<word>[^\W\d_]+)|(?P<digit>\d)"
)


def _plain(word: str) -> str:
    decomposed = unicodedata.normalize("NFKD", word.upper())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def anonymize(text: str, rng: random.Random) -> str:
    """Troca tudo o que não é rótulo conhecido, mantendo o comprimento e a posição."""

    def replace(match: re.Match[str]) -> str:
        if match["label"]:
            return match["label"]
        if match["date"]:
            return FAKE_DATE
        if match["digit"]:
            return str(rng.randrange(10))
        word = match["word"]
        kept = _plain(word) in (_SINGLE if len(word) == 1 else ALLOWED)
        return word if kept else "X" * len(word)

    return _TOKEN.sub(replace, text)


def read_pdf(path: Path, password: str) -> str:
    import pdfplumber  # noqa: PLC0415 - só existe no ambiente isolado deste script

    with pdfplumber.open(path, password=password) as pdf:
        pages = (page.extract_text(layout=True) or "" for page in pdf.pages)
        return "\n\f\n".join(pages)


def is_locked(error: Exception) -> bool:
    return "PDFPasswordIncorrect" in f"{type(error).__name__} {error!r}"


def unlock(
    path: Path,
    number: int,
    known: list[str],
    *,
    ask: Callable[[str], str],
    read: Callable[[Path, str], str] = read_pdf,
    locked: Callable[[Exception], bool] = is_locked,
) -> str | None:
    """O texto do PDF: tenta sem senha e com as já digitadas; depois pergunta. `None`
    quando a pessoa desiste (Enter) ou erra `ATTEMPTS` vezes."""
    candidates = ["", *known]
    asked = 0
    while True:
        if candidates:
            password = candidates.pop(0)
        elif asked < ATTEMPTS:
            password = ask(f"Senha do arquivo {number} (Enter para pular): ")
            asked += 1
            if not password:
                return None
        else:
            return None
        try:
            text = read(path, password)
        except Exception as error:
            if not locked(error):
                raise
            continue
        if password and password not in known:
            known.append(password)
        return text


def main(argv: list[str]) -> int:
    if len(argv) != 1 or not Path(argv[0]).is_dir():
        print('Uso: uv run scripts/anonymize_note.py "C:\\pasta-com-os-pdfs"')
        return 2
    folder = Path(argv[0])
    output = folder / OUTPUT
    files = sorted(p for p in folder.rglob("*") if p.suffix.lower() == ".pdf" and p.is_file())
    if not files:
        print("Nenhum PDF nessa pasta.")
        return 1
    output.mkdir(exist_ok=True)
    known: list[str] = []
    rng = random.SystemRandom()
    written = 0
    for number, path in enumerate(files, start=1):
        try:
            text = unlock(path, number, known, ask=getpass.getpass)
        except Exception as error:  # borda: um PDF estranho não para os outros
            print(f"{number}: não consegui ler ({type(error).__name__}).")
            continue
        if text is None:
            print(f"{number}: pulado (sem a senha).")
        elif not text.strip():
            print(f"{number}: sem texto (parece uma imagem).")
        else:
            target = output / f"nota-{number:02}.txt"
            target.write_text(anonymize(text, rng), encoding="utf-8")
            written += 1
            print(f"{number}: gravado {target.name}")
    print(f"{written} de {len(files)} em {output}. Abra e confira antes de compartilhar.")
    return 0 if written else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
