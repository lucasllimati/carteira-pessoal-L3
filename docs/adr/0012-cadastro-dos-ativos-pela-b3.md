# 0012. Setor e segmento dos ativos sugeridos pelas páginas públicas da B3

- **Status:** Aceito
- **Data:** 2026-11-28
- **Decisores:** o dono do projeto. Ele pediu gráficos de distribuição "por gestora, podendo editar no cadastro, por ramo, segmento, tipo, ativo, nacional/internacional" e, entre "B3 sugere, eu ajusto" e "só eu preencho", escolheu a primeira.

## Contexto

- **Dados que faltavam:** setor (ramo), segmento e gestora não existem no app. Digitar tudo à mão é chato para quem tem dezenas de ativos.
- **A regra:** proíbe raspar sites de terceiros (`.claude/rules/pipelines.md`). O ADR 0011 abriu uma exceção autorizada para os proventos.
- **O que a B3 responde (conferido em 28/11/2026):**
  - empresas: `GetListedSupplementCompany` traz o `codeCVM`, e `GetDetail` traz "Setor / Subsetor / Segmento";
  - fundos: nenhuma rota pública respondeu com gestora ou segmento.

## Decisão

- **Exceção ampliada:** a do ADR 0011 passa a cobrir também essas duas rotas de empresas, com os mesmos limites:
  - uso pessoal e não comercial;
  - só num clique ("Sugerir pela B3");
  - sai só o código de 4 letras das ações e units em reais da carteira;
  - no máximo 100 por busca;
  - uma busca na B3 por pessoa de cada vez (a mesma trava dos proventos);
  - sem cookies, compressão nem redirecionamento.
- **Validação da resposta:**
  - `codeCVM` só com dígitos;
  - o detalhe precisa ser da mesma empresa;
  - as três partes passam pela limpeza do cadastro (sem controle nem invisível, até 60 caracteres).
- **Preenchimento:**
  - só preenche o setor e o segmento vazios: o que a pessoa escreveu nunca é trocado;
  - gestora e segmento dos FIIs ficam manuais.
- **Cache por código de um dia** (o setor quase nunca muda); falha espera 10 minutos.
- **HTTP comum:** o código das duas rotas da B3 fica em `adapters/market_data/b3_http.py`, compartilhado com os proventos.

## Gestora e administrador dos FIIs pela CVM (28/11/2026)

- **Fonte:** os dados abertos da CVM (dados.cvm.gov.br), que **não são raspagem**: são publicação oficial para reúso.
  - O informe mensal dos FIIs (`inf_mensal_fii_<ano>.zip`) liga o ISIN da cota (o código de 4 letras) ao CNPJ do fundo.
  - O cadastro de fundos (`registro_fundo_classe.zip`) dá o **gestor** e o **administrador** de cada CNPJ.
- **Privacidade:** os dois arquivos são baixados inteiros, então nada da carteira sai do computador (nem os códigos). O índice vale por um dia. Por isso a tela de Análise busca a gestora e o administrador dos FIIs sozinha ao abrir (`sources=cvm`); a B3, que recebe os códigos, continua só no clique.
- **Segmento e setor dos FIIs continuam da pessoa:** o segmento da CVM é autodeclarado e não bate com o mercado (HGLG11 "Multicategoria", MXRF11 "Logística"), e a classificação ANBIMA vem vazia no cadastro. O editor sugere a classificação usual (setor Tijolo, Papel, Híbrido, Fundo de Fundos, Desenvolvimento; segmento Logística, Shopping, Lajes corporativas, Renda urbana, Recebíveis…).
- **Mesma regra de preenchimento:** só preenche gestora e administrador vazios (`COALESCE` no SQL).
- **Planilha (CSV):** o cadastro inteiro pode ser baixado e importado. O arquivo é lido no navegador e nunca é enviado; vai para a API só o JSON validado (`PUT /assets/profiles`, tudo ou nada).

## Alternativas

- **Só manual:** nada sai do computador, mas tudo começa em "Sem setor".
- **Lista embutida de setores:** fica desatualizada e não cobre ativos novos.
- **brapi:** o setor existe nos planos pagos. Fica como troca de conector se a B3 mudar.

## Consequências

- **Exceção na regra:** o dono registra em `.claude/rules/pipelines.md` a exceção, que agora abrange proventos e cadastro. Enquanto isso, valem os ADRs 0011 e 0012.
- **Rotas não documentadas:** podem mudar. A validação estrita transforma mudança em "a B3 não respondeu para X", nunca em dado errado.
- **Dado do cadastro:** é da pessoa (`user_asset_profiles`), entra na exportação LGPD v12 e sai com a conta.

## Acréscimo (2026-12-12): tipo e segmento dos FIIs por uma lista fixa

- Pedido do dono: os FIIs ficavam com setor e segmento em branco ("falta") e cada pessoa tinha de inventar um padrão. Agora a sugestão preenche, **só no que está vazio**, o **setor = tipo do FII** (Tijolo, Papel, Híbrido ou Fundo de fundos) e o **segmento = onde investe** (Logística, Shoppings, Lajes corporativas, Renda urbana, Híbrido, Recebíveis (CRI), Fundo de fundos).
- A fonte é uma **lista fixa no domínio** (`domain/portfolio/fii_types.py`) com os FIIs mais negociados, pelo código de 4 letras. Nada sai do computador, então roda junto da parte da CVM, inclusive quando a tela chama sozinha.
- Alternativa rejeitada de novo: o segmento da CVM (autodeclarado, não bate com o mercado). Alternativa adiada: buscar a classificação num site de mercado (raspagem e mais um terceiro).
- Consequência: fundo fora da lista continua a ser preenchido à mão, e a lista precisa de revisão quando um fundo muda de estratégia (fusão, troca de gestor ou de mandato).
- Campo de FII que a pessoa apaga e deixa vazio volta a ser sugerido na próxima abertura do cadastro (o que ela escreve nunca é trocado). A CVM só é consultada quando algum FII ainda está sem gestora ou administrador.

