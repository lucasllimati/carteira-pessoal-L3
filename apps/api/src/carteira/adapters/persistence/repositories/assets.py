"""Ativos: cadastro, códigos antigos, grupos, ajustes e lista de acompanhamento."""

import uuid
from collections.abc import Collection, Iterable, Mapping, Sequence
from decimal import Decimal

from sqlalchemy import (
    String,
    case,
    column,
    delete,
    exists,
    func,
    select,
    update,
    values,
)
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, aliased

from carteira.adapters.persistence.models import (
    AllocationTargetRow,
    AssetClassRow,
    AssetGoalRow,
    AssetGroupRow,
    AssetProfileRow,
    AssetSettingsRow,
    CorporateEventRow,
    CustomClassRow,
    CustomClassTargetRow,
    IncomeEventRow,
    TickerAliasRow,
    TradeRow,
    WatchlistItemRow,
)
from carteira.adapters.persistence.repositories.base import _PortfolioScoped
from carteira.domain.money import Currency
from carteira.domain.ticker_alias import resolve

_LEDGER_ROWS = (TradeRow, CorporateEventRow, IncomeEventRow)


_TWIN_DAYS = 5


class AssetGroupRepository:
    """Códigos agrupados à mão da pessoa (ADR 0029), em todas as carteiras dela."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def mapping(self, user_id: uuid.UUID) -> dict[str, str]:
        rows = self._session.execute(
            select(AssetGroupRow.ticker, AssetGroupRow.parent_ticker).where(
                AssetGroupRow.user_id == user_id
            )
        )
        return {row.ticker: row.parent_ticker for row in rows}

    def save(self, user_id: uuid.UUID, ticker: str, parent: str) -> None:
        self._session.execute(
            insert(AssetGroupRow)
            .values(user_id=user_id, ticker=ticker, parent_ticker=parent)
            .on_conflict_do_update(
                index_elements=["user_id", "ticker"],
                set_={"parent_ticker": parent, "updated_at": func.now()},
            )
        )

    def delete(self, user_id: uuid.UUID, ticker: str) -> bool:
        removed = self._session.scalar(
            delete(AssetGroupRow)
            .where(AssetGroupRow.user_id == user_id, AssetGroupRow.ticker == ticker)
            .returning(AssetGroupRow.ticker)
        )
        return removed is not None


class TickerAliasRepository:
    """Trocas de código da pessoa (ADR 0013) e o recálculo das linhas que elas pedem.

    Por pessoa: a troca vale em todas as carteiras dela. Toda negociação, evento e
    provento guarda o código com que entrou (o original): `ticker_before` quando o código
    de hoje é outro. `reapply` recalcula o código de hoje a partir do original seguindo as
    trocas, então registrar, desfazer ou redirecionar uma troca, em qualquer ordem, e
    gravar linhas novas com o código do arquivo dão sempre o mesmo resultado. As chaves de
    deduplicação não mudam. `merge_settings` junta classe, cadastro, teto e metas.
    """

    def __init__(self, session: Session) -> None:
        self._session = session

    def mapping(self, user_id: uuid.UUID) -> dict[str, str]:
        rows = self._session.execute(
            select(TickerAliasRow.old_ticker, TickerAliasRow.new_ticker).where(
                TickerAliasRow.user_id == user_id
            )
        )
        return {row.old_ticker: row.new_ticker for row in rows}

    def list_rows(self, user_id: uuid.UUID) -> Sequence[TickerAliasRow]:
        return self._session.scalars(
            select(TickerAliasRow)
            .where(TickerAliasRow.user_id == user_id)
            .order_by(TickerAliasRow.old_ticker)
        ).all()

    def save(self, user_id: uuid.UUID, old: str, new: str) -> None:
        self._session.execute(
            insert(TickerAliasRow)
            .values(user_id=user_id, old_ticker=old, new_ticker=new)
            .on_conflict_do_update(
                index_elements=["user_id", "old_ticker"],
                set_={"new_ticker": new, "updated_at": func.now()},
            )
        )

    def delete(self, user_id: uuid.UUID, old: str) -> str | None:
        """Apaga a troca e devolve o código novo que ela tinha (`None` se não existia)."""
        return self._session.scalar(
            delete(TickerAliasRow)
            .where(TickerAliasRow.user_id == user_id, TickerAliasRow.old_ticker == old)
            .returning(TickerAliasRow.new_ticker)
        )

    def _originals(self, user_id: uuid.UUID) -> set[str]:
        """Códigos originais das linhas que hoje estão com outro código."""
        found: set[str] = set()
        for row in _LEDGER_ROWS:
            found.update(
                code
                for code in self._session.scalars(
                    select(row.ticker_before)
                    .where(row.user_id == user_id, row.ticker_before.is_not(None))
                    .distinct()
                )
                if code is not None
            )
        return found

    def reapply(
        self,
        user_id: uuid.UUID,
        mapping: Mapping[str, str],
        codes: Iterable[str] | None = None,
    ) -> int:
        """O código de hoje de cada linha é `resolve(trocas, original)`. Recalcula as
        linhas cujo original está em `codes` (todas as envolvidas em alguma troca, se
        `None`) e devolve quantas mudaram."""
        wanted = set(mapping) | self._originals(user_id) if codes is None else set(codes)
        pairs = [(code, resolve(mapping, code)) for code in sorted(wanted)]
        if not pairs:
            return 0
        renames = values(
            column("orig", String(12)), column("target", String(12)), name="renames"
        ).data(pairs)
        changed = 0
        for row in _LEDGER_ROWS:
            changed += len(
                self._session.scalars(
                    update(row)
                    .where(
                        row.user_id == user_id,
                        func.coalesce(row.ticker_before, row.ticker) == renames.c.orig,
                        row.ticker != renames.c.target,
                    )
                    .values(
                        ticker=renames.c.target,
                        ticker_before=case(
                            (renames.c.target == renames.c.orig, None), else_=renames.c.orig
                        ),
                    )
                    .returning(row.id)
                ).all()
            )
        return changed

    def twin_trades(self, user_id: uuid.UUID, ticker: str, joined: Collection[str]) -> int:
        """Negociações que acabaram de ser juntadas (original em `joined`) e têm uma gêmea
        de outro código do mesmo papel: mesma carteira, lado, quantidade e preço, até 5
        dias de diferença. Talvez a mesma operação lançada por duas fontes antes da troca.
        `EXISTS` para na primeira gêmea de cada linha."""
        row, twin = aliased(TradeRow), aliased(TradeRow)
        original = func.coalesce(row.ticker_before, row.ticker)
        twin_original = func.coalesce(twin.ticker_before, twin.ticker)
        has_twin = (
            exists()
            .where(
                twin.user_id == user_id,
                twin.portfolio_id == row.portfolio_id,
                twin.ticker == ticker,
                twin_original.not_in(list(joined)),
                twin.side == row.side,
                twin.quantity == row.quantity,
                twin.unit_price == row.unit_price,
                func.abs(twin.trade_date - row.trade_date) <= _TWIN_DAYS,
            )
            .correlate(row)
        )
        found = self._session.scalar(
            select(func.count(row.id)).where(
                row.user_id == user_id,
                row.ticker == ticker,
                original.in_(list(joined)),
                has_twin,
            )
        )
        return found or 0

    def merge_settings(self, user_id: uuid.UUID, old: str, new: str) -> None:
        """Classe, cadastro, teto e metas do código antigo vão para o novo. Se o novo já
        tem os seus, valem os dele, e cada campo vazio dele é completado com o do antigo."""
        self._merge_class(user_id, old, new)
        self._merge_profile(user_id, old, new)
        self._merge_asset_settings(user_id, old, new)
        self._merge_asset_goals(user_id, old, new)

    def _merge_class(self, user_id: uuid.UUID, old: str, new: str) -> None:
        twin = aliased(AssetClassRow)
        self._session.execute(
            update(AssetClassRow)
            .where(
                AssetClassRow.user_id == user_id,
                AssetClassRow.ticker == old,
                ~exists()
                .where(twin.user_id == user_id, twin.ticker == new)
                .correlate(AssetClassRow),
            )
            .values(ticker=new)
        )
        self._session.execute(
            delete(AssetClassRow).where(
                AssetClassRow.user_id == user_id, AssetClassRow.ticker == old
            )
        )

    def _merge_profile(self, user_id: uuid.UUID, old: str, new: str) -> None:
        source = aliased(AssetProfileRow)
        fields = (
            "sector",
            "segment",
            "category",
            "manager",
            "administrator",
            "region",
            "notes",
            "annual_fee_pct",
        )
        # CNPJ e razão social andam juntos: os do código novo, ou (sem nenhum) os do antigo.
        mine = AssetProfileRow.cnpj.is_not(None) | AssetProfileRow.legal_name.is_not(None)
        pair = {
            name: case((mine, getattr(AssetProfileRow, name)), else_=getattr(source, name))
            for name in ("cnpj", "legal_name")
        }
        self._session.execute(
            update(AssetProfileRow)
            .where(
                AssetProfileRow.user_id == user_id,
                AssetProfileRow.ticker == new,
                source.user_id == AssetProfileRow.user_id,
                source.ticker == old,
            )
            .values(
                {
                    **{
                        name: func.coalesce(getattr(AssetProfileRow, name), getattr(source, name))
                        for name in fields
                    },
                    **pair,
                }
            )
        )
        twin = aliased(AssetProfileRow)
        self._session.execute(
            update(AssetProfileRow)
            .where(
                AssetProfileRow.user_id == user_id,
                AssetProfileRow.ticker == old,
                ~exists()
                .where(twin.user_id == user_id, twin.ticker == new)
                .correlate(AssetProfileRow),
            )
            .values(ticker=new)
        )
        self._session.execute(
            delete(AssetProfileRow).where(
                AssetProfileRow.user_id == user_id, AssetProfileRow.ticker == old
            )
        )

    def _merge_asset_settings(self, user_id: uuid.UUID, old: str, new: str) -> None:
        """Por carteira: o teto e a meta do novo valem; os que faltam vêm do antigo (o teto
        só na mesma moeda)."""
        source = aliased(AssetSettingsRow)
        keep_target = AssetSettingsRow.target_pct.is_not(None)
        self._session.execute(
            update(AssetSettingsRow)
            .where(
                AssetSettingsRow.user_id == user_id,
                AssetSettingsRow.ticker == new,
                source.user_id == AssetSettingsRow.user_id,
                source.portfolio_id == AssetSettingsRow.portfolio_id,
                source.ticker == old,
            )
            .values(
                ceiling_price=case(
                    (
                        AssetSettingsRow.currency == source.currency,
                        func.coalesce(AssetSettingsRow.ceiling_price, source.ceiling_price),
                    ),
                    else_=AssetSettingsRow.ceiling_price,
                ),
                target_class=case(
                    (keep_target, AssetSettingsRow.target_class), else_=source.target_class
                ),
                target_custom_class_id=case(
                    (keep_target, AssetSettingsRow.target_custom_class_id),
                    else_=source.target_custom_class_id,
                ),
                target_pct=case(
                    (keep_target, AssetSettingsRow.target_pct), else_=source.target_pct
                ),
            )
        )
        twin = aliased(AssetSettingsRow)
        self._session.execute(
            update(AssetSettingsRow)
            .where(
                AssetSettingsRow.user_id == user_id,
                AssetSettingsRow.ticker == old,
                ~exists()
                .where(
                    twin.user_id == user_id,
                    twin.portfolio_id == AssetSettingsRow.portfolio_id,
                    twin.ticker == new,
                )
                .correlate(AssetSettingsRow),
            )
            .values(ticker=new)
        )
        self._session.execute(
            delete(AssetSettingsRow).where(
                AssetSettingsRow.user_id == user_id, AssetSettingsRow.ticker == old
            )
        )

    def _merge_asset_goals(self, user_id: uuid.UUID, old: str, new: str) -> None:
        """Por carteira: se o código novo já tem metas, valem as dele; senão, as do antigo."""
        twin = aliased(AssetGoalRow)
        self._session.execute(
            update(AssetGoalRow)
            .where(
                AssetGoalRow.user_id == user_id,
                AssetGoalRow.ticker == old,
                ~exists()
                .where(
                    twin.user_id == user_id,
                    twin.portfolio_id == AssetGoalRow.portfolio_id,
                    twin.ticker == new,
                )
                .correlate(AssetGoalRow),
            )
            .values(ticker=new)
        )
        self._session.execute(
            delete(AssetGoalRow).where(AssetGoalRow.user_id == user_id, AssetGoalRow.ticker == old)
        )


class _WithWatched:
    """Cadastro e classe também valem para o ativo acompanhado, que não tem lançamento."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def watched(self, user_id: uuid.UUID) -> dict[str, Currency]:
        """Os ativos da lista de acompanhamento da pessoa, com a moeda de cada um."""
        rows = self._session.execute(
            select(WatchlistItemRow.ticker, WatchlistItemRow.currency).where(
                WatchlistItemRow.user_id == user_id
            )
        )
        return {row.ticker: Currency(row.currency) for row in rows}


