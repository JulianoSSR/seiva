# Radar de Ferramentas

**O radar acha ferramenta nova por comando, e ela só passa a rodar sozinha com uso medido, revisão de outra instância e o seu sim.** Detecção não chama modelo. Novidade só registra e avisa.

## Onde entra

`bash <skill>/scripts/radar-escanear.sh` roda na etapa 0 (Terreno) de qualquer instalação. No plugin do Claude Code, também no início da sessão, pelo `hooks/hooks.json`. O hook fica mudo sem novidade e em projeto sem `.seiva-memoria/`, e uma falha dele não impede a sessão de abrir.

| Harness | O que lê | Até onde vai |
|---|---|---|
| Claude Code | skills, agentes, comandos, plugins, MCP, hooks e versão do app | F0 a F3 |
| Codex | `config.toml` (MCP) e skills | F1: o `medir.sh` não mede Codex |
| Gemini CLI | `settings.json` (MCP e hooks) e extensões | F1, pelo mesmo motivo |
| Outros | `--harness generico --manifesto <json>` | F1, salvo se houver medição do `medir.sh` |

Ferramenta embutida no app não aparece em arquivo nenhum. O radar mostra que a versão do harness mudou, e quem está na sessão confere o que veio nela.

O catálogo fica em `.seiva-memoria/ferramentas/<harness>.json`: nome, versão, fonte e hash. Valor de variável, cabeçalho, URL, caminho e descrição não são gravados; a exceção é o `--manifesto` do harness genérico, cujo caminho fica no catálogo local. A pasta se exclui do git, e o radar recusa trabalhar se alguém a versionar. O catálogo, o registro de consentimento e o do Canal A levam o selo de uma chave que só existe nesta máquina (`~/.local/state/seiva/radar.chave`). Assim, um consentimento vindo num PR ou copiado de outro computador não libera nada.

## Níveis

| Nível | O que vale | Como chega |
|---|---|---|
| F0 observada | nada; só está no catálogo | varredura |
| F1 ad hoc | um uso, numa tarefa | ficha aberta e a frase da pessoa em `--autorizacao` |
| F2 no adaptador | uso automático nas etapas da ficha | uso medido, revisão e consentimento |
| F3 padrão local | a primeira escolha nessas etapas | duas tarefas sem piora, pelo [Canal A](ajustes-locais.md) |

O adaptador é o registro local do projeto. Os arquivos da skill e as 12 regras do núcleo não são tocados.

## Passo a passo

```bash
R="python3 <skill>/scripts/radar.py"
$R mostrar
$R avaliar skill:lupa --ficha ficha.json
$R usar skill:lupa --tarefa <tarefa> --etapa 2 --autorizacao 'frase da pessoa'
$R medir --tarefa <tarefa>                      # congela a medição e imprime as linhas do conferente
$R conferir --tarefa <tarefa> --attempt <id>    # fecha com o relatório dele
$R fechar skill:lupa                            # imprime a linha RADAR F2 dos revisores
$R propor skill:lupa --tarefa <tarefa> --attempt <id> [--attempt <id>]
$R consentir skill:lupa --revisao <revisao> --decisao autorizar|recusar --frase 'resposta da pessoa'
$R descartar skill:lupa --tarefa <tarefa> --motivo '...'   # uso que não deu para medir
$R recomecar --motivo '...' [--tarefa <tarefa>]          # registro estragado ou de outra máquina; guarda o antigo
```

A ficha, antes do primeiro uso:

```json
{"etapas": [2], "mecaniza": "busca", "substitui": "batedor",
 "risco": {"rede": false, "credencial": false, "producao": false, "escrita": false},
 "superficie": "lê os arquivos do repositório", "degradacao": "volta-ao-comando"}
```

