# 0025. Proventos pelo histórico do Yahoo, gravados a pedido

- **Status:** Aceito
- **Data:** 2026-12-15

## Contexto

Quem aumenta as compras espera ver os proventos crescerem juntos. Isso não acontecia em dois casos. O provento lançado à mão só com o total não tem de onde recalcular, e o ativo sem provento lançado fica com zero. "Conferir com o Yahoo" já mostrava as duas falhas, mas só lia: acertar centenas de linhas ficava para a pessoa. "Buscar na B3" (ADR 0011) cobre só ações e FIIs.

## Decisão

- `POST /income/yahoo-check` refaz a conferência e grava o que a pessoa escolher. As duas opções são separadas e a tela confirma cada uma:
  - **Lançar o que falta** (`add_missing`): entra como estimado (`origin = 'auto'`) com `per_share` e data com. O total acompanha o ledger pela regra do ADR 0023.
  - **Corrigir o total fixo** (`fix`, a lista dos escolhidos): a tela mostra o antes e o depois de cada um e a pessoa desmarca o que não quer. Só vale para **rendimento de FII em reais**, lançado à mão só com o total e com par certo: com a data com, ou com uma única data-ex nos 31 dias antes do pagamento que nenhum outro pagamento disputa. O do extrato e o que já é por cota nunca mudam.
- **Por que só FII:** sem a data com, o par é um palpite pela data de pagamento. Empresas pagam meses depois e em qualquer ordem, então o palpite trocaria valores certos entre si. No JCP e no exterior, o Yahoo traz o bruto e a pessoa lançou o líquido. Esses a conferência mostra, e a pessoa corrige à mão.
- **O que o Yahoo não diz:** o dia do pagamento (fica a data-ex), o imposto retido (fica o valor do histórico) e o tipo (FII vira rendimento; os outros, dividendo). Por isso é estimado, e o estimado não entra nas linhas do Imposto de renda (caso irpf-005).
- **Quem vale mais:** o real (extrato, planilha ou à mão), depois o anúncio da B3, depois o Yahoo. Quando chega um que vale mais para o mesmo provento, o estimado do Yahoo sai.
- **Pedir de novo é seguro:** os estimados ficam iguais ao histórico e ao ledger de hoje, só nos ativos que o Yahoo respondeu e no período pedido. O que a pessoa excluiu não volta, nem pela outra fonte.
- **Teto:** até 15 mil estimados do Yahoo por pessoa, para sobrar espaço aos reais no limite de 50 mil.
- O estimado sem posição na data com é apagado, e não guardado como o lançado à mão.
- O período vai até 240 meses. Saem só os códigos dos ativos, a cada clique.

## Alternativas

- **Calcular na hora, sem gravar:** as telas passariam a depender do Yahoo a cada abertura, e os códigos sairiam sem um clique.
- **Corrigir todo total fixo de uma vez, sem mostrar cada um:** apagaria um valor que a pessoa pode ter copiado do extrato, e não há desfazer.
- **Uma origem nova (`yahoo`):** toda regra do estimado (imposto, projeção, exclusão) teria de ser repetida. `auto` com `per_share` já distingue os dois.

## Consequências

- Um ativo comprado depois precisa de uma nova conferência para trazer os proventos dele.
- No exterior e nos JCP, o estimado pode ser maior que o recebido.
- O check do banco passa a aceitar `per_share` no estimado (migração 0048). O downgrade apaga esses estimados, que se refazem com um clique.

## Acréscimo de 2026-12-21: uma busca só e a data com dos lançamentos reais

- **Uma busca só.** "Buscar proventos" faz a B3 primeiro (ADR 0011) e, no mesmo clique, o Yahoo para o que a B3 não cobre (exterior, BDRs, papéis antigos). Como a B3 já guardou os estimados, o Yahoo só lista como faltando o que a B3 não trouxe. A B3 falhar não impede o Yahoo. O opt-in continua sendo o clique, e só saem os códigos dos ativos.
- **Data com dos lançamentos reais** (`dated`, terceira opção ao lado de `add_missing` e `fix`). O extrato da B3 traz só o pagamento; o Yahoo traz a data-ex e a data com é o último pregão antes dela. Para cada lançamento real (extrato ou à mão) sem data com, `propose_dates` procura a data-ex em que a posição na véspera vezes o valor por ação dá o valor lançado, na tolerância da conferência. Só propõe quando:
  - **uma única** data-ex da janela de pagamento (31 dias num FII, 120 no resto) explica o valor;
  - nenhum outro pagamento disputa essa data-ex, nem ela já pertence a um lançamento com data com.
