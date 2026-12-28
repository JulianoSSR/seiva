// O jogo: física, decisões do Broto e tudo que aparece na tela. Desenha numa grade de
// pontos grandes (a tela dividida pelo tamanho escolhido), ampliada em blocos exatos.
import { ACOES, LADO, PE_X, PE_Y, desenhar } from './sprite.js'
import { DESVIOS, FASES, GOSTOS, JEITOS, PASSATEMPOS, criarSacola, criarTeclado, olharPara, podeChicotear } from './regras.js'

const tela = document.getElementById('tela')
const c = tela.getContext('2d')
const boneco = document.createElement('canvas')
boneco.width = boneco.height = LADO
const cb = boneco.getContext('2d')

const G = 900
const ANDAR = 42
const CORRER = 125
/** Tempos da chicotada, em segundos: arma, acerta, segura, recolhe. */
const ARMA = 0.13
const ACERTA = 0.2
const SOLTA = 0.36
const FIM = 0.56
/** Altura do boneco em cada fase, do chão à ponta da cabeça. */
const ALTURAS = [36, 46, 55, 60, 60]
/** Cliques nele em pouco tempo até ele se deixar pegar. */
const PEGOU = 3
/** Trabalhando sem ação nova, ele repete a chicotada neste intervalo. */
const RITMO = 1.5

let W = 640
let H = 360
let CHAO = 340
let E = 3
let escala = 1
let som = true

const rnd = (a, b) => a + Math.random() * (b - a)
const limitar = (v, a, b) => Math.max(a, Math.min(b, v))

const b = {
  x: 120, y: 0, vx: 0, vy: 0, lado: 1, noChao: false, acao: 'cair', q: 0,
  humor: 'ocioso', desde: 0, plat: null, rota: [], pausa: 1, corre: false,
}
let subagentes = 0
let golpes = 0
let chicote = null
let desdeGolpe = 0
let congela = 0
let treme = 0
let agindo = false
let golpesDados = 0
/** Fase, jeito e saúde do projeto em uso. */
let fase = 0
let jeito = ''
let saude = 'bem'
/** Crescendo: pisca entre a fase velha e a nova. */
let muda = null
/** Reação em curso: { acao, t, dura, mimo, toa }. `toa` é passatempo: qualquer coisa interrompe. */
let reacao = null
let novidade = null
let vistas = new Set()
let mimo = ''
let ponteiro = null
let paradoHa = 0
let veloz = 0
let olharTecla = null
let calmaHa = 0
let cliques = []
let janela = null
let espirra = 6
const teclado = criarTeclado()
const desvio = criarSacola(DESVIOS)
let passatempo = criarSacola(PASSATEMPOS)
let plataformas = []
let pontos = []
let letreiros = []
let rastro = []
let T = 0

// ---------------------------------------------------------------- som 8 bits
let audio
function estalo() {
  if (!som) return
  audio ??= new AudioContext()
  const t = audio.currentTime
  const vol = 0.22
  const tom = (tipo, f0, f1, ini, dur, v) => {
    const o = audio.createOscillator()
    const g = audio.createGain()
    o.type = tipo
    o.frequency.setValueAtTime(f0, t + ini)
    o.frequency.exponentialRampToValueAtTime(f1, t + ini + dur)
    g.gain.setValueAtTime(v, t + ini)
    g.gain.exponentialRampToValueAtTime(0.001, t + ini + dur)
    o.connect(g).connect(audio.destination)
    o.start(t + ini)
    o.stop(t + ini + dur)
  }
  // Ruído em degraus, como o canal de ruído dos consoles antigos.
  const n = Math.floor(audio.sampleRate * 0.12)
  const buf = audio.createBuffer(1, n, audio.sampleRate)
  const d = buf.getChannelData(0)
  let v = 0
  for (let i = 0; i < n; i++) {
    if (i % 5 === 0) v = Math.random() < 0.5 ? -1 : 1
    d[i] = v * Math.pow(1 - i / n, 3)
  }
  const r = audio.createBufferSource()
  const g = audio.createGain()
  r.buffer = buf
  g.gain.value = vol
  r.connect(g).connect(audio.destination)
  r.start(t)
  tom('square', 1500, 180, 0, 0.09, vol * 0.7)
  tom('square', 620, 930, 0.07, 0.07, vol * 0.35)
}