- **Nível da tarefa.** N2 no mínimo. É N3 se tocar rede, credencial ou produção, ou se o hash não cobrir todo o conteúdo (servidor remoto, `pacote@latest`, script que importa outros, plugin com hook ou servidor local, comando que baixa da internet). A configuração manda: ficha que nega um risco visível é recusada.
- **Uso real.** `usar` sai 0 e libera, ou sai 2 e diz por quê. Uso sem medição conferida trava o próximo. `descartar` só solta a trava quando a tarefa não dá mesmo para medir: o uso não vira evidência, a tarefa não entra em linha de base e, no F2, a ferramenta volta a F1.
- **Medição.** `medir` roda o `medir.sh` e guarda uma cópia. Medição parcial, estimada ou velha não serve. O conferente cita a marca da cópia no relatório. O radar mede de novo ao conferir e antes do uso seguinte: gasto que apareceu depois entra na conta. Em tarefa sem ferramenta em teste, a mesma dupla `medir` e `conferir` cria a linha de base, e o F2 exige duas do mesmo nível. Uso automático em outro nível também pede duas.
- **Revisão.** O conferente não construiu e tem conversa própria medida; nome de papel digitado não basta. Em N3 aprovam dois agentes, e um deles é o Resina, sobre o diff da incorporação.
- **Consentimento.** Um por ferramenta. Mostre à pessoa o texto que `propor` imprime e registre a resposta dela. Recusa ou silêncio não libera. Conteúdo, ficha ou etapa que muda derruba a autorização. Quando o hash não cobre tudo, ela vence em 30 dias.
- **Se falhar em uso,** siga a degradação da ficha: volta ao comando anterior, volta ao modelo ou a etapa fica pendente.

## Reversão

A partir da segunda tarefa, qualquer aumento de tokens ou de quedas na média, contra a linha de base do mesmo nível, reverte. Não há folga nem apelo: aquele conteúdo não volta a ser avaliado, nem com outro nome. Depois de virar padrão, a ferramenta continua medida e ainda pode sair.

Conferência negativa tira do uso automático na hora, e voltar pede uso, revisão e consentimento novos. Para tirar à mão: `$R revogar <id> --motivo '...'`. Revogar e autorizar de novo não apaga o que já foi medido. `recomecar` só tira do caminho registro inválido; com tudo íntegro ele recusa, porque apagaria reversão e medida. Se o registro do radar sumiu e a ferramenta ficou segurando a vaga de teste: `ajustes.py retirar-ferramenta --trabalho <pasta> --ferramenta <id> --motivo '...'`.

## Proposta ao repositório da Seiva

Com três tarefas de uso automático seguidas, evidência positiva e a comparação do Canal A já feita (F3), `$R upstream <id> --nome-publico <nome>` monta título, corpo, canal e visibilidade. O corpo só tem campo de lista fechada. O nome é recusado se citar o projeto, a pessoa, um caminho, um hash ou uma credencial. Ferramenta do próprio projeto não sai.

Mostre o texto inteiro, pergunte se a pessoa autoriza aquele texto e se o nome é público, e registre com `$R upstream-decidir <id> --revisao <revisao> --decisao autorizar|recusar --frase '...'`. O comando não envia. Com a autorização, publique o título e o corpo exatos no [canal de propostas](aprendizado.md).

## O que o hook poupa e o que custa

Medido em 2026-12-31, numa sessão da nuvem com 25 ferramentas:

| | Por sessão |
|---|---|
| Custo sem novidade | 0 token, cerca de 0,1 s |
| Custo com novidade | até 170 tokens (600 caracteres), uma vez |
| O que evita | ler a lista e comparar com a anterior: cerca de 610 tokens só da lista, fora o raciocínio |

O ganho é estimado por caracteres / 3,5, não por comparação de sessões. Com 240 MB de plugins, a varredura levou menos de um segundo.

## Limites

- **É portão de protocolo.** Nada impede tecnicamente um agente de chamar a ferramenta sem passar por `usar`, nem de digitar uma frase que a pessoa não disse.
- **A amostra é pequena.** Duas tarefas contra duas confundem tamanho de tarefa com efeito da ferramenta, e a regra sem folga reverte ferramenta neutra com frequência. O erro cai para o lado de gastar menos.
- **O hash cobre o que está em disco.** Servidor remoto pode mudar sem o hash mudar; daí o N3 e o prazo de 30 dias. Ficam fora do hash `.git`, `.seiva`, o cache do Python que tem o fonte ao lado e o valor de credencial. Também fica fora o script externo que uma skill, agente ou comando manda rodar só por texto. Pasta acima de 5.000 arquivos ou 40 MB conta como coberta em parte, e cai no N3 com prazo.
- **O primeiro uso de ferramenta sensível vem antes do Resina.** Ele entra na incorporação. O uso ad hoc tem a tarefa N3 e a frase da pessoa.
- **O selo protege de fora, não de dentro.** Quem roda comandos com a conta da pessoa lê a chave.
- **Gasto do orquestrador depois da última marca da tarefa não aparece.** O dos agentes, sim.
- **Consentimento não viaja.** Na nuvem o catálogo some com a máquina, e cada sessão nova começa pela linha de base.
- **O filtro de nome não conhece todo segredo.** Nome interno sem relação com o repositório passa; por isso a pessoa lê a ficha.
- Codex e Gemini foram testados só com arquivos simulados.
