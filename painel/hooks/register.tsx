import { atom, read, update } from 'claude-code'
import type { EngineInterface, Register } from 'claude-code'

import type { Agente, Humor, Memoria, Seiva, Subagente, TarefaSeiva, Vida } from '../types'
import {
  BYTES_MAX_ESTADO,
  CARA,
  ROTULO,
  broto,
  duracao,
  humorVisto,
  lerEstado,
  lerProgresso,
  ondeRoda,
  ordenar,
  barraTexto,
  contarVida,
  recado,
} from './logica'
import { SAO, codigo, contarLinhas, diaDe, saude, sentir, viver } from './regras.js'

const PAINEL = 'seiva-painel'
const TITULO = 'Seiva'
/** De quanto em quanto tempo o painel relê as tarefas da Seiva e acerta os relógios. */
const VOLTA_MS = 15_000
/** Sinal de vida para o Broto da área de trabalho: calado por 15 s, ele vai embora. */
const SINAL_MS = 5_000
/** Tempo mínimo entre duas tentativas de abrir o Broto. */
const REABRIR_MS = 60_000
/** Tempo mínimo entre duas contagens de linhas do projeto. */
const CONTAR_MS = 60_000

// Troque a marca quando o formato de um valor mudar: o que uma versão antiga
// guardou sobrevive ao recarregamento e precisa ser recusado.
const agente = atom({ plugin: 'seiva-painel', key: 'agente' } as const, { humor: 'ocioso', desde: 0, detalhe: '' } as Agente, {
  shape: 'agente-1',
})
const subagentes = atom({ plugin: 'seiva-painel', key: 'subagentes' } as const, [] as Subagente[], { shape: 'subagentes-1' })
const seiva = atom({ plugin: 'seiva-painel', key: 'seiva' } as const, { pasta: null, tarefas: [], lidoEm: 0 } as Seiva, {
  shape: 'seiva-1',
})
const relogio = atom({ plugin: 'seiva-painel', key: 'relogio' } as const, 0, { shape: 'relogio-1' })
const vida = atom({ plugin: 'seiva-painel', key: 'vida' } as const, { memoria: null, saude: 'bem', novidade: { tipo: '', em: 0 } } as Vida, {
  shape: 'vida-1',
})

type Dolar = EngineInterface

/** Pasta do Broto da área de trabalho, vista daqui; null quando não está instalado. */
let casa: string | null = null
let sessao = ''
/** Chicotadas pedidas por esta sessão: sobe um a cada ação de qualquer agente. */
let golpes = 0
/** Ações em andamento, cada uma com o agente que a faz; vazio é o principal. */
const emAcao = new Map<symbol, string>()
let corpo = SAO
let contouEm = 0
/** Última atividade da sessão; o sinal de vida não mexe nela. */
let ativoEm = 0
let tentouEm = 0
/** O que só se faz uma vez por processo; a promessa evita repetir. */
let ligado: Promise<void> | null = null
/** Uma gravação por vez; a última pedida vence. */
let gravando = false
let deNovo = false

const CMD = '/mnt/c/Windows/System32/cmd.exe'
const POWERSHELL = '/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe'
const ABRIR =
  '$app = "$env:LOCALAPPDATA\\Broto\\app"; Start-Process -FilePath "$app\\node_modules\\electron\\dist\\electron.exe" -ArgumentList "`"$app`""'

/** O Electron como Node comum, sem janela: responde em meio segundo e termina. */
const SONDAR = 'set ELECTRON_RUN_AS_NODE=1&& cd /d %LOCALAPPDATA%\\Broto\\app&& node_modules\\electron\\dist\\electron.exe sonda.cjs'

/** Acha %LOCALAPPDATA%\\Broto: direto no Windows, por /mnt/c no WSL. */
async function acharCasa($: Dolar): Promise<string | null> {
  if (!(await $.fs.exists(CMD).catch(() => false))) return null
  const r = await $.process.run([CMD, '/c', 'echo %LOCALAPPDATA%'], { cwd: '/mnt/c' })
  const m = /^([A-Za-z]):\\(.+)$/.exec(r.stdout.trim())
  if (!m?.[1] || !m[2]) return null
  const pasta = '/mnt/' + m[1].toLowerCase() + '/' + m[2].replaceAll('\\', '/') + '/Broto'
  return (await $.fs.exists(pasta + '/app/principal.cjs')) ? pasta : null
}

