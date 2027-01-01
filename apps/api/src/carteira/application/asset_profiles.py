"""Cadastro dos ativos para a distribuição da carteira (plano 2026-11-28-asset-distribution).

- `list_profiles`: cada ativo aberto da carteira em uso e cada um da lista de
  acompanhamento (`watched`), com classe, moeda, setor, segmento, gestora e a região efetiva
  (escolhida ou automática).
- `profile_of`: o cadastro de um ativo do histórico (também o já vendido) ou acompanhado,
  para a tela do ativo; `save_notes` grava só a anotação livre dele e `save_fee`, só a taxa ao ano.
- `save_profile` / `clear_profile`: o ativo precisa estar na carteira ou na lista de
  acompanhamento (404 se não);
  textos limpos no domínio; auditoria sem os textos.
- Sugestão (ADR 0012), em duas pontas com os terceiros no meio sem conexão aberta:
  `funds_lacking_registry` (FIIs e ETFs para a CVM) e
  `companies_lacking_sector` (empresas para a B3 e o Yahoo); depois `apply_known` (lista fixa, nada
  sai), `apply_funds` (CVM), `apply_industries` (B3) e `apply_companies` (Yahoo);
  sempre só no que está vazio, o que a pessoa escreveu nunca é trocado.
"""

import unicodedata
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from carteira.adapters.persistence.models import AssetProfileRow
from carteira.adapters.persistence.repositories import (
    AssetProfileRepository,
    AssetRepository,
    AuditRepository,
    LedgerRepository,
)
from carteira.application.allocation import AssetNotFoundError, resolve_classes
from carteira.application.holdings import looks_like_account
from carteira.core import plural
from carteira.domain.ledger import LedgerEntry, normalize_ticker
from carteira.domain.money import Currency
from carteira.domain.portfolio.classes import AssetClass
from carteira.domain.portfolio.cnpj import clean_cnpj
from carteira.domain.portfolio.fii_types import standard_label
from carteira.domain.portfolio.known_assets import FUND_CNPJS, known_asset
from carteira.domain.portfolio.position import build_portfolio
from carteira.domain.portfolio.profile import (
    MAX_ADMINISTRATOR,
    MAX_CATEGORY,
    MAX_LEGAL_NAME,
    MAX_MANAGER,
    MAX_SECTOR,
    MAX_SEGMENT,
    FundFetch,
    IndustryFetch,
    InvalidProfileError,
    Region,
    clean_label,
    default_region,
)

_CODE_LENGTH = 4
# Fundos com gestora e administrador no cadastro da CVM, e empresas (setor no Yahoo).
_REGISTERED = frozenset({AssetClass.FIIS, AssetClass.ETFS})
_COMPANIES = frozenset({AssetClass.ACOES, AssetClass.BDRS, AssetClass.STOCKS, AssetClass.REITS})


@dataclass(frozen=True, slots=True)
class ProfileView:
    ticker: str
    asset_class: AssetClass
    currency: Currency
    sector: str | None
    segment: str | None
    manager: str | None
    administrator: str | None
    region: Region
    region_auto: bool
    cnpj: str | None = None
    legal_name: str | None = None
    notes: str | None = None
    annual_fee_pct: Decimal | None = None
    category: str | None = None  # nome livre da pessoa
    watched: bool = False  # só acompanhado: sem posição aberta na carteira em uso


MAX_NOTES = 1000
MAX_ANNUAL_FEE = Decimal(20)


@dataclass(frozen=True, slots=True)
class ProfileInput:
    """O que a pessoa digitou para um ativo (textos crus; limpos em `save_profiles`)."""

    ticker: str
    sector: str | None = None
    segment: str | None = None
    manager: str | None = None
    administrator: str | None = None
    region: Region | None = None  # nula = automática
    cnpj: str | None = None
    legal_name: str | None = None
    category: str | None = None
    keep_category: bool = False  # o pedido veio sem o campo: não mexe no que está salvo


MAX_BATCH = 300


def _currencies(entries: Sequence[LedgerEntry]) -> dict[str, Currency]:
    """Posições abertas e a moeda delas (a mesma que a web usa na distribuição)."""
    positions = build_portfolio(entries).positions
    return {ticker: position.total_cost.currency for ticker, position in positions.items()}


