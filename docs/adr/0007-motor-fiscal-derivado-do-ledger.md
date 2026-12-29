# 0007. Motor fiscal derivado do ledger, com regras versionadas e fonte

- **Status:** Aceito
- **Data:** 2026-11-20
- **Decisores:** dono do projeto (pediu as entregas 2 e 3: IR mensal com DARF e IRPF)

## Contexto

O app precisava apurar o IR mensal das vendas em bolsa (termômetro dos R$ 20 mil, prejuízo a compensar, DARF) e montar o que vai para a declaração anual (Bens e Direitos, rendimentos, renda variável). As regras do projeto exigem fonte legal, vigência e caso documentado para cada regra fiscal, e proíbem editar à mão posição, preço médio e IR.

As alíquotas, limites e códigos foram validados em 20/11/2026 nas fontes oficiais:

- Lei 11.033/2004, Lei 8.668/1993, Lei 9.430/1996 e Lei 9.250/1995 (Planalto);
- IN RFB 1.585/2015;
- Perguntas e Respostas IRPF 2026 e a Ajuda do programa IRPF 2026.

A MP 1.303/2025 perdeu a vigência. A Lei 15.270/2025 não muda a apuração mensal.

Restrições:

- o histórico de muita gente vem do extrato de Movimentação da B3, que traz a data de **liquidação**, não a do pregão;
- day trade era recusado pelo ledger (desde 12/2026 tem grupo próprio na apuração; dúvidas 5, 25 e 26);
- o exterior segue a apuração anual da Lei 14.754/2023 e ainda depende da PTAX (dúvida 1).

## Decisão

- **Derivar sempre.** O IR mensal e o relatório do IRPF são recalculados do ledger a cada consulta. Corrigir um lançamento corrige o imposto. O único dado fiscal guardado é o prejuízo de antes do primeiro lançamento (`tax_opening_losses`), que só a pessoa conhece.
- **Regras versionadas.** Cada alíquota, limite, código de DARF e código do IRPF é um `Versioned` com vigência e fonte (link oficial), e o cálculo usa a versão vigente na data do fato gerador. Sem versão para a data, o motor recusa (`NoRuleInForceError`) ou devolve o código vazio. Para anos depois da última tabela conferida, usa essa tabela **sempre com aviso** (`codes_confirmed`). A web não tem nenhum número fiscal: tudo vem da API, com as fontes.
- **Grupos de compensação.** Ações, ETF e BDR formam um grupo, a 15%. FII e Fiagro formam outro, a 20%. Mês isento tira só o ganho líquido das ações; prejuízo continua compensável (IN 1.585, art. 59, § 1º).
- **IRRF estimado.** 0,005% das alienações do mês; quando a soma do mês dá até R$ 1,00, a retenção é dispensada. Desde 05/12/2026, a venda com nota de corretagem aplicada usa a parte dela no IRRF que a nota mostra como descontado, no lugar da estimativa (casos irrf-006 e irrf-007; ADR 0017). O IRRF abate o imposto das operações comuns do mês e o que sobra abate os meses seguintes até dezembro; o saldo vai para a declaração.
- **Do lado seguro quando a fonte não decide:**
  - vencimento pelo mês do pregão (o Perguntão 2026, pergunta 745, conta da liquidação, que é igual ou posterior);
  - fechamentos bancários (carnaval, Sexta-feira Santa, Corpus Christi, 31/12) contam como dias não úteis;
  - arredondamento: imposto para cima no meio centavo, crédito de IRRF para baixo;
  - o IRRF só abate o imposto das operações comuns.
  - Assim, a data mostrada nunca fica depois da real.
- **Estimativa marcada.** Negociação com a data da liquidação (`trades.is_settlement_date`) deixa o mês como estimativa, e também o mês anterior quando cai nos primeiros dias. Importar o Excel de Negociação corrige a data e tira a marca.
- **Dúvidas visíveis.** Units em mês isento, leilão de frações e o valor de renda fixa no IRPF ficam registrados em `docs/fiscal/duvidas.md` e são avisados na tela.

## Alternativas consideradas

- **Gravar a apuração de cada mês:** permitiria marcar DARF pago, mas guardaria um valor derivado que fica errado quando um lançamento muda. Fica para depois, se a pessoa quiser registrar pagamentos. (Em 2026-11-22 o DARF pago passou a ser registrado sem gravar a apuração: só o fato informado pela pessoa, com a situação derivada na consulta.)
- **Emitir o DARF:** a emissão fica no Sicalc da Receita. O app mostra valor, código e vencimento, e não lida com dados de pagamento.

## Consequências

- **Positivas:** nada fiscal fica desatualizado; cada número tem fonte; mudança de lei é uma versão nova, sem mexer nas antigas.
- **Negativas:** o registro de DARF pago só chegou em 2026-11-22 (`darf_payments`, plano `docs/plans/2026-11-22-darf-payments.md`), como dado informado pela pessoa, sem gravar a apuração. O vencimento pode ficar antes do real (até um mês, numa venda no fim do mês liquidada no seguinte). Com várias corretoras, o IRRF real pode diferir do estimado.
- **A revisar:** a tabela de códigos de cada declaração nova; a Lei 15.270/2025 (IRPFM) quando for regulamentada; o exterior quando a PTAX entrar.