async function onde($: Dolar) {
  return ondeRoda(await $.session.surfaces(), await $.env.get('CLAUDE_CODE_ENTRYPOINT'))
}

/** Conta ao Broto da área de trabalho o que esta sessão faz. Falha de gravação não atrapalha o agente. */
async function avisar($: Dolar, atividade = true) {
  if (!casa || !sessao) return
  if (atividade) ativoEm = await $.clock.now()
  if (gravando) {
    deNovo = true
    return
  }
  gravando = true
  try {
    do {
      deNovo = false
      const lugar = await onde($)
      if (!lugar) return
      const a = await read($, agente)
      const subs = await read($, subagentes)
      const v = await read($, vida)
      const dado = recado({
        sessao,
        onde: lugar,
        humor: a.humor,
        subagentes: subs.length,
        golpes,
        agindo: emAcao.size > 0,
        fase: v.memoria?.fase ?? 0,
        jeito: v.memoria?.jeito ?? 0,
        saude: v.saude,
        novidade: v.novidade,
        em: ativoEm,
      })
      await $.fs.write(casa + '/estado/' + sessao + '.json', dado)
    } while (deNovo)
  } catch {
    // Pasta sumiu ou disco ocupado: o próximo aviso tenta de novo.
  } finally {
    gravando = false
  }
}

/** Apaga o arquivo da sessão: o Broto sai em dois segundos, se não houver outra aberta. */
async function despedir($: Dolar, id: string) {
  if (casa) await $.fs.remove(casa + '/estado/' + id.replace(/[^\w-]/g, '') + '.json').catch(() => undefined)
}

/** Start-Process solta o programa: o comando volta na hora. */
async function lancar($: Dolar, fechar = false) {
  await $.process.run([POWERSHELL, '-NoProfile', '-Command', fechar ? ABRIR + ", '--fechar'" : ABRIR], { cwd: '/mnt/c' })
}

/** Abre o Broto junto com o Claude, a não ser que já esteja na tela ou que a pessoa o tenha fechado. */
async function chamar($: Dolar) {
  if (!casa) return
  try {
    if (!(await onde($))) return
    const agora = await $.clock.now()
    if (agora - tentouEm < REABRIR_MS) return
    if (await $.fs.exists(casa + '/dispensado')) return
    const vivo = await $.fs.stat(casa + '/aberto').catch(() => null)
    if (vivo && Math.abs(agora - vivo.mtimeMs) < 15_000) return
    tentouEm = agora
    await avisar($, false)
    await lancar($)
  } catch {
    // O Broto é enfeite: se não abrir, o agente segue.
  }
}

/** Há menos de quinze segundos o Broto deu sinal ou outra sessão já procurou a janela? */
async function recente($: Dolar, nome: string, agora: number) {
  const s = await $.fs.stat(casa + nome).catch(() => null)
  return !!s && Math.abs(agora - s.mtimeMs) < VOLTA_MS - 1000
}

/**
 * Fechar a janela do Claude não encerra a sessão, e reabrir não gera evento nenhum.
 * Por isso, com o Broto fora da tela, pergunta ao Windows se a janela voltou.
 * Uma sessão pergunta por todas.
 */
async function procurar($: Dolar) {
  if (!casa) return
  try {
    if ((await onde($)) !== 'app') return
    const agora = await $.clock.now()
    if (agora - tentouEm < REABRIR_MS) return
    if (await $.fs.exists(casa + '/dispensado')) return
    if ((await recente($, '/aberto', agora)) || (await recente($, '/procurou', agora))) return
    await $.fs.write(casa + '/procurou', '')
    const r = await $.process.run([CMD, '/d', '/c', SONDAR], { cwd: '/mnt/c', timeoutMs: 10_000 })
    if (r.stdout.trim() === 'sim') await chamar($)
  } catch {
    // Sem resposta do Windows: a próxima volta pergunta de novo.
  }
}