def _classes(
    ledger: LedgerRepository, assets: AssetRepository, user_id: uuid.UUID
) -> dict[str, tuple[AssetClass, Currency]]:
    """Os ativos abertos e os acompanhados; nos que estão nos dois, vale a moeda da posição."""
    currencies = assets.watched(user_id) | _currencies(ledger.list_ledger(user_id))
    classes = resolve_classes(sorted(currencies.items()), assets.classes(user_id))
    return {ticker: (classes[ticker], currency) for ticker, currency in currencies.items()}


def _currency(
    ledger: LedgerRepository, profiles: AssetProfileRepository, user_id: uuid.UUID, code: str
) -> Currency | None:
    """A moeda do ativo no histórico ou, sem nada nele, na lista de acompanhamento."""
    return ledger.currency_of(user_id, code) or profiles.watched(user_id).get(code)


def list_profiles(
    ledger: LedgerRepository,
    assets: AssetRepository,
    profiles: AssetProfileRepository,
    user_id: uuid.UUID,
) -> list[ProfileView]:
    rows = profiles.list_rows(user_id)
    held = _currencies(ledger.list_ledger(user_id))
    return [
        _view(ticker, asset_class, currency, rows.get(ticker), watched=ticker not in held)
        for ticker, (asset_class, currency) in sorted(_classes(ledger, assets, user_id).items())
    ]


def _view(
    ticker: str,
    asset_class: AssetClass,
    currency: Currency,
    row: AssetProfileRow | None,
    *,
    watched: bool = False,
) -> ProfileView:
    chosen = Region(row.region) if row and row.region else None
    return ProfileView(
        ticker=ticker,
        asset_class=asset_class,
        currency=currency,
        sector=standard_label(row.sector) if row else None,
        segment=standard_label(row.segment) if row else None,
        manager=row.manager if row else None,
        administrator=row.administrator if row else None,
        region=chosen or default_region(asset_class, currency),
        region_auto=chosen is None,
        cnpj=row.cnpj if row else None,
        legal_name=row.legal_name if row else None,
        notes=row.notes if row else None,
        annual_fee_pct=row.annual_fee_pct if row else None,
        category=row.category if row else None,
        watched=watched,
    )


def profile_of(
    ledger: LedgerRepository,
    assets: AssetRepository,
    profiles: AssetProfileRepository,
    user_id: uuid.UUID,
    ticker: str,
) -> ProfileView:
    """O cadastro de um ativo do histórico da carteira, aberto ou já vendido, ou da lista de
    acompanhamento (a tela do ativo). Fora dos dois = `AssetNotFoundError` (404)."""
    code = normalize_ticker(ticker)
    followed = profiles.watched(user_id)
    currency = ledger.currency_of(user_id, code) or followed.get(code)
    if currency is None:
        raise AssetNotFoundError("Ativo não encontrado na sua carteira.")
    classes = resolve_classes([(code, currency)], assets.classes(user_id))
    watched = code in followed and code not in _currencies(ledger.list_ledger(user_id))
    row = profiles.list_rows(user_id).get(code)
    return _view(code, classes[code], currency, row, watched=watched)


def clean_notes(raw: str | None) -> str | None:
    """Anotação sem caracteres de controle ou invisíveis (fora quebra de linha e tab), que
    esconderiam um CPF do filtro; vazia vira None."""
    text = "".join(
        c for c in raw or "" if c in "\n\t" or not unicodedata.category(c).startswith("C")
    )
    return text.strip() or None


def save_notes(  # noqa: PLR0917 - repositórios + pessoa + ativo + texto, como save_profile
    ledger: LedgerRepository,
    profiles: AssetProfileRepository,
    audit: AuditRepository,
    user_id: uuid.UUID,
    ticker: str,
    notes: str | None,
) -> str:
    """Grava só a anotação do ativo (vazia apaga). Recusa número de conta, cartão e CPF;
    a auditoria não leva o texto."""
    code = normalize_ticker(ticker)
    text = clean_notes(notes)
    if text is not None and len(text) > MAX_NOTES:
        msg = f"A anotação aceita até {MAX_NOTES} caracteres."
        raise InvalidProfileError(msg)
    if text is not None and looks_like_account(text.replace("_", " ")):
        msg = "Não use número de conta, cartão ou CPF na anotação."
        raise InvalidProfileError(msg)
    ledger.lock_user(user_id)
    if _currency(ledger, profiles, user_id, code) is None:
        raise AssetNotFoundError("Ativo não encontrado na sua carteira.")
    profiles.save_notes(user_id, code, text)
    audit.record(user_id, "asset.notes_set", f"{code}: anotação {'salva' if text else 'apagada'}")
    return code


