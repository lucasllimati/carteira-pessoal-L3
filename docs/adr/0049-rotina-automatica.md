# 0049. Rotina automática: o que o app faz sozinho e o que espera a pessoa

- **Status:** Aceito (amplia as 0011, 0033, 0038 e 0048)
- **Data:** 2026-12-27
- **Decisores:** dono do projeto, que pediu proventos diários, pendências numa tela só, aviso para baixar o extrato, leitura de uma pasta, backup automático e o caso do empréstimo sem a linha "Empréstimo".

## Contexto

Cada tarefa já existia, mas dependia de a pessoa lembrar e clicar. Automatizar tem dois riscos: mandar dados para fora sem querer e gravar algo errado sem ninguém ver.

## Decisão

- **Proventos:** com as cotações ligadas, a busca da B3 (ADR 0011) roda uma vez por dia ao abrir a Visão geral ou Proventos. Grava **estimados**, como o botão, e avisa quando algo mudou.
- **Pendências** (`/pendencias`): junta o que já existia (avisos dos ativos, eventos, vencidos, fontes paradas, lembretes e arquivos novos), com o caminho para resolver. Não guarda nada nem calcula de outro jeito.
- **Extrato da B3:** do dia 1 ao 10, para quem já importou um e ainda não importou no mês, o app diz o período que falta, no site e no celular.
- **Pasta de notas e extratos: lida pelo navegador, não pelo servidor.** A pessoa escolhe a pasta uma vez (Chrome e Edge no computador). A permissão e as marcas do que já foi visto ficam no navegador, por conta. Nenhum arquivo é enviado antes do clique em importar.
- **Backup:** com a pasta e a chave configuradas (`pnpm backup:setup`), a API faz um por dia enquanto estiver ligada, com as regras do comando.
- **Empréstimo sem a linha "Empréstimo":** a saída sem preço e sem volta no mesmo arquivo fica em `loan_exits` (migração 0100), fora do ledger. Uma compra importada com a mesma quantidade, em até um ano, vira pergunta. Nada muda sem a resposta.

## Alternativas consideradas

| Alternativa                                                  | Por que não                                                                                                     |
| ------------------------------------------------------------ | --------------------------------------------------------------------------------------------------------------- |
| O servidor vigiar a pasta                                    | Serviria só na máquina do servidor, com um caminho no `.env`, e daria à API acesso a uma pasta pessoal inteira. |
| Importar sozinho o arquivo novo                              | Um arquivo errado entraria sem ninguém ver; a prévia e o desfazer dependem de a pessoa saber que importou.      |
| Tratar a compra igual como volta de empréstimo sem perguntar | Uma compra de verdade com a mesma quantidade sumiria, com o custo dela.                                         |
| Backup agendado só no Windows                                | Continua possível, mas exige montar o comando à mão; o dono nunca chegou a configurar.                          |

## Consequências

- **Positivas:** o dia a dia vira conferir e confirmar.
- **Negativas / custos:** com o app fechado, nada roda. Extratos importados antes desta versão precisam ser enviados de novo para o app conhecer as saídas (não duplica nada). A pasta não funciona no Firefox, no Safari nem no celular.
- **Revisar quando:** o app passar a rodar num servidor sempre ligado.
