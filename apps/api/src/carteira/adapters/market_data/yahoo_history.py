"""Leitura dos fechamentos diários do endpoint de gráficos do Yahoo (`interval=1d`).

- O dia de cada fechamento é o da bolsa: horário UTC + `gmtoffset` do meta.
- O "close" do Yahoo vem **ajustado por desdobramento**. O ledger guarda as
  quantidades da época, então o ajuste é desfeito: cada fechamento anterior a um
  desdobramento (ou grupamento) é multiplicado por numerador ÷ denominador dele.
- Validação: números finitos, preço em [10^-8, 10^9) guardado com 8 casas (dia fora
  disso é pulado), barras e desdobramentos antes de 2000 pulados, proporções de
  desdobramento plausíveis, listas do mesmo tamanho e com tamanho limitado. Estrutura
  inválida levanta `InvalidHistoryError`.
- O desajuste usa o fator acumulado dos desdobramentos posteriores (bisseção), não
  uma volta por desdobramento em cada barra.
- Moeda diferente da posição é uma resposta válida e vazia (o preço não serve).
- Proventos (`parse_dividends`): o valor por ação do Yahoo também vem ajustado por
  desdobramento; o ajuste é desfeito do mesmo jeito (valor da época, por ação da época).
  Até `MAX_DIVIDENDS` eventos, valor em (0, `MAX_PRICE`) com 8 casas.
"""

import json
from bisect import bisect_right
from collections.abc import Mapping
from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_HALF_EVEN, Decimal, localcontext
from fractions import Fraction

from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT, Currency

MIN_PRICE = Decimal("0.00000001")
MAX_PRICE = Decimal(10) ** 9
PRICE_STEP = Decimal("0.00000001")
MAX_POINTS = 20_000
MAX_SPLITS = 50
MAX_DIVIDENDS = 2_000
MAX_GMT_OFFSET_SECONDS = 14 * 3600
MIN_SPLIT_RATIO = Decimal("0.0001")
MAX_SPLIT_RATIO = Decimal(10_000)
EARLIEST = datetime(2000, 1, 1, tzinfo=UTC)


class InvalidHistoryError(Exception):
    """Resposta fora do formato esperado (o pedido conta como falha)."""


def _reject_constant(name: str) -> object:
    raise InvalidHistoryError(name)


def parse_closes(body: bytes, currency: Currency, start: date, end: date) -> dict[date, Decimal]:
    try:
        data = json.loads(body, parse_float=Decimal, parse_constant=_reject_constant)
        result = data["chart"]["result"][0]
        meta = result["meta"]
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise InvalidHistoryError(type(exc).__name__) from None
    if meta.get("currency") != currency.value:
        return {}
    offset = _gmt_offset(meta.get("gmtoffset", 0))
    stamps, closes = _series(result)
    split_days, factors = _factors(_splits(result.get("events") or {}, offset))
    prices: dict[date, Decimal] = {}
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        for stamp, close in zip(stamps, closes, strict=True):
            day = _local_date(stamp, offset)
            price = _price(close)
            if day is None or price is None or not start <= day <= end:
                continue
            # Produto dos desdobramentos depois deste dia (o do próprio dia já vale).
            unadjusted = _price(price * factors[bisect_right(split_days, day)])
            if unadjusted is not None:
                prices[day] = unadjusted
    return prices


def parse_dividends(
    body: bytes, currency: Currency, start: date, end: date
) -> list[tuple[date, Decimal]]:
    """Proventos por ação na data-ex (dia da bolsa), dentro do período, sem o ajuste de
    desdobramento. Mais de um no mesmo dia: somados. Moeda diferente → `[]`."""
    try:
        data = json.loads(body, parse_float=Decimal, parse_constant=_reject_constant)
        result = data["chart"]["result"][0]
        meta = result["meta"]
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise InvalidHistoryError(type(exc).__name__) from None
    if meta.get("currency") != currency.value:
        return []
    offset = _gmt_offset(meta.get("gmtoffset", 0))
    events = result.get("events") or {}
    split_days, factors = _factors(_splits(events, offset))
    raw = events.get("dividends") if isinstance(events, Mapping) else None
    if not raw:
        return []
    if not isinstance(raw, Mapping) or len(raw) > MAX_DIVIDENDS:
        raise InvalidHistoryError("dividends")
    by_day: dict[date, Decimal] = {}
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        for item in raw.values():
            stamp = item.get("date") if isinstance(item, Mapping) else None
            if not isinstance(stamp, int) or isinstance(stamp, bool):
                raise InvalidHistoryError("dividend")
            amount = _price(item.get("amount"))
            if stamp > datetime.now(tz=UTC).timestamp() + 86_400:
                continue  # data-ex futura já anunciada: ainda não é histórico
            day = _local_date(stamp, offset)
            if amount is None or day is None or not start <= day <= end:
                continue
            unadjusted = _price(amount * factors[bisect_right(split_days, day)])
            if unadjusted is not None:
                by_day[day] = by_day.get(day, Decimal(0)) + unadjusted
    # A soma do dia passa pela mesma faixa (vários valores perto do teto não estouram).
    return [(day, total) for day, value in sorted(by_day.items()) if (total := _price(value))]


