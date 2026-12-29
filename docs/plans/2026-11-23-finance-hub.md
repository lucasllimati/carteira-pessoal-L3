# Finanças: contas, cartões, orçamento e previsão (desenho)

Pedido do dono, em 23/11: "Os dois tipos, controle de cartões, e também orçamento vs gastos, previsão de gastos por categoria, tanto recorrente, quanto em um mês específico do ano, um gasto preciso que acontece a cada 2 meses, 12, 2 anos...".

Instituições citadas: Inter, Nubank, Bradesco, Itaú, Mercado Pago, Rico, XP, Amex, Porto Seguro e Caixa.

Status: **aprovado em 29/11/2026** ("inicie a finanças"); **F1 e F2 implementadas** (ADR 0014). As decisões de cada fase estão no fim do arquivo.

## Por quê

Hoje o app mostra só os investimentos. Os gastos do dia a dia ficam em outro lugar (planilha ou app de terceiros). O que se quer:

- ver contas e cartões juntos, com o que entrou e saiu;
- saber para onde vai o dinheiro (categorias);
- comparar o planejado com o real (orçamento × gasto);
- antecipar os gastos que voltam: os todo mês, a cada 2 meses, uma vez por ano num mês certo, a cada 2 anos.

**Sucesso:** no começo do mês, a pessoa importa os arquivos dos bancos em poucos minutos. As categorias saem quase todas certas sozinhas. A tela responde "quanto já gastei de cada categoria, quanto falta do orçamento e o que vem pela frente nos próximos meses".

## Objetivos

1. **Contas e cartões** de várias instituições, com saldo, extrato e fatura.
2. **Lançamentos** importados de arquivo (sem duplicar ao importar de novo) ou digitados à mão.
3. **Categorias com regras** que aprendem com as correções da pessoa.
4. **Cartão de crédito:** fechamento, vencimento, fatura do mês, parcelas futuras e pagamento da fatura sem contar em dobro.
5. **Orçamento × gasto** por categoria e mês.
6. **Previsão de gastos por categoria**, com recorrência de qualquer intervalo ("a cada N meses a partir de um mês") e gastos de um mês específico.

## Não objetivos (por agora)

- Ler PDF de fatura (fica para depois, um leitor por emissor, se fizer falta).
- Open Finance / Pluggy. É possível no futuro, com opt-in (ver "Abordagens").
- Pagar contas, gerar boleto ou PIX: o app só registra.
- Visão familiar consolidada (fase 3 do roadmap).
- Despesas dedutíveis no IRPF (depois, aproveitando as categorias).

## Antiobjetivos (falharia mesmo funcionando)

- Pagamento de fatura ou transferência entre contas contado como gasto (gasto em dobro).
- Reimportar o mesmo arquivo e duplicar lançamentos.
- Dados de terceiros (nomes em PIX, número de conta) aparecendo em log, URL ou mensagem de erro, ou saindo da máquina sem opt-in.
- Saldo calculado com float ou somando moedas diferentes.
- Precisar categorizar tudo à mão todo mês.

## Restrições do projeto

- Dinheiro em `Decimal`/`NUMERIC(20,2)` com moeda; datas de negócio em `date` no fuso de São Paulo.
- Tudo filtrado por `user_id` da sessão; recurso alheio = 404; teste de isolamento em toda rota nova.
- Importações idempotentes (`dedupe_key`).
- PII cifrada com a chave de dados da pessoa (AES-256-GCM, ADR do endurecimento): número de conta/cartão e descrição dos lançamentos.
- Upload: limite de tamanho, tipo real, `defusedxml` no OFX, arquivo hostil vira erro genérico (as mesmas defesas do `adapters/connectors`).
- Docs vivas e `/security-check` + `security-auditor` antes de cada PR.

## Abordagens consideradas (como os lançamentos entram)

