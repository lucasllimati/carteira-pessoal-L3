# Checklist de anonimização de fixtures

- [ ] Nome, CPF, CNPJ do investidor, conta, agência, código de cliente: substituídos por fictícios (CPF de teste válido).
- [ ] Número da nota, protocolo e IDs de transação: trocados por sequenciais.
- [ ] Valores: escalados por um fator fixo ou substituídos, mantendo consistência interna (totais batem).
- [ ] Datas: deslocadas por um offset fixo, preservando dia útil e ordem.
- [ ] Tickers podem ser reais (são públicos); quantidades alteradas.
- [ ] Metadados do arquivo (autor no PDF/XLSX, propriedades) removidos.
- [ ] Rodar `gitleaks` e revisar o diff antes do commit.
- [ ] Original real **nunca** entra no repo (fica em `data/`, ignorado).