// ---------------------------------------------------------------- caminho e física
/** Monta o caminho até um ponto: correr pelo chão ou subir por plataformas. */
function irPara(x, y, corre) {
  x = limitar(x, 24, W - 24)
  y = limitar(y, 70, CHAO)
  for (const p of b.rota) if (p.plat) p.plat.some = true
  b.rota = []
  b.corre = corre
  const alto = CHAO - y > 26
  if (!alto) {
    if (b.plat) b.rota.push({ tipo: 'salto', x: limitar(b.x + Math.sign(x - b.x || 1) * 40, 24, W - 24), y: CHAO })
    b.rota.push({ tipo: 'anda', x })
    return
  }
  let ax = b.x
  let ay = b.y
  // Do chão, primeiro chega perto; depois sobe em saltos curtos.
  const perto = x + (ax < x ? -1 : 1) * Math.min(Math.abs(x - ax), (CHAO - y) * 0.7)
  if (!b.plat && Math.abs(perto - ax) > 12) {
    b.rota.push({ tipo: 'anda', x: perto })
    ax = perto
  }
  const n = Math.max(1, Math.ceil(Math.max(Math.abs(y - ay) / 82, Math.abs(x - ax) / 105)))
  for (let i = 1; i <= n; i++) {
    const zig = i < n ? (i % 2 ? 16 : -16) : 0
    b.rota.push({ tipo: 'salto', x: limitar(ax + ((x - ax) * i) / n + zig, 24, W - 24), y: ay + ((y - ay) * i) / n, cria: true })
  }
}

function saltar(p) {
  const alto = Math.max(b.y - p.y, 0) + 26
  const sobe = Math.sqrt((2 * alto) / G)
  const desce = Math.sqrt((2 * Math.max(alto + p.y - b.y, 1)) / G)
  b.vy = -G * sobe
  b.vx = (p.x - b.x) / (sobe + desce)
  if (Math.abs(b.vx) > 4) b.lado = Math.sign(b.vx)
  b.noChao = false
  b.destino = p
  if (b.plat) b.plat.some = true
  b.plat = null
  if (p.cria) {
    p.plat = { x: Math.round(p.x), y: Math.round(p.y), idade: 0, some: false, fim: 0 }
    plataformas.push(p.plat)
  }
  poeira(b.x, b.y, 3)
}

function pousar(y, plat) {
  b.y = y
  b.vy = b.vx = 0
  b.noChao = true
  b.plat = plat
  b.destino = null
  b.amassa = 0.09
  poeira(b.x, y, 4)
}

function poeira(x, y, n) {
  for (let i = 0; i < n; i++) pontos.push({ tipo: 'po', x: x + rnd(-7, 7), y: y - 1, vx: rnd(-26, 26), vy: rnd(-22, -4), vida: rnd(0.25, 0.45), t: 0 })
}

// ---------------------------------------------------------------- chicote
function chicotear(x, y) {
  chicote = { x, y, t: 0, bateu: false }
  golpesDados++
  b.lado = x < b.x ? -1 : 1
  desdeGolpe = 0
}

function impacto() {
  const { x, y } = chicote
  estalo()
  congela = 0.05
  treme = 0.12
  letreiros.push({ x: limitar(x + 13, 4, W - 34), y: limitar(y - 14, 12, H - 6), t: 0 })
  pontos.push({ tipo: 'estrela', x, y, vx: 0, vy: 0, vida: 0.26, t: 0 })
  for (let i = 0; i < 9; i++) {
    const a = rnd(0, Math.PI * 2)
    pontos.push({ tipo: 'faisca', x, y, vx: Math.cos(a) * rnd(50, 130), vy: Math.sin(a) * rnd(50, 130) - 40, vida: rnd(0.25, 0.5), t: 0, cor: ['#fff', '#ffe45c', '#ff9a2e'][i % 3] })
  }
}

// ---------------------------------------------------------------- reações
function reagir(acao, dura, extra = {}) {
  reacao = { acao, t: 0, dura, ...extra }
  calmaHa = 0
}

const parar = () => {
  if (b.noChao && b.plat === null) b.rota = []
}

/** Clicaram nele: tenta escapar de um jeito diferente a cada vez. */
function desviar(x) {
  cliques = [...cliques.filter(t => T - t < 2.5), T]
  parar()
  if (cliques.length >= PEGOU) {
    cliques = []
    return reagir('erro', 1.8)
  }
  const qual = desvio()
  // Foge para o lado oposto ao clique; na beirada, passa por baixo dele.
  let para = x < b.x ? 1 : -1
  if (b.x + para * 90 < 24 || b.x + para * 90 > W - 24) para = -para
  b.lado = qual === 'fugir' ? para : x < b.x ? -1 : 1
  if (qual === 'abaixar') reagir('abaixar', 0.8)
  else if (qual === 'inclinar') reagir('inclinar', 0.8)
  else if (qual === 'fugir') {
    irPara(b.x + para * rnd(90, 150), CHAO, true)
    reagir('fugir', 1.1, { anda: true })
  } else if (b.noChao) {
    b.rota = []
    saltar({ x: limitar(b.x + para * 45, 24, W - 24), y: CHAO })
    reagir('susto', 0.6, { anda: true })
  }
}