| Abordagem                                      | Como funciona                                                                                                                                                                                                             | Prós                                                                                                      | Contras                                                                                                                                 |
| ---------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------- |
| **A. Arquivos genéricos + manual (escolhida)** | Um leitor **OFX** genérico (v1 SGML e v2 XML) cobre toda conta que exporta OFX. **CSV/XLSX** com mapeamento de colunas salvo por conta, com modelos prontos quando o formato é conhecido. Formulário rápido para o resto. | Nada sai da máquina; não depende de cada banco manter um layout; segue o ADR 0002 (conectores por fonte). | Fatura só em PDF (provável em Amex, Porto Seguro e alguns cartões) vira lançamento manual até existir leitor de PDF.                    |
| B. Um leitor dedicado por banco                | Dez leitores, um por instituição e tipo de arquivo.                                                                                                                                                                       | Zero configuração para a pessoa.                                                                          | Frágil (layout muda sem aviso); vários formatos não são públicos; muito código para pouco ganho sobre o OFX genérico.                   |
| C. Open Finance (Pluggy)                       | Conecta as contas e puxa os lançamentos sozinho.                                                                                                                                                                          | Cobre as dez instituições, inclusive cartões, sem arquivo.                                                | Dados vão a um terceiro (exige opt-in pela regra do projeto), tem custo e depende de consentimento renovado; está na fase 3 do roadmap. |

**Escolha:** A agora, com o modelo de dados pronto para receber C mais tarde como mais uma fonte (opt-in), sem mudar o resto.

O que se sabe dos formatos (pesquisa de 23/11, a confirmar com os arquivos da pessoa):

- contas de Inter, Nubank, Bradesco, Itaú e Caixa exportam extrato em OFX pelo app ou internet banking;
- o Nubank também exporta em CSV;
- fatura de cartão varia por emissor: CSV em alguns, só PDF em outros;
- Mercado Pago: relatório em CSV/XLSX.

## Decisões de desenho

Itens marcados _(proposta)_ são escolhas minhas, que a pessoa pode trocar ao revisar.

### Escopo por pessoa

- Finanças é **da pessoa**, não da carteira de investimentos (as várias carteiras do ADR 0009 continuam só para investimentos).
- _(proposta)_ **Rico e XP:** o saldo parado na corretora continua em Investimentos (saldo em conta, como hoje). Em Finanças entra só o **cartão XP**, se existir. Assim o dinheiro não aparece duas vezes.

### Contas (`finance_accounts`)

- **Tipos:**
  - `checking`: conta corrente / conta de pagamento (Inter, Nubank, Bradesco, Itaú, Caixa, Mercado Pago);
  - `savings`: poupança;
  - `cash`: dinheiro vivo;
  - `credit_card`: Nubank, Inter, Itaú, Amex, Porto Seguro, XP, Mercado Pago...
- **Campos:**
  - apelido;
  - instituição (lista fixa com as dez citadas + "outra");
  - moeda;
  - saldo inicial com data;
  - ativa/arquivada.
- **Número da conta ou do cartão:**
  - _(proposta)_ guardar só os **4 últimos dígitos**, cifrados;
  - para reconhecer de qual conta é um arquivo OFX, guardar um **HMAC** do número da conta (com a chave da pessoa), nunca o número em claro.
- **Cartão:** dia de fechamento, dia de vencimento, limite (opcional) e conta que paga a fatura (opcional).

### Lançamentos (`finance_transactions`)

- **Campos:**
  - conta;
  - data;
  - valor com sinal (saída negativa), `NUMERIC(20,2)`, na moeda da conta;
  - descrição **cifrada**: PIX traz nome de terceiros;
  - descrição normalizada também cifrada, usada pelas regras em memória;
  - categoria;
  - origem (`manual`, `ofx`, `csv`, `xlsx`);
  - `dedupe_key`;
  - observação;
  - vínculo de transferência.
- **Idempotência:**
  - OFX: `FITID` + conta;
  - CSV/XLSX sem id: hash de (conta, data, valor, descrição normalizada, ordem da repetição no arquivo). A ordem na chave serve para que duas compras iguais no mesmo dia não virem uma só.
- **Compra no exterior (Amex etc.):** valor na moeda da fatura (BRL), com valor e moeda originais opcionais, só informativos.
- _(proposta)_ **Saldo:** saldo inicial mais os lançamentos. Quando o OFX traz o saldo do banco (`LEDGERBAL`), a tela compara com o calculado e avisa a diferença, sem corrigir sozinha.
- _(proposta)_ **Estorno no cartão:** entra com sinal positivo na mesma categoria da compra e abate o gasto do mês.
- **Volume esperado:** poucos milhares por ano por pessoa. Regras e agregações rodam em memória depois de decifrar, dentro dos tetos por conta (como os 50 mil lançamentos de investimentos).

### Transferências e pagamento de fatura

