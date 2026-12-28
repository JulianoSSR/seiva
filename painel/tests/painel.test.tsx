import { expect, test } from 'claude-code/testing'

import {
  MS_ATE_DORMIR,
  ROTULO,
  broto,
  contarVida,
  etapaAtual,
  humorVisto,
  lerEstado,
  lerProgresso,
  ondeRoda,
  ordenar,
} from '../hooks/logica'

const PAINEL = {
  plugin: 'seiva-painel',
  component: 'Pane',
  requestId: 'seiva-painel',
  props: {
    title: 'Seiva',
    isFocused: false,
    bodyColumns: 40,
    placement: 'dock',
    scroll: { offset: 0, bodyRows: 30 },
    view: {},
  },
} as const

const COMANDO = { args: '', origin: { kind: 'composer' }, presentation: { isFullscreen: false, columns: 80 } } as const

const AGORA = Date.parse('2026-12-16T12:00:00Z')

function estado(attempts: Record<string, unknown>, feitas = 6) {
  const nomes = ['Terreno', 'Triagem', 'Reconhecer', 'Propor', 'Atacar o plano', 'Decidir', 'Construir', 'Verificar', 'Atacar o código', 'Entregar e aprender']
  const stages: Record<string, { name: string; status: string }> = {}
  nomes.forEach((name, n) => (stages[String(n)] = { name, status: n < feitas ? (n === 2 ? 'pulada: N1' : 'feita') : 'pendente' }))
  return JSON.stringify({ schema: 1, stages, attempts })
}

test('etapa atual pula feitas e puladas e diz quando acabou', () => {
  expect(etapaAtual({ '0': { name: 'Terreno', status: 'feita' }, '1': { name: 'Triagem', status: 'em-curso' } })).toBe('1 Triagem · em-curso')
  expect(etapaAtual({ '0': { name: 'Terreno', status: 'feita' }, '1': { name: 'Triagem', status: 'pulada: x' } })).toBe('concluída')
  expect(etapaAtual({ '10': { name: 'Extra', status: 'pendente' }, '9': { name: 'Entregar', status: 'feita' } })).toBe('10 Extra')
})

test('tentativas: rodando, sem sinal, interrompida; terminadas ficam de fora', () => {
  const t = lerEstado(
    'uma',
    estado({
      a1: { agent: 'implementador', status: 'running', terminal: null, last_seen_at: '2026-12-16T11:55:00Z', model: 'sonnet', model_category: 'padrao' },
      a2: { agent: 'revisor', status: 'running', terminal: null, last_seen_at: '2026-12-16T11:30:00Z', model: 'opus' },
      a3: { agent: 'batedor', status: 'interrompida', terminal: null, last_seen_at: '2026-12-16T10:00:00Z' },
      a4: { agent: 'construtor', status: 'concluido', terminal: { status: 'concluido' } },
    }),
    AGORA,
    AGORA,
  )
  expect(t?.etapa).toBe('6 Construir')
  expect(t?.tentativas.map(x => x.id + ':' + x.situacao)).toEqual(['a1:rodando', 'a2:sem-sinal', 'a3:interrompida'])
  expect(t?.tentativas[0]?.minutos).toBe(5)
})

test('estado inválido não derruba o painel; progresso.md serve de reserva', () => {
  expect(lerEstado('x', '{quebrado', 0, AGORA)).toBeNull()
  const md = '| Etapa | Status | Quando | Artefatos |\n|---|---|---|---|\n| 0 Terreno | feita | | |\n| 1 Triagem | em-curso | | |\n'
  expect(lerProgresso('x', md, 0)?.etapa).toBe('1 Triagem · em-curso')
  expect(lerProgresso('x', 'nada aqui', 0)).toBeNull()
})

test('abertas antes das concluídas, concluídas velhas somem', () => {
  const t = (nome: string, etapa: string, horas: number) => ({ nome, etapa, tentativas: [], parcial: false, mexidaEm: AGORA - horas * 3600_000 })
  const lista = ordenar([t('velha', 'concluída', 48), t('nova', 'concluída', 1), t('aberta', '3 Propor', 30)], AGORA)
  expect(lista.map(x => x.nome)).toEqual(['aberta', 'nova'])
})

