# Revisão: atacar, julgar, parar

## Por que o revisor é outro

Modelos avaliam melhor o próprio texto (autopreferência), tendem a concordar com quem pergunta (bajulação) e confundem texto longo com texto bom (verbosidade). Fontes: Zheng et al. 2023, Panickssery et al. 2024, Sharma et al. 2024. As defesas que funcionam:

- revisor de contexto limpo, que recebe o plano ou o diff, não a conversa;
- revisor em modelo diferente do construtor, e de outro provedor quando der;
- rubrica fechada (as perguntas da lente e a tabela de severidade), não "dê uma nota";
- prova obrigatória e limiar de confiança, contra o falso positivo;
- veredito final de quem tem o código na mão: o orquestrador.

## Portões

| Portão | N1 | N2 | N3 | Entrada |
|---|---|---|---|---|
| Plano (etapa 4) | — | adversário + lentes acionadas, até 2 rodadas | adversário + lentes, até 3 rodadas | `plano.md`, relatório do batedor, fichas e `trechos.md` |
| Código (etapa 8) | 1 revisor (a lente acionada, ou o adversário), 1 rodada | adversário em 1 rodada; lente só com sinal novo no diff; 2ª rodada só por CRÍTICO confirmado | lentes recalculadas pelo diff + adversário, até 3 rodadas | `diff.patch` (de `scripts/diff-tarefa.sh`), `plano.md`, fichas dos arquivos do diff, IDs abertos de `achados.md` |