- Um lançamento pode ser **transferência**, ligado ao seu par em outra conta. Transferência não conta como receita nem gasto.
- **Sugestão automática:** mesmo valor com sinal oposto, em contas diferentes, até 3 dias de distância. A pessoa confirma com um toque.
- **Pagamento de fatura** é uma transferência da conta corrente para o cartão. O gasto conta nas compras do cartão, uma vez só.

### Cartão de crédito

- **Fatura** derivada, não digitada: as compras entram na fatura pelo dia de fechamento. Fechamento ou vencimento num dia que o mês não tem (31 em fevereiro) cai no último dia do mês. A fatura mostra total, vencimento e situação (aberta, fechada, paga), esta pelo pagamento vinculado.
- **Parcelas:**
  - quando a descrição traz "Parcela 3/10", "3/10" ou equivalente, o app projeta as parcelas restantes como lançamentos previstos nas faturas seguintes;
  - a parcela importada depois substitui a prevista;
  - também dá para lançar uma compra parcelada à mão.
- _(proposta)_ **Mês do gasto:**
  - orçamento e "para onde vai o dinheiro" usam a **data da compra**;
  - o fluxo de caixa (quanto sai da conta em cada mês) usa o **vencimento da fatura**.

### Categorias e regras

- Categorias padrão em dois níveis (categoria e subcategoria), editáveis:
  - **gastos:** Moradia, Contas da casa, Alimentação, Mercado, Transporte, Saúde, Educação, Lazer, Compras, Assinaturas, Viagem, Pets, Presentes e doações, Impostos e taxas, Outros;
  - **receitas:** Salário, Rendimentos, Reembolsos, Outras receitas; desde 2026-12-02 também Pró-labore, Lucros e dividendos da empresa, Freelas e serviços, 13º, férias e bônus, Aluguéis recebidos, Venda de bens, Presentes recebidos, Dívidas recebidas, Restituição de IR, Cashback e prêmios;
  - **para terceiros:** "Para terceiros (a receber)" (gasto): a compra feita por alguém e o reembolso dela na mesma categoria se anulam; o saldo é o que ainda te devem.
- **Regras:**
  - formato: "descrição contém X", opcionalmente restrita a uma conta e a uma faixa de valor, leva à categoria Y;
  - ao recategorizar um lançamento, o app pergunta "aplicar a parecidos?", cria a regra e reaplica aos lançamentos sem categoria manual;
  - categoria escolhida à mão nunca é sobrescrita por regra.
- **Ordem:** a regra mais específica vence (com conta > sem conta; texto mais longo > mais curto). Empate: a mais recente.
- _(proposta)_ Apagar uma categoria leva os lançamentos, as regras e as previsões dela para "Outros". Nada some.
- Sem IA na primeira versão. Sugestão por IA só com opt-in, numa fase futura.

### Orçamento × gasto

- **Orçamento por categoria:** valor mensal padrão, com exceção por mês (ex.: dezembro com mais Presentes).
- **Tela do mês:**
  - por categoria: orçado, gasto, quanto falta e % usado;
  - barra com sinal e texto, nunca só cor;
  - aviso em 80% e acima de 100%.
- Categorias sem orçamento aparecem em "Sem orçamento", com o gasto.

### Previsão de gastos (recorrências)

- **Gasto previsto:**
  - nome;
  - categoria;
  - valor estimado;
  - conta ou cartão (opcional);
  - **a cada N meses** (1 a 60) a partir de um **mês âncora**;
  - fim opcional;
  - dia do mês opcional.
- **Cobre todos os casos pedidos:**

  | Caso                                                    | Configuração                     |
  | ------------------------------------------------------- | -------------------------------- |
  | Mensal (aluguel)                                        | N = 1                            |
  | A cada 2 meses (gás)                                    | N = 2 a partir do mês do próximo |
  | Anual num mês certo (IPVA em janeiro, seguro em agosto) | N = 12 a partir desse mês        |
  | A cada 2 anos (renovação da CNH, troca de pneus)        | N = 24                           |
  | Gasto único num mês específico (matrícula, viagem)      | "só uma vez"                     |

- **Projeção dos próximos 12 meses** por categoria = previstos + parcelas futuras do cartão. Mês a mês, comparada com o orçamento.
- **Realizado × previsto:**
  - _(proposta)_ um lançamento da mesma categoria no mês da ocorrência, com valor até 30% diferente, marca a ocorrência como realizada; a pessoa pode ligar ou desligar à mão;
  - o que não se realizou fica como "previsto em aberto".