## Acréscimo (2026-12-16): preenchimento automático de todas as classes

- **Pedido do dono:** o cadastro ficava em branco mesmo clicando em "Preencher automaticamente". As causas: BDRs, ETFs, stocks, REITs e cripto não tinham fonte; B3SA (código com dígito) era descartado; FIIs e Fiagros fora da lista ficavam vazios; e a chamada automática da abertura fazia o clique logo depois receber "já está rodando".
- **Fontes, sempre só no que está vazio:**
  - **Lista fixa do app** (`known_assets.py`, nada sai): ETFs da B3 (setor, segmento e região: índice de fora = internacional), ETFs dos EUA (com a gestora), cripto e FIIs/Fiagros (`fii_types.py`, ampliada).
  - **CVM** (nada sai): gestora e administrador dos FIIs e também dos ETFs e Fiagros, pelo CNPJ da lista fixa.
  - **B3** (sai o código): setor e segmento das ações. Desde 17/12/2026, se `GetListedSupplementCompany` vier vazio, a busca `GetInitialCompanies` pelo código dá o `codeCVM`.
  - **Yahoo** (sai o código, novo): a busca pública (`/v1/finance/search`, sem crumb nem cookie) dá setor e indústria de BDRs, stocks, REITs e das ações que a B3 não respondeu; os 11 setores e as indústrias são traduzidos para os nomes da B3. A B3 vem primeiro nas ações porque classifica melhor as brasileiras (ITSA4: B3 "Holdings Diversificadas", Yahoo "Conglomerados").
- **Quando roda sozinho:** ao abrir a Distribuição ou o Cadastro dos ativos, se falta algo. Com as cotações ligadas (o opt-in que já manda os códigos ao Yahoo), com todas as fontes; sem elas, só a lista fixa e a CVM, e a B3 e o Yahoo ficam para o clique. O botão espera esse preenchimento terminar.
- **Gestora e administrador só onde valem:** ação, BDR, stock, REIT e cripto mostram "Não se aplica" e não contam como "falta"; o ETF do exterior tem gestora, mas não administrador brasileiro.
- **Consequência:** o que nenhuma fonte cobre aparece como "Faltam completar à mão" com os códigos. A lista fixa precisa de revisão quando um fundo muda de estratégia ou um ETF novo chega.

## Acréscimo de 2026-12-24: valor patrimonial e vacância dos FIIs

- **O que mudou.** Dos mesmos dados abertos da CVM vêm o valor patrimonial da cota, os cotistas (informe mensal) e a vacância (informe trimestral), para a página do fundo e o P/VP em Posições. Só leitura: nada é gravado.
- **Privacidade:** arquivos inteiros, um download por dia para todos; nenhum código sai.
- **Os números são do fundo, e a CVM não os corrige.** Conferido nos arquivos de 2026:
  - vacância: 34 de 286 fundos passam de 50%, e o XP Malls declara 92%, que parece a ocupação. Acima de 50% a tela não afirma o número, só avisa. O corte é nosso;
  - rendimento do mês: vários zerados ou negativos. Não é usado; o dividend yield sai do histórico de proventos.
- **CNPJ certo com ISIN repetido.** 15 dos 616 códigos aparecem em mais de um CNPJ (fundo pequeno que copia o ISIN de outro). Antes valia o informe mais recente, e o TRXF11 saía com o CNPJ de um fundo de 1 cotista, que ia para o cadastro e a ficha do IRPF. Agora vale o negociado em bolsa, depois o de mais cotistas. Quem já tem o CNPJ errado salvo precisa corrigir no cadastro do ativo.
- **Fora:** Fiagro (outro informe) e o histórico do valor patrimonial.

## Acréscimo de 2026-12-26: lucro e patrimônio das empresas

- **O que mudou.** Dos mesmos dados abertos vêm os balanços trimestrais (ITR) e anuais (DFP) das empresas, para o P/L e o P/VP das ações. Só leitura: nada é gravado e nenhum código sai.
- **Lucro de 12 meses:** o do último exercício, mais o acumulado deste, menos o mesmo acumulado do anterior; só a parte dos sócios da empresa. O patrimônio também sai sem os minoritários.
- **A quantidade de ações vem sem dizer a unidade.** Nos arquivos de 2026, cerca de 220 códigos usam unidades e 100 usam milhares. O lucro por ação que a própria empresa declara decide; quando nenhum confere, a empresa fica sem número (301 empresas têm; o Santander, por exemplo, não).
- **Units:** a composição vem do formulário cadastral, numa lista fixa. IGTI11 fica de fora: a preferencial tem direito a mais que a ordinária.
- **Limite:** ON e PN contam igual, e o preço é o de hoje contra o balanço do fim do trimestre. Um desdobramento depois do balanço, registrado nos eventos da pessoa, tira os números até o próximo.
