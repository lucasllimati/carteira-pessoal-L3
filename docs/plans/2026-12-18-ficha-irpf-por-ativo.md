# Ficha do IRPF por ativo

Pedido do dono (2026-12-18): na tela de Imposto de renda, para cada ativo, o que lançar no
programa da declaração (ticker, nome, CNPJ do cadastro, administrador, posição e custo em
31/12 ao longo dos anos, proventos do ano), numa tabela para comparar os anos e ir
preenchendo. O dono aprovou a proposta e deixou as regras para o projeto definir.

## Campos do programa (IRPF 2026, ano-calendário 2025)

- **Bens e Direitos:** grupo e código (tabela já conferida em `tax-rules/references/darf-irpf.md`),
  localização (país), CNPJ, discriminação, situação em 31/12 do ano anterior e do ano,
  "negociado em bolsa" com o código de negociação.
- **Rendimentos Isentos (09, 18, 99) e Exclusivos (10):** CNPJ e nome da fonte pagadora e o
  valor. Os códigos são os do caso `irpf-003`; nada novo de regra fiscal.

## Regras

1. **Onde:** o cartão Bens e Direitos da aba Declaração (IRPF) vira a ficha. No topo, uma
   tabela comparativa (ativo, CNPJ, 31/12 do ano anterior, 31/12 do ano, proventos do ano);
   cada ativo abre a ficha com os campos que o programa pede, cada um com botão de copiar.
2. **Que ativos:** os mesmos que já vão para Bens e Direitos (bolsa em reais com código
   conferido, inclusive comprados e vendidos no ano). Exterior e investimentos pelo valor
   continuam onde estão.
3. **Proventos da ficha:** só o que já entra nos códigos 09, 99, 10 e 18 do cartão
   Rendimentos, pelo mesmo critério (estimados ficam de fora). A soma por código bate com o
   cartão Rendimentos.
4. **Histórico:** uma linha por ano até o ano escolhido, nos anos com posição em 31/12,
   provento registrado ou negócio (ou evento societário); ano parado sem nada fica de fora.
   Cada linha: quantidade e custo em 31/12 (média ponderada, igual à declaração) e proventos
   registrados no ano (valores reais em reais, de qualquer tipo, sem os estimados nem a
   bonificação, que vai no código 18 da ficha do ano).
5. **CNPJ e razão social no cadastro do ativo:** duas colunas novas, editáveis em Cadastro e
   na planilha do cadastro. O CNPJ é validado pelos dígitos verificadores, também no formato
   alfanumérico (IN RFB 2.229/2024). A sugestão automática só preenche o que está vazio:
   - ETFs e Fiagros da lista fixa (`FUND_CNPJS`), sem sair do servidor;
   - FIIs e ETFs pela CVM (CNPJ pelo informe mensal, razão social pelo cadastro de fundos);
   - ações pela B3 (`GetDetail`: `cnpj` e `companyName`), lido com cuidado: campo estranho
     é ignorado.
     CNPJ de empresa ou fundo é dado público, não é dado pessoal; o campo recusa CPF (11
     dígitos não passam na validação). CNPJ e razão social da fonte entram só como par: se a
     pessoa já tem outro CNPJ, a razão social da fonte não entra.
6. **Sem CNPJ:** a ficha mostra "Preencha em Cadastro" com o link, e o resto continua.

## Tarefas

1. Domínio `domain/portfolio/cnpj.py`: `clean_cnpj(raw) -> str | None` (14 posições, dígitos
   verificadores, aceita pontuação). A pontuação para exibir fica na web (`lib/cnpj.ts`).
   Testes primeiro.
2. Migração 0052 (`cnpj` String(14), `legal_name` String(120) em `user_asset_profiles`),
   modelo, repositório (`save`, `fill`, junção de códigos), exportação da conta (v35),
   rota e tela do cadastro, planilha do cadastro.
3. Sugestão automática: lista fixa, CVM e B3 preenchem CNPJ e razão social vazios.
4. Relatório do IRPF: por ativo, CNPJ, razão social, administrador, proventos do ano por
   código e histórico; rota `GET /tax/irpf` devolve os campos novos.
5. Web: tabela comparativa e ficha por ativo no cartão Bens e Direitos.
6. Docs: caso `irpf-006`, `fluxos.md`, modelo de dados, threat model (B3 e CVM devolvem mais
   dois campos), READMEs.