- **Fase posterior:** sugerir recorrências a partir do histórico (a mesma descrição todo mês ou todo ano).

### Telas (web)

Finanças ganha abas:

1. **Resumo:** saldo das contas, faturas abertas, gasto do mês por categoria e o que vence nos próximos 30 dias.
2. **Lançamentos:** extrato com filtros (período, conta, categoria, texto) e recategorização em linha.
3. **Cartões:** fatura por mês e parcelas futuras.
4. **Orçamento:** orçado × gasto.
5. **Previsão:** recorrências e projeção de 12 meses.
6. **Importar:** OFX/CSV/XLSX, com prévia antes de gravar (como a importação de investimentos).

Mobile-first, "ocultar valores" em tudo, estados de carregando, vazio e erro, e gráficos pela skill `dataviz`.

### Segurança e LGPD

- Exportação de dados (LGPD) inclui Finanças; apagar conta apaga tudo.
- Rate limit na importação (já existe o `MutationLimiter`).
- Tetos por conta: lançamentos, regras e previsões.
- Threat model: nova superfície de upload (OFX/CSV/XLSX de banco) e PII de terceiros nas descrições.
- ADR novo (0010) com as decisões de escopo por pessoa, cifragem da descrição e recorrência "a cada N meses".

## Fases (cada uma um PR, na ordem)

| Fase   | Entrega                                                                                                                                                                                                                 | Depende de                        |
| ------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------- |
| F1     | Contas (sem cartão), lançamentos manuais, importação OFX com prévia e sem duplicar, categorias padrão, regras com "aplicar a parecidos", transferências sugeridas, abas Resumo e Lançamentos                            | —                                 |
| F2     | Cartões: fatura por fechamento, vencimento, pagamento de fatura como transferência, parcelas projetadas; CSV/XLSX com mapeamento de colunas salvo por conta (modelos prontos onde o formato for conhecido); aba Cartões | F1                                |
| F3     | Orçamento × gasto com avisos; previsões "a cada N meses"; projeção de 12 meses por categoria; abas Orçamento e Previsão; selo no menu quando o orçamento estoura                                                        | F1 (F2 para parcelas na projeção) |
| Depois | Patrimônio líquido (contas + investimentos − faturas), leitor de PDF por emissor se fizer falta, sugestão de recorrências, Pluggy com opt-in                                                                            | F1–F3                             |

## Deixado para quem constrói

- Nomes exatos de tabelas e colunas, índices e migrações (skill `migration`, dicionário de dados).
- Layout fino das telas (skills `ui-component`, `frontend-design`, `dataviz`).
- Variações de OFX encontradas nos arquivos (encoding Latin-1, cabeçalho SGML sem fechamento de tags, `TRNAMT` com vírgula): tratar no leitor com golden files **sintéticos**.
- Lista de padrões de parcela ("Parc 03/10", "3 de 10"...), com testes.

## Em aberto (precisa da pessoa)

- Confirmar, ao exportar, que formato cada banco e cartão realmente entrega. Basta dizer o tipo (OFX, CSV, XLSX ou PDF), sem mandar o arquivo.

## F1: o que foi feito (29/11/2026)

- **Propostas aceitas como estavam:** Rico e XP ficam em Investimentos; só os 4 últimos dígitos (cifrados) e o HMAC do número da conta; saldo = inicial + lançamentos, com o saldo do OFX só para conferência; estorno abate o gasto da categoria; apagar categoria leva tudo para a de sobra.
- **Decisões tomadas na construção:**
  - categorias em **um nível** nesta fase (subcategorias depois);
  - a chave de deduplicação e o número da conta são **HMAC** (não SHA-256 puro), para um dump não confirmar palpites;
  - lançamento do arquivo só muda categoria e observação, e sai desfazendo a importação;
  - transferências sugeridas ignoram os lançamentos com categoria escolhida à mão;
  - apagar conta com lançamentos pede a palavra APAGAR (arquivar é o caminho comum);
  - regras por conta e por faixa de valor existem no modelo, mas a F1 só cria regras pelo "aplicar a parecidos" (sem conta nem faixa); a tela de regras completa fica para a F3;
  - regra de gasto só pega saídas e de receita só entradas (estorno fica à mão);
  - a lista de lançamentos é sempre de um mês; as transferências sugeridas olham o mês (resumo) ou os últimos 120 dias;
  - desfazer a importação não devolve o saldo do banco anterior (só conferência).
