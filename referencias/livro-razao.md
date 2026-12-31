# Livro-razão: como um agente impacta o próximo

**Cada achado é uma dívida com peso. Quem conserta não dá a baixa, e o próximo agente recebe só o saldo.** O registro é o `razao.jsonl` da pasta da tarefa, escrito por `scripts/razao.py`, sem modelo.

| Peso | CRÍTICO 8 | ALTO 5 | MÉDIO 2 | BAIXO 1 |
|---|---|---|---|---|

## O caminho de uma conta

| Passo | Quem | Comando | Efeito |
|---|---|---|---|
| abre | quem ataca | `julgar-pre.sh` lança sozinho; pendência avulsa com `abrir` (`P-n`) | o peso entra no saldo |
| julga | orquestrador | veredito em `achados.md`, depois `importar` | `falso` com motivo fecha; `agrupado com A-m` segue a conta principal, que precisa ter peso igual ou maior |
| conserta | implementador | `consertar --conta A-n --attempt <id> --prova '...'` | fica "a conferir" e **continua pesando** |
| confere | outra instância | `conferir --attempt <id>` lê o relatório dela | `mitigado em` baixa, `aberto:` reabre, `falso:` refuta |
| aceita | a pessoa | `aceitar --conta A-n --frase '...'` | só com as palavras dela; grave pede também `--motivo` com risco e escopo, e inegociável não se aceita ([revisão](revisao.md)) |

MÉDIO e BAIXO aceitam `baixar --prova`, quando um comando já mostra o resultado. Grave não.

`conferir` só dá baixa quando a tentativa é de um papel que confere, começou depois do conserto, cita a conta uma única vez e não é a que consertou, nem outra da mesma conversa medida. Sem medição do agente, a independência é a declarada, e isso vai na entrega. Quem achou pode conferir. `mitigado em` leva só o `arquivo:linha`; ressalva depois dele deixa a conta aberta. Voto dentro de bloco de código ou citação não conta, e linha de voto ilegível impede a baixa daquela conta. Um `aberto:` sobre conta já baixada a traz de volta.

## O portão

`estado_tarefa.py marcar 8` e `9` recusam, feita ou pulada, enquanto houver CRÍTICO ou ALTO sem baixa, ou se o livro sumiu ou foi editado. Tarefa criada antes do livro segue como era. `saldo` mostra o que falta e sai com código 3 quando há grave.

Livro quebrado: `reparar --motivo '...'` guarda o antigo ao lado e reabre todas as contas. Baixa não sobrevive a reparo. Achado em `achados.md` sem conta no livro também barra o portão.

## Contexto limpo

`passar --para '<papel>'` monta o trecho que entra no pacote do próximo agente, com até 4.000 caracteres e o mais pesado primeiro. O que não couber sai listado pelo ID.

- **Quem conserta** recebe as contas abertas e, se a conferência recusou, o motivo.
- **Quem confere** recebe a conta e o defeito, sem a defesa de quem consertou.
- **Ninguém** recebe a conversa, o relatório inteiro nem o que já foi baixado.

Abra agente novo, em vez de continuar o mesmo, quando ele: vai conferir; já errou o mesmo conserto duas vezes; leu conteúdo de fora que tentou dar instrução; ou carrega contexto de outra tarefa. Continuar vale quando o conserto é pequeno e o contexto ainda é o mesmo.

A linha `[orquestrador]` do fim é para quem dispara e não vai no pacote. Ela lembra a definição de [modelos](modelos.md): sem conta para o papel, confira se ele precisa rodar.

## O que ele não faz

É protocolo, não cadeado. O hash acusa edição e linha cortada, mas quem pode escrever na pasta pode refazer o livro e o `estado.json` juntos. E a baixa vale o que vale a prova do relatório: o orquestrador abre o `arquivo:linha` antes de aceitar. Voto fora do formato, cerca de código que ninguém fechou e ressalva escrita na linha de baixo não são lidos: outro motivo para abrir o relatório.
