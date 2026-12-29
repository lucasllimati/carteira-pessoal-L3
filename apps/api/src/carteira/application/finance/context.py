"""O que todo caso de uso de Finanças recebe: repositórios, chave mestra e a pessoa.

A descrição dos lançamentos (PIX traz nome de terceiros), a observação, o texto das
regras, os 4 últimos dígitos da conta e os comprovantes anexados são cifrados com a
chave de dados da pessoa (`FieldCipher`, AES-256-GCM), com contexto por coluna e pessoa.
Chaves de deduplicação e o número da conta viram HMAC com chave derivada da chave dos
HMACs (`Keys.hashing`, fixa quando a mestra é trocada): um dump do banco não permite
testar palpites de valor e descrição.
"""

import uuid
from dataclasses import dataclass, field

from carteira.adapters.persistence.finance import FinanceRepository
from carteira.adapters.persistence.repositories import AuditRepository, UserRepository
from carteira.core.crypto import FieldCipher, Keys, keyed_hash, new_wrapped_data_key
from carteira.domain.errors import DomainError

DESCRIPTION = "finance_transactions.description"
NOTE = "finance_transactions.note"
TITLE = "finance_transactions.title"
REMINDER = "finance_transactions.reminder"
RELATED = "finance_transactions.related"
PATTERN = "finance_rules.pattern"
RULE_TITLE = "finance_rules.title"
LAST4 = "finance_accounts.number_last4"


class FinanceNotFoundError(DomainError):
    """Conta, categoria, lançamento, regra ou importação que a pessoa não tem."""


class FinanceConflictError(DomainError):
    """A mudança não cabe no estado atual (ex.: excluir lançamento do arquivo)."""


@dataclass(slots=True)
class Finance:
    repo: FinanceRepository
    users: UserRepository
    audit: AuditRepository
    keys: Keys
    user_id: uuid.UUID
    _cipher: FieldCipher | None = field(default=None, repr=False)

    def _field(self) -> FieldCipher:
        if self._cipher is None:
            owner = str(self.user_id)
            wrapped = self.users.ensure_data_key(
                self.user_id, new_wrapped_data_key(self.keys.master, owner=owner)
            )
            self._cipher = FieldCipher.for_user(self.keys.master, wrapped, owner=owner)
        return self._cipher

    def seal(self, column: str, value: str) -> bytes:
        return self._field().encrypt(value, context=f"{column}:{self.user_id}")

    def open(self, column: str, sealed: bytes) -> str:
        return self._field().decrypt(sealed, context=f"{column}:{self.user_id}")

    def seal_bytes(self, column: str, value: bytes) -> bytes:
        """Conteúdo binário (comprovantes), no mesmo envelope e contexto."""
        return self._field().encrypt_bytes(value, context=f"{column}:{self.user_id}")

    def open_bytes(self, column: str, sealed: bytes) -> bytes:
        return self._field().decrypt_bytes(sealed, context=f"{column}:{self.user_id}")

    def mac(self, purpose: str, value: str) -> str:
        """HMAC da pessoa para comparar sem guardar o valor (chave, número da conta)."""
        return keyed_hash(self.keys.hashing, f"{self.user_id}|{value}", purpose=purpose)