def _series(result: Mapping[str, object]) -> tuple[list[int], list[object]]:
    stamps = result.get("timestamp") or []
    indicators = result.get("indicators") or {}
    quotes = indicators.get("quote") if isinstance(indicators, Mapping) else None
    first = quotes[0] if isinstance(quotes, list) and quotes else {}
    closes = first.get("close") if isinstance(first, Mapping) else None
    closes = closes or []
    if not isinstance(stamps, list) or not isinstance(closes, list):
        raise InvalidHistoryError("series")
    if len(stamps) != len(closes) or len(stamps) > MAX_POINTS:
        raise InvalidHistoryError("length")
    if not all(_is_int(stamp) for stamp in stamps):
        raise InvalidHistoryError("timestamp")
    return stamps, closes


def parse_splits(
    body: bytes, currency: Currency, start: date, end: date
) -> list[tuple[date, Fraction]]:
    """Desdobramentos (e bonificações, que o Yahoo trata igual) pela data-ex, no período:
    ações novas por ação antiga. O que ainda vai acontecer fica de fora."""
    try:
        data = json.loads(body, parse_float=Decimal, parse_constant=_reject_constant)
        result = data["chart"]["result"][0]
        meta = result["meta"]
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise InvalidHistoryError(type(exc).__name__) from None
    if meta.get("currency") != currency.value:
        return []
    offset = _gmt_offset(meta.get("gmtoffset", 0))
    found: list[tuple[date, Fraction]] = []
    for stamp, numerator, denominator in _split_parts(result.get("events") or {}):
        if stamp > datetime.now(tz=UTC).timestamp() + 86_400:
            continue
        day = _local_date(stamp, offset)
        if day is not None and start <= day <= end:
            found.append((day, Fraction(numerator) / Fraction(denominator)))
    return sorted(found)


def _split_parts(events: object) -> list[tuple[int, Decimal, Decimal]]:
    """(horário, numerador, denominador) de cada desdobramento, já validados."""
    raw = events.get("splits") if isinstance(events, Mapping) else None
    if not raw:
        return []
    if not isinstance(raw, Mapping) or len(raw) > MAX_SPLITS:
        raise InvalidHistoryError("splits")
    parts: list[tuple[int, Decimal, Decimal]] = []
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        for item in raw.values():
            stamp = item.get("date") if isinstance(item, Mapping) else None
            if not isinstance(stamp, int) or isinstance(stamp, bool):
                raise InvalidHistoryError("split")
            # Cada parte na faixa e nas casas de um preço: a razão de dois números com
            # milhões de dígitos também é 2, e a conta exata (`Fraction`) travaria a API.
            numerator, denominator = _price(item.get("numerator")), _price(item.get("denominator"))
            if numerator is None or denominator is None:
                raise InvalidHistoryError("split ratio")
            if not MIN_SPLIT_RATIO <= numerator / denominator <= MAX_SPLIT_RATIO:
                raise InvalidHistoryError("split ratio")
            parts.append((stamp, numerator, denominator))
    return parts


def _splits(events: object, offset: int) -> list[tuple[date, Decimal]]:
    result: list[tuple[date, Decimal]] = []
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        for stamp, numerator, denominator in _split_parts(events):
            day = _local_date(stamp, offset)
            if day is not None:
                result.append((day, numerator / denominator))
    return result


def _factors(splits: list[tuple[date, Decimal]]) -> tuple[list[date], list[Decimal]]:
    """Dias dos desdobramentos em ordem e, para cada posição de bisseção, o produto das
    proporções dos desdobramentos a partir dela (o último fator é 1)."""
    ordered = sorted(splits)
    days = [day for day, _ in ordered]
    factors = [Decimal(1)] * (len(ordered) + 1)
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        for index in range(len(ordered) - 1, -1, -1):
            factors[index] = factors[index + 1] * ordered[index][1]
    return days, factors


def _gmt_offset(value: object) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or abs(value) > MAX_GMT_OFFSET_SECONDS:
        raise InvalidHistoryError("gmtoffset")
    return value


def _local_date(stamp: int, offset: int) -> date | None:
    """Dia da bolsa; antes de 2000 fica de fora (`None`); no futuro é resposta inválida."""
    latest = datetime.now(tz=UTC) + timedelta(days=1)
    if stamp > latest.timestamp():
        raise InvalidHistoryError("timestamp range")
    if stamp < EARLIEST.timestamp():
        return None
    return datetime.fromtimestamp(stamp + offset, tz=UTC).date()


def _price(value: object) -> Decimal | None:
    number = _number(value)
    if number is None or not MIN_PRICE <= number < MAX_PRICE:
        return None
    return number.quantize(PRICE_STEP, rounding=ROUND_HALF_EVEN)


def _number(value: object) -> Decimal | None:
    if isinstance(value, bool) or not isinstance(value, int | Decimal):
        return None
    number = Decimal(value)
    return number if number.is_finite() else None


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)