const FESTAS = { nasceu: 'contente', voltou: 'carinho', commit: 'vencer', cresceu: 'vencer' }
/** Mostra a novidade quando está livre: não corta chicotada nem pedido à pessoa. */
function festejar() {
  if (!novidade || (reacao && !reacao.toa) || chicote || !b.noChao || b.humor === 'esperando') return
  const tipo = novidade
  novidade = null
  parar()
  if (tipo.startsWith('presente-')) reagir('presente', 4, { mimo: tipo.slice(9) })
  else reagir(FESTAS[tipo] ?? 'contente', 2.5)
  if (tipo !== 'commit') return
  for (let i = 0; i < 12; i++) pontos.push({ tipo: 'faisca', x: b.x, y: b.y - 50, vx: rnd(-90, 90), vy: rnd(-140, -30), vida: rnd(0.4, 0.8), t: 0, cor: ['#8fdc55', '#ffd23f', '#ff9ac0'][i % 3] })
}

/** O que ele inventa quando ninguém precisa dele, sorteado conforme o jeito. */
function brincar() {
  switch (passatempo()) {
    case 'passear': return irPara(rnd(30, W - 30), CHAO, false)
    case 'correr': return irPara(rnd(30, W - 30), CHAO, true)
    case 'plataforma': return irPara(rnd(40, W - 40), rnd(H * 0.22, CHAO - 50), false)
    case 'espiar': {
      // Vai até a borda da tela e olha para fora.
      irPara(b.x < W / 2 ? 24 : W - 24, CHAO, false)
      b.rota.push({ tipo: 'faz', acao: 'espiar', dura: 3 })
      return
    }
    case 'janela': {
      // Senta no alto da janela do Claude, se houver espaço em cima dela.
      if (!janela || janela.y < 70 || janela.y > CHAO - 40) return irPara(rnd(30, W - 30), CHAO, false)
      irPara(rnd(janela.x + 30, janela.x + janela.largura - 30), janela.y, false)
      b.rota.push({ tipo: 'faz', acao: 'espiar', dura: 6 })
      return
    }
    case 'dancar': return reagir('dancar', 3, { toa: true })
    case 'malabar': return reagir('malabar', 3.5, { toa: true })
    case 'cochilar': return reagir('dormir', 6, { toa: true })
  }
}

/** Para onde os olhos vão: a seta apertada vence o ponteiro. */
function olhar() {
  if (olharTecla && T < olharTecla.ate) return olharTecla.para
  if (!ponteiro) return undefined
  const [x, y] = olharPara(ponteiro.x - b.x, ponteiro.y - (b.y - ALTURAS[fase] * 0.62))
  return [x * b.lado, y]
}

/** Carinho com o ponteiro parado nele, susto quando passa voando. */
const emCima = p => Math.abs(p.x - b.x) < 9 + 9 * (ALTURAS[fase] / 60) && p.y < b.y + 3 && p.y > b.y - ALTURAS[fase] - 8
function sentirPonteiro(dt) {
  paradoHa += dt
  veloz = Math.max(0, veloz - dt * 4000)
  if (!ponteiro || (reacao && !reacao.toa) || chicote || !b.noChao || b.humor === 'esperando') return
  if (emCima(ponteiro) && paradoHa > 0.7 && !ponteiro.acariciou) {
    ponteiro.acariciou = true
    parar()
    reagir('carinho', 2.5)
  }
}

