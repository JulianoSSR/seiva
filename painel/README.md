# Painel da Seiva

Um painel ao lado da conversa no app Claude. Em cima fica o **Broto**, um herói em pixel art com cabeça de gota de seiva, crista de folhas e cachecol, que muda de pose conforme o que o agente está fazendo. Embaixo, as tarefas da Seiva do projeto e o uso da conta.

No Windows, o Broto também pode andar por cima da área de trabalho, com um chicote que estala a cada ação dos agentes e onde você clicar.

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

As tarefas saem de `.seiva/tarefas/` ou de `.claude/seiva/tarefas/` na raiz do repositório da sessão, relidas a cada 15 segundos e no fim de cada turno. O painel só lê esses arquivos e não grava nada neles. Um `estado.json` maior que 2 MB (a foto da base antiga chegava a 23 MB) não é aberto: nesse caso as etapas saem do `progresso.md` e as tentativas ficam de fora, com aviso.

## O Broto na área de trabalho

É um programa à parte, só para Windows, que conversa com o Claude Code rodando no WSL. O Broto corre, pula em plataformas que surgem pela tela e passa por cima de qualquer janela.

- **Trabalhando:** cada ação de qualquer agente, inclusive subagente, vale uma chicotada com som. Numa ação demorada, ele repete a chicotada até ela acabar. Muitas ações ao mesmo tempo formam uma fila curta, e o excesso é descartado.
- **Clique:** onde você clicar com o botão esquerdo, ele estala o chicote ali e corre para perto. O clique continua valendo para o programa de baixo.
- **Subagentes:** até três gotinhas correm atrás dele.
- **Espera, fim e erro:** cruza os braços com um "!", comemora ou fica tonto. Depois de cinco minutos sem novidade, dorme.

Para instalar, com Node 22 ou mais novo no Windows, rode no WSL:

```bash
bash painel/area-de-trabalho/instalar.sh
```

Com o plugin instalado, o Broto aparece quando você abre uma sessão e some quando o Claude fecha. Ele nunca começa sozinho com o Claude fechado:

- No app, ele fica enquanto houver sessão ativa e a janela do Claude existir. Minimizada, ele continua; fechada para perto do relógio, ele sai em cerca de dois segundos.
- No terminal ou no VS Code, ele sai cerca de dois segundos depois do fim da sessão. Se a sessão cair sem avisar, sai em menos de 20 segundos.
- Sessão sem ninguém olhando, como `claude -p`, não abre o Broto.

`/seiva-broto fechar`, ou "Fechar" no ícone perto do relógio, dispensa o Broto, que só volta com `/seiva-broto`. O mesmo ícone desliga o som, muda o tamanho e esconde o Broto.

O que convém saber:

- A instalação baixa o Electron e fica toda em `%LOCALAPPDATA%\Broto`. Para remover, feche o Broto e apague essa pasta.
- Para saber onde você clicou, ele pergunta ao Windows o estado do botão esquerdo e a posição do ponteiro. Não lê teclado, não olha a tela, não usa a rede e não guarda os cliques. Para saber se o app está aberto, confere uma vez por segundo se existe uma janela visível do `claude.exe`.
- O plugin grava em `Broto\estado` um arquivo pequeno por sessão, regravado a cada 5 segundos e apagado no fim dela: identificador, onde a sessão roda (app ou terminal), humor, hora da última atividade, número de subagentes e de ações. Nada da conversa vai junto.
- Aparece só no monitor principal. Enquanto se mexe, usa memória e um pouco de processador (medido: cerca de 460 MB, somando os quatro processos, e 15% de um núcleo).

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
```

`hooks/logica.ts` tem a parte pura: humores, leitura do `estado.json` e do `progresso.md`, e o SVG do painel. `hooks/sprite.js` desenha o Broto ponto a ponto e serve ao painel e à área de trabalho. `hooks/register.tsx` liga os eventos do app ao estado, desenha o painel e avisa o Broto. Os testes ficam em `tests/painel.test.tsx`.

Em `area-de-trabalho/`: `jogo.js` é a física, as decisões e o desenho; `principal.cjs`, a janela transparente; `claude-aberto.cjs`, a procura pela janela do Claude; `estado.cjs`, a soma das sessões e a regra de ficar ou sair, com testes em `estado.test.cjs` (`node --test`). Depois de mudar algo, rode `instalar.sh` de novo, feche e abra o Broto.

Algumas restrições do painel que já custaram uma tentativa:

- o app só deixa desenhar atrás da conversa, nunca por cima: por isso o Broto que anda é um programa à parte;
- abrir o programa com `cmd /c start` prende o comando até ele fechar; `Start-Process` não;
- `Text` não aceita `mono`, `tabular` nem `weight`;
- `Progress` só existe onde o app avisa que o desenha, então há uma barra em texto de reserva;
- interrupção não tem evento próprio: ela chega pelo `turn.complete` com `reason: 'aborted'`;
- `atom` precisa de `plugin` e `key` escritos literalmente.

## Arte

O Broto foi desenhado para este projeto e segue a licença MIT do repositório. A ideia de um bichinho que reage ao agente veio do [clawd-on-desk](https://github.com/rullerzhou-afk/clawd-on-desk). O estilo lembra os jogos de 16 bits, com personagem próprio. Nenhum código, personagem ou desenho do clawd-on-desk foi copiado: lá o código é AGPL e a arte tem todos os direitos reservados.
