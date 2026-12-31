# Categorias de modelo

**O agente certo para cada tarefa, com o esforço necessário, nem a mais nem a menos.** Agente a mais gasta e não acha mais; esforço a menos devolve o trabalho em outra rodada.

A categoria descreve a capacidade que a atividade exige. Cada categoria tem **um** modelo da família Claude 5, e o agente nasce com ele explícito.

| Categoria | Uso | Modelo (alias do Agent / ID) | Esforço (`effort`) |
|---|---|---|---|
| `script` | contagem, hash, diff, teste, extração e validação determinística | nenhum: comando direto, sem agente | — |
| `rapido` | localização, extração curta e premissa mensurável | `haiku` / `claude-haiku-5-5` | `low` |
| `padrao` | implementação delimitada, teste, plano e revisão N2 | `sonnet` / `claude-sonnet-5-6` | `medium` |
| `forte` | plano e lentes N3, implementação delicada | `opus` / `claude-opus-5-6` | `high` |
| `profundo` | adversário N3, arquitetura e defeito persistente | `fable` / `claude-fable-5-2` | `xhigh` |

`max` não entra na tabela: só se o usuário pedir por tarefa. O esforço é a segunda metade da categoria: o modelo define a capacidade, o esforço define quanto ela pensa antes de responder.

## Modelo da sessão não é padrão

O modelo selecionado na sessão (Sonnet, Opus ou Fable) **nunca** é herdado por agente. Cada disparo passa `model` com o alias da categoria, e o registro da tentativa grava a categoria antes da execução. `estado_tarefa.py attempt-start` recusa sem `--categoria`, recusa `script` (vira comando) e recusa modelo diferente do da categoria, salvo `--fora-da-categoria 'motivo'`, que fica registrado. Ao concluir, se o modelo real declarado não é da mesma família do registrado (alias e ID valem igual: `sonnet` = `claude-sonnet-5-6`), a tentativa não conclui com ele.

Subir de categoria exige evidência de que a menor não dá conta (falha de critério, não preferência). Descer exige que o critério continue verificado. A escolha entre Haiku, Sonnet, Opus e Fable fica com a atividade, não com a sessão.

O esforço (`effort`) vem da tabela acima e é passado no disparo junto com o `model`. Quem definiu a tabela foi o orquestrador, a pedido do usuário [usuário, 2026-11-12]; mudar um valor é uma linha, e exige a mesma aprovação de qualquer regra do núcleo.

O mapa do ambiente (quais aliases a conta aceita) é detectado no início da tarefa e guardado no perfil com fonte, data e limitações. Se um alias não estiver disponível, a tarefa para e registra a lacuna: não troca por outro modelo em silêncio.

### Fable indisponível

O Fable exige cobrança extra na conta, por isso pode não estar disponível em alguns momentos [usuário, 2026-11-12]. Para a categoria `profundo`, isso segue a regra de indisponibilidade:

- A tentativa **não abre** com outro modelo. Ela fica pendente, registrada com a data da observação.
- Se a tarefa for sensível (N3, adversário de plano ou de código, revisão de segurança), não troca por Opus automaticamente: espera o Fable ou o responsável escolhe, com o custo e a perda de independência escritos.
- Se a tarefa não for sensível, um Opus com `--fora-da-categoria 'Fable indisponível em AAAA-MM-DD'` é permitido, e a revisão fica marcada como de categoria menor.
- Quando o Fable voltar, a categoria `profundo` é conferida de novo antes de dar a tarefa por encerrada.

Isso não muda a tabela: `profundo` continua Fable. A indisponibilidade é do dia, não permanente.

## Teto de gasto por agente

| Categoria | Teto inicial (tokens) |
|---|---|
| `rapido` | 60 mil |
| `padrao` | 160 mil |
| `forte` | 220 mil |
| `profundo` | 260 mil |

São valores de partida: o de `padrao` vem de agentes do ciclo-arboris que gastaram de 114 a 160 mil em dezembro de 2026; os outros são estimativa. `--teto-tokens` aperta ou alarga por tentativa.

O teto vai escrito no pacote. Ao concluir, `attempt-complete --tokens N` compara. Acima dele, o resultado válido é aproveitado, porque jogá-lo fora gastaria de novo, mas o próximo disparo da mesma categoria na tarefa fica recusado até `--correcao-gasto 'o que cortou do pacote'`. O agente não guarda memória entre disparos, então a cobrança recai sobre quem monta o pacote. `conferir` soma o gasto por modelo e mostra as tentativas sem medida, que escapam da trava.

Teto não justifica pular revisão nem rebaixar categoria: agente que chega perto devolve `parcial`.

## O que otimizar

O alvo é o menor consumo **total** que mantenha os critérios de qualidade. Inclua orquestrador, todos os agentes, tentativas interrompidas, repetição, contexto retransmitido, cache e retomadas. Compare volume bruto de tokens, preço e unidades ponderadas separadamente: modelo de menor preço pode gastar mais tokens para concluir.

1. Use script quando não houver julgamento.
2. Escolha a menor categoria que dê conta com evidência. Não use um modelo pequeno se ele precisar de sucessivas correções ou de um pacote enorme.
3. Meça ao fim da tarefa com a fonte disponível. Notificação de término não cobre necessariamente cache nem tentativas anteriores.
4. Não declare economia sem base comparável. A avaliação em [AVALIACOES](../docs/AVALIACOES.md) controla tarefa, qualidade e fonte.

## Independência

Quem implementa não aprova. Ordem de diversidade: `outro-provedor`, `outro-modelo`, `mesmo-modelo-contexto-limpo`, `mesmo-contexto`. A última é autoconferência e não substitui o portão independente exigido.

N2 admite outra instância no mesmo modelo, de contexto limpo. N3 requer a diversidade prevista no perfil e na triagem. Se o ambiente não consegue fornecê-la, declare a lacuna antes de prosseguir; não a esconda atrás de um nome de papel.

## Categoria por papel e modelo real

A triagem fixa a categoria de **cada papel** (batedor, construtor, adversário, lentes, implementador, verificador, revisor, conserto) e o pacote a registra. O disparo passa o `model` explícito; agente que herda o modelo da sessão não cumpre a categoria. Se o adaptador não deixa escolher o modelo, a tarefa registra a lacuna e **não declara independência**: o `attempt-start` grava o modelo da categoria como pedido, e só o `--modelo-real` mostra o que rodou. Cada relatório e cada tentativa guardam o modelo real usado (`attempt-complete --modelo-real`), porque o pedido e a execução podem divergir. Revisão e conserto em categoria menor que a exigida valem como autoconferência, não como portão.

## Repetição e indisponibilidade

- Rodada 2: nova instância, mesma categoria, pacote com o erro e a evidência anterior.
- Rodada 3, se o portão permitir: categoria acima. Ao esgotar a categoria ou o teto, interrompa e registre a pendência.
- Falta de acesso, saldo ou suporte é indisponibilidade, não prova de que a categoria inferior serve.
- **Nunca rebaixe automaticamente tarefa ou revisão sensível.** Preserve o nível e os requisitos; espere, troque por capacidade equivalente comprovada ou leve as opções ao responsável.
- Em tarefa não sensível, uma alternativa menor exige justificativa registrada, critérios de verificação preservados e autorização quando as regras do projeto a exigirem.
- Não grave uma indisponibilidade momentânea como rebaixamento permanente. Registre quando foi observada e confira novamente quando houver sinal de mudança.

Nomes de modelos, esforço e parâmetros pertencem ao adaptador. Não copie mapas antigos de outra conta como se estivessem disponíveis aqui.
