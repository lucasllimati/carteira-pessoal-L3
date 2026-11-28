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

## Alternativas

- **Só manual:** nada sai do computador, mas tudo começa em "Sem setor".
- **Lista embutida de setores:** fica desatualizada e não cobre ativos novos.
- **brapi:** o setor existe nos planos pagos. Fica como troca de conector se a B3 mudar.

## Consequências

- **Exceção na regra:** o dono registra em `.claude/rules/pipelines.md` a exceção, que agora abrange proventos e cadastro. Enquanto isso, valem os ADRs 0011 e 0012.
- **Rotas não documentadas:** podem mudar. A validação estrita transforma mudança em "a B3 não respondeu para X", nunca em dado errado.
- **Dado do cadastro:** é da pessoa (`user_asset_profiles`), entra na exportação LGPD v12 e sai com a conta.