test('terminou parado vira sono; o Broto desenha todo humor dentro do limite do Svg', () => {
  expect(humorVisto('terminou', AGORA - MS_ATE_DORMIR - 1, AGORA)).toBe('dormindo')
  expect(humorVisto('esperando', AGORA - MS_ATE_DORMIR - 1, AGORA)).toBe('esperando')
  const poses = (Object.keys(ROTULO) as (keyof typeof ROTULO)[]).flatMap(h => [0, 1, 2, 3, 4].map(f => broto(h, f)))
  poses.push(broto('ocioso', 4, 'resfriado'), broto('ocioso', 4, 'cansado'), broto('ocioso', 4, 'cheio'))
  for (const svg of poses) {
    expect(svg.startsWith('<svg')).toBe(true)
    expect(svg.length < 131072).toBe(true)
    expect(svg.includes('<path')).toBe(true)
    expect(svg.includes('<script')).toBe(false)
  }
})

test('o painel acompanha o agente e lê a Seiva do projeto', async ($, on) => {
  on('clock.now', () => ({ value: Date.now() }))
  on('command.register', () => ({ value: { command: 'seiva-painel' } }))
  on('ui.open', () => ({ value: { isPlaced: true } }))
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  on('session.repo', () => ({ value: { root: '/proj', remote: null, internal: false, name: null } }))
  on('session.usage', () => ({
    value: { startedAt: 0, context: { window: 200000, percent: 40 }, rateLimits: [{ kind: 'five_hour', percentUsed: 72 }] },
  }))
  on('fs.exists', (_, e) => ({ value: e.path === '/proj/.seiva/tarefas' }))
  on('fs.list', (_, e) => ({
    value:
      e.path === '/proj/.seiva/tarefas'
        ? [{ name: '2026-12-16-painel', kind: 'dir', size: 0, mtimeMs: 0, isLink: false }]
        : [{ name: 'estado.json', kind: 'file', size: 900, mtimeMs: AGORA, isLink: false }],
  }))
  on('fs.read', () => ({
    value: estado({ r1: { agent: 'revisor', status: 'running', terminal: null, last_seen_at: new Date().toISOString(), model: 'sonnet' } }),
  }))
  on('tool.call', () => ({ result: {} }))

  await $.session.start({ cwd: '/proj', surface: 'desktop', isInteractive: true })
  await $.command.run({ ...COMANDO, command: 'seiva-painel' })

  const ui = await $.ui.mount({ ...PAINEL, surface: 'desktop' })
  expect((await ui.find({ type: 'Svg' })) != null).toBe(true)
  expect((await ui.find({ type: 'Text', text: /2026-12-16-painel/ })) != null).toBe(true)
  expect((await ui.find({ type: 'Text', text: /etapa 6 Construir/ })) != null).toBe(true)
  expect((await ui.find({ type: 'Text', text: /revisor · sonnet/ })) != null).toBe(true)
  await ui.unmount()

  await $.tool.call({ tool: 'Bash', command: 'ls' })
  const depois = await $.ui.mount({ ...PAINEL, surface: 'terminal' })
  // O terminal não tem Svg: a cara vai em texto; depois da ferramenta o agente volta a pensar.
  expect((await depois.find({ type: 'Text', text: /^Pensando$/ })) != null).toBe(true)
  expect((await depois.find({ type: 'Svg' })) == null).toBe(true)
  await depois.unmount()
})

test('projeto sem Seiva diz isso, sem erro', async ($, on) => {
  on('clock.now', () => ({ value: Date.now() }))
  on('session.repo', () => ({ value: null }))
  on('session.root', () => ({ value: '/outro' }))
  on('fs.exists', () => ({ value: false }))
  on('command.register', () => ({ value: { command: 'seiva-painel' } }))
  on('ui.open', () => ({ value: { isPlaced: true } }))
  await $.command.run({ ...COMANDO, command: 'seiva-painel' })
  const ui = await $.ui.mount({ ...PAINEL, surface: 'desktop' })
  expect((await ui.find({ type: 'Text', text: /não tem pasta da Seiva/ })) != null).toBe(true)
  await ui.unmount()
})

