"""Tipo (setor) e segmento dos FIIs mais negociados, numa lista fixa e revisável.

O segmento da CVM é autodeclarado e não bate com o mercado (ADR 0012), então a sugestão
de setor e segmento dos FIIs vem desta lista: setor = o tipo do fundo (Tijolo, Papel,
Híbrido ou Fundo de fundos) e segmento = onde ele investe. Só preenche o que está vazio;
o que a pessoa escreveu fica. Fundo fora da lista continua a preencher à mão. Revisar
quando um fundo mudar de estratégia (fusão, troca de gestor ou de mandato).
"""

from dataclasses import dataclass

_CODE_LENGTH = 4


@dataclass(frozen=True, slots=True)
class FiiType:
    sector: str
    segment: str


_LOGISTICS = FiiType("Tijolo", "Logística")
_MALLS = FiiType("Tijolo", "Shoppings")
_OFFICES = FiiType("Tijolo", "Lajes corporativas")
_URBAN = FiiType("Tijolo", "Renda urbana")
_MIXED = FiiType("Tijolo", "Híbrido")
_CRI = FiiType("Papel", "Recebíveis (CRI)")
_FOF = FiiType("Fundo de fundos", "Fundo de fundos")

KNOWN_FIIS: dict[str, FiiType] = {
    # Logística
    "BRCO": _LOGISTICS,
    "BTLG": _LOGISTICS,
    "GGRC": _LOGISTICS,
    "HGLG": _LOGISTICS,
    "LVBI": _LOGISTICS,
    "PATL": _LOGISTICS,
    "RBRL": _LOGISTICS,
    "SDIL": _LOGISTICS,
    "VILG": _LOGISTICS,
    "XPLG": _LOGISTICS,
    # Shoppings
    "HGBS": _MALLS,
    "HSML": _MALLS,
    "MALL": _MALLS,
    "VISC": _MALLS,
    "XPML": _MALLS,
    # Lajes corporativas
    "BRCR": _OFFICES,
    "HGRE": _OFFICES,
    "JSRE": _OFFICES,
    "PVBI": _OFFICES,
    "RBRP": _OFFICES,
    # Renda urbana (varejo, contratos atípicos)
    "HGRU": _URBAN,
    "TRXF": _URBAN,
    # Tijolo com mais de um segmento
    "ALZR": _MIXED,
    "KNRI": _MIXED,
    # Papel
    "BCRI": _CRI,
    "CPTS": _CRI,
    "HGCR": _CRI,
    "IRDM": _CRI,
    "KNCR": _CRI,
    "KNHY": _CRI,
    "KNIP": _CRI,
    "KNSC": _CRI,
    "MCCI": _CRI,
    "MXRF": _CRI,
    "RBRR": _CRI,
    "RECR": _CRI,
    "VGIR": _CRI,
    "VRTA": _CRI,
    # Fundo de fundos
    "HFOF": _FOF,
    "KFOF": _FOF,
    "RBRF": _FOF,
}


def fii_type(ticker: str) -> FiiType | None:
    """Tipo e segmento pelo código de 4 letras do FII (o sufixo da cota não importa)."""
    return KNOWN_FIIS.get(ticker.strip().upper()[:_CODE_LENGTH])