// ---------------------------------------------------------------- decisões
function decidir(dt) {
  const h = b.humor
  if (muda) return
  const parado = h === 'esperando' || h === 'interrompido' || h === 'dormindo' || ((h === 'terminou' || h === 'erro') && b.desde < 4)
  if (chicote || !b.noChao || b.amassa > 0) return
  const pode = podeChicotear({ agindo, humor: h })
  if (!pode && golpes > 0 && desdeGolpe > 1) golpes = 0
  // A ação que coube entre duas leituras também vale a dela.
  if ((golpes > 0 && h !== 'esperando') || (pode && desdeGolpe > RITMO)) {
    reacao = null
    golpes = Math.max(0, golpes - 1)
    const alto = Math.random()
    const lado = b.x < 80 ? 1 : b.x > W - 80 ? -1 : b.lado
    chicotear(b.x + lado * rnd(52, 70), b.y - 12 - alto * 46)
    return
  }
  if (reacao && !reacao.anda) {
    b.vx = 0
    return
  }
  if (b.rota.length) {
    const p = b.rota[0]
    if (p.tipo === 'faz') {
      b.rota.shift()
      b.vx = 0
      reagir(p.acao, p.dura, { toa: true })
      return
    }
    if (p.tipo === 'salto') {
      b.rota.shift()
      saltar(p)
      return
    }
    const falta = p.x - b.x
    const v = (b.corre ? CORRER : ANDAR) * (0.7 + 0.075 * fase) * (saude === 'bem' ? 1 : 0.6)
    if (Math.abs(falta) <= v * dt) {
      b.x = p.x
      b.vx = 0
      b.rota.shift()
      b.pausa = b.corre ? 1.2 : rnd(0.6, 2.4)
    } else {
      b.lado = Math.sign(falta)
      b.vx = b.lado * v
      b.x += b.vx * dt
      // Andar para fora da plataforma é cair.
      if (b.plat && Math.abs(b.x - b.plat.x) > 20) {
        b.plat.some = true
        b.plat = null
        b.noChao = false
        b.vy = 0
      }
    }
    return
  }
  b.vx = 0
  if (parado) return
  b.pausa -= dt
  if (b.pausa <= 0) {
    // Doente ou cansado, descansa entre um passeio curto e outro.
    if (saude !== 'bem') irPara(b.x + rnd(-60, 60), CHAO, false)
    else brincar()
    b.pausa = saude === 'bem' ? rnd(0.8, 2.6) : rnd(8, 14)
  }
}

function acaoAtual() {
  if (chicote) return chicote.t < ARMA ? 'armar' : 'bater'
  if (reacao && (b.noChao || reacao.acao !== 'fugir') && ACOES[reacao.acao]) return reacao.acao
  if (!b.noChao) return b.vy < 0 ? 'subir' : 'cair'
  if (b.amassa > 0) return 'pousar'
  if (Math.abs(b.vx) > 1) return b.corre ? 'correr' : 'andar'
  switch (b.humor) {
    case 'esperando': return 'esperar'
    case 'interrompido': return 'sentar'
    case 'dormindo': return 'dormir'
    case 'terminou': return b.desde < 4 ? 'vencer' : descanso()
    case 'erro': return b.desde < 4 ? 'erro' : saude === 'bem' ? 'pensar' : saude
    case 'pensando': case 'compactando': return 'pensar'
    case 'trabalhando': return 'parado'
    default: return descanso()
  }
}

/** Parado e sem ninguém mexendo há um minuto e meio, cochila. */
const descanso = () => (saude !== 'bem' ? saude : calmaHa > 90 && !b.rota.length ? 'dormir' : 'parado')

function passo(dt) {
  T += dt
  b.desde += dt
  desdeGolpe += dt
  calmaHa += dt
  if (reacao && (reacao.t += dt) > reacao.dura) reacao = null
  if (muda && (muda.t += dt) > 2) {
    muda = null
    reagir('vencer', 2)
  }
  sentirPonteiro(dt)
  festejar()
  if (saude === 'resfriado' && b.noChao && (espirra -= dt) < 0) {
    espirra = rnd(5, 11)
    for (let i = 0; i < 6; i++) pontos.push({ tipo: 'po', x: b.x + b.lado * 12, y: b.y - ALTURAS[fase] * 0.5, vx: b.lado * rnd(20, 70), vy: rnd(-15, 15), vida: rnd(0.25, 0.5), t: 0 })
  }
  if (congela > 0) {
    congela -= dt
    return
  }
  treme = Math.max(0, treme - dt)
  b.amassa = Math.max(0, (b.amassa || 0) - dt)

  if (chicote) {
    chicote.t += dt
    if (!chicote.bateu && chicote.t >= ACERTA) {
      chicote.bateu = true
      impacto()
    }
    if (chicote.t >= FIM) {
      chicote = null
    }
  }
  // Fica suspenso no ar enquanto chicoteia, como em jogo de plataforma.
  if (!b.noChao && !chicote) {
    b.vy = Math.min(b.vy + G * dt, 520)
    b.x = limitar(b.x + b.vx * dt, 14, W - 14)
    b.y += b.vy * dt
    const d = b.destino
    if (b.vy > 0 && d && b.y >= d.y) {
      b.x = d.x
      pousar(d.y, d.plat ?? null)
    } else if (b.y >= CHAO) pousar(CHAO, null)
  }
  decidir(dt)
  if (b.noChao && b.corre && Math.abs(b.vx) > 1 && Math.random() < dt * 9) poeira(b.x - b.lado * 8, b.y, 1)

  for (const p of plataformas) {
    p.idade += dt
    if (p.some) p.fim += dt
  }
  plataformas = plataformas.filter(p => p.fim < 0.5)
  for (const p of pontos) {
    p.t += dt
    p.x += p.vx * dt
    p.y += p.vy * dt
    if (p.tipo === 'faisca') p.vy += 260 * dt
  }
  pontos = pontos.filter(p => p.t < p.vida)
  for (const l of letreiros) l.t += dt
  letreiros = letreiros.filter(l => l.t < 0.75)
  rastro.unshift({ x: b.x, y: b.y, lado: b.lado })
  rastro.length = Math.min(rastro.length, 90)
}

