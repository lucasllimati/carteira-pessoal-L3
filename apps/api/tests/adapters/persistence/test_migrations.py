import uuid
from decimal import Decimal

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from sqlalchemy import Connection, Engine, inspect, text
from sqlalchemy.exc import IntegrityError

from carteira.adapters.persistence import models  # noqa: F401 - registra as tabelas
from carteira.adapters.persistence.db import Base
from carteira.domain.income import net_of

pytestmark = pytest.mark.integration

TABLES = {
    "users",
    "sessions",
    "imports",
    "trades",
    "user_asset_classes",
    "allocation_targets",
    "contribution_plans",
    "dollar_conversions",
    "income_events",
    "audit_events",
    "corporate_events",
    "holdings",
    "holding_entries",
    "reserve_goals",
    "index_rates",
    "user_asset_settings",
    "price_history",
    "price_coverage",
    "watchlist_items",
    "notice_marks",
    "price_alerts",
    "basket_prices",
    "tax_opening_losses",
    "user_totp",
    "user_recovery_codes",
    "login_challenges",
    "portfolios",
    "darf_payments",
    "deleted_items",
    "asset_goals",
    "portfolio_shares",
    "user_custom_classes",
    "custom_class_targets",
}


def test_migrations_upgrade_downgrade_and_upgrade_again(migrations: Config, engine: Engine) -> None:
    command.downgrade(migrations, "base")
    assert TABLES.isdisjoint(inspect(engine).get_table_names())

    command.upgrade(migrations, "head")
    assert set(inspect(engine).get_table_names()) >= TABLES


def test_migrations_match_the_models(engine: Engine) -> None:
    with engine.connect() as connection:
        diff = compare_metadata(MigrationContext.configure(connection), Base.metadata)

    assert diff == []


def test_new_asset_classes_are_accepted_after_the_upgrade(engine: Engine) -> None:
    with engine.begin() as connection:
        user_id = connection.scalar(
            text(
                "INSERT INTO users (id, email, password_hash) "
                "VALUES (gen_random_uuid(), 'classes@exemplo.com', 'x') RETURNING id"
            )
        )
        portfolio_id = connection.scalar(
            text(
                "INSERT INTO portfolios (id, user_id, name, is_main) "
                "VALUES (gen_random_uuid(), :user_id, 'Principal', true) RETURNING id"
            ),
            {"user_id": user_id},
        )
        connection.execute(
            text(
                "INSERT INTO allocation_targets (user_id, portfolio_id, currency, asset_class, "
                "target_pct) VALUES (:user_id, :portfolio_id, 'BRL', 'renda_fixa', 100)"
            ),
            {"user_id": user_id, "portfolio_id": portfolio_id},
        )


def test_trades_from_the_statement_are_marked_as_settlement_dates(
    migrations: Config, engine: Engine
) -> None:
    """0008: o que veio do extrato de Movimentação fica com a data da liquidação."""
    command.downgrade(migrations, "0007")
    with engine.begin() as connection:
        user_id = connection.scalar(
            text(
                "INSERT INTO users (id, email, password_hash) "
                "VALUES (gen_random_uuid(), 'liquidacao@exemplo.com', 'x') RETURNING id"
            )
        )
        for source in ("b3_movimentacao", "b3_negociacao"):
            import_id = connection.scalar(
                text(
                    "INSERT INTO imports (id, user_id, source, file_name, file_sha256, "
                    "trades_read, trades_inserted) VALUES (gen_random_uuid(), :user_id, "
                    ":source, 'x.xlsx', :sha, 1, 1) RETURNING id"
                ),
                {"user_id": user_id, "source": source, "sha": source.ljust(64, "0")},
            )
            connection.execute(
                text(
                    "INSERT INTO trades (id, user_id, import_id, trade_date, ticker, side, "
                    "quantity, unit_price, fees, currency, dedupe_key) VALUES "
                    "(gen_random_uuid(), :user_id, :import_id, '2026-03-03', 'ITSA4', 'buy', "
                    "1, 10, 0, 'BRL', :key)"
                ),
                {"user_id": user_id, "import_id": import_id, "key": source},
            )

    command.upgrade(migrations, "head")

    with engine.connect() as connection:
        flags = dict(
            connection.execute(text("SELECT dedupe_key, is_settlement_date FROM trades")).all()
        )
    assert flags == {"b3_movimentacao": True, "b3_negociacao": False}


