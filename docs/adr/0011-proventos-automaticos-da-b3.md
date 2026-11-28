# 0011. Proventos automáticos estimados dos anúncios públicos da B3

- **Status:** Aceito
- **Data:** 2026-11-24
- **Decisores:** dono do projeto. Pediu "quero e preciso que implementem os proventos automáticos, caso não tenha no arquivo da B3 ou subiu um arquivo diferente ele pesquisa a quantidade". Escolheu a fonte (A) em 24/11 e, avisado do conflito com a regra de conectores, mandou seguir ("ajuste e aplique as alterações").

## Contexto

- Os proventos entram hoje pelo Excel de Movimentação da B3 ou à mão. Quem não importa esse arquivo (ou importa outro) fica sem eles.
- Fontes avaliadas:
  - **brapi:** o plano gratuito não traz proventos; o Pro custa R$ 116,66/mês;
  - **Yahoo:** não separa JCP de dividendo, não tem data de pagamento e ajusta os valores por bonificação;
  - **rotas JSON públicas do site da B3:** gratuitas e oficiais, com tipo, data com, data de aprovação, pagamento e valor bruto por ação ou cota, para empresas e FIIs.
- A regra de conectores (`.claude/rules/pipelines.md`) proíbe raspar sites de terceiros. Os termos do site da B3 proíbem o uso **comercial** sem autorização; o uso aqui é pessoal e familiar.

## Decisão

- **Fonte:** as rotas públicas do site da B3 (`GetListedSupplementCompany` e `GetListedSupplementFunds`), como **exceção autorizada pelo dono** à regra de não raspar sites, com estes limites:
  - uso pessoal e sem fins comerciais;
  - só num clique da pessoa ("Buscar proventos na B3");
  - sai só o código de 4 letras das empresas e fundos que ela tem, no máximo 100 por busca;
  - uma busca por pessoa de cada vez; prazo total e por chamada;
  - cada resposta validada inteira; o que falhar vira aviso ("não consegui buscar X") e nada trava.
- **Estimativa:**
  - quantidade na data com, recalculada do ledger da carteira em uso;
  - bruto = quantidade × valor por ação;
  - JCP com o IRRF da data do crédito (regra versionada: 15% até 2025, 17,5% desde 2026, LC 224/2025);
  - dividendos e rendimentos de FII sem retenção.
- **Guardar:** como provento com `origin = 'auto'` e o bruto (migração 0015). O real ganha sempre:
  - o anúncio que já tem provento manual ou importado do mesmo ativo, tipo e pagamento não gera outro;
  - o Excel de Movimentação apaga os estimados do mesmo ativo, tipo e pagamento ao entrar.

## Alternativas

- **brapi Pro:** API licenciada e documentada, sem conflito com a regra, mas com custo mensal. Fica como troca de conector se a B3 mudar ou bloquear (a porta `AnnouncementProvider` não muda).
- **Só Yahoo:** sem tipo nem data de pagamento; o valor do JCP sairia errado.
- **Sem fonte automática:** não atende o pedido.

## Consequências

- **Rotas não documentadas:** podem mudar sem aviso; a validação estrita transforma mudança em aviso, não em dado errado.
- **Exceção na regra:** o dono registra a exceção em `.claude/rules/pipelines.md` (a sessão do Claude não edita regras). Enquanto isso, este ADR é a autorização.
- **Estimativa:** o valor é estimado (arredondamento e data do crédito podem diferir da corretora); a tela diz isso e o arquivo da B3 substitui.
- **Próximo passo:** conferência pelo Yahoo (divergência ou ausência vira aviso, sem criar provento).
