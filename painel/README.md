# Painel da Seiva

Um painel ao lado da conversa no app Claude. Em cima fica o **Broto**, um herói em pixel art com cabeça de gota de seiva, crista de folhas e cachecol, que muda de pose conforme o que o agente está fazendo. Embaixo, as tarefas da Seiva do projeto e o uso da conta.

Cada projeto tem o seu Broto: ele nasce bebê, cresce com o código, adoece e sara, e lembra dos dias que passou com você.

No Windows, ele também pode andar por cima da área de trabalho, reagindo ao mouse, às teclas e aos agentes.

O painel é opcional e separado da skill. Instalar a Seiva não instala o painel: ele só entra na sua máquina se você pedir.

## O que ele mostra

| O Broto | Quando |
|---|---|
| À toa | sessão aberta, nada rodando |
| Pensando | você mandou mensagem ou uma ferramenta acabou de voltar |
| Trabalhando | o agente está usando uma ferramenta (o nome aparece embaixo) |
| Esperando você | pedido de permissão, pergunta ou aviso do app |
| Terminou | o turno acabou com resposta |
| Deu erro | ferramenta falhou, turno falhou ou o modelo recusou |
| Interrompido | você parou o turno |
| Compactando o contexto | o app está resumindo a conversa |
| Dormindo | terminou ou ficou à toa por mais de 5 minutos |

Os subagentes rodando aparecem ao lado, com quantidade e tipo.

Abaixo do Broto:

- **Uso:** contexto da conversa, janela de 5 horas e semana, em porcentagem. Os números vêm do próprio app, sem chamada extra.
- **Tarefas da Seiva:** até quatro tarefas, as abertas primeiro. Cada uma mostra a etapa atual e as tentativas em aberto:
  - `●` rodando, com o tempo desde o último sinal;
  - `◌` sem sinal há mais de 15 minutos, provável queda;
  - `✕` interrompida, esperando decisão de retomar.

## Como ele cresce

O plugin conta as linhas de código não vazias dos arquivos versionados no git. Ficam de fora dependências, arquivos gerados, documentos, JSON e binários.

| Fase | Linhas de código |
|---|---|
| Bebê | até 1.999 |
| Criança | 2.000 a 9.999 |
| Jovem | 10.000 a 49.999 |
| Adulto | 50.000 a 149.999 |
| Mestre | 150.000 ou mais |

- Ele sempre nasce bebê e sobe no máximo uma fase por dia de uso, até alcançar o tamanho do projeto.
- Se as linhas diminuem, ele não encolhe.
- Com projetos diferentes abertos, a área de trabalho mostra o Broto do projeto usado por último.
- Pasta sem git não tem contagem: ele fica bebê.

A contagem é refeita no início da sessão e no fim dos turnos, no máximo uma vez por minuto.

## Saúde

| Estado | Quando | Como passa |
|---|---|---|
| Cansado | o uso de 5 horas chega a 85% | quando o uso baixa |
| Resfriado | três ferramentas falham seguidas, ou o turno falha | três ações certas seguidas, ou 10 minutos |
| Barriga cheia | o contexto da conversa chega a 85% | ao compactar ou abrir outra sessão |

Ele nunca morre, e ficar dias sem abrir o Claude não piora nada: na volta, ele recebe você com carinho.

## O que ele lembra

- **Jeito:** sorteado quando ele nasce (curioso, dorminhoco, palhaço ou valente). Muda o que ele mais gosta de fazer sozinho.
- **Dias juntos:** só contam os dias de uso.
- **Presentes:** a cada três dias de uso ele traz um. São oito, e a coleção se completa antes de repetir.
- **Festas:** quando nasce, cresce, vê commit novo ou você volta depois de um dia fora.

A memória fica no armazenamento do plugin, na pasta de configuração do Claude Code. São só números, sob um código no lugar do caminho do projeto.

As tarefas saem de `.seiva/tarefas/` ou de `.claude/seiva/tarefas/` na raiz do repositório da sessão, relidas a cada 15 segundos e no fim de cada turno. O painel só lê esses arquivos e não grava nada neles. Um `estado.json` maior que 2 MB (a foto da base antiga chegava a 23 MB) não é aberto: nesse caso as etapas saem do `progresso.md` e as tentativas ficam de fora, com aviso.

## O Broto na área de trabalho

É um programa à parte, só para Windows, que conversa com o Claude Code rodando no WSL. O Broto corre, pula em plataformas que surgem pela tela e passa por cima de qualquer janela.

- **Chicote:** só com agente trabalhando. Cada ação, inclusive de subagente, vale uma chicotada com som, repetida enquanto a ação durar. O clique nunca solta o chicote.
- **Clique nele:** ele tenta escapar: pula, se abaixa, se inclina ou sai correndo. Com três cliques seguidos você o pega, e ele fica tonto. O clique continua valendo para o programa de baixo.
- **Ponteiro:** ele segue com os olhos. Parado em cima dele, vira carinho; passando depressa, ele se esquiva.
- **Teclas, com o Claude na frente:** ele olha para o lado da seta, pula no Enter, digita junto quando você digita depressa e varre o chão quando você apaga muito. Sem mexer em nada por um minuto e meio, ele cochila.
- **Sozinho:** passeia, corre, sobe em plataformas, espia pela borda da tela, sobe no alto da janela do Claude, dança, faz malabarismo e cochila. O sorteio nunca repete o último passatempo.
- **Subagentes:** até três gotinhas correm atrás dele.
- **Espera, fim e erro:** cruza os braços com um "!", comemora ou fica tonto. Depois de cinco minutos sem novidade, dorme.

Para instalar, com Node 22 ou mais novo no Windows, rode no WSL:

