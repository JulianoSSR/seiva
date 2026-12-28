// Janela transparente por cima da área de trabalho, onde o Broto anda.
// Não recebe foco nem clique: tudo passa para o programa de baixo. Para reagir ao mouse,
// pergunta ao Windows onde está o ponteiro e se o botão esquerdo foi apertado. Do teclado,
// só com o Claude na frente, vê seis teclas e o ritmo (teclas.cjs), nunca as letras. Não
// olha a tela e não guarda nada disso.
//
// Só existe com o Claude aberto: sem ele, sai antes de criar a janela; se ele fechar, sai junto.
const { app, BrowserWindow, Menu, Tray, ipcMain, nativeImage, screen } = require('electron')
const fs = require('node:fs')
const path = require('node:path')
const { criarOlheiro } = require('./claude-aberto.cjs')
const { criarTeclas } = require('./teclas.cjs')
const { juntar, lerPasta, podeFicar } = require('./estado.cjs')

const CASA = path.join(__dirname, '..')
const PASTA = path.join(CASA, 'estado')
const AJUSTES = path.join(CASA, 'ajustes.json')
/** Enquanto existe e é recente, o plugin sabe que o Broto está na tela. */
const ABERTO = path.join(CASA, 'aberto')
/** Existe quando a pessoa fechou o Broto: o plugin não o abre de novo sozinho. */
const DISPENSADO = path.join(CASA, 'dispensado')
const captura = process.argv.find(a => a.startsWith('--captura='))?.slice(10)

let ajuste = { som: true, tamanho: 3, teclas: true }
try {
  ajuste = { ...ajuste, ...JSON.parse(fs.readFileSync(AJUSTES, 'utf8')) }
} catch {
  // Primeira vez: fica o padrão.
}

app.commandLine.appendSwitch('autoplay-policy', 'no-user-gesture-required')
if (process.platform === 'win32') app.setAppUserModelId('seiva.broto')

