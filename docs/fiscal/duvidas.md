# Dúvidas fiscais em aberto

Validação nas fontes oficiais em 20/11/2026 (Leis 11.033/2004, 8.668/1993, 9.430/1996 e 9.250/1995; IN RFB 1.585/2015; Perguntas e Respostas IRPF 2026; Ajuda do programa IRPF 2026). O que ficou sem resposta oficial está aqui, com o que o app faz enquanto isso.

| # | Tema | Dúvida | O que o app faz | Status |
|---|---|---|---|---|
| 1 | Exterior | Qual PTAX (compra/venda) e qual data usar na conversão de custo, venda e dividendos (Lei 14.754/2023 e IN regulamentadora) | Vendas e bens do exterior ficam fora da apuração mensal e aparecem no IRPF "para conferir", na moeda original | aberta |
| 2 | Proventos | Lei 15.270/2025: IRRF de 10% sobre dividendos acima de R$ 50 mil/mês da mesma empresa (desde 2026) e tributação mínima (IRPFM) a partir da declaração de 2027, com ganhos em bolsa na base | Não calcula; a forma de declarar ainda não foi regulamentada | aberta |
| 3 | BDR | Tratamento dos dividendos de BDR (carnê-leão mensal ou outra regra vigente) | Dividendo de BDR fica fora do código 09, na lista "fora destas linhas" com o motivo; rendimento de outra classe que não FII fica fora do 99 | aberta |
| 4 | Preço médio | Custos (corretagem, emolumentos, liquidação) no custo e abatidos da venda | Confirmado: Perguntão 2026, pergunta 708; IN RFB 1.585/2015, art. 56, § 3º. Rateio por valor quando há várias operações no dia (§ 4º) | **resolvida** |
| 5 | Day trade | Separação de day trade (quantidade casada no dia, preço médio do dia) | O ledger recusa compra e venda do mesmo ativo no mesmo dia; day trade não entra na apuração | aberta |
| 6 | Eventos | Leilão de frações (sobras de grupamento ou bonificação): venda no limite de R$ 20 mil ou redução de custo? Nada no Perguntão 2026, na IN 1.585 nem na Ajuda | Entra como venda da fração (baixa o custo proporcional; conta no limite e no resultado). Bonificação pelo custo informado (Lei 9.249/1995, art. 10, § 1º) | aberta |
| 7 | Units | Units (certificados de depósito de ações, ex.: TAEE11) contam como ações no limite de R$ 20 mil? A RFB interpreta isenções de forma literal (CTN, art. 111) e não há manifestação | Units na classe Ações contam como ações; o mês isento com unit ganha um aviso para conferir com um contador | aberta |
| 8 | DARF | Prazo: a IN 1.585, art. 56, § 5º conta do mês da **liquidação**; o limite de R$ 20 mil usa a data do pregão (Perguntão 2026, pergunta 745) | Vencimento pelo mês do pregão (igual ou anterior ao real) | decisão conservadora |
| 9 | DARF | "Dia útil" não é definido pela RFB para DARF (CTN, art. 210: expediente normal); as datas oficiais saem na Agenda Tributária | Feriados nacionais e fechamentos bancários contam como não úteis; a tela manda conferir no Sicalc | decisão conservadora |
| 10 | IRPF | Ações e ETFs no exterior: 03.01 com o país ou 04.99 (a Ajuda de 2026 é ambígua) | Ficam "para conferir" sem código | aberta |
| 11 | IRPF | Renda fixa e Tesouro: declarar o valor aplicado ou o saldo do informe em 31/12? A lei fala em valores de aquisição; bancos variam | Ficam "para conferir", com o código provável e sem valor | aberta |
| 12 | IRPF | Rendimentos de FII e Fiagro são isentos só com cotas em bolsa e 100 cotistas ou mais (Lei 14.754/2023); a IN 1.585 e a Ajuda ainda dizem 50 | Lança no código 99 com o aviso de conferir no informe do fundo | aberta |
| 13 | FII | Compensação de prejuízo de Fiagro: o programa tem um demonstrativo único "FII ou Fiagro", sem norma expressa | Fiagro no mesmo grupo de FII | parcial |
| 14 | ETF | ETF de renda fixa (ex.: IMAB11) tem regra própria (Lei 13.043/2014) e código 07.08 | ETF na classe ETFs é tratado como renda variável; mude a classe do ETF de renda fixa para Renda fixa | aberta |
| 15 | IRRF | Com várias corretoras, cada uma retém sobre as próprias operações; o app estima como se fosse uma | Estimativa marcada como tal; confira nas notas | aberta |