def save_fee(  # noqa: PLR0917 - repositórios + pessoa + ativo + taxa, como save_notes
    ledger: LedgerRepository,
    profiles: AssetProfileRepository,
    audit: AuditRepository,
    user_id: uuid.UUID,
    ticker: str,
    annual_fee_pct: Decimal | None,
) -> str:
    """Grava só a taxa de administração ao ano do ativo (nula apaga)."""
    code = normalize_ticker(ticker)
    ledger.lock_user(user_id)
    if _currency(ledger, profiles, user_id, code) is None:
        raise AssetNotFoundError("Ativo não encontrado na sua carteira.")
    profiles.save_fee(user_id, code, annual_fee_pct)
    done = "apagada" if annual_fee_pct is None else "salva"
    audit.record(user_id, "asset.fee_set", f"{code}: taxa de administração {done}")
    return code


def _cleaned(item: ProfileInput) -> dict[str, str | None]:
    code = normalize_ticker(item.ticker)
    texts = {
        "Setor": standard_label(clean_label(item.sector, MAX_SECTOR)),
        "Segmento": standard_label(clean_label(item.segment, MAX_SEGMENT)),
        "Categoria": clean_label(item.category, MAX_CATEGORY),
        "Gestora": clean_label(item.manager, MAX_MANAGER),
        "Administrador": clean_label(item.administrator, MAX_ADMINISTRATOR),
        "Razão social": clean_label(item.legal_name, MAX_LEGAL_NAME),
    }
    for field_name, value in texts.items():
        if value and looks_like_account(value.replace("_", " ")):
            msg = f"{code}, {field_name}: não use número de conta, cartão ou CPF."
            raise InvalidProfileError(msg)
    try:
        cnpj = clean_cnpj(item.cnpj)
    except InvalidProfileError as exc:
        raise InvalidProfileError(f"{code}: {exc}") from None
    return {
        "ticker": code,
        **texts,
        "CNPJ": cnpj,
        "region": item.region.value if item.region else None,
    }


def save_profiles(
    ledger: LedgerRepository,
    profiles: AssetProfileRepository,
    audit: AuditRepository,
    user_id: uuid.UUID,
    items: Sequence[ProfileInput],
) -> list[str]:
    """Grava vários ativos de uma vez, tudo ou nada: cada texto é limpo e validado antes
    de gravar qualquer um (o erro diz o ativo e o campo); ativo fora da carteira = 404."""
    if len(items) > MAX_BATCH:
        msg = f"Salve no máximo {MAX_BATCH} ativos de uma vez."
        raise InvalidProfileError(msg)
    cleaned = []
    for item in items:
        try:
            cleaned.append(_cleaned(item))
        except InvalidProfileError as exc:
            message = str(exc)
            code = normalize_ticker(item.ticker)
            raise InvalidProfileError(
                message if message.startswith(code) else f"{code}: {message}"
            ) from None
    ledger.lock_user(user_id)  # serializa com a sugestão da B3
    for values in cleaned:
        if _currency(ledger, profiles, user_id, values["ticker"] or "") is None:
            msg = f"{values['ticker']}: ativo não encontrado na sua carteira."
            raise AssetNotFoundError(msg)
    for item, values in zip(items, cleaned, strict=True):
        profiles.save(
            user_id,
            values["ticker"] or "",
            sector=values["Setor"],
            segment=values["Segmento"],
            manager=values["Gestora"],
            administrator=values["Administrador"],
            region=values["region"],
            cnpj=values["CNPJ"],
            legal_name=values["Razão social"],
            category=values["Categoria"],
            keep_category=item.keep_category,
        )
    codes = [values["ticker"] or "" for values in cleaned]
    if codes:
        detail = f"{codes[0]}: cadastro atualizado" if len(codes) == 1 else f"{len(codes)} ativos"
        audit.record(user_id, "asset.profile_set", detail)
    return codes


