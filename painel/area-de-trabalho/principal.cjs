// Janela transparente por cima da área de trabalho, onde o Broto anda.
// Não recebe foco nem clique: tudo passa para o programa de baixo. Para saber onde a
// pessoa clicou, pergunta ao Windows se o botão esquerdo do mouse foi apertado e onde
// está o ponteiro. Não lê teclado, não olha a tela e não guarda os cliques.
//
// Só existe com o Claude aberto: sem ele, sai antes de criar a janela; se ele fechar, sai junto.
const { app, BrowserWindow, Menu, Tray, ipcMain, nativeImage, screen } = require('electron')
const fs = require('node:fs')
const path = require('node:path')
const { criarOlheiro } = require('./claude-aberto.cjs')
const { juntar, lerPasta, podeFicar } = require('./estado.cjs')

const CASA = path.join(__dirname, '..')
const PASTA = path.join(CASA, 'estado')
const AJUSTES = path.join(CASA, 'ajustes.json')
/** Enquanto existe e é recente, o plugin sabe que o Broto está na tela. */
const ABERTO = path.join(CASA, 'aberto')
/** Existe quando a pessoa fechou o Broto: o plugin não o abre de novo sozinho. */
const DISPENSADO = path.join(CASA, 'dispensado')
const captura = process.argv.find(a => a.startsWith('--captura='))?.slice(10)

let ajuste = { som: true, tamanho: 3 }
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

  app.on('second-instance', (_, argv) => {
    if (argv.includes('--fechar')) app.quit()
  })

  const mandar = (canal, dado) => {
    if (janela && !janela.isDestroyed()) janela.webContents.send(canal, dado)
  }

  const ajustar = () => {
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
    janela.setIgnoreMouseEvents(true)
    janela.setAlwaysOnTop(true, 'screen-saver')
    janela.webContents.setWindowOpenHandler(() => ({ action: 'deny' }))
    janela.webContents.on('will-navigate', e => e.preventDefault())
    janela.loadFile('index.html')
    janela.once('ready-to-show', () => janela.showInactive())
    ipcMain.on('pronto', () => {
      ajustar()
      mandar('estado', { humor: 'ocioso', subagentes: 0, golpes: 0 })
    })
    screen.on('display-metrics-changed', ajustar)
  }

  function ouvirMouse() {
    if (process.platform !== 'win32') return
    const GetAsyncKeyState = require('koffi').load('user32.dll').func('short __stdcall GetAsyncKeyState(int vKey)')
    const BOTAO_ESQUERDO = 1
    let antes = true
    setInterval(() => {
      const v = GetAsyncKeyState(BOTAO_ESQUERDO)
      const agora = (v & 0x8000) !== 0
      // O bit baixo pega o clique rápido que coube entre duas perguntas.
      if ((agora || v & 1) && !antes) {
        const p = screen.getCursorScreenPoint()
        const b = janela.getBounds()
        if (p.x >= b.x && p.y >= b.y && p.x < b.x + b.width && p.y < b.y + b.height) mandar('clique', { x: p.x - b.x, y: p.y - b.y })
      }
      antes = agora
    }, 15)
  }

  const temJanela = process.platform === 'win32' ? criarOlheiro() : () => true
  const claudeAberto = () => podeFicar(lerPasta(PASTA, Date.now()), temJanela)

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
    setInterval(() => {
      faltas = claudeAberto() ? 0 : faltas + 1
      // Uma falta só pode ser o arquivo no meio da gravação.
      if (faltas === 1) return
      if (faltas > 1) {
        // Some da tela na hora; o resto do programa termina em seguida.
        janela.hide()
        app.quit()
      } else if (volta++ % 5 === 0) fs.writeFileSync(ABERTO, '')
    }, 1000)
    app.on('will-quit', () => fs.rmSync(ABERTO, { force: true }))
  }

  function ouvirAgentes() {
    const vistos = new Map()
    let ultimo = ''
    setInterval(() => {
      const r = juntar(lerPasta(PASTA, Date.now()), vistos, Date.now())
      const chave = r.humor + r.subagentes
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

  // Só para conferir o desenho: simula agentes e cliques e grava a própria janela.
  async function capturar(pasta) {
    const espera = ms => new Promise(r => setTimeout(r, ms))
    const foto = async nome => {
      const url = await janela.webContents.executeJavaScript("document.getElementById('tela').toDataURL()")
      fs.writeFileSync(path.join(pasta, nome + '.png'), Buffer.from(url.split(',')[1], 'base64'))
    }
    fs.mkdirSync(pasta, { recursive: true })
    janela.webContents.on('console-message', e => fs.appendFileSync(path.join(pasta, 'log.txt'), e.message + '\n'))
    fs.writeFileSync(path.join(pasta, 'log.txt'), JSON.stringify({ visivel: janela.isVisible(), area: janela.getBounds(), escala: screen.getPrimaryDisplay().scaleFactor }) + '\n')
    await espera(2500)
    await foto('0-solto')
    mandar('clique', { x: 1200, y: 300 })
    await espera(260)
    await foto('1-chicotada')
    await espera(900)
    await foto('2-indo')
    await espera(1500)
    await foto('3-perto')
    for (const [i, humor] of ['trabalhando', 'esperando', 'terminou', 'erro', 'interrompido', 'dormindo'].entries()) {
      mandar('estado', { humor, subagentes: humor === 'trabalhando' ? 3 : 0, golpes: humor === 'trabalhando' ? 1 : 0 })
      await espera(humor === 'trabalhando' ? 280 : 1800)
      await foto(4 + i + '-' + humor)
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
      ouvirMouse()
      ouvirAgentes()
    }
  })
  app.on('window-all-closed', () => app.quit())
}