// ---------------------------------------------------------------- desenho
const ponto = (x, y, w, h, cor) => {
  c.fillStyle = cor
  c.fillRect(Math.round(x), Math.round(y), w, h)
}
const PRETO = '#1d0f1c'

/** Desenho por letras: cada letra é uma cor. */
function carimbo(x, y, linhas, cores) {
  x = Math.round(x)
  y = Math.round(y)
  linhas.forEach((l, j) => {
    for (let i = 0; i < l.length; i++) {
      const cor = cores[l[i]]
      if (!cor) continue
      c.fillStyle = cor
      c.fillRect(x + i, y + j, 1, 1)
    }
  })
}

const TA = [
  '...................##.....',
  '..................#oo#....',
  '.########.....####oo#.###.',
  '#oooooooo#...#aaa#o#.#ooo#',
  '#aaaaaaaa#..#aaaaa#..#ooo#',
  '.###aa####.#aa###aa#.#aaa#',
  '...#aa#...#aa#..#aa#.#aaa#',
  '...#aa#...#aa#..#aa#.#aaa#',
  '...#aa#...#aaaaaaaa#..#a#.',
  '...#ee#...#eeeeeeee#..###.',
  '...#ee#...#ee####ee#.#eee#',
  '...#ee#...#ee#..#ee#.#eee#',
  '....##.....##....##...###.',
]
const BALAO = ['.#########.', '#wwwwwwwww#', '#wwwwwwwww#', '#wwwwwwwww#', '#wwwwwwwww#', '#wwwwwwwww#', '#wwwwwwwww#', '#wwwwwwwww#', '#wwwwwwwww#', '.###ww####.', '...#w#.....', '...##......']
const Z = ['#####', '##oo#', '.#o#.', '#oo##', '#####']
const MINI = ['......##....', '...##gG#....', '..#gGG#.....', '...###o#....', '....#ao#....', '...#aaoo#...', '..#eaaaoo#..', '.#eaaaaaao#.', '.#ea##aa##o#', '.#eaw#aaw#a#', '.#eaw#aaw#a#', '.#eeaaaaaa#.', '..#eeaaaa#..', '..#bb##bb#..', '..#bb##bb#..', '...##..##...']
const CORES_MINI = { '#': PRETO, a: '#ffb835', o: '#ffe07a', e: '#ee8a1f', g: '#3fae45', G: '#8fdc55', w: '#fff', b: '#8a4c25' }

function plataforma(p) {
  // Nasce crescendo e pisca antes de sumir.
  if (p.some && Math.floor(p.fim * 16) % 2) return
  const w = Math.round(38 * Math.min(1, p.idade / 0.12))
  const x = Math.round(p.x - w / 2)
  const y = Math.round(p.y)
  ponto(x - 1, y - 1, w + 2, 11, PRETO)
  ponto(x, y, w, 9, '#8a4c25')
  ponto(x, y + 7, w, 2, '#5a2e1a')
  for (let i = 0; i < w; i++) {
    const fundo = 3 + ((i * 7) % 5 < 2 ? 2 : (i * 3) % 4 === 0 ? 1 : 0)
    ponto(x + i, y, 1, fundo, '#3fae45')
    ponto(x + i, y, 1, 1, (i * 5) % 7 < 3 ? '#d4f58a' : '#8fdc55')
    ponto(x + i, y + fundo, 1, 1, '#1c7a3e')
    if ((i * 11) % 9 === 0) ponto(x + i, y + 6, 2, 1, '#b87438')
  }
}

