"""Finanças na exportação LGPD (v15): tudo da pessoa, decifrado para ela mesma.

Valores como string decimal; sem `dedupe_key`, sem o HMAC do número da conta (só os 4
últimos dígitos, que a tela mostra). Entra na exportação da conta (`POST /account/export`).
"""

from carteira.application.finance.accounts import list_accounts
from carteira.application.finance.attachments import all_attachments
from carteira.application.finance.categorize import rules
from carteira.application.finance.context import Finance
from carteira.application.finance.forecasts import list_forecasts
from carteira.application.finance.imports import list_imports
from carteira.application.finance.loans import loan_inputs
from carteira.application.finance.payables import NOTE as PAYABLE_NOTE
from carteira.application.finance.payables import WHO as PAYABLE_WHO
from carteira.application.finance.receivables import DETAILS as RECEIVABLE_DETAILS
from carteira.application.finance.receivables import NOTE as RECEIVABLE_NOTE
from carteira.application.finance.receivables import WHO as RECEIVABLE_WHO
from carteira.application.finance.reconciliation import PAID_BY
from carteira.application.finance.recurring import list_recurring
from carteira.application.finance.rewards import reward_inputs
from carteira.application.finance.settlement import CREDIT_WHO
from carteira.application.finance.splits import list_rules
from carteira.application.finance.transactions import all_transactions
from carteira.application.finance.warranties import list_warranties

type Json = str | int | bool | list[Json] | dict[str, Json] | None


def _plain(value: object) -> str | None:
    return None if value is None else str(value)


def _mapping(raw: dict[str, object] | None) -> Json:
    """As colunas lembradas (nomes, formato da data e sinal), como estão gravadas."""
    if not raw:
        return None
    return {
        key: value for key, value in raw.items() if value is None or isinstance(value, str | bool)
    }


def _budget_groups(fin: Finance) -> list[Json]:
    members = fin.repo.group_members(fin.user_id)
    return [
        {
            "name": g.name,
            "percent": _plain(g.percent),
            "category_ids": [
                str(c) for c in sorted(c for c, group in members.items() if group == g.id)
            ],
        }
        for g in fin.repo.budget_groups(fin.user_id)
    ]


def _recurring(fin: Finance) -> list[Json]:
    return [
        {
            "id": str(r.id),
            "description": r.description,
            "account_id": str(r.account_id),
            "category_id": None if r.category_id is None else str(r.category_id),
            "amount": _plain(r.amount),
            "day": r.day,
            "every_months": r.every,
            "start": str(r.start),
            "end": None if r.end is None else str(r.end),
        }
        for r in list_recurring(fin)
    ]


def _recurring_months(fin: Finance) -> list[Json]:
    return [
        {
            "recurring_id": str(m.recurring_id),
            "month": m.month.isoformat()[:7],
            "status": m.status,
            "transaction_id": None if m.transaction_id is None else str(m.transaction_id),
        }
        for m in fin.repo.all_recurring_months(fin.user_id)
    ]


