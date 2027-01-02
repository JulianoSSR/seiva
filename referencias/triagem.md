# Triagem: nível, lentes e orçamento

## Níveis

| Nível | Quando | Etapas | Agentes (típico) |
|---|---|---|---|
| **N0 · Direto** | Pergunta, texto, ajuste de uma linha óbvio, renomear algo local. Nenhuma superfície sensível. | O orquestrador faz. Se tocou código, roda a verificação do projeto. | 0 |
| **N1 · Leve** | 1 a 3 arquivos, fácil de desfazer, comportamento claro, nenhuma superfície sensível. | 2 (se preciso), 6, 7 e 8 com um revisor. Plano de até 5 linhas no registro. | 1 |
| **N2 · Padrão** | Feature ou bug de vários arquivos, regra de negócio nova ou alterada, ou código que **usa** um mecanismo sensível que já existe sem mudar como ele funciona (uma rota nova que chama a checagem de permissão de sempre, uma consulta nova com o filtro de cliente de sempre). | Todas. | 2 a 3 |
| **N3 · Crítico** | Pelo menos um critério da lista abaixo. | Todas, com os reforços. | 3 |

**Critérios de N3.** Cada um se verifica olhando o pedido, o relatório do batedor ou o diff:

1. muda **como** se decide quem acessa o quê: autenticação, sessão, permissão, isolamento entre clientes;
2. cria ou altera migration, ou mexe em dado em massa (importação, exclusão, correção retroativa);
3. altera cálculo de dinheiro, imposto, peso ou quantidade que vai para documento ou para fora;
4. altera o que sai do sistema: e-mail, nota fiscal, integração regulatória, arquivo exportado;
5. apaga dado, ou mexe em segredo, infraestrutura, deploy ou produção;
6. viola, ou chega perto de violar, um inegociável do perfil (seção L);
7. é bug que já voltou, ou um escape (ver a etapa 1 no SKILL.md).

**Reforços do N3:** adversário `profundo`, acima do construtor e em outro modelo; lentes em `forte`; adversário também sobre o diff; verificador em modelo diferente do implementador; plano com volta (rollback) obrigatória; nada de edição em paralelo; revisão por outro provedor quando o usuário tiver um disponível ([harness](harness.md)).

Regras:

- Na dúvida entre dois níveis, faça ao usuário **uma** pergunta de sim ou não que decida (por exemplo: "essa listagem pode mostrar registro de outro cliente?"). Ela custa quase nada perto de subir o nível à toa, que multiplica os agentes. O nível só sobe com superfície sensível concreta, que se cita no pedido, no relatório do batedor ou no diff, ou com pedido explícito. Se o usuário pediu para seguir sem perguntas, fica o maior.
- **Item que o projeto já registrou com gravidade** (um bug com severidade medida, um risco classificado) é o ponto de partida. Subir ou descer exige uma linha de motivo no registro. Como o registro pode estar velho, a medição do batedor pode mudar o nível.
- O nível sobe sozinho quando uma etapa encontra superfície sensível. Descer exige dizer ao usuário por quê.
- Pedido explícito de rigor ("revisa tudo", "não pode dar erro") sem superfície sensível citável vale N1 com um revisor a mais: dois revisores no portão do código, de modelos diferentes quando der. Com superfície citável, vale o nível dela, N2 no mínimo.
- Pedido de pressa não rebaixa um N3: diga o risco e pergunte.

## Teto de agentes

**No máximo 3 agentes por mudança, em qualquer nível.** O quarto só abre para fechar CRÍTICO ou ALTO confirmado e ainda aberto no livro-razão: `attempt-start --achado-grave A-n`. Sem conta grave aberta, o comando recusa. Não há quinto: grave que o quarto deixou aberto é pendência, dita na entrega e levada à pessoa.

O orquestrador reconhece o terreno, escreve o plano, constrói e conserta. Os agentes vão para onde só outra instância serve:

| Agente | N1 | N2 | N3 |
|---|---|---|---|
| 1 | revisor do diff, com a quebra curta | plano: adversário com as lentes acionadas | plano: adversário com as lentes acionadas |
| 2 | — | diff: verificador, adversário e lente de sinal novo; com sinal de segurança, também a quebra completa do Resina | diff: verificador, adversário e lentes |
| 3 | — | só com um segundo sinal sensível no diff, que se cita | Resina em modo mudança |
| 4 | só com grave aberto | só com grave aberto | só com grave aberto: confere o conserto |

- Um agente que junta papéis recebe os arquivos de papel e de lente de cada um, no mesmo pacote, e usa a categoria mais alta entre eles.
- O conserto do orquestrador entra no livro com uma tentativa cujo agente tem `orquestrador` no nome, e não conta. Redisparo de agente interrompido também não. A varredura do sistema inteiro é tarefa própria e conta à parte.
- Conserto de MÉDIO ou BAIXO fecha com comando e teste. Se nenhuma outra instância o conferiu, a entrega diz isso.
- Não cabe em 3? Parta a tarefa em entregas separadas. Partir só para ganhar mais agentes é furar o teto.

Origem: no teste às cegas de 2027-01-01, a entrega com 10 agentes custou de 3 a 4 vezes mais que as de 2 e 3 agentes e teve a menor nota das três. É amostra pequena. Onde outro trecho pedir um agente por papel, vale esta tabela.