Os papéis de um portão cabem em um agente, e a mudança inteira em 3 ([teto](triagem.md#teto-de-agentes)). Revisores rodam em paralelo quando houver capacidade e só leem. Nenhum revisor corrige o que audita. Fichas e mapa do batedor são o ponto de partida: o revisor pode descobrir fora do mapa, rastrear dependentes e ler arquivo inteiro quando necessário, com justificativa breve.

**N2, portão do código.** Em N2 as lentes atacam o plano, onde a proteção ainda é barata. No diff, o adversário revisa sozinho, a não ser que o diff real acione um sinal que o plano não previa (uma rota nova, uma escrita em tabela que não estava nas tarefas): aí entra a lente desse sinal, e só ela. Lente que atacou o plano não roda de novo. A exceção é a segurança: com a lente de segurança acionada, o Resina revisa o diff em modo mudança ([triagem](triagem.md)). Cada achado dela, se foi aceito, virou tarefa ou risco `R-n` no plano: o verificador confere na etapa 7 se a mitigação está no código, e o adversário cita o ID em uma linha (`A-3 → mitigado em arquivo:linha`) quando passa por ele. ALTO confirmado no diff volta ao implementador; outra instância confere o conserto com o comando e o `arquivo:linha`, com prova direcionada, sem repetir toda a exploração. Se faltar capacidade para conferir, o achado continua aberto.

**Pedido de rigor sem superfície sensível** ([triagem](triagem.md)): N1 com dois revisores no portão do código, de modelos diferentes quando der.

## Julgamento (etapas 5 e 8)

Antes de julgar, `scripts/julgar-pre.sh <pasta> <plano|codigo> <relatórios>` lê os relatórios da rodada, dá a cada achado um ID da tarefa (estável entre rodadas e portões), agrupa os que apontam o mesmo arquivo a até 3 linhas de distância e escreve em `achados.md` uma linha por achado, com a origem. Na conversa fica só a tabela que ele devolve. O detalhe (cenário, prova, correção) o orquestrador abre no relatório, pela origem, só para o que vai conferir. O script não julga: agrupar por causa e dar o veredito continua aqui. Quando um relatório traz achado fora do formato (`[L-n]`, `### L-1 (ALTO)`, `Arquivo:` sem `Onde:`), a 1ª linha termina em `N não contado(s): ver a lista abaixo`, e a lista diz o `relatório:linha` para abrir.

Para cada achado, o orquestrador:

1. **Confere a prova.** Abre o `arquivo:linha` ou a seção citada. Barato e obrigatório para CRÍTICO e ALTO.
2. **Dá o veredito:** `confirmado`, `falso` (com o motivo) ou `incerto`. Incerto em CRÍTICO ou ALTO vira uma pergunta objetiva a um agente `rapido`, que mede com comando, ou ao usuário. O mesmo vale para **suspeita** (confiança abaixo de 7) de severidade CRÍTICA ou ALTA: é medida antes de ser descartada, porque o defeito grave com confiança 6 é justamente o que não pode sumir. Suspeita MÉDIA ou BAIXA só é anotada.
3. **Agrupa por causa.** Três achados com a mesma raiz são um conserto só.
4. **Escolhe a rota:**

| Rota | Quando | Efeito |
|---|---|---|
| `intencao` | Falta decisão de negócio, ou o pedido é ambíguo. | Pergunta ao usuário. |
| `plano` | O plano está errado ou incompleto de forma que muda tarefas. | O construtor revisa; conta uma rodada. |
| `ajuste` | Conserto pequeno que não muda a intenção. | O orquestrador corrige, no plano e no código. |
| `adiar` | Real, mas fora do escopo ou MÉDIO e caro agora. | Vira item no registro de status do projeto (seção R do perfil), com o número pela regra do projeto, e aparece na entrega. Ficar só em `achados.md` não conta: essa pasta pode nem ser versionada. |

5. **Registra** e leva ao [livro-razão](livro-razao.md) com `razao.py importar`: uma linha de veredito em `achados.md` por achado: `A-3 → confirmado · plano · agrupado com A-5 (mesma causa)`.

Nenhum achado some em silêncio. Correção exige verificação e evidência atual; aceite exige responsável, data, escopo, motivo, risco e autorização permitida. Inegociável não admite aceite. Adiar não encerra grave bloqueante.

## Critério de parada

- Teto por portão: **1 rodada em N1, 2 em N2 e 3 em N3**.
- Uma rodada só é aberta por achado **CRÍTICO ou ALTO confirmado**. No portão do código em N2, só por **CRÍTICO**.
- O portão fecha somente quando todos os CRÍTICOS e ALTOS confirmados estão corrigidos e verificados, ou têm aceite explícito do responsável permitido pelas regras. Ausência de achado novo não encerra os anteriores.
- Estourou o teto com CRÍTICO ou ALTO aberto: interrompa sem aprovar e leve ao usuário o achado, as tentativas e as opções.
- Revisão de uma rodada seguinte recebe só o que mudou (o registro de mudanças do plano, ou o diff novo) e as linhas dos achados abertos em `achados.md`, não o texto inteiro deles nem tudo de novo.

O teto evita repetição sem progresso; não prova que revisão adicional seria inútil nem autoriza entregar uma falha grave sem fechamento.

## O que não é achado

Vale para todas as lentes:

- preferência de estilo sem regra escrita no projeto;
- risco teórico sem cenário concreto neste código;
- "falta teste" genérico, sem apontar o comportamento que ficaria descoberto;
- dependência desatualizada sem falha conhecida que se aplique aqui;
- negação de serviço teórica sem vetor;
- problema preexistente sem relação com o fluxo alterado. Se a mudança o torna alcançável ou amplia seu risco, julgue no portão atual. **Irmão não se adia:** se a mudança já conserta um defeito que viola regra inegociável do projeto (dado de um cliente aparecendo para outro, por exemplo), o mesmo defeito nos outros caminhos do mesmo dado entra nesta entrega, inclusive com registro antigo. Se o conserto for grande ou pedir decisão, fica como grave aberto e é a primeira linha da entrega. Nos demais casos vira `adiar`, com a anotação "preexistente", e não bloqueia;
- arquivo que é só teste, a não ser que o teste esteja provando a coisa errada.

## Independência honesta

Cada portão registra a independência que teve de fato: `outro-provedor`, `outro-modelo`, `mesmo-modelo-contexto-limpo` ou `mesmo-contexto`. Em N2 o construtor e o adversário ficam no `padrao`: a independência é `mesmo-modelo-contexto-limpo`, a não ser que o perfil ponha o adversário em outra categoria. A entrega repete essa informação. Nunca diga "revisão independente" quando foi o mesmo modelo no mesmo contexto.