class AssetProfileRepository(_WithWatched):
    """Cadastro dos ativos da pessoa (setor, segmento, gestora, região escolhida)."""

    def list_rows(self, user_id: uuid.UUID) -> dict[str, AssetProfileRow]:
        rows = self._session.scalars(
            select(AssetProfileRow)
            .where(AssetProfileRow.user_id == user_id)
            .order_by(AssetProfileRow.ticker)
        )
        return {row.ticker: row for row in rows}

    def save(
        self,
        user_id: uuid.UUID,
        ticker: str,
        *,
        sector: str | None,
        segment: str | None,
        manager: str | None,
        administrator: str | None,
        region: str | None,
        cnpj: str | None = None,
        legal_name: str | None = None,
        category: str | None = None,
        keep_category: bool = False,
    ) -> None:
        values = {
            "category": category,
            "sector": sector,
            "segment": segment,
            "manager": manager,
            "administrator": administrator,
            "region": region,
            "cnpj": cnpj,
            "legal_name": legal_name,
        }
        if keep_category:
            del values["category"]
        self._session.execute(
            insert(AssetProfileRow)
            .values(user_id=user_id, ticker=ticker, **values)
            .on_conflict_do_update(
                index_elements=["user_id", "ticker"], set_={**values, "updated_at": func.now()}
            )
        )

    def save_notes(self, user_id: uuid.UUID, ticker: str, notes: str | None) -> None:
        """Só a anotação: o resto do cadastro fica como está (e vice-versa no `save`)."""
        self._session.execute(
            insert(AssetProfileRow)
            .values(user_id=user_id, ticker=ticker, notes=notes)
            .on_conflict_do_update(
                index_elements=["user_id", "ticker"],
                set_={"notes": notes, "updated_at": func.now()},
            )
        )

    def save_fee(self, user_id: uuid.UUID, ticker: str, annual_fee_pct: Decimal | None) -> None:
        """Só a taxa de administração, como a anotação: o resto do cadastro não muda."""
        self._session.execute(
            insert(AssetProfileRow)
            .values(user_id=user_id, ticker=ticker, annual_fee_pct=annual_fee_pct)
            .on_conflict_do_update(
                index_elements=["user_id", "ticker"],
                set_={"annual_fee_pct": annual_fee_pct, "updated_at": func.now()},
            )
        )

    def fill(
        self,
        user_id: uuid.UUID,
        ticker: str,
        *,
        sector: str | None = None,
        segment: str | None = None,
        manager: str | None = None,
        administrator: str | None = None,
        region: str | None = None,
        cnpj: str | None = None,
        legal_name: str | None = None,
    ) -> None:
        """Sugestão (lista fixa, B3, CVM, Yahoo): preenche só o que está vazio, no próprio SQL
        (uma gravação da pessoa ao mesmo tempo nunca é sobrescrita)."""
        values = {
            "sector": sector,
            "segment": segment,
            "manager": manager,
            "administrator": administrator,
            "region": region,
            "cnpj": cnpj,
            "legal_name": legal_name,
        }
        table = AssetProfileRow.__table__
        statement = insert(AssetProfileRow).values(user_id=user_id, ticker=ticker, **values)
        kept = {name: func.coalesce(table.c[name], statement.excluded[name]) for name in values}
        self._session.execute(
            statement.on_conflict_do_update(
                index_elements=["user_id", "ticker"], set_={**kept, "updated_at": func.now()}
            )
        )

    def delete(self, user_id: uuid.UUID, ticker: str) -> bool:
        """Apaga o cadastro; com anotação, taxa ou categoria (só da pessoa), limpa o resto e
        elas ficam."""
        mine = (
            AssetProfileRow.notes.is_not(None)
            | AssetProfileRow.annual_fee_pct.is_not(None)
            | AssetProfileRow.category.is_not(None)
        )
        where = (AssetProfileRow.user_id == user_id, AssetProfileRow.ticker == ticker)
        removed = self._session.scalars(
            delete(AssetProfileRow).where(*where, ~mine).returning(AssetProfileRow.ticker)
        ).all()
        kept = self._session.scalars(
            update(AssetProfileRow)
            .where(*where, mine)
            .values(
                sector=None,
                segment=None,
                manager=None,
                administrator=None,
                region=None,
                cnpj=None,
                legal_name=None,
                updated_at=func.now(),
            )
            .returning(AssetProfileRow.ticker)
        ).all()
        return bool(removed or kept)