- **Por que o valor escolhe a data:** quem pagou 411 cotas e tem 462 no dia do pagamento (compra depois da data com) só bate com a data-ex em que a posição era 411. Valores iguais em meses seguidos, JCP líquido do IR e retenção no exterior não fecham com um só candidato: não se propõe nada, e a pessoa informa a data à mão.
- **O que muda:** só a data com. Valor, pagamento, imposto retido e origem ficam. É o único caso em que o Yahoo escreve num lançamento real, e só a pedido, linha a linha, com o antes e o depois.
- **O cliente não escolhe a data:** o corpo leva cada id com a data com que a pessoa viu (`dated: [{id, com_date}]`, separado de `add_missing` e `fix`); o servidor recalcula as propostas com os dados de agora (sob a trava da pessoa) e grava a **dele**, só se for igual à vista e só com todos os lançamentos do pagamento. Se o lançamento mudou desde a conferência, nada é gravado nele. Id de outra pessoa ou carteira, já datado ou por cota é ignorado (`dated: 0`, sem diferença de resposta para id inexistente).
- **Mostrar a data-ex:** a tela mostra a data-ex ao lado da data com, porque é a data que as fontes e os sites de proventos mostram.
- **Descartado:** trocar o pagamento ou o valor pelo do Yahoo (o extrato é o que entrou na conta); propor pela data de pagamento sem o valor (palpite, como no total fixo).

## Acréscimo de 2026-12-24: proventos em dólar com o imposto dos EUA descontado

- **O que mudou.** O estimado em dólar passa a guardar o que chega à conta: o bruto menos os 30% retidos nos EUA, com o bruto em `gross_amount`. A migração 0066 acerta os que já existiam. Fonte e exemplo no caso [exterior-004](../fiscal/casos/exterior-004-retencao-nos-eua.md).
- **Conferência.** O lançado em dólar confere se bater com o líquido ou com o bruto, porque a pessoa pode ter digitado qualquer um. Com isso o app também consegue propor a data com de um provento em dólar. Quem lançou só o bruto não recebe aviso para informar o retido, e sem ele o imposto pago lá fora não abate.
- **Só estimativa.** O imposto do exterior continua usando apenas o que a pessoa lançou, com o retido que ela informar.
- **Limites aceitos.** A alíquota vale para todo ativo em dólar, mesmo onde a retenção real pode ser menor (dúvida 34). O Yahoo não traz o dia do pagamento nem anúncio futuro; a API pública da Nasdaq, que teria os dois, não respondeu ao teste e ficou de fora.
- **Histórico público por ativo** (`GET /market/asset-history`): proventos por ação e desdobramentos desde 2000 na página do ativo, sem ler nem gravar dado da pessoa.

## Acréscimo de 2026-12-24: dia do pagamento nos EUA pela Massive

- **Por que.** O dono pediu outra fonte para o dia do pagamento e para o que ainda vai ser pago. O estimado em dólar ficava na data-ex.
- **O que mudou.** Com uma chave gratuita em `MASSIVE_API_KEY`, "Lançar o que falta" pergunta à [Massive](https://massive.com/docs/rest/stocks/corporate-actions/dividends) (antiga Polygon) o dia do pagamento dos ativos em dólar que tiveram provento nos últimos 2 anos (o que o plano gratuito cobre). Pagamento futuro aparece como previsto. Valor e data-ex continuam sendo do Yahoo.
- **Opt-in.** Sem a chave nada sai. Com ela, só no clique da pessoa, e só os códigos dos ativos dos EUA, num pedido só e com o mesmo período para todos. Os [termos](https://massive.com/legal/individuals-terms-of-service) do plano individual permitem uso pessoal e não comercial.
- **Falha não piora.** Sem resposta, o dia já gravado fica; linha duvidosa não vale e o provento fica na data-ex.
- **Descartadas:** Investidor 10 (os termos proíbem baixar ou reproduzir o conteúdo), Status Invest (bloqueia acesso automático), Nasdaq (não respondeu), Financial Modeling Prep (não confirmamos ETFs no plano gratuito). A Alpha Vantage é a reserva: documenta passados e já declarados, mas são 25 pedidos por dia, um ativo em cada.
- **Limites.** Provento anunciado cuja data-ex ainda não passou não aparece. O formato foi conferido só na documentação: a primeira busca com a chave confirma na prática.

## Acréscimo de 2027-01-01: períodos curtos e busca automática

- **Por que.** O dono pediu para buscar só o último mês ou datas escolhidas, e uma forma de o app fazer isso sozinho.
- **Datas escolhidas** (`start` e `end`). Na conferência, vale o dia do pagamento; no que falta, a data-ex, porque o Yahoo não traz o pagamento. Gravar num período não apaga nem muda os estimados de fora dele.
- **Busca automática.** Desligada até a pessoa marcar "Buscar sozinho todo dia". É a exceção à confirmação a cada clique: uma vez por dia, com as cotações ligadas, os códigos saem como no botão e o que falta entra como estimado, desde o começo do mês passado ou do mês anterior ao da última busca. Com `MASSIVE_API_KEY`, os códigos dos EUA também vão à Massive.
- **O que ela não faz:** corrigir total fixo nem completar data com. Isso muda lançamento real e continua linha a linha.
- **Onde fica a escolha:** no navegador, por pessoa. Outro aparelho começa desligado.