def test_queries_have_a_statement_timeout(engine: Engine) -> None:
    with engine.connect() as connection:
        assert connection.scalar(text("SHOW statement_timeout")) == "15s"


def test_a_forgotten_open_transaction_is_closed_by_the_server(engine: Engine) -> None:
    """DE-1: conexão parada no meio de uma transação (espera do Yahoo, pedido travado)
    não fica presa para sempre."""
    with engine.connect() as connection:
        assert connection.scalar(text("SHOW idle_in_transaction_session_timeout")) == "1min"


def _user(connection: Connection, email: str) -> object:
    return connection.scalar(
        text(
            "INSERT INTO users (id, email, password_hash) "
            "VALUES (gen_random_uuid(), :email, 'x') RETURNING id"
        ),
        {"email": email},
    )


def _main(connection: Connection, user_id: object) -> object:
    return connection.scalar(
        text("SELECT id FROM portfolios WHERE user_id = :u AND is_main"), {"u": user_id}
    )


def test_history_moves_into_the_main_portfolio(migrations: Config, engine: Engine) -> None:
    """0010/0011: cada pessoa ganha a "Carteira principal" com todo o histórico dela."""
    command.downgrade(migrations, "0009")
    with engine.begin() as connection:
        people = [_user(connection, f"carteira{n}@exemplo.com") for n in range(2)]
        for user_id in people:
            connection.execute(
                text(
                    "INSERT INTO trades (id, user_id, trade_date, ticker, side, quantity, "
                    "unit_price, fees, currency, dedupe_key) VALUES (gen_random_uuid(), :u, "
                    "'2026-03-03', 'ITSA4', 'buy', 1, 10, 0, 'BRL', 'mesma-chave')"
                ),
                {"u": user_id},
            )
            connection.execute(
                text(
                    "INSERT INTO allocation_targets (user_id, currency, asset_class, target_pct) "
                    "VALUES (:u, 'BRL', 'acoes', 100)"
                ),
                {"u": user_id},
            )

    command.upgrade(migrations, "head")

    with engine.connect() as connection:
        for user_id in people:
            portfolios = connection.execute(
                text("SELECT name, is_main FROM portfolios WHERE user_id = :u"), {"u": user_id}
            ).all()
            main = _main(connection, user_id)
            trade_portfolios = connection.scalars(
                text("SELECT portfolio_id FROM trades WHERE user_id = :u"), {"u": user_id}
            ).all()
            target_portfolios = connection.scalars(
                text("SELECT portfolio_id FROM allocation_targets WHERE user_id = :u"),
                {"u": user_id},
            ).all()
            assert portfolios == [("Carteira principal", True)]
            assert trade_portfolios == [main]
            assert target_portfolios == [main]


def test_a_person_has_a_single_main_portfolio(engine: Engine) -> None:
    with engine.begin() as connection:
        user_id = _user(connection, "duas-principais@exemplo.com")
        connection.execute(
            text(
                "INSERT INTO portfolios (id, user_id, name, is_main) "
                "VALUES (gen_random_uuid(), :u, 'Principal', true)"
            ),
            {"u": user_id},
        )

    with pytest.raises(IntegrityError), engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO portfolios (id, user_id, name, is_main) "
                "VALUES (gen_random_uuid(), :u, 'Outra principal', true)"
            ),
            {"u": user_id},
        )


def test_a_row_never_points_to_another_persons_portfolio(engine: Engine) -> None:
    with engine.begin() as connection:
        ana, bia = (_user(connection, f"{n}-fk@exemplo.com") for n in ("ana", "bia"))
        for user_id in (ana, bia):
            connection.execute(
                text(
                    "INSERT INTO portfolios (id, user_id, name, is_main) "
                    "VALUES (gen_random_uuid(), :u, 'Principal', true)"
                ),
                {"u": user_id},
            )
        bia_main = _main(connection, bia)

    with pytest.raises(IntegrityError), engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO trades (id, user_id, portfolio_id, trade_date, ticker, side, "
                "quantity, unit_price, fees, currency, dedupe_key) VALUES (gen_random_uuid(), "
                ":u, :p, '2026-03-03', 'ITSA4', 'buy', 1, 10, 0, 'BRL', 'k')"
            ),
            {"u": ana, "p": bia_main},
        )