class AssetRepository(_WithWatched):
    """Classe escolhida pela pessoa para cada ativo (sem linha = vale a sugestão)."""

    def classes(self, user_id: uuid.UUID) -> dict[str, str]:
        rows = self._session.execute(
            select(AssetClassRow.ticker, AssetClassRow.asset_class).where(
                AssetClassRow.user_id == user_id
            )
        )
        return {row.ticker: row.asset_class for row in rows}

    def set_class(
        self,
        user_id: uuid.UUID,
        ticker: str,
        asset_class: str,
        custom_class_id: uuid.UUID | None = None,
    ) -> None:
        """Grava a classe-base e, se houver, a classe criada pela pessoa (sem ela, limpa)."""
        values = {"asset_class": asset_class, "custom_class_id": custom_class_id}
        statement = (
            insert(AssetClassRow)
            .values(user_id=user_id, ticker=ticker, **values)
            .on_conflict_do_update(
                index_elements=["user_id", "ticker"],
                set_={**values, "updated_at": func.now()},
            )
        )
        self._session.execute(statement)

    def assigned_custom(self, user_id: uuid.UUID) -> dict[str, uuid.UUID]:
        """Os ativos que estão numa classe criada pela pessoa."""
        rows = self._session.execute(
            select(AssetClassRow.ticker, AssetClassRow.custom_class_id).where(
                AssetClassRow.user_id == user_id, AssetClassRow.custom_class_id.is_not(None)
            )
        )
        return {row.ticker: row.custom_class_id for row in rows}

    def custom_rows(self, user_id: uuid.UUID) -> Sequence[CustomClassRow]:
        return self._session.scalars(
            select(CustomClassRow)
            .where(CustomClassRow.user_id == user_id)
            .order_by(CustomClassRow.currency, CustomClassRow.name, CustomClassRow.id)
        ).all()

    def add_custom(
        self, user_id: uuid.UUID, *, name: str, currency: str, base_class: str
    ) -> CustomClassRow:
        row = CustomClassRow(user_id=user_id, name=name, currency=currency, base_class=base_class)
        self._session.add(row)
        self._session.flush()
        return row

    def rename_custom(self, user_id: uuid.UUID, class_id: uuid.UUID, name: str) -> None:
        self._session.execute(
            update(CustomClassRow)
            .where(CustomClassRow.user_id == user_id, CustomClassRow.id == class_id)
            .values(name=name, updated_at=func.now())
        )

    def delete_custom(self, user_id: uuid.UUID, class_id: uuid.UUID) -> None:
        """Apaga a classe criada, em todas as carteiras da pessoa. Ativos e investimentos
        ficam na classe-base (o banco limpa a ligação); a meta da classe soma na da base,
        para cada carteira continuar em 100%; as metas por ativo dela saem."""
        moved = (
            select(
                CustomClassTargetRow.user_id,
                CustomClassTargetRow.portfolio_id,
                CustomClassRow.currency,
                CustomClassRow.base_class,
                CustomClassTargetRow.target_pct,
            )
            .join(CustomClassRow, CustomClassRow.id == CustomClassTargetRow.custom_class_id)
            .where(
                CustomClassTargetRow.user_id == user_id,
                CustomClassRow.user_id == user_id,
                CustomClassRow.id == class_id,
            )
        )
        merged = insert(AllocationTargetRow).from_select(
            ["user_id", "portfolio_id", "currency", "asset_class", "target_pct"], moved
        )
        self._session.execute(
            merged.on_conflict_do_update(
                index_elements=["portfolio_id", "currency", "asset_class"],
                set_={
                    "target_pct": AllocationTargetRow.target_pct + merged.excluded.target_pct,
                    "updated_at": func.now(),
                },
            )
        )
        of_class = (
            AssetSettingsRow.user_id == user_id,
            AssetSettingsRow.target_custom_class_id == class_id,
        )
        self._session.execute(
            delete(AssetSettingsRow).where(*of_class, AssetSettingsRow.ceiling_price.is_(None))
        )
        self._session.execute(
            update(AssetSettingsRow)
            .where(*of_class)
            .values(
                target_class=None,
                target_custom_class_id=None,
                target_pct=None,
                updated_at=func.now(),
            )
        )
        self._session.execute(
            delete(CustomClassRow).where(
                CustomClassRow.user_id == user_id, CustomClassRow.id == class_id
            )
        )

    def clear_class(self, user_id: uuid.UUID, ticker: str) -> None:
        self._session.execute(
            delete(AssetClassRow).where(
                AssetClassRow.user_id == user_id, AssetClassRow.ticker == ticker
            )
        )