def export_finance(fin: Finance) -> dict[str, Json]:
    """Sem gravar nada (é um GET): quem nunca usou Finanças recebe listas vazias, sem
    criar a chave de dados nem as categorias padrão."""
    if (
        not fin.repo.accounts(fin.user_id)
        and not fin.repo.categories(fin.user_id)
        and not fin.repo.budget_groups(fin.user_id)
        and not fin.repo.recurring(fin.user_id)
        and not fin.repo.loans(fin.user_id)
        and not fin.repo.rewards(fin.user_id)
        and not fin.repo.warranties(fin.user_id)
        and not fin.repo.receivables(fin.user_id)
        and not fin.repo.payables(fin.user_id)
        and not fin.repo.tag_limits(fin.user_id)
    ):
        return {
            "accounts": [],
            "categories": [],
            "subcategories": [],
            "transactions": [],
            "rules": [],
            "imports": [],
            "budgets": [],
            "budget_groups": [],
            "forecasts": [],
            "loans": [],
            "rewards": [],
            "warranties": [],
            "reimbursements": [],
            "receivables": [],
            "payables": [],
            "income_credits": [],
            "split_rules": [],
            "invoice_checks": [],
            "entry_changes": [],
            "paid_by": [],
            "chosen_invoices": [],
            "separated_purchases": [],
            "box_uses": [],
            "balance_checks": [],
            "closed_months": [],
            "recurring": [],
            "recurring_months": [],
            "attachments": [],
            "bank_links": [],
            "bank_boxes": [],
            "tag_limits": [],
        }
    mappings: dict[object, Json] = {
        row.id: _mapping(row.table_mapping) for row in fin.repo.accounts(fin.user_id)
    }
    return {
        "accounts": [
            {
                "id": str(a.id),
                "name": a.name,
                "institution": a.institution.value,
                "kind": a.kind.value,
                "currency": a.currency.value,
                "opening_balance": str(a.opening_balance.amount),
                "opening_date": a.opening_date.isoformat(),
                "last4": a.last4,
                "bank_balance": _plain(a.bank_balance.amount if a.bank_balance else None),
                "bank_balance_date": _plain(a.bank_balance_date),
                "archived": a.archived,
                "closing_day": a.closing_day,
                "due_day": a.due_day,
                "credit_limit": _plain(a.credit_limit.amount if a.credit_limit else None),
                "payment_account_id": _plain(a.payment_account_id),
                "table_mapping": mappings.get(a.id),
            }
            for a in list_accounts(fin)
        ],
        # As chaves e os ids da Pluggy não saem: abrem o extrato da pessoa fora daqui.
        "bank_links": [
            {
                "account_id": str(b.account_id),
                "bank": b.bank,
                "since": b.since.isoformat(),
                "synced_at": _plain(b.synced_at),
            }
            for b in fin.repo.bank_links(fin.user_id)
        ],
        "bank_boxes": [
            {
                "bank": row.bank,
                "cdi_pct": _plain(row.cdi_pct),
                "gross": str(row.gross),
                "net": str(row.net),
                "deposits": row.deposits,
                "seen_at": _plain(row.seen_at),
            }
            for row in fin.repo.bank_boxes(fin.user_id)
        ],
        "tag_limits": [
            {
                "tag": row.tag,
                "amount": str(row.amount),
                "starts_on": _plain(row.starts_on),
                "ends_on": _plain(row.ends_on),
            }
            for row in fin.repo.tag_limits(fin.user_id)
        ],
        "categories": [
            {
                "id": str(c.id),
                "kind": c.kind,
                "name": c.name,
                "neutral": c.is_neutral,
                "nature": c.nature,
                "pay_order": c.pay_order,
            }
            for c in fin.repo.categories(fin.user_id)
        ],
        "subcategories": [
            {
                "id": str(s.id),
                "category_id": str(s.category_id),
                "name": s.name,
                "nature": s.nature,
                "is_fixed": s.is_fixed,
            }
            for s in fin.repo.subcategories(fin.user_id)
        ],
        "paid_by": [
            {"expense_id": str(expense), "income_id": str(income)}
            for expense, income in fin.repo.paid_by(fin.user_id)
        ],
        "separated_purchases": [
            {
                "line_id": str(line.id),
                "purchase_id": str(line.purchase_id),
                "payment_id": str(line.payment_id),
            }
            for line in fin.repo.split_lines(fin.user_id)
        ],
        "chosen_invoices": [
            {"transaction_id": str(key), "month": month.isoformat()[:7]}
            for key, month in fin.repo.chosen_invoices(fin.user_id).items()
        ],
        "transactions": [
            {
                "id": str(t.id),
                "account_id": str(t.account_id),
                "posted_on": t.posted_on.isoformat(),
                "amount": str(t.amount.amount),
                "description": t.description,
                "title": t.title,
                "note": t.note,
                "category_id": _plain(t.category_id),
                "category_source": t.category_source,
                "origin": t.origin,
                "import_id": _plain(t.import_id),
                "transfer_id": _plain(t.transfer_id),
                "tags": list(t.tags),
                "reconciled": t.reconciled,
                "own_share": _plain(t.own_share),
                "subcategory_id": _plain(t.subcategory_id),
                "is_fixed": t.is_fixed,
                "reference_on": t.reference_on.isoformat() if t.reference_on else None,
                "reminder": t.reminder,
                "reminder_on": t.reminder_on.isoformat() if t.reminder_on else None,
                "related": list(t.related),
                "paid_with": t.paid_with,
                "parts": [
                    {
                        "category_id": str(p.category_id),
                        "subcategory_id": _plain(p.subcategory_id),
                        "amount": _plain(p.amount),
                    }
                    for p in t.parts
                ],
            }
            for t in all_transactions(fin)
        ],
        "rules": [
            {
                "id": str(r.id),
                "pattern": r.pattern,
                "category_id": str(r.category_id),
                "account_id": _plain(r.account_id),
                "min_amount": _plain(r.min_amount),
                "max_amount": _plain(r.max_amount),
                "title": r.title,
                "subcategory_id": _plain(r.subcategory_id),
                "tags": list(r.tags),
                "reconciled": r.reconciled,
            }
            for r in rules(fin)
        ],
        "imports": [
            {
                "id": str(i.id),
                "account_id": str(i.account_id),
                "file_name": i.file_name,
                "rows_read": i.rows_read,
                "rows_inserted": i.rows_inserted,
                "created_at": i.created_at.isoformat(),
            }
            for i in list_imports(fin)
        ],
        "budgets": [
            {
                "category_id": str(b.category_id),
                "month": None if b.month is None else b.month.isoformat()[:7],
                "amount": _plain(b.amount),
                "carry_from": None if b.carry_from is None else b.carry_from.isoformat()[:7],
            }
            for b in fin.repo.budgets(fin.user_id)
        ],
        "budget_groups": _budget_groups(fin),
        "forecasts": [
            {
                "name": f.name,
                "category_id": str(f.category_id),
                "amount": _plain(f.amount),
                "start": str(f.start),
                "every_months": f.every,
                "end": None if f.end is None else str(f.end),
                "saved": _plain(f.saved),
                "saved_for": None if f.saved_for is None else str(f.saved_for),
            }
            for f in list_forecasts(fin)
        ],
        "loans": [
            {
                "name": loan.name,
                "method": loan.method.value,
                "amount": _plain(loan.amount),
                "rate_pct": _plain(loan.rate_pct),
                "rate_period": loan.rate_period.value,
                "months": loan.months,
                "first_due": _plain(loan.first_due),
                "balance": _plain(loan.balance),
                "balance_on": _plain(loan.balance_on),
            }
            for loan in loan_inputs(fin)
        ],
        "rewards": [
            {
                "name": reward.name,
                "kind": reward.kind.value,
                "balance": _plain(reward.balance),
                "expiring": _plain(reward.expiring),
                "expires_on": _plain(reward.expires_on),
                "result_year": reward.result_year,
                "returned": _plain(reward.returned),
                "fee": _plain(reward.fee),
            }
            for reward in reward_inputs(fin)
        ],
        # A nota entra só pelo tipo e tamanho; o arquivo se baixa na tela.
        "warranties": [
            {
                "name": item.data.name,
                "bought_on": _plain(item.data.bought_on),
                "ends_on": _plain(item.data.ends_on),
                "kind": item.kind.value if item.kind else None,
                "size_bytes": item.size_bytes,
            }
            for item in list_warranties(fin)
        ],
        "reimbursements": [
            {
                "expense_id": str(row.expense_id),
                "income_id": str(row.income_id),
                "amount": str(row.amount),
                "who": fin.open(PAID_BY, row.who) if row.who else None,
            }
            for row in fin.repo.reimbursements(fin.user_id)
        ],
        "receivables": [
            {
                "expense_id": _plain(row.expense_id),
                "who": fin.open(RECEIVABLE_WHO, row.who),
                "note": fin.open(RECEIVABLE_NOTE, row.note) if row.note else None,
                "amount": _plain(row.amount),
                "share": _plain(row.share),
                "remind_on": _plain(row.remind_on),
                "monthly": row.monthly,
                "settled_on": _plain(row.settled_on),
                "given_up_on": _plain(row.given_up_on),
                "details": fin.open(RECEIVABLE_DETAILS, row.details) if row.details else None,
                "lent_on": _plain(row.lent_on),
                "due_on": _plain(row.due_on),
                "income_id": _plain(row.income_id),
            }
            for row in fin.repo.receivables(fin.user_id)
        ],
        "payables": [
            {
                "who": fin.open(PAYABLE_WHO, row.who),
                "note": fin.open(PAYABLE_NOTE, row.note) if row.note else None,
                "amount": str(row.amount),
                "bought_on": _plain(row.bought_on),
                "remind_on": _plain(row.remind_on),
                "method": row.method,
                "paid_on": _plain(row.paid_on),
                "payment_id": _plain(row.payment_id),
            }
            for row in fin.repo.payables(fin.user_id)
        ],
        "income_credits": [
            {
                "income_id": str(row.income_id),
                "purchase_id": _plain(row.purchase_id),
                "who": fin.open(CREDIT_WHO, row.who),
                "amount": str(row.amount),
                "is_spent": row.is_spent,
            }
            for row in fin.repo.income_credits(fin.user_id)
        ],
        "split_rules": [
            {
                "who": rule.who,
                "pattern": rule.pattern,
                "account_id": _plain(rule.account_id),
                "own_pct": str(rule.own_pct),
            }
            for rule in list_rules(fin)
        ],
        "invoice_checks": [
            {
                "account_id": str(row.account_id),
                "month": row.month.isoformat()[:7],
                "total": str(row.total),
            }
            for row in fin.repo.invoice_checks(fin.user_id)
        ],
        "entry_changes": [
            {
                "transaction_id": str(row.transaction_id),
                "changed_at": row.changed_at.isoformat(),
                "field": row.field,
                "before": row.before,
                "after": row.after,
            }
            for row in fin.repo.entry_changes(fin.user_id)
        ],
        "balance_checks": [
            {
                "account_id": str(row.account_id),
                "checked_on": str(row.checked_on),
                "balance": str(row.balance),
            }
            for row in fin.repo.balance_checks(fin.user_id)
        ],
        "closed_months": [row.month.isoformat()[:7] for row in fin.repo.closed_months(fin.user_id)],
        "box_uses": [
            {"withdrawal_id": str(row.withdrawal_id), "expense_id": str(row.expense_id)}
            for row in fin.repo.box_uses(fin.user_id)
        ],
        "recurring": _recurring(fin),
        "recurring_months": _recurring_months(fin),
        # Os comprovantes entram listados (o conteúdo se baixa um a um, na tela).
        "attachments": [
            {
                "id": str(a.id),
                "transaction_id": str(a.transaction_id),
                "kind": a.kind.value,
                "size_bytes": a.size_bytes,
                "created_at": a.created_at.isoformat(),
            }
            for a in all_attachments(fin)
        ],
    }