def test_the_same_trade_fits_in_two_portfolios_of_the_same_person(engine: Engine) -> None:
    with engine.begin() as connection:
        user_id = _user(connection, "duas-carteiras@exemplo.com")
        for name, is_main in (("Principal", True), ("Carteira 2", False)):
            portfolio_id = connection.scalar(
                text(
                    "INSERT INTO portfolios (id, user_id, name, is_main) "
                    "VALUES (gen_random_uuid(), :u, :n, :m) RETURNING id"
                ),
                {"u": user_id, "n": name, "m": is_main},
            )
            connection.execute(
                text(
                    "INSERT INTO trades (id, user_id, portfolio_id, trade_date, ticker, side, "
                    "quantity, unit_price, fees, currency, dedupe_key) VALUES "
                    "(gen_random_uuid(), :u, :p, '2026-03-03', 'ITSA4', 'buy', 1, 10, 0, "
                    "'BRL', 'mesma-chave')"
                ),
                {"u": user_id, "p": portfolio_id},
            )

        count = connection.scalar(
            text("SELECT count(*) FROM trades WHERE user_id = :u"), {"u": user_id}
        )

    assert count == 2


def test_downgrade_refuses_to_merge_portfolios(migrations: Config, engine: Engine) -> None:
    with engine.begin() as connection:
        user_id = _user(connection, "nao-junta@exemplo.com")
        connection.execute(
            text(
                "INSERT INTO portfolios (id, user_id, name, is_main) VALUES "
                "(gen_random_uuid(), :u, 'Principal', true), "
                "(gen_random_uuid(), :u, 'Carteira 2', false)"
            ),
            {"u": user_id},
        )

    with pytest.raises(RuntimeError, match="mais de uma carteira"):
        command.downgrade(migrations, "0009")

    with engine.begin() as connection:
        connection.execute(text("DELETE FROM users WHERE id = :u"), {"u": user_id})
    command.upgrade(migrations, "head")


def _two_portfolios(connection: Connection, email: str) -> tuple[object, object, object]:
    user_id = _user(connection, email)
    first, second = (
        connection.scalar(
            text(
                "INSERT INTO portfolios (id, user_id, name, is_main) "
                "VALUES (gen_random_uuid(), :u, :n, :m) RETURNING id"
            ),
            {"u": user_id, "n": name, "m": is_main},
        )
        for name, is_main in (("Principal", True), ("Carteira 2", False))
    )
    return user_id, first, second


def test_an_entry_never_points_to_a_holding_of_another_portfolio(engine: Engine) -> None:
    """0012: movimento e investimento são da mesma carteira (FK composta)."""
    with engine.begin() as connection:
        user_id, first, second = _two_portfolios(connection, "movimento@exemplo.com")
        holding = connection.scalar(
            text(
                "INSERT INTO holdings (id, user_id, portfolio_id, name, asset_class, currency) "
                "VALUES (gen_random_uuid(), :u, :p, 'CDB', 'renda_fixa', 'BRL') RETURNING id"
            ),
            {"u": user_id, "p": first},
        )

    with pytest.raises(IntegrityError), engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO holding_entries (id, user_id, portfolio_id, holding_id, entry_date, "
                "kind, amount, dedupe_key) VALUES (gen_random_uuid(), :u, :p, :h, '2026-01-05', "
                "'deposit', 100, 'k')"
            ),
            {"u": user_id, "p": second, "h": holding},
        )