test('cada ação de agente, até de subagente, vira uma chicotada para a área de trabalho', async ($, on) => {
  const gravados: { caminho: string; dado: { humor: string; golpes: number; subagentes: number; agindo: boolean } }[] = []
  on('clock.now', () => ({ value: 1_000_000 }))
  on('command.register', () => ({ value: { command: 'seiva-painel' } }))
  on('ui.open', () => ({ value: { isPlaced: true } }))
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  on('session.id', () => ({ value: 'abc-1' }))
  on('session.repo', () => ({ value: null }))
  on('session.root', () => ({ value: '/x' }))
  on('fs.exists', (_, e) => ({ value: e.path.startsWith('/mnt/c/') }))
  on('env.get', () => ({ value: undefined }))
  on('session.surfaces', () => ({ value: ['desktop'] }))
  on('clock.every', () => ({ value: undefined }))
  on('process.run', () => ({ value: { exitCode: 0, stdout: 'C:\\Users\\eu\\AppData\\Local\r\n', stderr: '', isStdoutTruncated: false, isStderrTruncated: false } }))
  on('fs.write', (_, e) => {
    gravados.push({ caminho: e.path, dado: JSON.parse(e.text) })
    return { value: undefined }
  })
  // Uma ação de verdade demora: dá tempo de gravar que ela está em andamento.
  on('tool.call', async () => {
    for (let i = 0; i < 400; i++) await Promise.resolve()
    return { result: {} }
  })
  await $.session.start({ cwd: '/x', surface: 'desktop', isInteractive: true })
  await $.tool.call({ tool: 'Bash', command: 'ls' })
  await $.tool.call({ tool: 'Bash', command: 'ls', agentId: 'sub-1' })
  for (let i = 0; i < 400; i++) await Promise.resolve()
  const ultimo = gravados.at(-1)
  expect(ultimo?.caminho).toBe('/mnt/c/Users/eu/AppData/Local/Broto/estado/abc-1.json')
  expect(ultimo?.dado.golpes).toBe(2)
  expect(gravados.some(g => g.dado.humor === 'trabalhando' && g.dado.agindo)).toBe(true)
  // Acabou a última ação: o chicote guarda. E nada do comando vai para o arquivo.
  expect(ultimo?.dado.agindo).toBe(false)
  expect(Object.keys(ultimo?.dado ?? {}).sort()).toEqual(['agindo', 'em', 'fase', 'golpes', 'humor', 'jeito', 'novidade', 'onde', 'saude', 'sessao', 'subagentes', 'v'])
})

test('sem o programa instalado nada é gravado, e o comando explica', async ($, on) => {
  let gravou = false
  on('clock.now', () => ({ value: 1_000_000 }))
  on('fs.exists', () => ({ value: false }))
  on('fs.write', () => {
    gravou = true
    return { value: undefined }
  })
  on('tool.call', () => ({ result: {} }))
  const r = await $.command.run({ ...COMANDO, command: 'seiva-broto' })
  expect(/instalar\.sh/.test(r.text ?? '')).toBe(true)
  await $.tool.call({ tool: 'Bash', command: 'ls' })
  expect(gravou).toBe(false)
})

test('só há Broto onde alguém vê a sessão', () => {
  expect(ondeRoda(['desktop'])).toBe('app')
  expect(ondeRoda(['terminal', 'desktop'])).toBe('terminal')
  expect(ondeRoda(['mobile'])).toBe('')
  expect(ondeRoda([])).toBe('')
  expect(ondeRoda([], 'claude-desktop')).toBe('app')
  expect(ondeRoda(['terminal'], 'claude-desktop')).toBe('terminal')
  expect(ondeRoda([], 'sdk-cli')).toBe('')
})

test('abre com o Claude, não insiste, respeita quem fechou e se despede no fim', async ($, on) => {
  let agora = 1_000_000
  let dispensado = false
  let telas: ('desktop' | 'mobile')[] = []
  const abriu: string[] = []
  const apagados: string[] = []
  const calma = async () => {
    for (let i = 0; i < 80; i++) await Promise.resolve()
  }
  on('clock.now', () => ({ value: agora }))
  on('clock.every', () => ({ value: undefined }))
  on('command.register', () => ({ value: { command: 'seiva-painel' } }))
  on('ui.open', () => ({ value: { isPlaced: true } }))
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  on('session.end', (_, e) => ({ sessionId: e.sessionId }))
  on('session.id', () => ({ value: 'abc-1' }))
  on('session.repo', () => ({ value: null }))
  on('session.root', () => ({ value: '/x' }))
  on('env.get', () => ({ value: undefined }))
  on('session.surfaces', () => ({ value: telas }))
  on('fs.exists', (_, e) => ({ value: e.path.endsWith('/dispensado') ? dispensado : e.path.startsWith('/mnt/c/') }))
  on('fs.stat', () => {
    throw new Error('não está aberto')
  })
  on('fs.write', (_, e) => {
    if (e.path.endsWith('/dispensado')) dispensado = true
    return { value: undefined }
  })
  on('fs.remove', (_, e) => {
    apagados.push(e.path)
    if (e.path.endsWith('/dispensado')) dispensado = false
    return { value: undefined }
  })
  on('process.run', (_, e) => {
    const linha = e.argv.join(' ')
    if (linha.includes('Start-Process')) abriu.push(linha.includes('--fechar') ? 'fechar' : 'abrir')
    return { value: { exitCode: 0, stdout: 'C:\\Users\\eu\\AppData\\Local\r\n', stderr: '', isStdoutTruncated: false, isStderrTruncated: false } }
  })
  on('tool.call', () => ({ result: {} }))
  const agir = async () => {
    await $.tool.call({ tool: 'Bash', command: 'ls' })
    await calma()
  }

  await $.session.start({ cwd: '/x', surface: null, isInteractive: false })
  await agir()
  expect(abriu).toEqual([]) // ninguém vendo a sessão
  telas = ['desktop']
  await agir()
  await agir()
  expect(abriu).toEqual(['abrir'])
  agora += 61_000
  await agir()
  expect(abriu).toEqual(['abrir', 'abrir'])
  await $.command.run({ ...COMANDO, command: 'seiva-broto', args: 'fechar' })
  agora += 61_000
  await agir()
  expect(abriu).toEqual(['abrir', 'abrir', 'fechar'])
  await $.command.run({ ...COMANDO, command: 'seiva-broto' })
  expect(abriu.at(-1)).toBe('abrir')
  await $.session.end({ reason: 'other', sessionId: 'abc-1', resume: { id: 'abc-1' } } as never)
  expect(apagados.at(-1)).toBe('/mnt/c/Users/eu/AppData/Local/Broto/estado/abc-1.json')
})