- **Entregue:** contas, categorias padrão, lançamentos à mão, OFX com prévia e sem duplicar, regras com "aplicar a parecidos", transferências sugeridas e confirmadas, resumo do mês por categoria, exportação v15; telas Resumo, Lançamentos, Contas e Importar.
- **Próximas fases:** F2 (cartões, faturas, parcelas, CSV/XLSX mapeado) e F3 (orçamento, previsões "a cada N meses", projeção de 12 meses).

## F2: o que foi feito (30/11/2026)

- **Entregue:** cartão de crédito como conta (fechamento, vencimento, limite, conta que paga), fatura derivada pelo fechamento com situação (aberta, fechada, paga, vencida), pagamento como transferência, parcelas previstas nas faturas seguintes, OFX de cartão, planilhas CSV/XLSX com colunas escolhidas e lembradas por conta (Nubank reconhecido), aba Cartões.
- **Decisões tomadas na construção:**
  - compra no dia do fechamento vai para a fatura seguinte (o fechamento é o corte);
  - a fatura é chamada pelo mês do vencimento;
  - "paga" pelo saldo do cartão (devido até o fechamento menos o pago até o fechamento seguinte): antecipado, parcial e com sobra contam;
  - "3/10" sem a palavra parcela só projeta com duas parcelas da compra ("05/11" pode ser uma data);
  - uma fonte por conta: OFX e planilha da mesma conta duplicam (chaves por origem);
  - parcelas previstas só aparecem no cartão (a projeção de 12 meses entra na F3);
  - o formato de cada banco fica para a pessoa confirmar ao exportar: o app aceita OFX e qualquer CSV/XLSX com colunas mapeadas.
- **Próxima fase:** F3 (orçamento × gasto, previsões "a cada N meses", projeção de 12 meses com as parcelas, tela de regras completa).

## Rodada de usabilidade (2026-11-30)

- **Entregue:** o Resumo abre com "Em contas", "Faturas de cartão" e "Sobrou no mês" (receitas − gastos, sem transferências) e um gráfico de receitas × gastos dos últimos 6 meses (`trend` em `GET /finance/summary`); a Visão geral ganhou o cartão "Finanças do mês" (só aparece com conta cadastrada, inclusive com a carteira de investimentos vazia); Finanças saiu de "Em breve" e virou o grupo "Dia a dia" no menu.
- **Fica para depois:** patrimônio líquido somando investimentos e contas (linha "Depois" acima).

## F3a: orçamento (2026-12-01)

- **Entregue:** orçamento por categoria de gasto em reais (padrão de todo mês e exceção de um mês), tela Orçamento com orçado, gasto, quanto falta e situação em palavras (aviso a partir de 80%, estourado acima de 100%), "Sem orçamento" e novo orçamento; tabela `finance_budgets` (0022); exportação v17.
- **Fica para a F3b:** previsões "a cada N meses", projeção de 12 meses com as parcelas do cartão, realizado × previsto e o selo no menu quando o orçamento estoura. Depois: tela completa de regras (F3c).

## F3b: previsão (2026-12-02)

- **Entregue:**
  - gasto previsto por categoria de gasto, em reais: a cada N meses (1 a 60) a partir de um mês, com fim opcional, ou só uma vez; nome cifrado;
  - aba Previsão: o previsto para o mês com o que já se realizou, os próximos 12 meses (previsto + parcelas que ainda vêm nos cartões, comparados com o orçamento, em gráfico e tabela) e o cadastro das previsões;
  - realizado × previsto: um gasto da mesma categoria no mês, até 30% diferente, realiza a ocorrência (cada gasto realiza uma só; o mais perto vence);
  - selo no item Finanças do menu com quantas categorias estouraram o orçamento neste mês (some com os valores ocultos);
  - tabela `finance_forecasts` (0023); apagar a categoria leva as previsões para "Outros"; exportação v18.
- **Decisões desta fase (do construtor):**
  - parcelas entram na projeção pelo mês da compra (como o orçamento) e com a categoria da última parcela que chegou; só cartões em reais;
  - a projeção começa no mês escolhido em Finanças e vai 12 meses para a frente;
  - ligar ou desligar à mão uma ocorrência como realizada, conta/cartão e dia do mês na previsão ficam para depois (o plano listava como opcionais).