def test_a_row_never_points_to_an_import_of_another_portfolio(engine: Engine) -> None:
    """0012: desfazer uma importação nunca apaga linha de outra carteira."""
    with engine.begin() as connection:
        user_id, first, second = _two_portfolios(connection, "importacao@exemplo.com")
        import_id = connection.scalar(
            text(
                "INSERT INTO imports (id, user_id, portfolio_id, source, file_name, file_sha256, "
                "trades_read, trades_inserted) VALUES (gen_random_uuid(), :u, :p, "
                "'template_csv', 'c.csv', :sha, 1, 1) RETURNING id"
            ),
            {"u": user_id, "p": first, "sha": "a" * 64},
        )

    with pytest.raises(IntegrityError), engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO trades (id, user_id, portfolio_id, import_id, trade_date, ticker, "
                "side, quantity, unit_price, fees, currency, dedupe_key) VALUES "
                "(gen_random_uuid(), :u, :p, :i, '2026-03-03', 'ITSA4', 'buy', 1, 10, 0, "
                "'BRL', 'k')"
            ),
            {"u": user_id, "p": second, "i": import_id},
        )


def test_deleting_an_import_keeps_the_portfolio_of_its_trades(engine: Engine) -> None:
    """`SET NULL (import_id)`: a importação some, a carteira do negócio fica."""
    with engine.begin() as connection:
        user_id, first, _ = _two_portfolios(connection, "set-null@exemplo.com")
        import_id = connection.scalar(
            text(
                "INSERT INTO imports (id, user_id, portfolio_id, source, file_name, file_sha256, "
                "trades_read, trades_inserted) VALUES (gen_random_uuid(), :u, :p, "
                "'template_csv', 'c.csv', :sha, 1, 1) RETURNING id"
            ),
            {"u": user_id, "p": first, "sha": "b" * 64},
        )
        connection.execute(
            text(
                "INSERT INTO trades (id, user_id, portfolio_id, import_id, trade_date, ticker, "
                "side, quantity, unit_price, fees, currency, dedupe_key) VALUES "
                "(gen_random_uuid(), :u, :p, :i, '2026-03-03', 'ITSA4', 'buy', 1, 10, 0, "
                "'BRL', 'k')"
            ),
            {"u": user_id, "p": first, "i": import_id},
        )
        connection.execute(text("DELETE FROM imports WHERE id = :i"), {"i": import_id})

        row = connection.execute(
            text("SELECT portfolio_id, import_id FROM trades WHERE user_id = :u"), {"u": user_id}
        ).one()

    assert (row.portfolio_id, row.import_id) == (first, None)


def test_people_already_in_finance_get_the_new_categories_once(
    migrations: Config, engine: Engine
) -> None:
    """0024: quem já tem categorias ganha as padrão novas; nome igual (sem caixa) fica;
    quem nunca usou Finanças não ganha nada; o downgrade só tira as que nada usa."""
    command.downgrade(migrations, "0023")
    with engine.begin() as connection:
        user, outsider = (
            _user(connection, "fin24@exemplo.com"),
            _user(connection, "x24@exemplo.com"),
        )
        for kind, name in (
            ("income", "Salário"),
            ("income", "pró-labore"),
            ("income", "Retirada de Lucro"),
            ("expense", "Empréstimos"),
        ):
            connection.execute(
                text(
                    "INSERT INTO finance_categories (id, user_id, kind, name) "
                    "VALUES (gen_random_uuid(), :u, :k, :n)"
                ),
                {"u": user, "k": kind, "n": name},
            )

    command.upgrade(migrations, "head")

    with engine.connect() as connection:
        names = set(
            connection.scalars(
                text("SELECT name FROM finance_categories WHERE user_id = :u"), {"u": user}
            ).all()
        )
        nothing = connection.scalar(
            text("SELECT count(*) FROM finance_categories WHERE user_id = :u"), {"u": outsider}
        )
    assert {"Dívidas recebidas", "pró-labore", "Cashback e prêmios"} <= names
    # Equivalentes que a pessoa já tinha: não ganha a nova.
    assert names.isdisjoint(
        {"Pró-labore", "Lucros e dividendos da empresa", "Para terceiros (a receber)"}
    )
    assert nothing == 0

    command.downgrade(migrations, "0023")
    with engine.connect() as connection:
        left = set(
            connection.scalars(
                text("SELECT name FROM finance_categories WHERE user_id = :u"), {"u": user}
            ).all()
        )
    command.upgrade(migrations, "head")
    assert left == {"Salário", "pró-labore", "Retirada de Lucro", "Empréstimos"}