def save_profile(
    ledger: LedgerRepository,
    profiles: AssetProfileRepository,
    audit: AuditRepository,
    user_id: uuid.UUID,
    item: ProfileInput,
) -> str:
    [code] = save_profiles(ledger, profiles, audit, user_id, [item])
    return code


def clear_profile(
    ledger: LedgerRepository,
    profiles: AssetProfileRepository,
    audit: AuditRepository,
    user_id: uuid.UUID,
    ticker: str,
) -> None:
    code = normalize_ticker(ticker)
    ledger.lock_user(user_id)
    if _currency(ledger, profiles, user_id, code) is None:
        raise AssetNotFoundError("Ativo não encontrado na sua carteira.")
    if profiles.delete(user_id, code):
        audit.record(user_id, "asset.profile_cleared", f"{code}: cadastro apagado")


def funds_lacking_registry(
    ledger: LedgerRepository,
    assets: AssetRepository,
    profiles: AssetProfileRepository,
    user_id: uuid.UUID,
) -> dict[str, str]:
    """FIIs e ETFs em reais ainda sem gestora, administrador ou CNPJ, com o código de 4 letras que
    vai à CVM (o código inteiro volta na resposta de quem falhou): sem nenhum, a CVM nem é
    consultada."""
    rows = profiles.list_rows(user_id)
    return {
        ticker: ticker[:_CODE_LENGTH]
        for ticker, (found, currency) in _classes(ledger, assets, user_id).items()
        if found in _REGISTERED
        and currency is Currency.BRL
        and not ((row := rows.get(ticker)) and row.manager and row.administrator and row.cnpj)
    }


def companies_lacking_sector(
    ledger: LedgerRepository,
    assets: AssetRepository,
    profiles: AssetProfileRepository,
    user_id: uuid.UUID,
) -> dict[str, tuple[AssetClass, Currency]]:
    """Ações, BDRs, stocks e REITs ainda sem setor ou segmento, com a classe e a moeda."""
    rows = profiles.list_rows(user_id)
    return {
        ticker: (found, currency)
        for ticker, (found, currency) in _classes(ledger, assets, user_id).items()
        if found in _COMPANIES and not ((row := rows.get(ticker)) and row.sector and row.segment)
    }


def _registry(
    row: AssetProfileRow | None, cnpj: str | None, name: str | None
) -> dict[str, str | None]:
    """CNPJ e razão social da fonte só como par coerente: se a pessoa já tem outro CNPJ,
    nenhum dos dois entra (a razão social seria de outra empresa)."""
    if row and row.cnpj and row.cnpj != cnpj:
        return {"cnpj": None, "legal_name": None}
    return {"cnpj": cnpj, "legal_name": name}


def _adds(row: AssetProfileRow | None, values: dict[str, str | None]) -> bool:
    """Algum campo vazio da linha ganharia valor (o `fill` só preenche o vazio)."""
    return any(value and not (row and getattr(row, name)) for name, value in values.items())


def stocks_lacking_cnpj(
    ledger: LedgerRepository,
    assets: AssetRepository,
    profiles: AssetProfileRepository,
    user_id: uuid.UUID,
) -> set[str]:
    """Ações em reais sem CNPJ ou razão social (a B3 dá os dois, com o setor)."""
    rows = profiles.list_rows(user_id)
    return {
        ticker
        for ticker, (found, currency) in _classes(ledger, assets, user_id).items()
        if found is AssetClass.ACOES
        and currency is Currency.BRL
        and not ((row := rows.get(ticker)) and row.cnpj and row.legal_name)
    }


def apply_funds(  # noqa: PLR0917 - repositórios e a resposta da CVM
    ledger: LedgerRepository,
    assets: AssetRepository,
    profiles: AssetProfileRepository,
    audit: AuditRepository,
    user_id: uuid.UUID,
    fetched: FundFetch,
) -> int:
    """Preenche só a gestora, o administrador, o CNPJ e a razão social vazios dos FIIs e
    ETFs (CVM). Quantos."""
    rows = profiles.list_rows(user_id)
    filled = 0
    for ticker, (asset_class, currency) in sorted(_classes(ledger, assets, user_id).items()):
        if asset_class not in _REGISTERED or currency is not Currency.BRL:
            continue
        fund = fetched.found.get(ticker[:_CODE_LENGTH])
        if fund is None or not (fund.manager or fund.administrator or fund.cnpj):
            continue
        row = rows.get(ticker)
        values = {
            "manager": fund.manager,
            "administrator": fund.administrator,
            **_registry(row, fund.cnpj, fund.name),
        }
        if not _adds(row, values):
            continue
        profiles.fill(user_id, ticker, **values)
        filled += 1
    if filled:
        audit.record(
            user_id, "asset.profiles_suggested", f"CVM: {plural.count(filled, 'fundo')} com gestora"
        )
    return filled