function corda(mx, my) {
  const t = chicote.t
  const ax = chicote.x
  const ay = chicote.y
  const s = b.lado
  const pts = []
  const N = 60
  // A ponta voa de trás da cabeça até o alvo e depois volta para a mão.
  const vai = limitar((t - ARMA) / (ACERTA - ARMA), 0, 1)
  const volta = limitar((t - SOLTA) / (FIM - SOLTA), 0, 1)
  let px = mx - s * 26
  let py = my - 20
  let bojo = 16
  if (t >= ARMA) {
    px += (ax - px) * vai
    py += (ay - py) * vai
    const l = Math.hypot(ax - mx, ay - my)
    bojo = (1 - vai) * 40 + (t > SOLTA ? volta * 26 : 0) + Math.min(l * 0.05, 9)
    px += (mx + s * 8 - px) * volta * volta
    py += (my + 14 - py) * volta * volta
  }
  const l = Math.max(1, Math.hypot(px - mx, py - my))
  const nx = -(py - my) / l
  const ny = (px - mx) / l
  const forca = t < ARMA ? 0 : Math.min(l * 0.12, 16) * (1 - limitar((t - ACERTA) / 0.13, 0, 1))
  for (let i = 0; i <= N; i++) {
    const u = i / N
    const o = Math.sin(u * 13 - t * 55) * forca * 4 * u * (1 - u)
    pts.push([mx + (px - mx) * u + nx * o, my + (py - my) * u + ny * o - Math.sin(Math.PI * u) * bojo])
  }
  // Preenche ponto a ponto, sem falhas: primeiro o contorno, depois a trança.
  const cheio = []
  for (let i = 1; i < pts.length; i++) {
    const [x0, y0] = pts[i - 1]
    const [x1, y1] = pts[i]
    const k = Math.max(1, Math.ceil(Math.max(Math.abs(x1 - x0), Math.abs(y1 - y0))))
    for (let j = 0; j < k; j++) cheio.push([Math.round(x0 + ((x1 - x0) * j) / k), Math.round(y0 + ((y1 - y0) * j) / k)])
  }
  const grossa = i => (i < cheio.length * 0.55 ? 2 : 1)
  cheio.forEach(([x, y], i) => ponto(x - 1, y - 1, grossa(i) + 2, grossa(i) + 2, PRETO))
  cheio.forEach(([x, y], i) => ponto(x, y, grossa(i), grossa(i), i % 6 < 3 ? '#dca35c' : '#a35a2a'))
}

function estrela(p) {
  const f = Math.floor((p.t / p.vida) * 4)
  const r = [6, 12, 15, 17][f]
  const dentro = [0, 0, 7, 13][f]
  for (const [cor, g] of [[PRETO, 1], ['#ff9a2e', 0], ['#ffe45c', -0.7], ['#fff', -1.4]]) {
    for (let i = 0; i < 8; i++) {
      const a = (i * Math.PI) / 4 + 0.2
      const comp = i % 2 ? r * 0.62 : r
      for (let d = dentro; d <= comp + g; d++) {
        const w = Math.max(0, (1 - d / (comp + 1)) * 4.2 + g)
        if (w > 0) ponto(p.x + Math.cos(a) * d - w / 2, p.y + Math.sin(a) * d - w / 2, Math.ceil(w), Math.ceil(w), cor)
      }
    }
  }
}

let quadroAnterior = ''
/** Nas outras poses os olhos já têm o que fazer. */
const OLHA = new Set(['parado', 'andar', 'subir', 'cair', 'esperar'])
function pintarBoneco(acao, q, x, y, lado) {
  // Crescendo, alterna a fase velha e a nova cada vez mais depressa.
  const nivel = muda && Math.floor(muda.t * muda.t * 5) % 2 === 0 ? muda.de : fase
  const para = olhar()
  const chave = acao + q + nivel + para + mimo
  if (chave !== quadroAnterior) {
    pintarBoneco.r = desenhar(acao, q, { fase: FASES[nivel].id, olhar: OLHA.has(acao) ? para : undefined, mimo })
    cb.putImageData(new ImageData(new Uint8ClampedArray(pintarBoneco.r.px.buffer), LADO, LADO), 0, 0)
    quadroAnterior = chave
  }
  c.save()
  c.translate(x, y)
  c.scale(lado, 1)
  c.drawImage(boneco, -PE_X, -PE_Y)
  c.restore()
  return pintarBoneco.r
}

function balao(x, y, desenho) {
  x = Math.round(x)
  y = Math.round(y)
  carimbo(x, y, BALAO, { '#': PRETO, w: '#fff' })
  desenho(x, y)
}