```bash
bash painel/area-de-trabalho/instalar.sh
```

Com o plugin instalado, o Broto aparece quando você abre uma sessão e some quando o Claude fecha. Ele nunca começa sozinho com o Claude fechado:

- No app, ele fica enquanto houver sessão ativa e a janela do Claude existir. Minimizada, ele continua; fechada para perto do relógio, ele sai em cerca de dois segundos. Quando a janela reabre e há sessão ativa, ele volta em cerca de 20 segundos, ou em até um minuto e meio se tinha acabado de abrir. Para isso, com o Broto fora da tela, uma das sessões pergunta ao Windows a cada 15 segundos se a janela existe; a consulta usa cerca de 50 ms de processador e termina.
- No terminal ou no VS Code, ele sai cerca de dois segundos depois do fim da sessão. Se a sessão cair sem avisar, sai em menos de 20 segundos.
- Sessão sem ninguém olhando, como `claude -p`, não abre o Broto.

`/seiva-broto fechar`, ou "Fechar" no ícone perto do relógio, dispensa o Broto, que só volta com `/seiva-broto`. O mesmo ícone desliga o som e a reação às teclas, muda o tamanho e esconde o Broto.

O que convém saber:

- A instalação baixa o Electron e fica toda em `%LOCALAPPDATA%\Broto`. Para remover, feche o Broto e apague essa pasta.
- Do mouse, ele pergunta ao Windows a posição do ponteiro e o estado do botão esquerdo.
- Do teclado, só com a janela do app Claude na frente, pergunta se uma de seis teclas está apertada (setas, Enter e Backspace) e a hora da última atividade. Pela hora ele percebe o ritmo, sem saber que tecla foi. Não lê letras. A roda do mouse pode ser confundida com digitação. No terminal ou no VS Code, ele não reage às teclas.
- Nada disso é gravado nem enviado. Ele não olha a tela e não usa a rede.
- Para saber se o app está aberto e onde está a janela, procura as janelas do `claude.exe`. O título não é lido.
- O plugin grava em `Broto\estado` um arquivo pequeno por sessão, regravado a cada 5 segundos e apagado no fim dela: identificador, onde a sessão roda (app ou terminal), humor, hora da última atividade, número de subagentes e de ações, se há ação em andamento, fase, jeito, saúde e a última novidade. Nada da conversa vai junto.
- Aparece só no monitor principal. Enquanto se mexe, usa memória e um pouco de processador (medido com agentes trabalhando: cerca de 600 MB, somando os processos, e 18% de um núcleo).

## Instalar

No app Claude ou no terminal do Claude Code:

```
/plugin marketplace add JulianoSSR/seiva
/plugin install seiva-painel@seiva
```

Abra uma sessão nova. O painel abre sozinho; se você o fechar, `/seiva-painel` abre de novo.

Para testar uma cópia local sem instalar:

```bash
claude --plugin-dir /caminho/para/seiva/painel
```

O painel usa módulos de hooks do Claude Code, um recurso que ainda está em acesso antecipado. Se ele não aparecer, a sua versão pode ainda não carregar esses módulos.

No terminal não há desenho: o Broto vira uma carinha em texto, como `(•‿•)`. No app, no VS Code e no celular aparece o desenho animado.

## Desenvolver

```bash
claude plugin validate painel
CLAUDE_CODE_ENABLE_FUNCTION_HOOKS=1 claude plugin test painel
node --test painel/area-de-trabalho/*.test.*
```

`hooks/logica.ts` tem a parte pura: humores, leitura do `estado.json` e do `progresso.md`, e o SVG do painel. `hooks/regras.js` guarda crescimento, saúde, memória, teclas, chicote e sorteio, e `hooks/sprite.js` desenha o Broto ponto a ponto; os dois servem ao painel e à área de trabalho. `hooks/register.tsx` liga os eventos do app ao estado, desenha o painel e avisa o Broto. Os testes ficam em `tests/painel.test.tsx`.

Em `area-de-trabalho/`: `jogo.js` é a física, as decisões e o desenho; `principal.cjs`, a janela transparente; `claude-aberto.cjs`, a procura pela janela do Claude; `sonda.cjs`, a mesma procura feita pelo plugin; `teclas.cjs`, as seis teclas e o ritmo; `estado.cjs`, a soma das sessões e a regra de ficar ou sair. Para conferir o desenho sem olhar a tela, `electron.exe <pasta do app> --captura=<pasta>` simula tudo e grava as imagens. Depois de mudar algo, rode `instalar.sh` de novo, feche e abra o Broto.

Algumas restrições do painel que já custaram uma tentativa:

- o app só deixa desenhar atrás da conversa, nunca por cima: por isso o Broto que anda é um programa à parte;
- abrir o programa com `cmd /c start` prende o comando até ele fechar; `Start-Process` não;
- `Text` não aceita `mono`, `tabular` nem `weight`;
- `Progress` só existe onde o app avisa que o desenha, então há uma barra em texto de reserva;
- interrupção não tem evento próprio: ela chega pelo `turn.complete` com `reason: 'aborted'`;
- no app, `ui.key` não dispara: ele só existe no terminal. Por isso as teclas vêm do Windows;
- `atom` precisa de `plugin` e `key` escritos literalmente.

## Arte

O Broto foi desenhado para este projeto e segue a licença MIT do repositório. A ideia de um bichinho que reage ao agente veio do [clawd-on-desk](https://github.com/rullerzhou-afk/clawd-on-desk). O estilo lembra os jogos de 16 bits, com personagem próprio. Nenhum código, personagem ou desenho do clawd-on-desk foi copiado: lá o código é AGPL e a arte tem todos os direitos reservados.