/**
 * Liga o plugin no primeiro evento que chegar. Instalado com a sessão já aberta,
 * ele não recebe `session.start`, e sem isto ficaria mudo até a próxima sessão.
 */
function acordar($: Dolar): Promise<void> {
  return (ligado ??= ligar($).catch(() => undefined))
}

async function ligar($: Dolar) {
  await $.command.register({ name: 'seiva-painel', description: 'Abre o painel da Seiva com o Broto' })
  await $.command.register({ name: 'seiva-broto', description: 'Abre ou fecha o Broto que anda pela área de trabalho' })
  sessao = (await $.session.id().catch(() => '')).replace(/[^\w-]/g, '')
  casa = await acharCasa($).catch(() => null)
  void atualizarSeiva($)
  void crescer($)
  $.clock.every(SINAL_MS, () => void avisar($, false))
  $.clock.every(VOLTA_MS, () => {
    void atualizarSeiva($)
    void examinar($).catch(() => undefined)
    void procurar($)
    void $.clock.now().then(agora => update($, relogio, () => agora))
  })
}

/** Traz o Broto de volta à tela, ligando antes o plugin se ainda não estiver ligado. */
async function trazer($: Dolar) {
  if (!ligado) await acordar($)
  await chamar($)
}

async function mudar($: Dolar, humor: Humor, detalhe = '') {
  const agora = await $.clock.now()
  await update($, agente, a => (a.desde > 0 && a.humor === humor && a.detalhe === detalhe ? a : { humor, detalhe, desde: agora }))
  void avisar($)
}

/** Relê a saúde: as falhas desta sessão e o uso da conta, sem contar janela que já virou. */
async function examinar($: Dolar) {
  const agora = await $.clock.now()
  const uso = await $.session.usage().catch(() => null)
  const cinco = uso?.rateLimits.find(r => r.kind === 'five_hour')
  const valida = cinco && !(cinco.resetsAt && Date.parse(cinco.resetsAt) <= agora)
  const nova = saude(corpo, { cincoHoras: valida ? cinco.percentUsed : 0, contexto: uso?.context?.percent ?? 0 }, agora)
  await update($, vida, v => (v.saude === nova ? v : { ...v, saude: nova }))
}

async function reparar($: Dolar, tipo: 'acerto' | 'falha' | 'turno') {
  corpo = sentir(corpo, tipo, await $.clock.now())
  await examinar($).catch(() => undefined)
}

/**
 * Conta as linhas do projeto e dá um passo na vida do Broto dele. A memória fica no
 * armazenamento do próprio plugin, só com números, sob um código no lugar do caminho.
 */
async function crescer($: Dolar) {
  const agora = await $.clock.now()
  if (contouEm && agora - contouEm < CONTAR_MS) return
  contouEm = agora
  try {
    const raiz = (await $.session.repo())?.root ?? (await $.session.root())
    const git = async (...args: string[]) => {
      const r = await $.process.run(['git', '-C', raiz, ...args], { env: { GIT_OPTIONAL_LOCKS: '0' } }).catch(() => null)
      return r && r.exitCode === 0 ? r.stdout : null
    }
    // -I pula binário; o padrão casa linha com algo além de espaço; só arquivo versionado.
    const saida = await git('grep', '-zcI', '--full-name', '-e', '[^[:space:]]')
    const commits = await git('rev-list', '--count', 'HEAD')
    const passo = { linhas: saida === null ? null : contarLinhas(saida), commits: commits === null ? null : Number(commits) || 0, dia: diaDe(agora), sorte: Math.random() }
    const chave = 'broto-' + codigo(raiz)
    // Outra sessão pode gravar no meio: quem perde relê e refaz a conta.
    for (let i = 0; i < 3; i++) {
      const { value, version } = await $.store.get(chave, { isVersioned: true })
      const antes = value as Memoria | undefined
      const { memoria, novidade } = viver(antes, passo)
      if (JSON.stringify(memoria) !== JSON.stringify(antes)) {
        const { isSet } = await $.store.set(chave, memoria, { ifVersion: version })
        if (!isSet) continue
      }
      await update($, vida, v => ({ ...v, memoria, novidade: novidade ? { tipo: novidade, em: agora } : v.novidade }))
      break
    }
    await avisar($, false)
  } catch {
    // Sem git ou sem armazenamento, ele segue como estava.
  }
}

