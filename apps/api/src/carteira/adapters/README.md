# carteira.adapters: integrações e persistência

Implementações concretas das portas definidas no domínio. É o único lugar com I/O (banco, rede, arquivos).

| Item | Para que serve |
| --- | --- |
| `connectors` | Leitores de arquivos: modelo CSV, Excel de Negociação e de Movimentação da B3, notas SINACOR em PDF (corretagem e empréstimo de ações), OFX e planilha CSV/XLSX de Finanças ([README](connectors/README.md)). Próximos (ADR 0002): extrato Nomad, CSV de corretora estrangeira e Pluggy (opt-in). |
| `market_data` | Provedores de mercado: cotações e fechamentos pelo Yahoo Finance (opt-in), CDI, IPCA e PTAX do Banco Central, proventos anunciados e cadastro das empresas pela B3 e gestora dos FIIs pela CVM ([README](market_data/README.md)). Próximo: Tesouro Transparente. |
| `persistence` | Modelos SQLAlchemy, sessão e repositórios sempre filtrando por `user_id` (e pela carteira em uso) ([README](persistence/README.md)). Migrações em `apps/api/migrations`. |
| `postgres_backup.py` | I/O do backup, sempre por `docker` (sem shell, com prazo; usuário, banco e container validados): `latest` (data do backup mais recente na pasta), `compose_container` (serviço `db`), `dump` (`pg_dump` custom dentro do container, sem os dados do cache público de cotações `price_history` e `price_coverage`, que voltam sozinhos do provedor; a estrutura das tabelas vai junto), `write` (grava o arquivo já cifrado por temporário + rename e apaga temporários antigos), `prune` (retenção; nunca apaga o recém-gravado, datas no futuro, links ou outros arquivos; falha ao apagar vira aviso), `restore_check` (container **descartável sem rede**, `pg_restore` por stdin, contagem fixa das tabelas principais e da migração, container sempre apagado) e `restore` (por stdin no banco do app, só se ele não tiver tabelas). Erros sem repetir a saída do banco. `copy`: segunda cópia do arquivo já cifrado, byte a byte, em outra pasta (temporário criado com `O_EXCL`, que não segue link plantado, e renomeado). |
| `push.py` | `WebPushSender`: manda o aviso **sem conteúdo** ao servidor de push do navegador; sem redirecionamento, sem o endereço no log. `Delivery` diz se chegou, falhou ou se o aparelho desligou. |
| `watched_http.py` | `WatchedTransport`: transporte do httpx usado por todas as fontes externas; anota se cada servidor respondeu, sem caminho nem parâmetro (ADR 0050). |

Para criar um conector, use a skill `new-connector`. Regras: `.claude/rules/pipelines.md` e `.claude/rules/security.md`.