if (!app.requestSingleInstanceLock() || process.argv.includes('--fechar')) app.quit()
else {
  let janela
  let bandeja
  let saindo = false
  const relogios = []

  /** Relógio que para antes de a janela sumir: depois disso, qualquer uso dela dá erro. */
  const repetir = (fazer, ms) => relogios.push(setInterval(() => saindo || fazer(), ms))

  /** Toda saída passa por aqui: Claude fechado, menu, --fechar ou janela encerrada pelo Windows. */
  function parar() {
    if (saindo) return
    saindo = true
    relogios.forEach(clearInterval)
    fs.rmSync(ABERTO, { force: true })
    // Se o Electron demorar a sair, encerra à força: Broto preso impede o próximo de abrir.
    setTimeout(() => app.exit(0), 2000)
  }
  app.on('before-quit', parar)

  app.on('second-instance', (_, argv) => {
    if (argv.includes('--fechar')) app.quit()
  })

  const mandar = (canal, dado) => {
    if (janela && !janela.isDestroyed()) janela.webContents.send(canal, dado)
  }

  const ajustar = () => {
    if (saindo) return
    const d = screen.getPrimaryDisplay()
    janela.setBounds(d.bounds)
    // O chão é o alto da barra de tarefas.
    const chao = d.workArea.y + d.workArea.height - d.bounds.y
    mandar('ajuste', { ...ajuste, chao, escala: d.scaleFactor })
  }

  const mudar = novo => {
    ajuste = { ...ajuste, ...novo }
    fs.writeFileSync(AJUSTES, JSON.stringify(ajuste))
    ajustar()
  }

  function abrir() {
    const d = screen.getPrimaryDisplay()
    janela = new BrowserWindow({
      ...d.bounds,
      transparent: true,
      frame: false,
      resizable: false,
      movable: false,
      focusable: false,
      skipTaskbar: true,
      hasShadow: false,
      show: false,
      title: 'Broto',
      webPreferences: { preload: path.join(__dirname, 'ponte.cjs'), contextIsolation: true, sandbox: true, backgroundThrottling: false },
    })
    janela.on('closed', parar)
    janela.setIgnoreMouseEvents(true)
    janela.setAlwaysOnTop(true, 'screen-saver')
    janela.webContents.setWindowOpenHandler(() => ({ action: 'deny' }))
    janela.webContents.on('will-navigate', e => e.preventDefault())
    janela.loadFile('index.html')
    janela.once('ready-to-show', () => janela.showInactive())
    ipcMain.on('pronto', () => {
      ajustar()
      mandar('estado', { humor: 'ocioso', subagentes: 0, golpes: 0, agindo: false, fase: 0, jeito: 0, saude: 'bem', novidade: null })
    })
    screen.on('display-metrics-changed', ajustar)
  }

  function ouvirPessoa() {
    if (process.platform !== 'win32') return
    const GetAsyncKeyState = require('koffi').load('user32.dll').func('short __stdcall GetAsyncKeyState(int vKey)')
    const BOTAO_ESQUERDO = 1
    const teclas = criarTeclas()
    let antes = true
    let p = screen.getCursorScreenPoint()
    let enviado = ''
    let frente = null
    let volta = 0
    repetir(() => {
      p = screen.getCursorScreenPoint()
      const b = janela.getBounds()
      const v = GetAsyncKeyState(BOTAO_ESQUERDO)
      const agora = (v & 0x8000) !== 0
      // O bit baixo pega o clique rápido que coube entre duas perguntas.
      if ((agora || v & 1) && !antes) {
        if (p.x >= b.x && p.y >= b.y && p.x < b.x + b.width && p.y < b.y + b.height) mandar('clique', { x: p.x - b.x, y: p.y - b.y })
      }
      antes = agora
      // O ponteiro vai a cada 60 ms, e só quando mudou de lugar.
      if (volta % 4 === 0 && enviado !== p.x + ',' + p.y) {
        enviado = p.x + ',' + p.y
        mandar('ponteiro', { x: p.x - b.x, y: p.y - b.y })
      }
      if (volta % 10 === 0) {
        const f = olheiro.frente()
        const chave = JSON.stringify(f)
        if (chave !== JSON.stringify(frente)) {
          const d = f && screen.screenToDipRect(null, f)
          mandar('janela', d && { x: d.x - b.x, y: d.y - b.y, largura: d.width })
        }
        frente = f
      }
      volta++
      if (frente && ajuste.teclas) for (const tipo of teclas.olhar(Date.now(), p, agora)) mandar('tecla', tipo)
      else teclas.esquecer()
    }, 15)
  }

  const olheiro = process.platform === 'win32' ? criarOlheiro() : { aberto: () => true, frente: () => null }
  const claudeAberto = () => podeFicar(lerPasta(PASTA, Date.now()), olheiro.aberto)

  /** Espera o primeiro sinal do plugin por três segundos. */
  async function esperarClaude() {
    fs.mkdirSync(PASTA, { recursive: true })
    for (let i = 0; i < 10; i++) {
      if (claudeAberto()) return true
      await new Promise(r => setTimeout(r, 300))
    }
    return false
  }

  function acompanharClaude() {
    let volta = 0
    let faltas = 0
    repetir(() => {
      faltas = claudeAberto() ? 0 : faltas + 1
      // Uma falta só pode ser o arquivo no meio da gravação.
      if (faltas === 1) return
      if (faltas > 1) {
        // Some da tela na hora; o resto do programa termina em seguida.
        janela.hide()
        app.quit()
      } else if (volta++ % 5 === 0) fs.writeFileSync(ABERTO, '')
    }, 1000)
  }

  function ouvirAgentes() {
    const vistos = new Map()
    let ultimo = ''
    repetir(() => {
      const r = juntar(lerPasta(PASTA, Date.now()), vistos, Date.now())
      const chave = JSON.stringify({ ...r, golpes: 0 })
      if (r.golpes > 0 || chave !== ultimo) mandar('estado', r)
      ultimo = chave
    }, 200)
  }

  function porBandeja() {
    bandeja = new Tray(nativeImage.createFromPath(path.join(__dirname, 'icone.png')))
    bandeja.setToolTip('Broto da Seiva')
    const montar = () =>
      bandeja.setContextMenu(
        Menu.buildFromTemplate([
          { label: 'Reagir às teclas', type: 'checkbox', checked: ajuste.teclas, click: i => mudar({ teclas: i.checked }) },
          { label: 'Som do chicote', type: 'checkbox', checked: ajuste.som, click: i => mudar({ som: i.checked }) },
          {
            label: 'Tamanho',
            submenu: [
              [2, 'Pequeno'],
              [3, 'Médio'],
              [4, 'Grande'],
            ].map(([n, label]) => ({ label, type: 'radio', checked: ajuste.tamanho === n, click: () => mudar({ tamanho: n }) })),
          },
          {
            label: 'Mostrar o Broto',
            type: 'checkbox',
            checked: true,
            click: i => (i.checked ? janela.showInactive() : janela.hide()),
          },
          { type: 'separator' },
          {
            label: 'Fechar',
            click: () => {
              fs.writeFileSync(DISPENSADO, '')
              app.quit()
            },
          },
        ]),
      )
    montar()
  }

  // Só para conferir o desenho: simula agentes, teclas e cliques e grava a própria janela.
  async function capturar(pasta) {
    const espera = ms => new Promise(r => setTimeout(r, ms))
    const foto = async nome => {
      const url = await janela.webContents.executeJavaScript("document.getElementById('tela').toDataURL()")
      fs.writeFileSync(path.join(pasta, nome + '.png'), Buffer.from(url.split(',')[1], 'base64'))
    }
    fs.mkdirSync(pasta, { recursive: true })
    janela.webContents.on('console-message', e => fs.appendFileSync(path.join(pasta, 'log.txt'), e.message + '\n'))
    fs.writeFileSync(path.join(pasta, 'log.txt'), JSON.stringify({ visivel: janela.isVisible(), area: janela.getBounds(), escala: screen.getPrimaryDisplay().scaleFactor }) + '\n')
    const base = { humor: 'ocioso', subagentes: 0, golpes: 0, agindo: false, fase: 0, jeito: 0, saude: 'bem', novidade: null }
    const js = c => janela.webContents.executeJavaScript(c)
    const onde = () => js('window.brotoAqui()')
    await espera(1500)
    mandar('ponteiro', { x: 1500, y: 20 })
    for (let fase = 0; fase < 5; fase++) {
      mandar('estado', { ...base, fase })
      await espera(1400)
      await foto('fase-' + fase)
    }
    for (const t of ['cima', 'baixo', 'esquerda', 'direita', 'enter']) {
      mandar('tecla', t)
      await espera(150)
      await foto('tecla-' + t)
      await espera(1000)
    }
    for (const [tipo, vezes] of [['outra', 18], ['apaga', 10]]) {
      for (let i = 0; i < vezes; i++) mandar('tecla', tipo)
      await espera(200)
      await foto('tecla-' + tipo)
      await espera(1800)
    }
    // Sem agente, clicar longe e clicar nele não pode soltar o chicote.
    mandar('clique', { x: 30, y: 30 })
    await espera(170)
    await foto('clique-longe')
    for (let i = 0; i < 4; i++) {
      mandar('clique', await onde())
      await espera(170)
      await foto('clique-nele-' + i)
      await espera(2700)
    }
    for (let i = 0; i < 3; i++) mandar('clique', await onde())
    await espera(200)
    await foto('clique-pegou')
    await espera(2200)
    const semAgente = await js('window.brotoAqui().golpesDados')
    for (const saude of ['resfriado', 'cansado', 'cheio']) {
      mandar('estado', { ...base, fase: 3, saude })
      await espera(2500)
      await foto('saude-' + saude)
    }
    mandar('estado', { ...base, fase: 3, novidade: { tipo: 'presente-flor', id: 'p' } })
    await espera(1500)
    await foto('novidade-presente')
    await espera(3000)
    mandar('estado', { ...base, fase: 3, humor: 'trabalhando', agindo: true, golpes: 1, subagentes: 3 })
    await espera(700)
    await foto('agente-trabalhando')
    await espera(4000)
    const comAgente = await js('window.brotoAqui().golpesDados')
    fs.appendFileSync(path.join(pasta, 'log.txt'), JSON.stringify({ semAgente, comAgente }) + '\n')
    for (const humor of ['esperando', 'terminou', 'erro', 'interrompido', 'dormindo']) {
      mandar('estado', { ...base, fase: 3, humor })
      await espera(1800)
      await foto('humor-' + humor)
    }
    app.quit()
  }

  app.whenReady().then(async () => {
    if (captura) {
      abrir()
      await capturar(captura)
    } else if (!(await esperarClaude())) app.quit()
    else {
      abrir()
      acompanharClaude()
      porBandeja()
      ouvirPessoa()
      ouvirAgentes()
    }
  })
  app.on('window-all-closed', () => app.quit())
}
