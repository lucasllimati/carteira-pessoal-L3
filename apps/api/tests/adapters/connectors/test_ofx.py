"""Leitor OFX (extrato bancário v1 SGML e v2 XML): golden files sintéticos e arquivo hostil."""

import json
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from carteira.adapters.connectors.ofx.parser import (
    MAX_TRANSACTIONS,
    OfxFileError,
    OfxStatement,
    parse_ofx,
)

FIXTURES = Path(__file__).parents[2] / "fixtures" / "ofx"


def as_json(statement: OfxStatement) -> dict[str, object]:
    return {
        "account_number": statement.account_number,
        "currency": statement.currency,
        "balance": str(statement.balance) if statement.balance is not None else None,
        "balance_date": statement.balance_date.isoformat() if statement.balance_date else None,
        "transactions": [
            {
                "fitid": t.fitid,
                "posted": t.posted.isoformat(),
                "amount": str(t.amount),
                "description": t.description,
            }
            for t in statement.transactions
        ],
        "errors": [{"line": e.line, "message": e.message} for e in statement.errors],
    }


@pytest.mark.parametrize("name", ["banco-v1", "banco-v2"])
def test_golden_files(name: str) -> None:
    content = (FIXTURES / f"{name}.ofx").read_bytes()
    expected = json.loads((FIXTURES / f"{name}.expected.json").read_text(encoding="utf-8"))

    assert as_json(parse_ofx(content)) == expected


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"data;ticker;operacao\n",
        b"\x89PNG\r\n\x1a\n",
        "<OFX>".encode("utf-16"),
    ],
)
def test_something_that_is_not_ofx_is_a_file_error(content: bytes) -> None:
    with pytest.raises(OfxFileError):
        parse_ofx(content)


def test_too_many_transactions_is_a_file_error() -> None:
    line = "<STMTTRN><DTPOSTED>20261101<TRNAMT>-1.00<FITID>{n}<MEMO>X</STMTTRN>"
    body = "".join(line.format(n=n) for n in range(MAX_TRANSACTIONS + 1))

    with pytest.raises(OfxFileError):
        parse_ofx(f"<OFX><BANKTRANLIST>{body}</BANKTRANLIST></OFX>".encode())


def test_absurd_values_and_texts_are_line_errors_not_crashes() -> None:
    long_text = "A" * 10_000
    content = (
        "<OFX><STMTTRN><DTPOSTED>20261101<TRNAMT>1E999<FITID>1<MEMO>x</STMTTRN>"
        "<STMTTRN><DTPOSTED>20261101<TRNAMT>0,00<FITID>2<MEMO>x</STMTTRN>"
        f"<STMTTRN><DTPOSTED>20261101<TRNAMT>-5,00<FITID>3<MEMO>{long_text}</STMTTRN>"
        "<STMTTRN><DTPOSTED>18000101<TRNAMT>-5,00<FITID>4<MEMO>x</STMTTRN></OFX>"
    ).encode()

    statement = parse_ofx(content)

    assert [t.fitid for t in statement.transactions] == ["3"]
    assert len(statement.transactions[0].description) == 200
    assert [e.line for e in statement.errors] == [1, 2, 4]


def test_invisible_and_control_characters_are_removed_from_descriptions() -> None:
    content = (
        "<OFX><STMTTRN><DTPOSTED>20261101<TRNAMT>-5,00<MEMO>Loja\u202e\u200b  X</STMTTRN></OFX>"
    )

    [item] = parse_ofx(content.encode()).transactions

    assert item.description == "Loja X"


def _one(amount: str, extra: str = "") -> bytes:
    return (
        f"<OFX>{extra}<STMTTRN><DTPOSTED>20261101<TRNAMT>{amount}<FITID>1<MEMO>x</STMTTRN></OFX>"
    ).encode()


def test_fractions_of_a_cent_are_a_line_error_not_a_zero() -> None:
    statement = parse_ofx(_one("0.001"))

    assert statement.transactions == []
    assert [e.line for e in statement.errors] == [1]


def test_thousands_with_comma_and_decimal_point() -> None:
    [item] = parse_ofx(_one("-1,234.56")).transactions

    assert str(item.amount) == "-1234.56"


def test_a_zero_bank_balance_is_kept() -> None:
    extra = "<LEDGERBAL><BALAMT>0,00<DTASOF>20261130</LEDGERBAL>"

    assert str(parse_ofx(_one("-1,00", extra)).balance) == "0.00"


def test_an_unknown_currency_is_reported_as_is() -> None:
    assert parse_ofx(_one("-1,00", "<CURDEF>EUR")).currency == "EUR"


def test_several_statements_in_one_file_are_refused() -> None:
    content = b"<OFX><STMTRS><CURDEF>BRL</STMTRS><CCSTMTRS><CURDEF>BRL</CCSTMTRS></OFX>"

    with pytest.raises(OfxFileError):
        parse_ofx(content)


def test_a_card_statement_says_it_is_a_card() -> None:
    content = (
        b"<OFX><CREDITCARDMSGSRSV1><CCSTMTTRNRS><CCSTMTRS><CURDEF>BRL"
        b"<CCACCTFROM><ACCTID>5555444433332222</CCACCTFROM><BANKTRANLIST>"
        b"<STMTTRN><DTPOSTED>20261103<TRNAMT>-12,50<FITID>C1<MEMO>Padaria</STMTTRN>"
        b"</BANKTRANLIST></CCSTMTRS></CCSTMTTRNRS></CREDITCARDMSGSRSV1></OFX>"
    )

    statement = parse_ofx(content)

    assert (statement.kind, statement.account_number) == ("card", "5555444433332222")
    assert parse_ofx(_one("-1,00")).kind == "bank"


@settings(max_examples=200)
@given(st.data())
def test_a_truncated_file_keeps_a_prefix_of_the_rows_or_is_a_file_error(
    data: st.DataObject,
) -> None:
    """Arquivo cortado (download interrompido): nunca outro erro, nunca lançamento a mais
    ou pela metade; só os lançamentos completos do começo, na ordem."""
    content = (FIXTURES / "banco-v1.ofx").read_bytes()
    full = parse_ofx(content).transactions
    cut = data.draw(st.integers(0, len(content)))

    try:
        statement = parse_ofx(content[:cut])
    except OfxFileError:
        return

    assert statement.transactions == full[: len(statement.transactions)]


def test_a_file_cut_before_the_first_row_has_no_rows() -> None:
    content = (FIXTURES / "banco-v1.ofx").read_bytes()

    statement = parse_ofx(content[: content.upper().find(b"<STMTTRN>")])

    assert (statement.transactions, statement.errors) == ([], [])