/** Acha a pasta tarefas/ da Seiva no projeto da sessão: .seiva/ ou .claude/seiva/. */
async function pastaDaSeiva($: Dolar): Promise<string | null> {
  const repo = await $.session.repo()
  const raiz = repo?.root ?? (await $.session.root())
  for (const sub of ['.seiva/tarefas', '.claude/seiva/tarefas']) {
    const caminho = raiz.replace(/\/$/, '') + '/' + sub
    if (await $.fs.exists(caminho)) return caminho
  }
  return null
}

async function lerSeiva($: Dolar): Promise<Seiva> {
  const agora = await $.clock.now()
  const pasta = await pastaDaSeiva($)
  if (!pasta) return { pasta: null, tarefas: [], lidoEm: agora }
  const tarefas: TarefaSeiva[] = []
  const dirs = (await $.fs.list(pasta)).filter(d => d.kind === 'dir')
  // Uma listagem por tarefa dá tamanho e data do estado.json sem abri-lo.
  const fichas = await Promise.all(
    dirs.map(async d => {
      const itens = await $.fs.list(pasta + '/' + d.name).catch(() => [])
      const estado = itens.find(i => i.name === 'estado.json' && i.kind === 'file')
      const progresso = itens.find(i => i.name === 'progresso.md' && i.kind === 'file')
      const mexidaEm = Math.max(estado?.mtimeMs ?? 0, progresso?.mtimeMs ?? 0)
      return { nome: d.name, estado, progresso, mexidaEm }
    }),
  )
  // Só as mais recentes são abertas: o painel mostra quatro.
  for (const f of fichas.sort((a, b) => b.mexidaEm - a.mexidaEm).slice(0, 8)) {
    const base = pasta + '/' + f.nome + '/'
    let tarefa: TarefaSeiva | null = null
    if (f.estado && f.estado.size <= BYTES_MAX_ESTADO) {
      tarefa = lerEstado(f.nome, await $.fs.read(base + 'estado.json'), f.mexidaEm, agora)
    }
    if (!tarefa && f.progresso) {
      tarefa = lerProgresso(f.nome, await $.fs.read(base + 'progresso.md'), f.mexidaEm)
      if (tarefa && !f.estado) tarefa = { ...tarefa, parcial: false }
    }
    if (tarefa) tarefas.push(tarefa)
  }
  return { pasta, tarefas: ordenar(tarefas, agora), lidoEm: agora }
}