def _account(
    connection: Connection, user_id: object, name: str, *, payer: object = None, card: bool = False
) -> object:
    return connection.scalar(
        text(
            "INSERT INTO finance_accounts (id, user_id, name, institution, kind, currency, "
            "opening_date, closing_day, due_day, payment_account_id) VALUES (gen_random_uuid(), "
            ":u, :n, 'outro', :k, 'BRL', '2026-01-01', :c, :d, :p) RETURNING id"
        ),
        {
            "u": user_id,
            "n": name,
            "k": "credit_card" if card else "checking",
            "c": 1 if card else None,
            "d": 10 if card else None,
            "p": payer,
        },
    )


def test_a_card_is_never_paid_by_another_persons_account(engine: Engine) -> None:
    """0031: a conta que paga a fatura é da mesma pessoa (FK composta)."""
    with engine.begin() as connection:
        ana, bia = (_user(connection, f"{n}-fatura@exemplo.com") for n in ("ana", "bia"))
        hers = _account(connection, bia, "Conta da Bia")

    with pytest.raises(IntegrityError), engine.begin() as connection:
        _account(connection, ana, "Cartão", payer=hers, card=True)


def test_deleting_a_person_takes_cards_and_the_accounts_that_pay_them(engine: Engine) -> None:
    with engine.begin() as connection:
        user_id = _user(connection, "apaga-fatura@exemplo.com")
        payer = _account(connection, user_id, "Conta")
        _account(connection, user_id, "Cartão", payer=payer, card=True)

    with engine.begin() as connection:
        connection.execute(text("DELETE FROM users WHERE id = :u"), {"u": user_id})

        left = connection.scalar(
            text("SELECT count(*) FROM finance_accounts WHERE user_id = :u"), {"u": user_id}
        )
    assert left == 0


def test_card_payers_that_point_nowhere_are_cleared_before_the_key(
    migrations: Config, engine: Engine
) -> None:
    """0031: o que apontava para conta que não existe, ou de outra pessoa, fica vazio."""
    command.downgrade(migrations, "0030")
    with engine.begin() as connection:
        ana, bia = (_user(connection, f"{n}-limpa@exemplo.com") for n in ("ana", "bia"))
        payer = _account(connection, ana, "Conta")
        hers = _account(connection, bia, "Conta da Bia")
        _account(connection, ana, "Certo", payer=payer, card=True)
        _account(connection, ana, "Alheio", payer=hers, card=True)
        _account(connection, ana, "Sumido", payer=uuid.uuid4(), card=True)

    command.upgrade(migrations, "head")

    with engine.connect() as connection:
        payers = dict(
            connection.execute(
                text(
                    "SELECT name, payment_account_id FROM finance_accounts "
                    "WHERE user_id = :u AND kind = 'credit_card'"
                ),
                {"u": ana},
            ).all()
        )
    assert payers == {"Certo": payer, "Alheio": None, "Sumido": None}


def test_a_trade_needs_a_known_currency(engine: Engine) -> None:
    """0046: `trades.currency` tem o mesmo check de moeda das outras tabelas."""
    with engine.begin() as connection:
        user_id = _user(connection, "moeda-trade@exemplo.com")
        portfolio_id = connection.scalar(
            text(
                "INSERT INTO portfolios (id, user_id, name, is_main) "
                "VALUES (gen_random_uuid(), :u, 'Principal', true) RETURNING id"
            ),
            {"u": user_id},
        )

    with pytest.raises(IntegrityError), engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO trades (id, user_id, portfolio_id, trade_date, ticker, side, "
                "quantity, unit_price, fees, currency, dedupe_key) VALUES (gen_random_uuid(), "
                ":u, :p, '2026-03-03', 'ITSA4', 'buy', 1, 10, 0, 'EUR', 'moeda')"
            ),
            {"u": user_id, "p": portfolio_id},
        )


def _exclusion(connection: Connection, user_id: object, portfolio_id: object, kind: str) -> None:
    connection.execute(
        text(
            "INSERT INTO import_exclusions (id, user_id, portfolio_id, kind, dedupe_key) "
            "VALUES (gen_random_uuid(), :u, :p, :k, :key)"
        ),
        {"u": user_id, "p": portfolio_id, "k": kind, "key": f"chave-{kind}"},
    )


