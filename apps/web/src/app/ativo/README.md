# apps/web/src/app/ativo: tela do ativo (`/ativo?codigo=ITSA4`)

Tudo de um ativo numa tela, para ver e corrigir inconsistências sem pular entre telas. Os dados vêm das rotas que já existem, sempre da pessoa e da carteira da sessão; nada novo é gravado além do que o cadastro e a correção de negociação já gravavam. Abre pelo código em Posições (Resultado e Balanceamento, `AssetLink`) e pelo "Tudo do ativo" da central de inconsistências.

| Arquivo | Para que serve |
| --- | --- |
| `page.tsx` | A página: monta `AssetView` dentro de `Suspense` (lê `?codigo=` com `useSearchParams`). |
| `asset-view.tsx` | `AssetView`: código inválido ou ausente (`readAssetCode`) mostra "Ativo não encontrado". Depois, em ordem: **Posição e desempenho** (quantidade, preço médio, aplicado, mercado, ganho na cotação, proventos, retorno total em dinheiro e %, da posição em `usePortfolio`; sem posição aberta, só avisa), as inconsistências do ativo (`IssuesCard ticker`), a **evolução** aplicado × mercado só dele (`EvolutionCard ticker`), o **cadastro** (classe com `ClassSelect`, que vale para todas as carteiras, e `AssetProfileForm`) e o **histórico completo** (`AssetHistoryTable`) com "Corrigir" abrindo o `TradeForm` num modal; depois de corrigir, relê o histórico e a carteira. |
| `asset-profile-form.tsx` | `AssetProfileForm`: setor, segmento, gestora e administrador (só onde valem, `fieldApplies`), CNPJ, razão social e região, salvos na hora por `PUT /assets/{ticker}/profile` (`draftInput` do Cadastro). A API só lista o cadastro de ativos com posição aberta; sem posição, aponta para Cadastro dos ativos. |