## Sinais que acionam cada lente

Leia o pedido, o relatório do batedor, o plano e, na etapa 8, o diff. **Anote no registro o sinal que acionou cada lente**: a evolução da skill depende dessa anotação.

| Lente | Sinais |
|---|---|
| [segurança](../papeis/lentes/seguranca.md) | autenticação, sessão, token, papel ou permissão, rota nova, entrada do usuário, upload, SQL montado, shell, segredo ou variável de ambiente, CORS e cabeçalhos, dependência nova, conteúdo externo lido por IA |
| [dados](../papeis/lentes/dados.md) | migration, schema, escrita em tabela, transação, importação ou exclusão em massa, isolamento entre clientes, cálculo de valor, peso ou quantidade, sincronização offline, repetição de envio, data e fuso |
| [design](../papeis/lentes/design.md) | tela, componente, texto de interface, fluxo, estados de vazio, erro e carregando, acessibilidade, relatório visual |
| [desempenho](../papeis/lentes/desempenho.md) | laço sobre coleção, consulta de listagem ou relatório, tamanho de resposta, paginação, job, lista longa no app, imagem ou arquivo grande |
| [operação](../papeis/lentes/operacao.md) | deploy, configuração, cron, job ou código que roda dentro do processo da API, servidor web, CI, aplicação de migration, backup, log e alerta, volta, ordem de subida |
| [contrato](../papeis/lentes/contrato.md) | mudança de API ou de formato que outro cliente consome (app já instalado, integração, outro serviço, exportação), campo removido ou renomeado, versão |
| [tributária](../papeis/lentes/tributaria.md) | cálculo de imposto, alíquota, base, retenção, regime ou crédito; nota fiscal, XML fiscal, DANFE ou DANFSe; NCM, CST, CFOP, NBS ou cClassTrib; CBS, IBS, ICMS, PIS, COFINS, ISS, Simples. Roda como agente próprio no portão: não se junta a outra lente |
| lentes do projeto | superfícies S do perfil. Se o projeto tem agente para ela e o arquivo do agente ainda existe, use o agente do projeto; se sumiu, use a lente da seiva mais próxima e anote. |

**Mestre invasor (Resina)** ([papel](../papeis/invasor.md)), `forte` nos dois modos:

- **Varredura** do sistema inteiro: na criação do perfil, uma vez em projeto cuja linha `Varredura do Resina` do perfil diz `nunca` ou `adiada` ou não existe, a pedido do usuário e em N3 cujo objeto é segurança (endurecer o sistema, fechar brecha; N3 que só passa por permissão ou migration não conta). Conta 2 agentes à parte (o Resina e o revisor), ditos na triagem numa linha própria. Antes, confirme capacidades e orçamento pela integração detectada. Com restrição ou leva que não cabe, a varredura fica adiada; sem histórico comparável, declare custo desconhecido. Números de ensaio antigo não são piso nem previsão de outra tarefa.
- **Modo mudança**: no portão do código de N2 e N3 quando a lente de segurança acionou, na triagem ou pelo diff, no lugar dela. Em N2 é a exceção à regra de que a lente que atacou o plano não volta no diff ([revisão](revisao.md)): o Resina entra mesmo assim. Lente e Resina juntos no mesmo diff dobram o custo e não acham mais. No diff do conserto de uma varredura da mesma tarefa revisa a lente de segurança, sem um segundo Resina. O Resina conta no [teto de agentes](#teto-de-agentes).

- **Quebra ao fim de cada criação.** N0: só os comandos. N1 com código e N2 sem sinal de segurança: o revisor ou adversário do portão faz a quebra curta, sem agente a mais. N2 com sinal e N3: o modo mudança acima já é a quebra completa.

O orquestrador confere a prova de cada achado do relatório antes de virar conserto. Quem achou não conserta, e a baixa é de quem não consertou ([livro-razão](livro-razao.md)).

**Adversário:** revisa o plano em N2 e N3 e o diff em N2 e N3. Em N2, no diff, só entra junto com ele a lente de um sinal que o plano não previa ([revisão](revisao.md)). Em N1, se nenhuma lente acionar no diff, o adversário é o revisor.

**Muitas lentes acionadas:** vão juntas no agente do portão, dentro do [teto](#teto-de-agentes), ou a tarefa se parte.

## Partir a tarefa

Um N3 grande vira etapas menores, cada uma com entrega própria. Sinais: plano com mais de 8 tarefas, mais de 15 arquivos ou duas superfícies N3 independentes.

## Anotação no registro

```
Nível: N2 — regra de negócio nova em 4 arquivos; usa o filtro de cliente existente sem mudá-lo
Superfícies: dados (escrita em tabela), contrato (app instalado lê o campo)
Lentes: plano → adversário, dados (sinal: escrita em tabela), contrato (sinal: campo lido pelo app) · diff → adversário + lente de sinal novo
Categorias: batedor rapido · construtor padrao · adversário padrao · lentes padrao · implementador padrao · verificador padrao · revisor padrao · conserto padrao (uma por papel; o disparo passa o modelo explícito e o relatório registra o real, ver [modelos](modelos.md))
Orçamento: 2 agentes · paradas com o usuário: plano, entrega
```
