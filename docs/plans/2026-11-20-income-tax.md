# IR mensal (DARF) e declaração anual (IRPF)

Pedido: "termine o que falta da entrega 1 ou, se acabar, entregue a 2 e 3". São os itens 1 a 3 dos próximos passos de 17/11 e do `docs/roadmap.md`. O item 1 (eventos do extrato) já estava feito na Fase B. Item 2: IR mensal com o termômetro dos R$ 20 mil e o DARF. Item 3: IRPF com Bens e Direitos prontos para copiar.

## Decisões

1. **Fontes antes do código.** Todas as regras estavam como "confirmar". Foram validadas em 20/11/2026 nas fontes oficiais (leis, IN RFB 1.585/2015, Perguntão 2026, Ajuda do programa IRPF 2026). O que ficou sem resposta foi para `docs/fiscal/duvidas.md`, com o que o app faz enquanto isso (ADR 0007).
2. **Derivado do ledger.** Nada de imposto é guardado, exceto o prejuízo de antes do primeiro lançamento.
3. **Estimativa marcada.** Negócios do extrato de Movimentação usam a data de liquidação. Eles ganham `trades.is_settlement_date`, e o mês do IR fica como estimativa até o Excel de Negociação trazer o pregão. Essa é a recomendação de 19/11, que o dono aprovou ao pedir a entrega.
4. **Do lado seguro.** Vencimento pelo mês do pregão, e fechamentos bancários como dias não úteis.
5. **Fora desta entrega:**
   - day trade (o ledger recusa);
   - exterior (PTAX, dúvida 1);
   - registro de DARF pago;
   - emissão da guia (Sicalc).

## Tarefas

- [x] Domínio `domain/tax/`: regras versionadas com fonte, apuração mensal, dias úteis e códigos do IRPF, com casos fiscais e propriedades (hypothesis).
- [x] Migração 0008: `trades.is_settlement_date` (com backfill) e `tax_opening_losses`; repositórios; exportação v6.
- [x] Aplicação e API: `GET /tax/monthly`, `PUT /tax/opening-losses` e `GET /tax/irpf`, com testes de isolamento.
- [x] Web `/imposto`, em duas abas:
  - **Mensal:** termômetro, DARF, prejuízo e meses;
  - **Declaração:** Bens e Direitos, rendimentos e renda variável, com botões de copiar.
- [x] Documentação:
  - casos em `docs/fiscal/casos/`, dúvidas e referências da skill `tax-rules`;
  - ADR 0007, dicionário de dados, READMEs, fluxos e roadmap.
- [x] Revisões: `tax-validator` (2 altos, 5 médios, 6 baixos), `code-reviewer` (2 altos, 8 médios, 5 baixos) e `security-auditor` (1 médio, 7 baixos), todos tratados; QA no navegador 28/28.
- [ ] PR.