test('instalado com a sessão aberta, sem session.start, o plugin se liga e o Broto volta na mensagem', async ($, on) => {
  let agora = AGORA
  const abriu: string[] = []
  const gravados: string[] = []
  const calma = async () => {
    for (let i = 0; i < 400; i++) await Promise.resolve()
  }
  on('clock.now', () => ({ value: agora }))
  on('clock.every', () => ({ value: undefined }))
  on('command.register', () => ({ value: { command: 'seiva-painel' } }))
  on('session.id', () => ({ value: 'abc-2' }))
  on('session.repo', () => ({ value: null }))
  on('session.root', () => ({ value: '/x' }))
  on('env.get', () => ({ value: undefined }))
  on('session.surfaces', () => ({ value: ['desktop'] }))
  on('fs.exists', (_, e) => ({ value: !e.path.endsWith('/dispensado') && e.path.startsWith('/mnt/c/') }))
  on('fs.stat', () => {
    throw new Error('não está aberto')
  })
  on('fs.write', (_, e) => {
    gravados.push(e.path)
    return { value: undefined }
  })
  on('process.run', (_, e) => {
    if (e.argv.join(' ').includes('Start-Process')) abriu.push('abrir')
    return { value: { exitCode: 0, stdout: 'C:\\Users\\eu\\AppData\\Local\r\n', stderr: '', isStdoutTruncated: false, isStderrTruncated: false } }
  })
  on('prompt.submit', (_, e) => ({ text: e.text }))
  const falar = async () => {
    await $.prompt.submit({ text: 'oi' } as never)
    await calma()
  }
  await falar()
  expect(abriu).toEqual(['abrir'])
  expect(gravados.includes('/mnt/c/Users/eu/AppData/Local/Broto/estado/abc-2.json')).toBe(true)
  await falar()
  expect(abriu).toEqual(['abrir']) // uma tentativa por minuto
  agora += 61_000
  await falar()
  expect(abriu).toEqual(['abrir', 'abrir'])
})

