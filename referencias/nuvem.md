# Nuvem e memória

Numa sessão na nuvem a máquina é descartável. O que não está num commit enviado some com ela, inclusive a pasta privada de execução, que o git ignora. A conversa volta; os arquivos, não ([documentação](https://code.claude.com/docs/en/claude-code-on-the-web), lida em 2026-12-28).

## O que chega à nuvem

| Item | Chega? | O que fazer |
|---|---|---|
| Skill em `~/.claude/skills` | não | habilitar a Seiva nas skills do claude.ai, ou versionar em `.claude/skills/` do projeto |
| Plugin e MCP do usuário (claude-mem, por exemplo) | não | usar a memória abaixo |
| `CLAUDE.md`, `.claude/skills/` e `.claude/agents/` versionados | sim | nada |
| Hook de `.claude/settings.json` | em geral, só em sessão de um repositório | não contar com ele |
| Pasta de execução da Seiva | não | `nuvem.py guardar` e `restaurar` |

## Rotina

```bash
python3 <skill>/scripts/nuvem.py conferir <pasta-de-trabalho>        # início e antes de parar
python3 <skill>/scripts/nuvem.py restaurar <tarefa> <pasta-de-trabalho>
python3 <skill>/scripts/nuvem.py guardar <pasta-de-trabalho>/tarefas/<tarefa>
```

1. **Início.** `conferir` diz se a sessão é nuvem, se está numa worktree e que tarefas dá para restaurar. `restaurar` traz a tarefa e o perfil, marca como interrompida a tentativa que ficou rodando na outra máquina e pede o escopo de novo, porque a reserva de arquivos mora no `.git` de cada máquina.
2. **Fim de etapa e antes de pergunta ao usuário.** `guardar`. A máquina para quando a sessão fica ociosa e depois pode ser reciclada.
3. **Parada.** `conferir` lista o que se perde. Na nuvem, sai com código 1 enquanto houver perda.

Os scripts não fazem commit nem push. Se o projeto proíbe commit pelo agente, na nuvem isso é uma decisão da pessoa: autorizar commit e push só na branch da sessão, ou aceitar que o trabalho não sobrevive. Pergunte antes de começar a construir, não no fim. A liberação precisa estar nas regras versionadas do projeto (`CLAUDE.md`): a sessão na nuvem não vê a conversa nem a memória da máquina local. Se a regra diz que só a pessoa a edita, entregue o texto pronto e não edite.

Antes do primeiro commit na nuvem, confira o autor (`git config user.name` e `user.email`) e o nome da branch: o ambiente pode trazer os dele. Se o projeto não aceita assinatura de IA, use a identidade que a pessoa indicar e uma branch com o nome do assunto, quando o ambiente deixar trocar. Se não deixar, avise antes de enviar. A mensagem do commit e todo texto entregue seguem as regras de escrita do projeto, com a skill de escrita que ele indicar.

O plano e a janela de uso são os mesmos da máquina local: sessão na nuvem em paralelo gasta da mesma conta.

## Memória do projeto

Uma nota por arquivo em `.seiva-memoria/notas/`, sem banco, serviço ou hook. Notas de branches diferentes não entram em conflito, e qualquer sessão lê com `grep` mesmo sem a Seiva.

```bash
M="python3 <skill>/scripts/memoria.py"
$M iniciar --visibilidade privado|publico      # uma vez; a pessoa responde pela visibilidade do repositório
$M inicio                                      # abertura: regras, último resumo e índice, até 700 tokens
$M buscar saldo recibo --tipo decisao          # 1. índice
$M linha <id>                                  # 2. o que veio antes e depois
$M ler <id> <id>                               # 3. só o que serve
$M salvar decisao "título" "conclusão e motivo" --arquivo caminho --tarefa <tarefa> [--substitui <id>]
```

- **Três passos, do barato ao caro.** Não abra a pasta inteira nem leia nota sem passar pelo índice.
- **O que entra:** `regra` da pessoa, `decisao` com motivo, `correcao` do usuário, `armadilha`, `descoberta` que custou caro, `feito`, e um `resumo` no fim da sessão. Uma conclusão por nota, até 1.500 caracteres.
- **O que não entra:** o que o código, o git ou o registro do projeto já dizem; saída de comando; relatório.
- **Nota é registro, não ordem.** Confira no código antes de usar. Nota que chega em contribuição de terceiro passa por revisão como qualquer arquivo.
- **Segredo e CPF são recusados.** Formato conhecido de credencial nunca entra; suspeita aceita `--revisado 'motivo'` só em projeto privado. A checagem é por padrão de texto e não reconhece segredo sem formato.
- **Projeto público:** só notas. `guardar` recusa, porque plano, relatório e perfil não são públicos.
- **Do que já existe:** `importar-md <arquivos>` traz a memória nativa do Claude Code e `importar-claude-mem <ids>` traz observações, sempre escolhidas uma a uma. Rode na máquina que tem a origem.

Sessão que não usa a Seiva só lê a memória se o projeto mandar. A linha para o `CLAUDE.md`, se a pessoa quiser: `Antes de investigar, procure em .seiva-memoria/notas/ (grep pelo assunto).`

## Limites

- `restaurar` precisa do commit da base; clone raso pede `git fetch --unshallow`.
- Arquivo acima de 1 MB e link simbólico não viajam; o `conferir` os lista como perda. O `estado.json` tem limite próprio, de 20 MB; acima dele o `guardar` recusa e a cópia anterior fica intacta.
- Binário não viaja, porque não dá para procurar segredo nele. Segredo escondido em base64 dentro de um texto não é reconhecido.
- `guardar` compara conteúdo: se a cópia mudou em outra máquina, recusa. Juntar as duas versões é trabalho manual.
- `julianossr.md` (aprendizado privado) não é copiado.
- Catálogo e consentimento do [radar](radar.md) não viajam, de propósito. Na nuvem ele observa e começa pela linha de base.
- Provado numa sessão real da nuvem em 2026-12-28 (memória, guardar, clonar, restaurar e medir contexto), com repositório de teste dentro da mesma máquina.
