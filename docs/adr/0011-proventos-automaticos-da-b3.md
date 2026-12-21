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
  - só num clique da pessoa ("Buscar proventos", que desde 2026-12-21 faz a B3 primeiro e depois o Yahoo);
  - sai só o código de 4 letras das empresas e fundos que ela tem, no máximo 100 por busca;
  - uma busca por pessoa de cada vez; prazo total e por chamada (cada chamada limitada ao que resta do prazo);
  - cache por código no processo (dado público): resposta boa vale 1 hora, falha (inclusive 429) espera 10 minutos, então cliques repetidos não voltam à B3;
  - sem cookies (política que recusa todos), sem compressão, User-Agent genérico, no máximo 1.000 linhas por resposta;
  - só as linhas do escopo são validadas, e qualquer coisa estranha nelas faz o código falhar; o que falhar vira aviso ("a B3 não respondeu para X") e nada trava;
  - a conexão com o banco não fica presa durante a chamada: lê os códigos numa transação curta, busca sem conexão e grava numa transação nova, sob a trava da pessoa (a mesma da importação).
- **Estimativa:**
  - quantidade na data com, recalculada do ledger da carteira em uso; data com ainda por vir não é estimada (só contada);
  - bruto = quantidade × valor por ação, a centavos; o IRRF do JCP sobre esse bruto arredondado;
  - JCP com o IRRF pela regra versionada (15% até 2025, 17,5% desde 2026, LC 224/2025); na virada, a maior alíquota entre a da aprovação e a do pagamento, porque a aprovação nem sempre é o crédito (decisão do dono em 28/11/2026, dúvida 20);
  - dividendos e rendimentos de FII sem retenção.
- **Guardar:** como provento com `origin = 'auto'` e o bruto (migração 0015). O real ganha sempre:
  - no mesmo ativo, tipo e pagamento, cada provento manual ou importado cobre um anúncio (o de valor estimado mais próximo); os que sobram seguem estimados (dois JCPs pagos no mesmo dia e só um no arquivo);
  - o Excel de Movimentação e o lançamento manual apagam os estimados do mesmo ativo, tipo e pagamento ao entrar.
- **Conciliação:** cada busca deixa os estimados iguais ao que os anúncios e o ledger dizem hoje: cria o novo, atualiza o valor quando a posição na data com mudou (lançamento editado, importação desfeita), apaga o que perdeu o sentido (pagamento remarcado, valor corrigido, real que chegou, posição que sumiu). Só apaga dentro da janela que a B3 devolveu para o código (da data com mais antiga da resposta em diante); código que falhou não mexe em nada.
- **Excluído pela pessoa não volta:** a chave do anúncio fica em `income_auto_dismissals` (só o hash, sem ativo nem valor).

## Alternativas

- **brapi Pro:** API licenciada e documentada, sem conflito com a regra, mas com custo mensal. Fica como troca de conector se a B3 mudar ou bloquear (a porta `AnnouncementProvider` não muda).
- **Só Yahoo:** sem tipo nem data de pagamento; o valor do JCP sairia errado.
- **Sem fonte automática:** não atende o pedido.

## Consequências

- **Rotas não documentadas:** podem mudar sem aviso; a validação estrita transforma mudança em aviso, não em dado errado.
- **Exceção na regra:** o dono registra a exceção em `.claude/rules/pipelines.md` (a sessão do Claude não edita regras). Enquanto isso, este ADR é a autorização.
- **Estimativa:** o valor é estimado (arredondamento e data do crédito podem diferir da corretora); a tela diz isso e o arquivo da B3 substitui.
- **IRPF:** o estimado nunca entra nas linhas nem no botão de copiar: fica em "fora destas linhas" com o motivo "declare o valor do informe" (decisão do dono em 28/11/2026, caso irpf-005). O real (importado ou manual) entra normalmente.
- **Empresa que mudou de código:** a B3 reemite o ISIN com o código novo (MOTV3 tem `BRMOTVACNOR7`, conferido em 28/11/2026), então o anúncio casa com o ticker do ledger. Quem ainda tem o código antigo no ledger não recebe estimado.
- **Fiagro e FII fora do tipo 7:** ficam sem estimado (a rota de fundos é chamada só com o tipo de FII).
- **Desfazer a importação:** os estimados que o arquivo substituiu voltam na busca seguinte.
- **Próximo passo:** conferência pelo Yahoo (divergência ou ausência vira aviso, sem criar provento).

## Atualização (04/12/2026): anúncios antes da data com

A busca passa a guardar os anúncios cuja data com ainda não passou (`income_announcements`,
por carteira), para a agenda de Proventos mostrar o que vem. Não viram provento: a
quantidade só se sabe na data com. A tela estima o líquido pela quantidade de hoje (mesma
regra de `domain.income_auto.estimate`), fora de qualquer total; depois da data com, a linha
fica sem valor até a próxima busca, que estima pela posição certa e a retira da lista. Cada
busca troca as linhas dos códigos respondidos pela B3; código que falhou mantém o que tinha.
Teto de 500 por carteira. Nenhum dado novo sai do computador.

## Atualização (08/12/2026): anunciado na projeção de 12 meses

O anúncio guardado entra também na projeção "O que vem pela frente", como **anunciado**,
separado do **lançado** (real, do arquivo ou à mão) e do **estimado** (pela posição na data
com): cada mês traz as três partes e o esperado, que por ativo é o maior entre a soma delas
e o mesmo mês do último ano. A quantidade é a de hoje e só se confirma na data com; depois
dela, a próxima busca troca o anúncio pelo estimado com a mesma `dedupe_key`. Para não
contar duas vezes, a leitura deixa de fora o anúncio cuja chave já virou provento ou foi
excluída pela pessoa e o que já tem o real no mesmo ativo, tipo e pagamento
(`without_real`). "Hoje" é a data em America/Sao_Paulo. Nada novo sai do computador: é a
mesma busca, com o mesmo opt-in (o clique em "Buscar proventos").