def test_an_exclusion_has_a_known_kind(engine: Engine) -> None:
    """0063 e 0075: `import_exclusions.kind` aceita evento e renda fixa e recusa o resto."""
    with engine.begin() as connection:
        user_id, main, _ = _two_portfolios(connection, "exclusao-tipos@exemplo.com")
        for kind in ("trade", "income", "event", "fixed"):
            _exclusion(connection, user_id, main, kind)

    with pytest.raises(IntegrityError), engine.begin() as connection:
        _exclusion(connection, user_id, main, "other")


def test_downgrade_forgets_the_excluded_events_and_keeps_the_rest(
    migrations: Config, engine: Engine
) -> None:
    """0063: o check antigo não aceita `event`; as chaves de evento saem, as outras ficam."""
    with engine.begin() as connection:
        user_id, main, _ = _two_portfolios(connection, "exclusao-volta@exemplo.com")
        for kind in ("trade", "event"):
            _exclusion(connection, user_id, main, kind)

    command.downgrade(migrations, "0062")

    with engine.connect() as connection:
        kinds = connection.scalars(
            text("SELECT kind FROM import_exclusions WHERE user_id = :u"), {"u": user_id}
        ).all()
    assert kinds == ["trade"]
    command.upgrade(migrations, "head")


def test_downgrade_forgets_the_excluded_fixed_income_and_keeps_the_rest(
    migrations: Config, engine: Engine
) -> None:
    """0075: o check antigo não aceita `fixed`; essas chaves saem, as outras ficam."""
    with engine.begin() as connection:
        user_id, main, _ = _two_portfolios(connection, "exclusao-renda-fixa@exemplo.com")
        for kind in ("event", "fixed"):
            _exclusion(connection, user_id, main, kind)

    command.downgrade(migrations, "0078")

    with engine.connect() as connection:
        kinds = connection.scalars(
            text("SELECT kind FROM import_exclusions WHERE user_id = :u"), {"u": user_id}
        ).all()
    assert kinds == ["event"]
    command.upgrade(migrations, "head")


def _event_sql(kind: str, unit_cost: str, currency: str = "BRL") -> str:
    return (  # valores fixos do próprio teste, nunca de fora
        "INSERT INTO corporate_events (id, user_id, portfolio_id, event_date, ticker, kind, "  # noqa: S608
        "quantity, currency, unit_cost, dedupe_key) VALUES (gen_random_uuid(), :u, :p, "
        f"'2020-06-15', 'HGLG11', '{kind}', 10, '{currency}', {unit_cost}, '{kind}')"
    )


@pytest.mark.parametrize(("unit_cost", "currency"), [("NULL", "BRL"), ("0", "BRL"), ("1", "USD")])
def test_an_amortization_has_a_value_in_reais(
    engine: Engine, unit_cost: str, currency: str
) -> None:
    with engine.begin() as connection:
        user_id, main, _ = _two_portfolios(connection, f"amort-{unit_cost}@exemplo.com")
    with pytest.raises(IntegrityError), engine.begin() as connection:
        connection.execute(
            text(_event_sql("amortization", unit_cost, currency)), {"u": user_id, "p": main}
        )


def test_downgrade_forgets_the_amortizations_and_keeps_the_rest(
    migrations: Config, engine: Engine
) -> None:
    """0079: o check antigo não aceita `amortization`; essas linhas saem, as outras ficam."""
    with engine.begin() as connection:
        user_id, main, _ = _two_portfolios(connection, "amortizacao-volta@exemplo.com")
        for kind in ("bonus", "amortization"):
            connection.execute(text(_event_sql(kind, "8.5")), {"u": user_id, "p": main})

    command.downgrade(migrations, "0075")

    with engine.connect() as connection:
        kinds = connection.scalars(
            text("SELECT kind FROM corporate_events WHERE user_id = :u"), {"u": user_id}
        ).all()
    assert kinds == ["bonus"]
    command.upgrade(migrations, "head")