async function atualizarSeiva($: Dolar) {
  try {
    const nova = await lerSeiva($)
    await update($, seiva, () => nova)
  } catch {
    // Pasta sumiu ou arquivo em gravação: a próxima volta tenta de novo.
  }
}

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    void $.ui.open({ id: PAINEL, title: TITULO })
    await acordar($)
    await mudar($, 'ocioso')
    void chamar($)
    return next(e)
  })

  // No app, a tela só se liga à sessão depois que ela começa.
  on('session.attach', async ($, e, next) => {
    const r = await next(e)
    void acordar($)
      .then(() => avisar($, false))
      .then(() => chamar($))
    return r
  })

  on('session.detach', async ($, e, next) => {
    const r = await next(e)
    if (!(await onde($))) await despedir($, sessao)
    return r
  })

  on('session.end', async ($, e, next) => {
    await despedir($, e.sessionId)
    const r = await next(e)
    // Depois de um /clear o processo segue com outra sessão.
    sessao = e.reason === 'clear' ? (await $.session.id().catch(() => '')).replace(/[^\w-]/g, '') : ''
    return r
  })

  on('command.run', { command: 'seiva-painel' }, async $ => {
    await $.ui.open({ id: PAINEL, title: TITULO })
    await atualizarSeiva($)
    return { text: 'Painel da Seiva aberto.' }
  })

  on('command.run', { command: 'seiva-broto' }, async ($, e) => {
    casa = await acharCasa($).catch(() => null)
    if (!casa) return { text: 'O Broto da área de trabalho não está instalado. No WSL, rode painel/area-de-trabalho/instalar.sh.' }
    const fechar = /fechar|sair|parar/i.test(e.args)
    // O arquivo guarda a escolha: fechado por você, ele não volta sozinho.
    if (fechar) await $.fs.write(casa + '/dispensado', '')
    else {
      await $.fs.remove(casa + '/dispensado').catch(() => undefined)
      await avisar($)
    }
    await lancar($, fechar)
    return { text: fechar ? 'Broto fechado.' : 'Broto na área de trabalho. Para fechar: /seiva-broto fechar.' }
  })

  on('prompt.submit', async ($, e, next) => {
    // Mensagem nova é prova de Claude aberto: se o Broto não estiver na tela, volta.
    void trazer($)
    await mudar($, 'pensando')
    return next(e)
  })

  on('tool.call', async ($, e, next) => {
    // Toda ação de qualquer agente vale uma chicotada, a dos subagentes também.
    const pergunta = String(e.tool) === 'AskUserQuestion'
    if (!pergunta) golpes++
    void trazer($)
    // Só o agente principal muda a cara; as gotinhas já contam os outros.
    const dono = 'agentId' in e && e.agentId ? String(e.agentId) : ''
    const vez = Symbol()
    if (!pergunta) emAcao.set(vez, dono)
    try {
      if (dono) void avisar($)
      else await mudar($, pergunta ? 'esperando' : 'trabalhando', pergunta ? 'pergunta para você' : String(e.tool))
      const r = await next(e)
      emAcao.delete(vez)
      const falhou = 'isError' in r && r.isError === true
      if (!pergunta) await reparar($, falhou ? 'falha' : 'acerto')
      if (dono) void avisar($)
      else await mudar($, falhou ? 'erro' : 'pensando', falhou ? String(e.tool) + ' falhou' : '')
      return r
    } finally {
      emAcao.delete(vez)
    }
  })

  on('classic.PermissionRequest', async ($, e, next) => {
    await mudar($, 'esperando', 'pede permissão: ' + e.tool_name)
    return next(e)
  })

  on('classic.Notification', async ($, e, next) => {
    if (/permission|idle|input|elicitation/i.test(e.notification_type)) await mudar($, 'esperando', e.message.slice(0, 80))
    return next(e)
  })

  on('classic.SubagentStart', async ($, e, next) => {
    const agora = await $.clock.now()
    await update($, subagentes, l => [...l.filter(s => s.id !== e.agent_id), { id: e.agent_id, tipo: e.agent_type, desde: agora }])
    void avisar($)
    return next(e)
  })

  on('classic.SubagentStop', async ($, e, next) => {
    await update($, subagentes, l => l.filter(s => s.id !== e.agent_id))
    for (const [vez, dono] of emAcao) if (dono === e.agent_id) emAcao.delete(vez)
    void avisar($)
    void atualizarSeiva($)
    return next(e)
  })

  on('classic.PreCompact', async ($, e, next) => {
    await mudar($, 'compactando')
    return next(e)
  })

  on('classic.PostCompact', async ($, e, next) => {
    await mudar($, 'pensando')
    return next(e)
  })

  on('turn.complete', async ($, e, next) => {
    // Só o turno do agente principal muda a cara; o fim de um subagente sai pelas gotinhas.
    if (e.agentId !== undefined) return next(e)
    // Turno cortado no meio de uma ação: ela não está mais em andamento.
    for (const [vez, dono] of emAcao) if (!dono) emAcao.delete(vez)
    if (e.reason === 'error') await reparar($, 'turno')
    if (e.reason === 'aborted') await mudar($, 'interrompido', 'você parou o turno')
    else if (e.reason === 'error') await mudar($, 'erro', 'o turno falhou')
    else if (e.reason === 'refusal') await mudar($, 'erro', 'o modelo recusou')
    else await mudar($, 'terminou')
    void atualizarSeiva($)
    void crescer($)
    return next(e)
  })

  on('ui.render', { component: 'Pane', requestId: PAINEL }, async ($, e) => {
    const els = $.ui.resolve(e)
    const { Box, Text } = els
    const a = await read($, agente)
    const subs = await read($, subagentes)
    const s = await read($, seiva)
    await read($, relogio) // redesenha a cada volta, para os relógios andarem
    const v = await read($, vida)
    const agora = await $.clock.now()
    const humor = humorVisto(a.humor, a.desde, agora)
    const uso = await $.session.usage().catch(() => null)
    const janelas = (uso?.rateLimits ?? []).filter(r => /five|seven|hour|day/i.test(r.kind))

    // Progress só existe onde o app avisou que o desenha; fora dele, a barra vai em texto.
    const barra = (rotulo: string, pct: number) => {
      const cor = pct >= 85 ? 'text-danger' : pct >= 60 ? 'text-warning' : undefined
      return 'Progress' in els && els.Progress ? (
        <els.Progress label={rotulo} value={pct} max={100} valueText={Math.round(pct) + '%'} color={cor} />
      ) : (
        <Text color={cor}>
          {barraTexto(rotulo, pct)}
        </Text>
      )
    }

    const desenho =
      'Svg' in els && els.Svg ? (
        <els.Svg
          source={broto(humor, v.memoria?.fase ?? 0, v.saude)}
          alt={'Broto: ' + ROTULO[humor]}
          width={96}
          height={96}
          isInteractive
        />
      ) : (
        <Text bold>{CARA[humor]}</Text>
      )

    return (
      <Box flexDirection="column" gap={1} padding={1}>
        <Box flexDirection="row" gap={1} alignItems="center">
          {desenho}
          <Box flexDirection="column">
            <Text bold>{ROTULO[humor]}</Text>
            {a.detalhe && humor !== 'dormindo' && <Text dimColor>{a.detalhe}</Text>}
            {a.desde > 0 && <Text dimColor>há {duracao(agora - a.desde)}</Text>}
            {subs.length > 0 && (
              <Text>
                {subs.length} {subs.length === 1 ? 'agente' : 'agentes'}: {subs.map(x => x.tipo).join(', ')}
              </Text>
            )}
          </Box>
        </Box>

        {v.memoria && (
          <Box flexDirection="column">
            {contarVida(v).map((linha, i) => (
              <Text bold={i === 0} dimColor={i > 0}>
                {linha}
              </Text>
            ))}
          </Box>
        )}

        {(uso?.context?.percent != null || janelas.length > 0) && (
          <Box flexDirection="column">
            <Text bold>Uso</Text>
            {uso?.context?.percent != null && barra('Contexto', uso.context.percent)}
            {janelas.map(j => barra(/five|hour/i.test(j.kind) ? 'Janela de 5 h' : 'Semana', j.percentUsed))}
          </Box>
        )}

        <Box flexDirection="column">
          <Text bold>Tarefas da Seiva</Text>
          {s.pasta === null && <Text dimColor>Este projeto não tem pasta da Seiva.</Text>}
          {s.pasta !== null && s.tarefas.length === 0 && <Text dimColor>Nenhuma tarefa recente.</Text>}
          {s.tarefas.map(t => (
            <Box flexDirection="column" marginTop={1}>
              <Text bold wrap="truncate-end">
                {t.nome}
              </Text>
              <Text dimColor>
                etapa {t.etapa}
                {t.parcial ? ' · estado grande, sem tentativas' : ''}
              </Text>
              {t.tentativas.map(x => (
                <Text
                  color={x.situacao === 'rodando' ? 'text-success' : x.situacao === 'sem-sinal' ? 'text-warning' : 'text-danger'}
                  wrap="truncate-end"
                >
                  {x.situacao === 'rodando' ? '● ' : x.situacao === 'sem-sinal' ? '◌ ' : '✕ '}
                  {x.agente}
                  {x.modelo ? ' · ' + x.modelo : ''}
                  {x.situacao === 'rodando'
                    ? ' · sinal há ' + x.minutos + ' min'
                    : x.situacao === 'sem-sinal'
                      ? ' · sem sinal há ' + x.minutos + ' min'
                      : ' · interrompida'}
                </Text>
              ))}
            </Box>
          ))}
        </Box>
      </Box>
    )
  })
}
