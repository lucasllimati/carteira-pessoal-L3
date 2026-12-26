/**
 * Textos de "Atividade recente" (Conta): cada código de auditoria que a API grava vira uma
 * frase em português. Nenhum código cru aparece na tela: o que não tem rótulo (ação nova
 * esquecida aqui) cai numa frase genérica. O teste do contrato
 * (`apps/api/tests/test_activity_labels_contract.py`) falha se a API passar a gravar um
 * código que não está neste mapa.
 */
export const ACTION_LABEL: Record<string, string> = {
  // Importação e planilha
  "import.created": "Importação",
  "import.restored": "Linhas excluídas trazidas de volta",
  "import.rights_added": "Direitos de subscrição trazidos de um extrato já importado",
  "import.brokers_added": "Corretora preenchida a partir de um arquivo",
  "import.deleted": "Importação desfeita",
  "trades.exported": "Planilha da carteira baixada",
  "trades.sheet_applied": "Carteira atualizada pela planilha",
  "brokerage_note.applied": "Nota de corretagem aplicada",
  "brokerage_note.deleted": "Nota de corretagem desfeita",
  // Compras, vendas, eventos e proventos
  "trade.created": "Lançamento adicionado",
  "trade.updated": "Lançamento editado",
  "trade.broker_set": "Corretora definida em lançamentos",
  "trade.deleted": "Lançamento excluído",
  "event.created": "Evento lançado",
  "event.updated": "Evento editado",
  "event.cost_set": "Custo do evento informado",
  "event.deleted": "Evento excluído",
  "income.created": "Provento registrado",
  "income.updated": "Provento corrigido",
  "income.deleted": "Provento excluído",
  "income.history_applied": "Proventos acertados pelo Yahoo",
  "income.auto_synced": "Proventos buscados automaticamente",
  // Ativos, metas e carteiras
  "asset.class_changed": "Classe alterada",
  "asset.class_reset": "Classe sugerida de volta",
  "class.created": "Classe criada",
  "class.renamed": "Classe renomeada",
  "class.deleted": "Classe apagada",
  "asset.profile_set": "Cadastro do ativo salvo",
  "asset.profile_cleared": "Cadastro do ativo limpo",
  "asset.profiles_suggested": "Cadastros preenchidos por sugestão",
  "asset.profiles_dropped": "Cadastro de ativo que saiu da carteira removido",
  "asset.notes_set": "Anotação do ativo salva",
  "asset.fee_set": "Taxa de administração do ativo alterada",
  "asset.grouped": "Ativo colocado num grupo",
  "asset.group_removed": "Ativo tirado de um grupo",
  "asset.ticker_renamed": "Troca de código registrada",
  "asset.ticker_rename_undone": "Troca de código desfeita",
  "asset.ceiling_set": "Preço teto definido",
  "asset.ceiling_cleared": "Preço teto removido",
  "asset.settings_dropped": "Ativo saiu da carteira",
  "asset.goals_set": "Meta por ativo definida",
  "asset.goals_cleared": "Meta por ativo removida",
  "asset.goals_dropped": "Metas de ativo que saiu da carteira",
  "targets.updated": "Metas atualizadas",
  "targets.tickers_updated": "Peso-alvo por ativo atualizado",
  "allocation.limits_set": "Limites de concentração atualizados",
  "allocation.region_set": "Meta Brasil × exterior atualizada",
  "allocation.rebalance_set": "Lembrete de rebalancear alterado",
  "allocation.rebalance_reviewed": "Carteira marcada como revisada",
  "contribution_plan.updated": "Plano de aporte atualizado",
  "goal.set": "Meta salva",
  "goal.deleted": "Meta apagada",
  "watchlist.saved": "Lista de acompanhamento atualizada",
  "watchlist.removed": "Saiu da lista de acompanhamento",
  "portfolio.created": "Carteira criada",
  "portfolio.renamed": "Carteira renomeada",
  "portfolio.main_changed": "Carteira principal trocada",
  "portfolio.deleted": "Carteira excluída",
  // Renda fixa, reserva, objetivos, aluguel e imposto
  "holding.created": "Investimento cadastrado",
  "holding.updated": "Investimento editado",
  "holding.deleted": "Investimento excluído",
  "holding.entry_added": "Movimento registrado",
  "holding.entry_deleted": "Movimento excluído",
  "reserve.goal_set": "Meta da reserva definida",
  "reserve.goal_deleted": "Meta da reserva removida",
  "scenario.saved": "Cenário do simulador salvo",
  "scenario.deleted": "Cenário do simulador apagado",
  "objective.saved": "Objetivo salvo",
  "objective.deleted": "Objetivo apagado",
  "lending_note.imported": "Notas de aluguel enviadas",
  "lending_note.deleted": "Contrato de aluguel apagado",
  "tax.opening_losses": "Prejuízo inicial do IR atualizado",
  "tax.darf_paid": "DARF marcado como pago",
  "tax.darf_unpaid": "DARF desmarcado como pago",
  // Finanças
  "finance.import": "Extrato importado em Finanças",
  "finance.import_undone": "Importação de Finanças desfeita",
  "finance.account_created": "Conta de Finanças criada",
  "finance.account_updated": "Conta de Finanças editada",
  "finance.account_deleted": "Conta de Finanças excluída",
  "finance.invoice_paid": "Fatura do cartão paga",
  "finance.transaction_created": "Transação criada",
  "finance.transaction_updated": "Transação editada",
  "finance.transaction_deleted": "Transação excluída",
  "finance.transaction_categorized": "Transação categorizada",
  "finance.transaction_marked": "Etiquetas ou conferência",
  "finance.transfer_linked": "Transferência ligada",
  "finance.transfer_unlinked": "Transferência desligada",
  "finance.attachment_added": "Anexo adicionado",
  "finance.attachment_deleted": "Anexo removido",
  "finance.category_created": "Categoria criada",
  "finance.category_renamed": "Categoria renomeada",
  "finance.category_deleted": "Categoria excluída",
  "finance.category_totals": "Categoria entra ou sai dos totais",
  "finance.rule_created": "Regra de categoria criada",
  "finance.rule_updated": "Regra de categoria editada",
  "finance.rule_deleted": "Regra de categoria excluída",
  "finance.budget_set": "Orçamento definido",
  "finance.budget_deleted": "Orçamento removido",
  "finance.budget_group_created": "Grupo de orçamento criado",
  "finance.budget_group_changed": "Grupo de orçamento alterado",
  "finance.budget_group_deleted": "Grupo de orçamento excluído",
  "finance.forecast_created": "Previsão de gasto criada",
  "finance.forecast_updated": "Previsão de gasto editada",
  "finance.forecast_deleted": "Previsão de gasto excluída",
  "finance.piggy_bank_saved": "Cofrinho atualizado",
  "finance.loan_created": "Dívida cadastrada",
  "finance.loan_updated": "Dívida editada",
  "finance.loan_deleted": "Dívida excluída",
  "finance.reward_created": "Programa de pontos cadastrado",
  "finance.reward_updated": "Programa de pontos editado",
  "finance.reward_deleted": "Programa de pontos excluído",
  "finance.recurring_created": "Lançamento recorrente criado",
  "finance.recurring_changed": "Lançamento recorrente editado",
  "finance.recurring_deleted": "Lançamento recorrente excluído",
  "finance.recurring_posted": "Recorrente lançado no mês",
  "finance.recurring_skipped": "Recorrente pulado no mês",
  "finance.recurring_reopened": "Recorrente reaberto no mês",
  // Conta, segurança e compartilhamento
  "account.created": "Conta criada",
  "account.exported": "Dados da conta baixados",
  "password.changed": "Senha alterada",
  "password.reset": "Senha redefinida pelo link",
  "password.reset_link": "Link para redefinir a senha gerado",
  "sessions.revoked": "Aparelhos desconectados",
  "2fa.enabled": "Verificação em duas etapas ligada",
  "2fa.disabled": "Verificação em duas etapas desligada",
  "2fa.disabled_by_admin": "Verificação em duas etapas desligada pelo administrador",
  "sessions.ended_by_admin": "Aparelhos desconectados pelo administrador",
  "admin.granted": "Acesso à Administração dado",
  "admin.revoked": "Acesso à Administração retirado",
  "admin.unlocked": "Administração aberta com senha e código",
  "admin.reset_link": "Administração: link de senha gerado",
  "admin.2fa_disabled": "Administração: verificação de uma conta desligada",
  "admin.sessions_ended": "Administração: aparelhos de uma conta desconectados",
  "admin.invite_created": "Administração: convite criado",
  "admin.invite_revoked": "Administração: convite cancelado",
  "admin.backup": "Administração: backup feito",
  "2fa.recovery_codes": "Novos códigos de recuperação",
  "2fa.recovery_used": "Entrada com código de recuperação",
  "login.blocked": "Muitas senhas erradas seguidas no login",
  "2fa.code_failed": "Senha certa, mas código errado no login",
  "phone.added": "Avisos no celular ligados",
  "phone.removed": "Avisos no celular desligados",
  "passkey.added": "Chave de acesso cadastrada",
  "passkey.renamed": "Chave de acesso renomeada",
  "passkey.removed": "Chave de acesso removida",
  "passkey.login": "Entrada com chave de acesso",
  "passkey.refused": "Chave de acesso recusada no login",
  "passkey.cloned": "Chave de acesso recusada: possível cópia",
  "share.granted": "Carteira compartilhada",
  "share.received": "Carteira compartilhada com você",
  "share.viewed": "Carteira compartilhada aberta",
  "share.revoked": "Acesso retirado",
  "share.ended": "Acesso encerrado",
  "share.left": "Saída de uma carteira compartilhada",
  "family.summed": "Soma da família aberta",
};

/** Em Finanças, o detalhe de categoria é o tipo gravado pela API ("expense" ou "income"). */
const KIND_DETAIL: Record<string, string> = { expense: "de despesa", income: "de receita" };

/** A frase da ação; o que não tem rótulo vira um texto genérico, nunca o código cru. */
export function activityLabel(action: string): string {
  return ACTION_LABEL[action] ?? "Alteração na conta";
}

// A API grava o detalhe da chave de acesso com a frase inteira ("Passkey cadastrada: Celular");
// o rótulo já diz isso, então sobra só o nome do aparelho.
const PASSKEY_PREFIX =
  /^(?:Passkey (?:cadastrada|renomeada|removida|recusada): |Contador da passkey não subiu \(possível cópia\): |Entrada com a passkey )/;

/**
 * O detalhe como a pessoa lê: o tipo da categoria em português, o nome do aparelho sem a
 * frase repetida nas ações `passkey.*`, o resto como veio.
 */
export function activityDetail(detail: string | null, action?: string): string | null {
  if (!detail) return null;
  if (action?.startsWith("passkey.")) return detail.replace(PASSKEY_PREFIX, "") || null;
  return KIND_DETAIL[detail] ?? detail;
}
