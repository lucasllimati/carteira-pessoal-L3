"""Tipo (setor) e segmento dos FIIs e Fiagros mais negociados, numa lista fixa e revisável.

O segmento da CVM é autodeclarado e não bate com o mercado (ADR 0012), então a sugestão
de setor e segmento dos FIIs vem desta lista: setor = o tipo do fundo (Tijolo, Papel,
Híbrido, Fundo de fundos, Desenvolvimento ou Fiagro) e segmento = onde ele investe. Só
preenche o que está vazio; o que a pessoa escreveu fica. Fundo fora da lista continua a
preencher à mão. Revisar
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
_HEDGE = FiiType("Híbrido", "Multiestratégia")
_AGRO = FiiType("Fiagro", "Recebíveis do agro (CRA)")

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
    "BLMG": _LOGISTICS,
    "FIIB": _LOGISTICS,
    "GLOG": _LOGISTICS,
    "HSLG": _LOGISTICS,
    "NEWL": _LOGISTICS,
    "TRBL": _LOGISTICS,
    "XPIN": _LOGISTICS,
    # Shoppings
    "HGBS": _MALLS,
    "HSML": _MALLS,
    "MALL": _MALLS,
    "VISC": _MALLS,
    "XPML": _MALLS,
    "AJFI": _MALLS,
    "BPML": _MALLS,
    "CPSH": _MALLS,
    "FVPQ": _MALLS,
    "GZIT": _MALLS,
    "HPDP": _MALLS,
    "PQDP": _MALLS,
    "SHPH": _MALLS,
    "WPLZ": _MALLS,
    # Lajes corporativas
    "BRCR": _OFFICES,
    "HGRE": _OFFICES,
    "JSRE": _OFFICES,
    "PVBI": _OFFICES,
    "RBRP": _OFFICES,
    "BBRC": _OFFICES,
    "BROF": _OFFICES,
    "CNES": _OFFICES,
    "EDGA": _OFFICES,
    "GTWR": _OFFICES,
    "HGPO": _OFFICES,
    "RBRK": _OFFICES,
    "RCRB": _OFFICES,
    "RNGO": _OFFICES,
    "TEPP": _OFFICES,
    "VINO": _OFFICES,
    # Renda urbana (varejo, contratos atípicos)
    "HGRU": _URBAN,
    "TRXF": _URBAN,
    "RBVA": _URBAN,
    "VIUR": _URBAN,
    # Tijolo com mais de um segmento
    "ALZR": _MIXED,
    "KNRI": _MIXED,
    "GARE": _MIXED,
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
    "AFHI": _CRI,
    "BTCI": _CRI,
    "CACR": _CRI,
    "CLIN": _CRI,
    "CVBI": _CRI,
    "DEVA": _CRI,
    "HABT": _CRI,
    "HCTR": _CRI,
    "HGIC": _CRI,
    "ICRI": _CRI,
    "KCRE": _CRI,
    "KNUQ": _CRI,
    "OUJP": _CRI,
    "PORD": _CRI,
    "RBRY": _CRI,
    "RZAK": _CRI,
    "SNCI": _CRI,
    "URPR": _CRI,
    "VGIP": _CRI,
    "XPCI": _CRI,
    # Fundo de fundos
    "HFOF": _FOF,
    "KFOF": _FOF,
    "RBRF": _FOF,
    "SNFF": _FOF,
    "XPSF": _FOF,
    # Papel, cotas e imóveis no mesmo fundo
    "BTHF": _HEDGE,
    "ITRI": _HEDGE,
    "JSAF": _HEDGE,
    "KNHF": _HEDGE,
    "MCRE": _HEDGE,
    "RBRX": _HEDGE,
    "SPXS": _HEDGE,
    "VGHF": _HEDGE,
    "VRTM": _HEDGE,
    # Desenvolvimento, hotéis, hospitais e terras
    "HCRI": FiiType("Tijolo", "Hospitalar"),
    "HTMX": FiiType("Tijolo", "Hotéis"),
    "MFII": FiiType("Desenvolvimento", "Residencial"),
    "NSLU": FiiType("Tijolo", "Hospitalar"),
    "RZTR": FiiType("Tijolo", "Terras agrícolas"),
    "TGAR": FiiType("Desenvolvimento", "Loteamentos e imóveis"),
    # Fiagros
    "BBGO": _AGRO,
    "CRAA": _AGRO,
    "EGAF": _AGRO,
    "FGAA": _AGRO,
    "GCRA": _AGRO,
    "KNCA": _AGRO,
    "OIAG": _AGRO,
    "RURA": _AGRO,
    "RZAG": _AGRO,
    "SNAG": _AGRO,
    "VCRA": _AGRO,
    "VGIA": _AGRO,
    "XPCA": _AGRO,
}


def fii_type(ticker: str) -> FiiType | None:
    """Tipo e segmento pelo código de 4 letras do FII (o sufixo da cota não importa)."""
    return KNOWN_FIIS.get(ticker.strip().upper()[:_CODE_LENGTH])