// Fechar a janela do Claude não encerra a sessão, e reabrir não gera evento: só o relógio percebe.
for (const [nome, janela, aberto, procurou, esperado] of [
  ['janela reaberta: o Broto volta sozinho', 'sim', 60_000, 60_000, [1, 1]],
  ['janela ainda fechada: pergunta e não abre nada', 'nao', 60_000, 60_000, [1, 0]],
  ['Broto na tela: nem pergunta', 'sim', 3_000, 60_000, [0, 0]],
  ['outra sessão acabou de perguntar: não repete', 'sim', 60_000, 3_000, [0, 0]],
] as const) {
  test(nome, async ($, on) => {
    let sondas = 0
    let abriu = 0
    let ligou = false
    let soar: () => void = () => undefined
    const calma = async () => {
      for (let i = 0; i < 400; i++) await Promise.resolve()
    }
    on('clock.now', () => ({ value: AGORA }))
    // Só o relógio de 15 s anda, uma vez, e quando o teste manda.
    on('clock.every', async (_, e) => {
      await new Promise<void>(r => {
        if (e.ms === 15_000) soar = r
      })
      return { value: undefined }
    })
    on('command.register', () => ({ value: { command: 'seiva-painel' } }))
    on('ui.open', () => ({ value: { isPlaced: true } }))
    on('session.start', (_, e) => ({ cwd: e.cwd }))
    on('session.id', () => ({ value: 'abc-3' }))
    on('session.repo', () => ({ value: null }))
    on('session.root', () => ({ value: '/x' }))
    on('session.usage', () => ({ value: { startedAt: 0, context: { window: 200000 }, rateLimits: [] } }))
    on('env.get', () => ({ value: undefined }))
    on('session.surfaces', () => ({ value: ['desktop'] }))
    on('fs.exists', (_, e) => ({ value: !e.path.endsWith('/dispensado') && e.path.startsWith('/mnt/c/') }))
    // Ao abrir a sessão o Broto está na tela; os tempos do caso valem depois.
    on('fs.stat', (_, e) => ({ value: { mtimeMs: AGORA - (!ligou ? 0 : e.path.endsWith('/procurou') ? procurou : aberto) } }) as never)
    on('fs.write', () => ({ value: undefined }))
    on('process.run', (_, e) => {
      const linha = e.argv.join(' ')
      const sonda = linha.includes('sonda.cjs')
      if (sonda) sondas++
      if (linha.includes('Start-Process')) abriu++
      return { value: { exitCode: 0, stdout: sonda ? janela : 'C:\\Users\\eu\\AppData\\Local\r\n', stderr: '', isStdoutTruncated: false, isStderrTruncated: false } }
    })
    await $.session.start({ cwd: '/x', surface: 'desktop', isInteractive: true })
    await calma()
    expect([sondas, abriu]).toEqual([0, 0])
    ligou = true
    soar()
    for (let i = 0; i < 5; i++) await calma()
    expect([sondas, abriu]).toEqual([...esperado])
  })
}

test('a vida do Broto no painel: fase, dias, doença explicada e presentes', () => {
  const memoria = { fase: 1, jeito: 2, dias: 6, dia: 10, linhas: 13904, commits: 3, presentes: [2, 0, 1, 0, 0, 0, 0, 0] }
  const linhas = contarVida({ memoria, saude: 'resfriado', novidade: { tipo: '', em: 0 } })
  expect(linhas[0]).toBe('Criança · 13.904 linhas de código · cresce no próximo dia de uso')
  expect(linhas[1]).toBe('Jeito: palhaço · 6 dias juntos')
  expect(/três ações certas/.test(linhas[2] ?? '')).toBe(true)
  expect(linhas[3]).toBe('Presentes: folha ×2, pedrinha')
  expect(contarVida({ memoria: null, saude: 'bem', novidade: { tipo: '', em: 0 } })).toEqual([])
})

test('a sessão conta as linhas do projeto, guarda só números e nasce um bebê', async ($, on) => {
  const guardado: { key: string; value: unknown }[] = []
  on('clock.now', () => ({ value: AGORA }))
  on('clock.every', () => ({ value: undefined }))
  on('command.register', () => ({ value: { command: 'seiva-painel' } }))
  on('ui.open', () => ({ value: { isPlaced: true } }))
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  on('session.repo', () => ({ value: { root: '/home/eu/loja-secreta', remote: null, internal: false, name: null } }))
  on('session.usage', () => ({ value: { startedAt: 0, context: { window: 200000 }, rateLimits: [] } }))
  on('fs.exists', () => ({ value: false }))
  on('process.run', (_, e) => ({
    value: { exitCode: 0, stdout: e.argv.includes('grep') ? 'a.js\x0012000\nREADME.md\x00900\n' : '7\n', stderr: '', isStdoutTruncated: false, isStderrTruncated: false },
  }))
  on('store.get', () => ({ value: undefined, version: 0 }))
  on('store.set', (_, e) => {
    guardado.push({ key: e.key, value: e.value })
    return { value: { isSet: true, version: 1 } }
  })
  await $.session.start({ cwd: '/home/eu/loja-secreta', surface: 'desktop', isInteractive: true })
  for (let i = 0; i < 400 && !guardado.length; i++) await Promise.resolve()
  expect(guardado.length).toBe(1)
  expect(/loja|home/.test(guardado[0]?.key ?? 'loja')).toBe(false)
  const m = guardado[0]?.value as Record<string, unknown>
  expect([m.fase, m.linhas, m.commits]).toEqual([0, 12000, 7])
  expect(Object.values(m).flat().every(x => typeof x === 'number')).toBe(true)
})