function pintar() {
  c.clearRect(0, 0, W, H)
  c.save()
  if (treme > 0) c.translate(Math.round(rnd(-1, 1)), Math.round(rnd(-1, 1)))
  plataformas.forEach(plataforma)

  // Ajudantes: um para cada subagente, até três, seguindo o Broto aos pulinhos.
  for (let i = Math.min(subagentes, 3); i >= 1; i--) {
    const r = rastro[Math.min(i * 22, rastro.length - 1)]
    if (!r) continue
    const atras = Math.abs(r.x - b.x) < 14 * i ? b.x - b.lado * 17 * i - r.x : 0
    const pulo = Math.abs(Math.sin(T * 9 + i * 1.3)) * 4
    c.save()
    c.translate(Math.round(r.x + atras), Math.round(r.y - 16 - pulo))
    c.scale(r.lado, 1)
    carimbo(-6, 0, MINI, CORES_MINI)
    c.restore()
  }

  const acao = acaoAtual()
  if (reacao?.mimo) mimo = reacao.mimo
  if (acao !== b.acao) {
    b.acao = acao
    b.q = 0
  }
  const x = Math.round(b.x)
  const y = Math.round(b.y)
  const r = pintarBoneco(acao, Math.floor(b.q), x, y, b.lado)
  if (chicote) corda(x + (r.maoX - PE_X) * b.lado, y + r.maoY - PE_Y)

  const cx = x + b.lado * 14
  const topo = y - ALTURAS[fase] - 18
  const sobe = Math.round(Math.abs(Math.sin(T * 5)) * 3)
  if (acao === 'esperar') {
    balao(cx, topo - sobe, (X, Y) => {
      ponto(X + 4, Y + 2, 3, 4, '#d62f3a')
      ponto(X + 4, Y + 7, 3, 2, '#d62f3a')
    })
  } else if (acao === 'pensar') {
    balao(cx, topo, (X, Y) => {
      for (let i = 0; i < 3; i++) if (Math.floor(T * 3) % 4 > i) ponto(X + 2 + i * 3, Y + 5, 2, 2, '#1f3f66')
    })
  } else if (acao === 'dormir') {
    for (let i = 0; i < 2; i++) {
      const f = (T * 0.5 + i * 0.5) % 1
      if (f < 0.85) carimbo(cx + Math.sin(f * 6) * 3 + i * 3, y - ALTURAS[fase] * 0.8 - f * 24, Z, { '#': PRETO, o: '#fff' })
    }
  } else if (acao === 'erro') {
    for (let i = 0; i < 3; i++) {
      const a = T * 5 + (i * Math.PI * 2) / 3
      const ex = x + Math.cos(a) * 15
      const ey = y - ALTURAS[fase] + Math.sin(a) * 4
      ponto(ex - 2, ey - 1, 5, 3, PRETO)
      ponto(ex - 1, ey - 2, 3, 5, PRETO)
      ponto(ex - 1, ey, 3, 1, '#ffe45c')
      ponto(ex, ey - 1, 1, 3, '#ffe45c')
    }
  }

  for (const p of pontos) {
    const f = p.t / p.vida
    if (p.tipo === 'estrela') estrela(p)
    else if (p.tipo === 'faisca') {
      const s = f < 0.6 ? 2 : 1
      ponto(p.x - 1, p.y - 1, s + 2, s + 2, PRETO)
      ponto(p.x, p.y, s, s, p.cor)
    } else {
      const s = f < 0.35 ? 4 : f < 0.7 ? 3 : 2
      ponto(p.x - s / 2, p.y - s / 2, s, s, f < 0.35 ? '#fff6dc' : '#dccaa8')
    }
  }
  for (const l of letreiros) {
    const sobe = l.t < 0.12 ? l.t * 70 : 8 + l.t * 6
    if (l.t > 0.55 && Math.floor(l.t * 24) % 2) continue
    carimbo(l.x, l.y - sobe, TA, { '#': PRETO, a: '#ffd23f', o: '#fff6b0', e: '#ff8a1f' })
  }
  c.restore()
}

// ---------------------------------------------------------------- laço
function medir() {
  W = Math.ceil((innerWidth * escala) / E)
  H = Math.ceil((innerHeight * escala) / E)
  tela.width = W
  tela.height = H
  tela.style.width = (W * E) / escala + 'px'
  tela.style.height = (H * E) / escala + 'px'
  c.imageSmoothingEnabled = false
  b.x = limitar(b.x, 24, W - 24)
  b.rota = []
  plataformas = []
  b.plat = null
  b.destino = null
  b.noChao = false
}