def _known_cnpj(ticker: str, asset_class: AssetClass, currency: Currency) -> str | None:
    """CNPJ dos ETFs e Fiagros da lista fixa (os FIIs vêm da CVM)."""
    if currency is not Currency.BRL or asset_class not in _REGISTERED:
        return None
    return FUND_CNPJS.get(ticker[:_CODE_LENGTH])


def apply_known(
    ledger: LedgerRepository,
    assets: AssetRepository,
    profiles: AssetProfileRepository,
    audit: AuditRepository,
    user_id: uuid.UUID,
) -> int:
    """Setor, segmento, gestora, região e CNPJ (ETFs e Fiagros) dos ativos da lista fixa
    (`known_assets`: FIIs, Fiagros, ETFs e cripto), só no que está vazio. Quantos ganharam
    alguma coisa."""
    rows = profiles.list_rows(user_id)
    filled = 0
    for ticker, (asset_class, currency) in sorted(_classes(ledger, assets, user_id).items()):
        known = known_asset(ticker, asset_class, currency)
        if known is None:
            continue
        values = {
            "sector": known.sector,
            "segment": known.segment,
            "manager": known.manager,
            "region": known.region.value if known.region else None,
            "cnpj": _known_cnpj(ticker, asset_class, currency),
        }
        row = rows.get(ticker)
        if row and all(getattr(row, name) or not value for name, value in values.items()):
            continue
        profiles.fill(user_id, ticker, **values)
        filled += 1
    if filled:
        audit.record(
            user_id, "asset.profiles_suggested", f"lista fixa: {plural.count(filled, 'ativo')}"
        )
    return filled


def apply_companies(  # noqa: PLR0917 - repositórios e a resposta do Yahoo
    ledger: LedgerRepository,
    assets: AssetRepository,
    profiles: AssetProfileRepository,
    audit: AuditRepository,
    user_id: uuid.UUID,
    fetched: IndustryFetch,
) -> int:
    """Setor e segmento do Yahoo, pelo código inteiro, só no que ainda está vazio."""
    if not fetched.found:
        return 0
    lacking = companies_lacking_sector(ledger, assets, profiles, user_id)
    found = sorted(set(lacking) & set(fetched.found))
    for ticker in found:
        industry = fetched.found[ticker]
        profiles.fill(user_id, ticker, sector=industry.sector, segment=industry.segment)
    if found:
        audit.record(user_id, "asset.profiles_suggested", f"Yahoo: {len(found)} com setor")
    return len(found)


def apply_industries(  # noqa: PLR0917 - repositórios e a resposta da B3
    ledger: LedgerRepository,
    assets: AssetRepository,
    profiles: AssetProfileRepository,
    audit: AuditRepository,
    user_id: uuid.UUID,
    fetched: IndustryFetch,
) -> int:
    """Setor, segmento, CNPJ e razão social das ações pela B3 (código de 4 letras), só no
    que está vazio."""
    if not fetched.found:
        return 0
    lacking = {
        ticker
        for ticker, (found, _) in companies_lacking_sector(
            ledger, assets, profiles, user_id
        ).items()
        if found is AssetClass.ACOES
    } | stocks_lacking_cnpj(ledger, assets, profiles, user_id)
    rows = profiles.list_rows(user_id)
    filled = 0
    for ticker in sorted(lacking):
        industry = fetched.found.get(ticker[:_CODE_LENGTH])
        if industry is None:
            continue
        row = rows.get(ticker)
        values = {
            "sector": industry.sector,
            "segment": industry.segment,
            **_registry(row, industry.cnpj, industry.company_name),
        }
        if not _adds(row, values):
            continue  # a B3 não trouxe nada novo: não conta nem grava
        profiles.fill(user_id, ticker, **values)
        filled += 1
    if filled:
        audit.record(
            user_id, "asset.profiles_suggested", f"B3: {plural.count(filled, 'ativo')} com setor"
        )
    return filled
