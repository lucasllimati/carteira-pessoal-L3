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