class AssetSettingsRepository(_PortfolioScoped):
    """Preço teto e meta na classe de cada ativo (uma linha por usuário e ativo)."""

    def list_rows(self, user_id: uuid.UUID) -> Sequence[AssetSettingsRow]:
        return self._session.scalars(
            select(AssetSettingsRow)
            .where(self._owned(AssetSettingsRow, user_id))
            .order_by(AssetSettingsRow.ticker)
        ).all()

    def set_ceiling(
        self, user_id: uuid.UUID, ticker: str, currency: str, ceiling_price: Decimal
    ) -> None:
        statement = (
            insert(AssetSettingsRow)
            .values(
                user_id=user_id,
                portfolio_id=self._target,
                ticker=ticker,
                currency=currency,
                ceiling_price=ceiling_price,
            )
            .on_conflict_do_update(
                index_elements=["portfolio_id", "ticker"],
                set_={
                    "ceiling_price": ceiling_price,
                    "currency": currency,
                    "updated_at": func.now(),
                },
            )
        )
        self._session.execute(statement)

    def clear_ceiling(self, user_id: uuid.UUID, ticker: str) -> bool:
        """Tira o teto; devolve se havia um. Linha sem meta sai inteira."""
        mine = (self._owned(AssetSettingsRow, user_id), AssetSettingsRow.ticker == ticker)
        had = self._session.scalar(
            select(AssetSettingsRow.ticker).where(
                *mine, AssetSettingsRow.ceiling_price.is_not(None)
            )
        )
        self._session.execute(
            delete(AssetSettingsRow).where(*mine, AssetSettingsRow.target_pct.is_(None))
        )
        self._session.execute(
            update(AssetSettingsRow)
            .where(*mine, AssetSettingsRow.ceiling_price.is_not(None))
            .values(ceiling_price=None, updated_at=func.now())
        )
        return had is not None

    def replace_targets(
        self,
        user_id: uuid.UUID,
        *,
        currency: str,
        asset_class: str,
        targets: Mapping[str, Decimal],
        custom_class_id: uuid.UUID | None = None,
    ) -> None:
        """Troca as metas por ativo de uma classe (dentro da transação da requisição). A
        classe-base e as criadas a partir dela não se misturam."""
        of_class = (
            self._owned(AssetSettingsRow, user_id),
            AssetSettingsRow.currency == currency,
            AssetSettingsRow.target_class == asset_class,
            AssetSettingsRow.target_custom_class_id.is_not_distinct_from(custom_class_id),
        )
        self._session.execute(
            delete(AssetSettingsRow).where(*of_class, AssetSettingsRow.ceiling_price.is_(None))
        )
        self._session.execute(
            update(AssetSettingsRow)
            .where(*of_class)
            .values(
                target_class=None,
                target_custom_class_id=None,
                target_pct=None,
                updated_at=func.now(),
            )
        )
        for ticker, target in targets.items():
            statement = (
                insert(AssetSettingsRow)
                .values(
                    user_id=user_id,
                    portfolio_id=self._target,
                    ticker=ticker,
                    currency=currency,
                    target_class=asset_class,
                    target_custom_class_id=custom_class_id,
                    target_pct=target,
                )
                .on_conflict_do_update(
                    index_elements=["portfolio_id", "ticker"],
                    set_={
                        "currency": currency,
                        "target_class": asset_class,
                        "target_custom_class_id": custom_class_id,
                        "target_pct": target,
                        "updated_at": func.now(),
                    },
                )
            )
            self._session.execute(statement)