window.broto.ao('ajuste', a => {
  escala = a.escala
  E = a.tamanho
  som = a.som
  medir()
  CHAO = Math.round((a.chao * escala) / E)
})
function acordar() {
  calmaHa = 0
  if (reacao?.acao === 'dormir') reacao = null
}
const naGrade = p => ({ x: (p.x * escala) / E, y: (p.y * escala) / E })
window.broto.ao('clique', p => {
  const c = naGrade(p)
  calmaHa = 0
  if (chicote || muda) return
  if (emCima(c)) desviar(c.x)
  // Longe dele, às vezes vai ver o que foi. Nunca com chicote.
  else if (livre() && Math.random() < 0.3) irPara(c.x + (b.x < c.x ? -30 : 30), CHAO, false)
})
window.broto.ao('ponteiro', p => {
  const c = naGrade(p)
  if (ponteiro) veloz = Math.max(veloz, Math.hypot(c.x - ponteiro.x, c.y - ponteiro.y) / 0.06)
  const passou = ponteiro && Math.min(ponteiro.x, c.x) < b.x + 20 && Math.max(ponteiro.x, c.x) > b.x - 20 && Math.abs(c.y - b.y + 30) < 50
  ponteiro = { ...c, acariciou: ponteiro?.acariciou === true && emCima(c) }
  paradoHa = 0
  acordar()
  if (passou && veloz > 1500 && livre()) reagir('inclinar', 0.6)
  if (livre() && Math.abs(c.x - b.x) > 14 && Math.abs(b.vx) < 1 && !b.rota.length) b.lado = Math.sign(c.x - b.x)
})
window.broto.ao('janela', j => {
  janela = j && { ...naGrade(j), largura: (j.largura * escala) / E }
})
window.broto.ao('tecla', tipo => {
  acordar()
  const r = teclado(tipo, performance.now())
  if (!r) return
  if (r.olhar) {
    olharTecla = { para: [Math.abs(r.olhar[0]), r.olhar[1]], ate: T + 0.9 }
    if (r.olhar[0] && livre()) {
      parar()
      b.pausa = Math.max(b.pausa, 1)
      b.lado = r.olhar[0]
    }
  } else if (!livre()) return
  else if (r.reacao === 'enter') {
    reacao = null
    if (b.noChao && !b.plat) saltar({ x: b.x, y: CHAO })
  } else {
    parar()
    reagir(r.reacao, 1.5)
  }
})
/** Livre para brincar: sem chicote, sem outra reação e sem pedido à pessoa. */
const livre = () => !chicote && !muda && b.noChao && (!reacao || reacao.toa || reacao.acao === 'digitar') && b.humor !== 'esperando'
/** Só para a captura de conferência: onde ele está e quantas chicotadas deu. */
window.brotoAqui = () => ({ x: (b.x * E) / escala, y: ((b.y - ALTURAS[fase] / 2) * E) / escala, golpesDados })
window.broto.ao('estado', s => {
  if (s.humor !== b.humor) {
    b.humor = s.humor
    b.desde = 0
    if (s.humor === 'esperando' || s.humor === 'terminou') b.rota = b.noChao ? [] : b.rota
  }
  subagentes = s.subagentes
  agindo = s.agindo
  if (s.saude !== saude && s.saude !== 'bem') {
    // Não está bem: larga o passeio e senta um pouco.
    if (b.noChao) b.rota = []
    b.pausa = 8
  }
  saude = s.saude
  if (s.fase !== fase) {
    // Cresceu na frente da pessoa: mostra a troca. Outro projeto: troca direto.
    if (s.novidade?.tipo === 'cresceu' && !vistas.has(s.novidade.id)) muda = { de: Math.max(0, s.fase - 1), t: 0 }
    fase = limitar(s.fase, 0, FASES.length - 1)
  }
  if (JEITOS[s.jeito] !== jeito) {
    jeito = JEITOS[s.jeito] ?? JEITOS[0]
    passatempo = criarSacola(PASSATEMPOS, GOSTOS[jeito])
  }
  if (s.novidade && !vistas.has(s.novidade.id)) {
    vistas.add(s.novidade.id)
    if (!muda) novidade = s.novidade.tipo
  }
  golpes = Math.min(4, golpes + s.golpes)
})

let antes = performance.now()
let sobra = 0
let pintado = 0
function laco(agora) {
  sobra = Math.min(sobra + (agora - antes) / 1000, 0.1)
  antes = agora
  let mudou = false
  while (sobra >= 1 / 60) {
    passo(1 / 60)
    b.q += ACOES[b.acao].fps / 60
    sobra -= 1 / 60
    mudou = true
  }
  // Parado, só redesenha quando o quadro do sprite muda: não gasta placa de vídeo à toa.
  const agitado = chicote || muda || !b.noChao || Math.abs(b.vx) > 1 || b.amassa > 0 || pontos.length || letreiros.length || plataformas.some(p => p.some || p.idade < 0.2)
  if (mudou && (agitado || agora - pintado > 90)) {
    pintar()
    pintado = agora
  }
  requestAnimationFrame(laco)
}
medir()
window.broto.pronto()
requestAnimationFrame(laco)