- **Próxima fase:** F3c (tela completa de regras). Depois: sugerir recorrências pelo histórico.

## F3c: tela de regras (2026-12-02)

- **Entregue:**
  - aba Regras: criar regra à mão (descrição contém, categoria, conta ou todas, faixa de valor), ajustar, apagar e filtrar por texto ou categoria;
  - "Testar" antes de gravar: em quantos lançamentos casa, quantos mudariam de categoria, quantos ficam por escolha à mão e até 5 exemplos;
  - editar mantém a data de criação (o desempate não muda) e reaplica só onde a regra antiga ou a nova casam;
  - a lista de regras saiu da aba Contas.
- **Decisões desta fase (do construtor):** o teste é sob demanda (botão, não a cada tecla) e vai por POST com corpo, para o texto da regra não ir para a URL nem para os logs.
- **Próxima fase:** sugerir recorrências e regras a partir do histórico; Pluggy com opt-in.

## Sugestões pelo histórico (2026-12-02)

- **Entregue:** "Gastos que voltam" na Previsão (assinaturas e contas a intervalos iguais viram previsão com um clique) e "Textos que se repetem" em Regras (texto repetido sem regra vira regra; a categoria vem marcada quando as escolhas à mão concordam). Nada grava sem a pessoa aceitar.
- **Decisões desta fase (do construtor):** intervalos de 1, 2, 3 ou 12 meses; valores até 30% diferentes (a mesma tolerância do realizado × previsto); só o que ainda está ativo; sem "dispensar sugestão" por enquanto (some ao virar previsão ou regra).

## Saldo projetado (2026-12-02)

- **Entregue:** na Previsão, quando o mês é o de hoje, o saldo no fim de cada um dos 12 meses: o de hoje nas contas em reais (cartões entram com a dívida) + a receita média − o maior entre o gasto médio e o que já está previsto (previsões + parcelas); resumo em palavras e aviso do primeiro mês negativo.
- **Decisões (do construtor):** médias dos até 3 últimos meses fechados com movimento (conta nova não puxa a média para baixo); o mês atual conta inteiro, mesmo já começado (aproximação simples, dita na tela pelas médias).

## Limite do cartão (2026-12-02)

- **Entregue:** na aba Cartões, o limite comprometido hoje: o que se deve mais as parcelas que ainda vêm (o banco já as reserva), disponível e situação em palavras (aviso a partir de 80%).
- **Decisão (do construtor):** um crédito no cartão não libera além do limite; o limite vem junto com a fatura (sem uma segunda leitura pesada).

## Calendário e gasto por categoria mês a mês (2026-12-02)

- **Entregue:** no Resumo, o calendário de gastos do mês (quanto saiu e entrou em cada dia, com o tom do valor) e a tabela de gasto por categoria nos últimos 12 meses (mais recente primeiro, com a média dos meses com gasto).
- **Decisões (do construtor):** somas no banco, sem decifrar (sem trava de leitura pesada); só em reais; semana de domingo a sábado.

## Importação de vários arquivos (2026-12-04)

- **Entregue:** escolher vários OFX, CSV ou XLSX de uma vez; prévia e importação do lote numa chamada cada; a conta de cada arquivo vem do número do OFX (ou a padrão), trocável; resumo por arquivo e linhas fechadas.
- **Decisões (do construtor):** até 20 arquivos e 2 MB somados (o limite de corpo do servidor não mudou); planilha de formato novo é importada sozinha, para escolher as colunas.
- **Fica para depois:** marcar na prévia as transferências entre contas próprias.

## "Te devem" no Resumo (2026-12-04)

- **Entregue:** cartão com o saldo de "Para terceiros (a receber)" em todo o histórico (pagou por alguém menos devoluções).
- **Decisão (do construtor):** a categoria é achada pelo nome padrão; renomeada, o cartão some.

## Categorias fora dos totais (2026-12-04)

- **Entregue:** "Não contar" em qualquer categoria (ex.: Investimentos): sai de gasto, receita, tendência, calendário, histórico, orçamento e sugestões de recorrentes; o saldo da conta e o saldo projetado continuam contando o dinheiro que saiu.
- **Decisões (do construtor):** a categoria de sobra e "Para terceiros" sempre contam.