def _income_sql(per_share: str, origin: str, ex_date: str, quantity: str, key: str) -> str:
    return (  # valores fixos do próprio teste, nunca de fora
        "INSERT INTO income_events (id, user_id, portfolio_id, ticker, kind, pay_date, "  # noqa: S608
        "ex_date, quantity, amount, currency, dedupe_key, origin, per_share) VALUES "
        f"(gen_random_uuid(), :u, :p, 'HGLG11', 'rendimento', '2020-06-15', {ex_date}, "
        f"{quantity}, 11, 'BRL', '{key}', '{origin}', {per_share})"
    )


@pytest.mark.parametrize(
    ("origin", "ex_date", "quantity"),
    [
        ("import", "'2020-05-29'", "10"),  # o do extrato não é por cota
        ("auto", "NULL", "10"),  # o estimado também precisa da data com (0048)
        ("manual", "NULL", "10"),  # sem data com não dá para refazer
        ("manual", "'2020-05-29'", "NULL"),
    ],
)
def test_per_share_needs_date_and_quantity_and_is_never_imported(
    engine: Engine, origin: str, ex_date: str, quantity: str
) -> None:
    """0047 e 0048: o por cota (ADR 0023 e 0025) só existe no manual e no estimado, com
    data com e quantidade; nunca no do extrato."""
    with engine.begin() as connection:
        user_id = _user(connection, f"por-cota-{origin}-{ex_date[:3]}-{quantity}@exemplo.com")
        portfolio_id = connection.scalar(
            text(
                "INSERT INTO portfolios (id, user_id, name, is_main) "
                "VALUES (gen_random_uuid(), :u, 'Principal', true) RETURNING id"
            ),
            {"u": user_id},
        )
        connection.execute(
            text(_income_sql("1.10", "manual", "'2020-05-29'", "10", "certo")),
            {"u": user_id, "p": portfolio_id},
        )

    with pytest.raises(IntegrityError), engine.begin() as connection:
        connection.execute(
            text(_income_sql("1.10", origin, ex_date, quantity, "errado")),
            {"u": user_id, "p": portfolio_id},
        )


def test_dollar_estimates_become_net_and_the_downgrade_gives_the_gross_back(
    migrations: Config, engine: Engine
) -> None:
    """0066: só o estimado do Yahoo em dólar perde os 30% dos EUA; o resto fica igual."""
    with engine.begin() as connection:
        user_id, main, _ = _two_portfolios(connection, "retido-eua@exemplo.com")
    command.downgrade(migrations, "0065")
    rows = [("auto", "USD"), ("auto", "BRL"), ("manual", "USD")]
    with engine.begin() as connection:
        for origin, currency in rows:
            sql = _income_sql("1.10", origin, "'2020-05-29'", "10", f"{origin}-{currency}")
            connection.execute(
                text(sql.replace("'BRL'", f"'{currency}'")), {"u": user_id, "p": main}
            )
        for gross in ("0.05", "0.15", "0.35"):  # empate de meio centavo
            sql = _income_sql("1.10", "auto", "'2020-05-29'", "10", f"tie-{gross}")
            sql = sql.replace("'BRL'", "'USD'").replace(" 11, ", f" {gross}, ")
            connection.execute(text(sql), {"u": user_id, "p": main})

    def amounts() -> dict[str, tuple[str, str | None]]:
        with engine.connect() as connection:
            found = connection.execute(
                text(
                    "SELECT dedupe_key, amount::text, gross_amount::text FROM income_events "
                    "WHERE user_id = :u"
                ),
                {"u": user_id},
            )
            return {key: (amount, gross) for key, amount, gross in found}

    before = amounts()
    assert {before[f"{origin}-{currency}"] for origin, currency in rows} == {("11.00", None)}
    command.upgrade(migrations, "head")
    ties = {gross: net_of(Decimal(gross), Decimal("0.30")) for gross in ("0.05", "0.15", "0.35")}
    assert amounts() == {
        **before,
        "auto-USD": ("7.70", "11.00"),
        **{f"tie-{gross}": (str(net), gross) for gross, net in ties.items()},
    }
    command.downgrade(migrations, "0065")
    assert amounts() == before
    command.upgrade(migrations, "head")
