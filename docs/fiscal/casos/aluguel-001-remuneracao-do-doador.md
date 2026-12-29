# aluguel-001: remuneração do aluguel de ações de quem emprestou

- Fontes:
  - até 31/12/2025: [Lei 13.043/2014](https://www.planalto.gov.br/ccivil_03/_ato2011-2014/2014/lei/l13043.htm), art. 6º (remuneração tributada pelas regras e alíquotas de renda fixa, retenção pela entidade de compensação e liquidação, § 3º) e art. 14 (devolver as mesmas ações não é fato gerador);
  - desde 01/01/2026: [Lei 15.265/2025](https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2025/lei/l15265.htm), art. 19 (renda fixa, retenção pela câmara; o imposto é **definitivo** para a pessoa física residente, § 4º, I), art. 30 (troca de titularidade sem imposto) e art. 40 (revoga os arts. 6º a 15 da Lei 13.043);
  - ficha: [Bora Investir, da B3](https://borainvestir.b3.com.br/noticias/imposto-de-renda/entenda-como-declarar-emprestimo-de-acoes-no-imposto-de-renda/) (atualizado em 10/04/2025): "Rendimentos Sujeitos à Tributação Exclusiva/Definitiva", como rendimento de aplicação financeira, com o valor líquido. Não dá o código.
  - Lidos em 21/12/2026.
- Decisão (21/12/2026, o dono delegou: "faça conforme achar melhor e for conforme a lei"; dúvida 23): o relatório do IRPF mostra, no ano da liquidação, a soma do líquido dos contratos de quem emprestou (das notas de aluguel da carteira principal), com a remuneração e o imposto retido ao lado. **Nenhum código é sugerido** (as fontes conferidas não dão um); a tela manda conferir no informe da B3 ou da corretora. As ações emprestadas continuam na posição e em Bens e Direitos.
- O líquido é o "Valor líquido" de cada contrato na nota: já desconta o IRRF **e** as taxas (emolumentos, corretagem). Por isso a remuneração menos o imposto pode não fechar com ele; a tela diz isso.
- Até 2025, o "definitivo" vem da orientação da B3 (imposto exclusivo na fonte) e da regra geral de renda fixa a que o art. 6º manda; a lei que diz isso para a pessoa física não foi conferida aqui. Desde 2026 está no art. 19, § 4º, I.
- Altas rendas (IRPFM, Lei 15.270/2025): o aluguel **fica fora** da base do aviso por ora; os rendimentos de tributação exclusiva parecem entrar nela, o que não foi conferido (dúvida 23).
- O seletor de anos do IRPF segue os lançamentos e proventos: um ano só com aluguel, antes de qualquer lançamento, não aparece (raro: emprestar exige ter as ações).
- **Reembolso de proventos** (lido em 26/12/2026 no [texto da Câmara](https://www2.camara.leg.br/legin/fed/lei/2025/lei-15265-21-novembro-2025-798325-publicacaooriginal-177074-pl.html)): o tomador paga o valor **líquido** que o emprestador receberia sem o empréstimo (Lei 15.265/2025, art. 20). Para a pessoa física residente, o reembolso de JCP ou de rendimento de tributação definitiva não paga imposto de novo (art. 21, I). O artigo não cita o reembolso de dividendo nem a ficha da declaração: por isso ele entra em Proventos (`reimbursement`), conta na renda e fica em "fora destas linhas" no IRPF, com o motivo. Também fica fora dos avisos de altas rendas, porque quem paga não é a empresa. Testes: `apps/api/tests/api/test_income_auto_routes.py` (reembolso).
- Fora do caso: quem toma emprestado (paga a remuneração; não é rendimento).
- Vigência: as duas leis levam ao mesmo resultado na declaração (imposto retido, nada a ajustar).
- Testes:
  - `apps/api/tests/domain/test_lending_irpf.py`;
  - `apps/api/tests/api/test_irpf_lending_routes.py` (só a carteira principal e a própria pessoa);
  - `apps/web/src/app/imposto/lending-income.test.tsx`.

## Entrada (sintética)

| liquidação | lado    | remuneração | IRRF    | líquido                              |
| ---------- | ------- | ----------- | ------- | ------------------------------------ |
| 10/03/2025 | doador  | R$ 40,00    | R$ 9,00 | R$ 31,00                             |
| 04/11/2025 | doador  | R$ 20,00    | R$ 4,50 | R$ 15,50                             |
| 05/01/2026 | doador  | R$ 10,00    | R$ 2,25 | R$ 7,75                              |
| 02/06/2025 | tomador | R$ 99,00    | -       | -R$ 99,00                            |
| 04/05/2026 | doador  | R$ 8,00     | R$ 1,71 | R$ 5,89 (com R$ 0,40 de emolumentos) |

## Esperado

- IRPF de 2025: aluguel de ações com 2 liquidações, R$ 60,00 de remuneração, R$ 13,50 retidos e **R$ 46,50** líquidos para a ficha de tributação exclusiva/definitiva, sem código.
- As liquidações de 2026 vão para o IRPF de 2026 (R$ 7,75 + R$ 5,89); a do tomador fica de fora.
- Com taxa: o líquido é o da nota (R$ 5,89), não R$ 8,00 − R$ 1,71.
- Ano sem liquidação: nada aparece.
- Confira com um contador; regras podem mudar.