class WatchlistRepository:
    """Ativos acompanhados pela pessoa (uma linha por usuário e ativo)."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def priorities(self, user_id: uuid.UUID) -> dict[str, int]:
        """A nota de 1 a 5 de cada ativo que tem uma."""
        rows = self._session.execute(
            select(WatchlistItemRow.ticker, WatchlistItemRow.priority).where(
                WatchlistItemRow.user_id == user_id, WatchlistItemRow.priority.is_not(None)
            )
        )
        return {row.ticker: row.priority for row in rows if row.priority is not None}

    def list_rows(self, user_id: uuid.UUID) -> Sequence[WatchlistItemRow]:
        return self._session.scalars(
            select(WatchlistItemRow)
            .where(WatchlistItemRow.user_id == user_id)
            .order_by(WatchlistItemRow.ticker)
        ).all()

    def count(self, user_id: uuid.UUID) -> int:
        return int(
            self._session.scalar(
                select(func.count())
                .select_from(WatchlistItemRow)
                .where(WatchlistItemRow.user_id == user_id)
            )
            or 0
        )

    def exists(self, user_id: uuid.UUID, ticker: str) -> bool:
        found = self._session.scalar(
            select(WatchlistItemRow.ticker).where(
                WatchlistItemRow.user_id == user_id, WatchlistItemRow.ticker == ticker
            )
        )
        return found is not None

    def save(
        self,
        user_id: uuid.UUID,
        ticker: str,
        *,
        currency: str,
        ceiling_price: Decimal | None,
        max_price_to_book: Decimal | None,
        priority: int | None,
        note: str | None,
    ) -> None:
        values = {
            "currency": currency,
            "ceiling_price": ceiling_price,
            "max_price_to_book": max_price_to_book,
            "priority": priority,
            "note": note,
        }
        self._session.execute(
            insert(WatchlistItemRow)
            .values(user_id=user_id, ticker=ticker, **values)
            .on_conflict_do_update(
                index_elements=["user_id", "ticker"], set_={**values, "updated_at": func.now()}
            )
        )

    def delete(self, user_id: uuid.UUID, ticker: str) -> bool:
        removed = self._session.scalars(
            delete(WatchlistItemRow)
            .where(WatchlistItemRow.user_id == user_id, WatchlistItemRow.ticker == ticker)
            .returning(WatchlistItemRow.ticker)
        ).all()
        return bool(removed)
