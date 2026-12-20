# Architecture Decision Records

Use a skill `adr` para criar novos registros.

| Nº | Título | Status |
| --- | --- | --- |
| [0001](0001-estrutura-inicial.md) | Estrutura inicial do projeto | Aceito |
| [0002](0002-conectores-por-corretora.md) | Conectores por corretora e ordem de implementação | Aceito |
| [0003](0003-provedor-de-cotacoes.md) | Provedor de cotações e opt-in de envio de tickers | Aceito |
| [0004](0004-dois-ledgers-e-importacao-tolerante.md) | Dois ledgers (quantidade e valor) e importação tolerante do extrato de Movimentação | Aceito |
| [0005](0005-cdi-do-banco-central.md) | CDI do Banco Central para comparar o rendimento | Aceito |
| [0006](0006-historico-de-valor-por-cotacoes-publicas.md) | Histórico do valor da carteira por cotações públicas e recálculo, sem guardar valores da pessoa | Aceito |
| [0007](0007-motor-fiscal-derivado-do-ledger.md) | Motor fiscal derivado do ledger, com regras versionadas e fonte (IR mensal, DARF e IRPF) | Aceito |
| [0008](0008-verificacao-em-duas-etapas-e-chave-por-pessoa.md) | Verificação em duas etapas (TOTP), chave de dados por pessoa, limite de alterações e `statement_timeout` | Aceito |
| [0009](0009-varias-carteiras-por-pessoa.md) | Várias carteiras por pessoa: repositório amarrado à carteira, FK composta, uma principal (a do imposto) e header `X-Carteira-Portfolio` | Aceito |
| [0010](0010-troca-e-redefinicao-de-senha.md) | Troca de senha (encerra as outras sessões e troca o cookie) e redefinição por link de uso único gerado pelo administrador, sem e-mail | Aceito |
| [0011](0011-proventos-automaticos-da-b3.md) | Proventos automáticos estimados dos anúncios públicos da B3 (exceção autorizada à regra de não raspar sites), com JCP pela maior alíquota entre aprovação e pagamento, conciliados a cada busca, o real sempre substituindo o estimado e o estimado fora das linhas do IRPF | Aceito |
| [0012](0012-cadastro-dos-ativos-pela-b3.md) | Setor e segmento das ações sugeridos pelas páginas públicas da B3 (extensão autorizada da exceção do ADR 0011), só preenchendo o vazio; gestora e segmento dos FIIs manuais | Aceito Acréscimo 2026-12-12: tipo e segmento dos FIIs por uma lista fixa no domínio (nada sai). |
| [0013](0013-troca-de-codigo-de-para.md) | Troca de código do ativo (de-para, 1 para 1): linhas reescritas com o código anterior guardado, chaves de deduplicação intactas, importações futuras já no código novo e "Desfazer" | Aceito |
| [0014](0014-financas-por-pessoa-cifradas.md) | Finanças por pessoa: OFX genérico sem parser XML, descrições e regras cifradas, HMAC na chave e no número da conta, regras que aprendem e transferências que não contam como gasto | Aceito |
| [0015](0015-rentabilidade-contra-indices.md) | Rentabilidade ponderada no tempo (compras e vendas como fluxo, proventos como retorno) contra CDI, IPCA (SGS 433, cache em memória) e Ibovespa (`^BVSP`, só com opt-in), tabela mês a mês e maior queda | Aceito |
| [0016](0016-patrimonio-em-reais-pela-ptax.md) | Patrimônio líquido em reais com o dólar convertido pela PTAX de venda (SGS 1), só para exibição | Aceito |
| [0017](0017-leitura-de-nota-em-pdf.md) | Nota de corretagem em PDF lida no servidor com `pdfplumber`, num processo separado e sem segredos, sem guardar o arquivo nem a senha; só acerta taxas e o pregão dos lançamentos | Aceito |
| [0018](0018-visao-da-familia-so-leitura.md) | Visão da família: acesso só de leitura a uma carteira, dado a outra conta, por rota própria, com cada abertura auditada e cotações só com permissão | Aceito |
| [0019](0019-rentabilidade-em-reais-com-o-dolar-pela-ptax.md) | Rentabilidade da carteira inteira em reais (`combined=true`), com o dólar pela PTAX de venda de cada dia, sem total quando falta câmbio | Aceito |
| [0020](0020-marcacao-na-curva-e-precos-do-tesouro.md) | Indexador estruturado (prefixado, % do CDI, IPCA +) com projeção bruta, antes do IR, na curva e no vencimento; preços do Tesouro Transparente (CSV público, opt-in de cotações, cache diário) para o valor de hoje do título ligado | Aceito |
| [0021](0021-visao-consolidada-da-familia.md) | Visão consolidada da família: o seu patrimônio somado às carteiras compartilhadas com você, por pessoa e por classe; só leitura, cada carteira alheia auditada antes da leitura, só somas por classe, revogar tira na hora | Aceito |
| [0022](0022-login-com-passkeys.md) | Login com passkeys (WebAuthn, `webauthn`/py_webauthn): RP ID e origens por configuração, desafio de uso único no servidor, verificação do usuário obrigatória, fator forte que dispensa o código do 2FA, senha nova apaga as passkeys | Aceito |
| [0023](0023-provento-por-cota.md) | Provento lançado à mão por cota (`per_share`, migração 0047): total = por cota vezes a posição na data com, refeito em toda escrita no ledger do ativo (`revalidate`); do extrato fica fixo e a central avisa quando não bate | Aceito |
| [0024](0024-planilha-da-carteira-vai-e-volta.md) | Planilha da carteira (compras e vendas e, na segunda aba do Excel, proventos) baixada com `id`, editada fora e enviada de volta: conferência do antes e depois, gravação com impressão digital do conferido, exclusão só com pedido explícito e edição no lugar do lançamento manual | Aceito |
| [0025](0025-proventos-pelo-historico.md) | Proventos pelo histórico do Yahoo, gravados a pedido: o que falta entra estimado por cota e o total fixo lançado à mão vira por cota, os dois seguindo a posição; o real e o anúncio da B3 valem mais e os substituem | Aceito |
| [0026](0026-totais-de-financas-para-a-familia.md) | Finanças para a família: só totais do mês (saldos, entrou, saiu e categorias), com permissão própria em cada acesso, desligada por padrão; nada de lançamentos nem descrições, e a conta roda sem a chave de cifra | Aceito |
| [0027](0027-liquido-estimado-da-renda-fixa.md) | Líquido estimado da renda fixa: tributação opcional no cadastro (`tax_regime`, migração 0054: tabela regressiva, isento até 2026, 5% a partir de 2027 pela Lei 15.588/2026; Tesouro sempre regressivo), IOF e IR de um resgate total, cada aplicação pelo seu prazo; só estimativa na tela | Aceito |
| [0028](0028-lancar-pela-nota-de-corretagem.md) | Lançar pela nota de corretagem: a linha sem lançamento vira compra ou venda com o código confirmado (taxas e IRRF juntos; desfazer apaga), o código dado a um título fica lembrado por pessoa (`note_titles`, migração 0055), casamento com folga de 5 dias quando nada casa no dia exato, e o Excel de Negociação não repete o negócio criado pela nota | Aceito |
| [0029](0029-proventos-agrupados-por-codigo.md) | Proventos de direitos e recibos de subscrição agrupados com o ativo principal (HGLG13 com HGLG11) só na visão: automático pela raiz do código, à mão no Cadastro (`asset_groups`, migração 0057), detalhe por código; extrato, posição, IR e IRPF seguem com o código original | Aceito |
| [0030](0030-posicao-de-direitos-e-recibos-de-subscricao.md) | Posição de direitos e recibos de subscrição a partir do extrato da B3, fora do ledger (`subscription_rights`, migração 0058): recebido, comprado, vendido, exercido, não exercido e convertido; não entra em preço médio, alocação nem imposto; reenviar o extrato grava só o que falta | Aceito |
