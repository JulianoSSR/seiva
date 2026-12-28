// O Broto em pixel art: herói de jogo 16 bits, desenhado ponto a ponto por código.
// Sem dependências: o painel (register.tsx) e o programa da área de trabalho usam o
// mesmo arquivo. Personagem próprio do projeto; nada foi copiado de jogo nenhum.
//
// Cada pose é um conjunto de juntas. As partes são pintadas de trás para a frente em
// poucos tons, com linha escura entre elas, e no fim a figura ganha contorno.

export const LADO = 72
/** Ponto do chão, entre os pés, dentro do quadro de 72x72. */
export const PE_X = 34
export const PE_Y = 68

/** Cor como o ImageData guarda (ABGR). */
const cor = hex => {
  const n = parseInt(hex, 16)
  return ((255 << 24) | ((n & 255) << 16) | (n & 0xff00) | (n >> 16)) >>> 0
}

// Do mais escuro ao mais claro; o primeiro é a linha interna da parte.
const rampa = (...tons) => tons.map(cor)
const SEIVA = rampa('8a2f14', 'c4541a', 'ee8a1f', 'ffb835', 'ffe07a')
const FOLHA = rampa('0f4a33', '1c7a3e', '3fae45', '8fdc55', 'd4f58a')
const COLETE = rampa('14253f', '1f3f66', '2c6390', '4a93b8', '8fd0dc')
const PANO = rampa('5e1026', '97182f', 'd62f3a', 'f4604c', 'ff9c74')
const COURO = rampa('32180f', '5a2e1a', '8a4c25', 'b87438', 'dca35c')
const LUVA = rampa('6b5a52', 'a8937f', 'dccaa8', 'f6ecd0', 'ffffff')
const CONTORNO = cor('1d0f1c')
const BRANCO = cor('ffffff')
const OLHO = cor('2a1230')
const BOCA = cor('6e1420')
const OURO = cor('ffd23f')

const SEM_VIDA = rampa('3a3f4d', '5c6475', '858da0', 'b0b8c7', 'dbe1ea')
const PALIDO = rampa('55602a', '8d9440', 'bdb95c', 'dcd68a', 'f2efc0')
const MURCHA = rampa('4a4a22', '6d6a30', '938c45', 'b3a95c', 'd0c888')
const DOURADO = rampa('5a3a08', 'a8690c', 'e0a020', 'ffd23f', 'fff0a0')

/**
 * Corpo de cada fase: k encurta as juntas, m afina as partes, cab é o raio da cabeça,
 * ponta a altura da gota, folhas a crista e pano o comprimento do cachecol.
 */
const CORPOS = {
  bebe: { k: 0.5, m: 0.72, cab: 10, ponta: 13, folhas: 1, pano: 0 },
  crianca: { k: 0.68, m: 0.82, cab: 10.6, ponta: 15, folhas: 2, pano: 0.55, bota: true },
  jovem: { k: 0.86, m: 0.92, cab: 11, ponta: 17, folhas: 3, pano: 0.8, bota: true, colete: true },
  adulto: { k: 1, m: 1, cab: 11.4, ponta: 18, folhas: 3, pano: 1, bota: true, colete: true },
  mestre: { k: 1, m: 1, cab: 11.4, ponta: 18, folhas: 5, pano: 1.15, bota: true, colete: true, flor: true },
}

function pintar(g, x, y, c) {
  x = Math.round(x)
  y = Math.round(y)
  if (x >= 0 && y >= 0 && x < LADO && y < LADO) g[y * LADO + x] = c
}

/** Parte arredondada entre dois pontos, com raio em cada ponta e luz vinda do alto. */
function parte(g, tons, ax, ay, ar, bx, by, br, luz = 0) {
  const dx = bx - ax
  const dy = by - ay
  const l2 = dx * dx + dy * dy || 1
  const m = Math.max(ar, br) + 2
  const x0 = Math.max(0, Math.floor(Math.min(ax, bx) - m))
  const x1 = Math.min(LADO - 1, Math.ceil(Math.max(ax, bx) + m))
  const y0 = Math.max(0, Math.floor(Math.min(ay, by) - m))
  const y1 = Math.min(LADO - 1, Math.ceil(Math.max(ay, by) + m))
  for (let y = y0; y <= y1; y++) {
    for (let x = x0; x <= x1; x++) {
      const t = Math.max(0, Math.min(1, ((x - ax) * dx + (y - ay) * dy) / l2))
      const r = ar + (br - ar) * t
      const nx = (x - ax - dx * t) / r
      const ny = (y - ay - dy * t) / r
      const d = Math.hypot(nx, ny) * r
      const i = y * LADO + x
      if (d <= r) {
        const nz = Math.sqrt(Math.max(0, 1 - nx * nx - ny * ny))
        const L = nx * 0.42 - ny * 0.62 + nz * 0.5 + luz
        g[i] = tons[L > 0.86 ? 4 : L > 0.48 ? 3 : L > 0.02 ? 2 : 1]
      } else if (d <= r + 1 && g[i]) g[i] = tons[0]
    }
  }
}

/** Folha pontuda: larga no meio, com nervura. */
function folha(g, tons, ax, ay, bx, by, larg) {
  const dx = bx - ax
  const dy = by - ay
  const c = Math.hypot(dx, dy)
  for (let y = 0; y < LADO; y++) {
    for (let x = 0; x < LADO; x++) {
      const t = ((x - ax) * dx + (y - ay) * dy) / (c * c)
      if (t < -0.02 || t > 1.02) continue
      const lado = ((x - ax) * dy - (y - ay) * dx) / c
      const w = larg * Math.sin(Math.PI * Math.pow(Math.max(0, Math.min(1, t)), 0.75))
      const i = y * LADO + x
      if (Math.abs(lado) <= w) g[i] = Math.abs(lado) < 0.5 && t > 0.15 && t < 0.8 ? tons[1] : lado > 0 ? tons[3] : tons[2]
      else if (Math.abs(lado) <= w + 1 && g[i]) g[i] = tons[0]
    }
  }
}

/** Texto em pontos: '#' pinta com a cor a, 'o' com b, '.' deixa como está. */
function carimbo(g, x, y, linhas, cores) {
  linhas.forEach((l, j) => {
    for (let i = 0; i < l.length; i++) {
      const c = cores[l[i]]
      if (c) pintar(g, x + i, y + j, c)
    }
  })
}

const S = Math.sin
const TAU = Math.PI * 2

/** Quantos quadros tem cada ação e quantos por segundo. */
export const ACOES = {
  parado: { n: 8, fps: 8 },
  andar: { n: 8, fps: 12 },
  correr: { n: 8, fps: 18 },
  subir: { n: 2, fps: 8 },
  cair: { n: 2, fps: 8 },
  pousar: { n: 1, fps: 8 },
  armar: { n: 1, fps: 8 },
  bater: { n: 1, fps: 8 },
  esperar: { n: 8, fps: 8 },
  pensar: { n: 8, fps: 6 },
  vencer: { n: 8, fps: 10 },
  erro: { n: 8, fps: 8 },
  sentar: { n: 8, fps: 4 },
  dormir: { n: 8, fps: 4 },
  contente: { n: 8, fps: 8 },
  carinho: { n: 8, fps: 8 },
  espiar: { n: 8, fps: 5 },
  digitar: { n: 4, fps: 12 },
  varrer: { n: 4, fps: 8 },
  abaixar: { n: 2, fps: 10 },
  inclinar: { n: 2, fps: 10 },
  fugir: { n: 8, fps: 22 },
  dancar: { n: 8, fps: 8 },
  malabar: { n: 8, fps: 10 },
  presente: { n: 8, fps: 8 },
  resfriado: { n: 8, fps: 4 },
  cansado: { n: 8, fps: 4 },
  cheio: { n: 8, fps: 4 },
}

// Juntas em relação ao chão: x para a frente, y para cima.
function juntas(acao, q) {
  const n = ACOES[acao].n
  const f = (q % n) / n
  const j = {
    quadril: [0, 12], tronco: [1, 21], cabeca: [2, 37], ponta: [-3, 55],
    peA: [-5, 0, 0], peB: [5, 0, 0], maoA: [-9, 14], maoB: [11, 15],
    olho: 'aberto', boca: 'sorriso', olhar: [0, 0], vento: 0.25 + 0.1 * S(f * TAU), onda: f * TAU, cinza: false,
  }
  const desce = v => {
    j.quadril[1] -= v * 0.6
    j.tronco[1] -= v
    j.cabeca[1] -= v
    j.ponta[1] -= v
    j.maoA[1] -= v
    j.maoB[1] -= v
  }
  switch (acao) {
    case 'parado': {
      desce(S(f * TAU) > 0.3 ? 1 : 0)
      if (q % 24 === 23) j.olho = 'fechado'
      break
    }
    case 'andar':
    case 'correr': {
      const r = acao === 'correr'
      const passo = r ? 11 : 7
      const alto = r ? 8 : 4
      const pe = a => {
        const c = Math.cos(a)
        const s = S(a)
        return [c * passo, Math.max(0, s) * alto + (r && c < -0.4 ? 3 : 0), s > 0 ? -0.5 * c : 0]
      }
      j.peA = pe(f * TAU + Math.PI)
      j.peB = pe(f * TAU)
      const inc = r ? 4 : 1
      j.tronco[0] += inc
      j.cabeca[0] += inc + 1
      j.ponta = [j.cabeca[0] - (r ? 9 : 6), r ? 53 : 55]
      const b = Math.cos(f * TAU)
      j.maoA = r ? [2 + b * 11, 19 + Math.abs(b) * 3] : [1 + b * 8, 14 + Math.abs(b)]
      j.maoB = r ? [6 - b * 9, 19 + Math.abs(b) * 3] : [4 - b * 8, 14 + Math.abs(b)]
      desce(Math.abs(b) > 0.6 ? 2 : r ? -1 : 0)
      j.vento = r ? 1 : 0.6
      if (r) j.boca = 'grito'
      break
    }
    case 'subir':
      j.peA = [-6, 1, -0.6]
      j.peB = [6, 6, 0.3]
      j.maoA = [-9, 13]
      j.maoB = [17, 34 + (q % 2)]
      j.ponta = [-4, 53]
      j.vento = -0.5
      j.boca = 'grito'
      break
    case 'cair':
      j.peA = [-7, 4, 0.4]
      j.peB = [6, 1, -0.4]
      j.maoA = [-12, 25 + (q % 2)]
      j.maoB = [13, 25 - (q % 2)]
      j.ponta = [0, 58]
      j.vento = 1.5
      break
    case 'pousar':
      j.peA = [-8, 0, 0]
      j.peB = [8, 0, 0]
      desce(6)
      j.maoA = [-11, 7]
      j.maoB = [12, 6]
      break
    case 'armar':
      j.peA = [-8, 0, 0]
      j.peB = [6, 0, 0]
      j.tronco[0] -= 2
      j.cabeca[0] -= 2
      j.ponta = [-6, 54]
      j.maoA = [9, 20]
      j.maoB = [-10, 33]
      j.olho = 'bravo'
      j.boca = 'dentes'
      j.vento = 0.1
      break
    case 'bater':
      j.peA = [-10, 0, 0]
      j.peB = [10, 0, 0]
      desce(3)
      j.tronco[0] += 4
      j.cabeca[0] += 5
      j.ponta = [-4, 51]
      j.maoA = [-10, 20]
      j.maoB = [19, 23]
      j.olho = 'bravo'
      j.boca = 'grito'
      j.vento = 1
      break
    case 'esperar': {
      // Braços cruzados, batendo o pé.
      j.peB = [6, q % 4 < 2 ? 0 : 2, q % 4 < 2 ? 0 : 0.35]
      j.maoA = [7, 20]
      j.maoB = [-3, 19]
      j.cruzado = true
      j.olho = q % 8 === 7 ? 'fechado' : 'aberto'
      j.boca = 'firme'
      break
    }
    case 'pensar':
      j.maoA = [-3, 18]
      j.maoB = [9, 25]
      j.cabeca[0] += 1
      j.cabeca[1] -= 1
      j.olho = q % 8 === 5 ? 'fechado' : 'aberto'
      j.olhar = [0, -1]
      j.boca = 'torta'
      break
    case 'vencer': {
      const p = Math.max(0, S(f * TAU))
      desce(p > 0 ? 0 : 2)
      j.peA = [-5, p * 3, 0]
      j.peB = [5, p * 3, 0]
      j.maoA = [-14, 42 + p * 3]
      j.maoB = [11, 14]
      j.boca = 'riso'
      break
    }
    case 'erro':
      j.tronco[0] += S(f * TAU)
      j.cabeca = [S(f * TAU) * 3, 35]
      j.ponta = [S(f * TAU) * -3 - 2, 52]
      j.maoA = [-10, 11]
      j.maoB = [10, 11]
      j.olho = 'xis'
      j.boca = 'torta'
      break
    case 'sentar':
    case 'dormir': {
      j.quadril = [-2, 5]
      j.tronco = [-2, 14]
      j.cabeca = [1, acao === 'dormir' ? 27 - (f > 0.5 ? 1 : 0) : 29]
      j.ponta = acao === 'dormir' ? [-9, 42] : [-6, 46]
      j.peA = [9, 1, 0.3]
      j.peB = [13, 0, 0.3]
      j.maoA = [3, 7]
      j.maoB = [8, 8]
      j.olho = 'fechado'
      j.boca = 'reta'
      j.vento = -0.4
      if (acao === 'sentar') {
        j.olho = 'aberto'
        j.cinza = true
      }
      break
    }
    case 'contente':
    case 'carinho':
      desce(S(f * TAU) > 0 ? 1 : 0)
      j.olho = 'feliz'
      j.boca = acao === 'carinho' ? 'sorriso' : 'riso'
      j.rubor = acao === 'carinho'
      break
    case 'espiar':
      // Mão em aba na testa, olhando longe para um lado e para o outro.
      j.maoB = [14, 37]
      j.olhar = f < 0.5 ? [1, 0] : [-1, 0]
      j.boca = 'o'
      break
    case 'digitar':
      j.maoA = [4, 15 + (q % 2) * 4]
      j.maoB = [14, 19 - (q % 2) * 4]
      j.olhar = [0, 1]
      j.boca = 'dentes'
      break
    case 'varrer':
      j.maoA = [12, 20]
      j.maoB = [14 + (q % 4 < 2 ? 2 : 0), 26]
      j.olhar = [1, 1]
      j.boca = 'torta'
      break
    case 'abaixar':
      desce(6)
      j.peA = [-8, 0, 0]
      j.peB = [8, 0, 0]
      j.cabeca[1] -= 5
      j.ponta[1] -= 5
      j.maoA = [-9, 26 + (q % 2)]
      j.maoB = [13, 26 - (q % 2)]
      j.olho = 'fechado'
      j.boca = 'dentes'
      break
    case 'inclinar':
      // Corpo jogado para trás, com o clique passando na frente.
      j.peA = [-3, 0, 0]
      j.peB = [7, 0, 0]
      j.tronco[0] -= 6
      j.cabeca = [-10, 33]
      j.ponta = [-19, 47]
      j.maoA = [-17, 14 + (q % 2) * 3]
      j.maoB = [4, 30 - (q % 2) * 3]
      j.olho = 'susto'
      j.boca = 'torta'
      j.vento = 1.4
      break
    case 'fugir': {
      const base = juntas('correr', q)
      base.olho = 'susto'
      base.suor = true
      return base
    }
    case 'dancar': {
      const v = q % 4 < 2 ? 1 : -1
      j.quadril[0] += v * 2
      j.cabeca[0] += v * 2
      j.ponta[0] -= v * 3
      j.maoA = v > 0 ? [-14, 34] : [-10, 12]
      j.maoB = v > 0 ? [12, 12] : [16, 34]
      j.peB = [6, v > 0 ? 3 : 0, 0]
      j.olho = 'feliz'
      j.boca = 'riso'
      break
    }
    case 'malabar':
      j.maoA = [-10, 20 + (q % 2) * 3]
      j.maoB = [14, 23 - (q % 2) * 3]
      j.olhar = [0, -1]
      break
    case 'presente':
      j.maoB = [17, 22]
      j.olho = 'feliz'
      j.boca = 'riso'
      break
    case 'resfriado':
    case 'cansado':
    case 'cheio': {
      const base = juntas('sentar', q)
      base.cinza = false
      base.olho = 'mole'
      base.boca = acao === 'resfriado' ? 'onda' : 'reta'
      base.cabeca[1] -= f > 0.5 ? 1 : 0
      base.palido = acao === 'resfriado'
      base.suor = acao === 'cansado'
      base.barriga = acao === 'cheio' ? 3.5 : 0
      if (acao === 'cheio') base.maoB = [7, 12 + (q % 4 < 2 ? 0 : 2)]
      return base
    }
  }
  return j
}

/** Encolhe as juntas para o corpo da fase e inclina a cabeça para onde ele olha. */
function ajustar(j, F) {
  const [ox, oy] = j.olhar
  const alto = j.cabeca[1] - j.tronco[1]
  const lado = j.cabeca[0] - j.tronco[0]
  const cai = [j.ponta[0] - j.cabeca[0], j.ponta[1] - j.cabeca[1]]
  for (const n of ['quadril', 'tronco', 'peA', 'peB', 'maoA', 'maoB']) {
    j[n][0] *= F.k
    j[n][1] *= F.k
  }
  j.cabeca = [j.tronco[0] + lado + ox * 2 - (oy < 0 ? 1 : 0), j.tronco[1] + alto * (0.42 + 0.58 * F.k) + (F.k < 0.6 ? 3 : 0) + (oy < 0 ? 1 : oy > 0 ? -2 : 0)]
  j.ponta = [j.cabeca[0] + cai[0] * F.k + oy * 5, j.cabeca[1] + (cai[1] * F.ponta) / 18 - (oy > 0 ? 2 : 0)]
}

function perna(g, qx, qy, pe, tons, atras, F) {
  const [px, py, giro] = pe
  const m = F.m
  const x = PE_X + px
  const y = PE_Y - py
  // Joelho para a frente, no meio do caminho.
  const kx = (qx + x) / 2 + 2.2 * m
  const ky = (qy + y - 4 * m) / 2
  const luz = atras ? -0.35 : 0
  parte(g, tons, qx, qy, 3.4 * m, kx, ky, 3 * m, luz)
  parte(g, tons, kx, ky, 3 * m, x - 1, y - 6 * m, 2.8 * m, luz)
  // Bota: cano e bico, com sola. O bebê anda descalço.
  const c = Math.cos(giro)
  const s = Math.sin(giro)
  const pele = F.bota ? COURO : tons
  parte(g, pele, x - 1, y - 6 * m, 3.4 * m, x - 1, y - 3.4 * m, 3.4 * m, luz)
  parte(g, pele, x - 1, y - 2.5, 3 * m, x + 4 * m * c, y - 2.5 - 4 * m * s, 3 * m, luz)
}

function braco(g, ox, oy, mao, tons, atras, F) {
  const m = F.m
  const x = PE_X + mao[0]
  const y = PE_Y - mao[1]
  const kx = (ox + x) / 2 - 1.5 * m
  const ky = (oy + y) / 2 + 2 * m
  const luz = atras ? -0.35 : 0
  parte(g, tons, ox, oy, 3 * m, kx, ky, 2.6 * m, luz)
  parte(g, tons, kx, ky, 2.6 * m, x, y, 2.6 * m, luz)
  parte(g, F.bota ? LUVA : tons, x, y, 3.8 * m, x, y, 3.8 * m, luz)
}

function rosto(g, x, y, j, F) {
  const [ox, oy] = j.olhar
  const X = Math.round(x + ox * 2)
  const Y = Math.round(y + oy * 3)
  const pele = j.cinza ? SEM_VIDA : j.palido ? PALIDO : SEIVA
  const cores = { '#': OLHO, o: BRANCO, m: BOCA, d: BRANCO, p: pele[2], r: cor('f0705a'), s: cor('7fd0f0') }
  const por = (dx, dy, linhas) => carimbo(g, X + dx, Y + dy, linhas, cores)
  if (j.olho === 'fechado') por(-4, 1, ['####..####', '.##....##.'])
  else if (j.olho === 'feliz') por(-4, -1, ['.##....##.', '#..#..#..#', '#..#..#..#'])
  else if (j.olho === 'xis') por(-4, -2, ['#..#..#..#', '.##....##.', '.##....##.', '#..#..#..#'])
  else {
    const susto = j.olho === 'susto'
    for (const e of [-4, 2]) {
      por(e, -3, ['.oo.', 'oooo', 'oooo', 'oooo', '.oo.'])
      por(e + 1 + ox, -2 + oy + (susto ? 1 : 0), susto ? ['#'] : ['o#', '##', '##'])
    }
    if (susto) por(-4, -6, ['.##....##.'])
    // Pálpebra pesada de quem não está bem.
    else if (j.olho === 'mole') por(-4, -3, ['pppp..pppp', 'pppp..pppp', '####..####'])
    // Sobrancelha caindo para o meio: só na hora do chicote.
    else if (j.olho === 'bravo') por(-4, -5, ['##......##', '.###..###.', '...#..#...'])
    else if (F.bota && oy >= 0) por(-4, -5, ['.###..###.'])
  }
  if (j.rubor || !F.bota) por(-6, 3, ['rr..........rr'])
  const bocas = {
    firme: ['....##', '####..'],
    reta: ['.####.'],
    torta: ['.##...', '#..###'],
    grito: ['######', '#mmmm#', '.####.'],
    dentes: ['######', '#d#d##', '######'],
    riso: ['######', '#dddd#', '.#mm#.', '..##..'],
    sorriso: ['#....#', '.####.'],
    o: ['..##..', '.#mm#.', '..##..'],
    onda: ['.#..#.', '#.##.#'],
  }
  por(-2, 4, bocas[j.boca])
  if (j.suor) por(9, -6, ['.s.', '.s.', 'sss', 'sss'])
}

const OBJETOS = { '#': CONTORNO, w: BRANCO, c: cor('b8b8c8'), g: COURO[2], y: OURO, r: cor('d62f3a'), R: cor('ff9c9c'), v: FOLHA[2], V: FOLHA[3], p: cor('ff9ac0'), a: cor('8d95a5'), A: cor('c3cad6'), t: LUVA[2] }
const CORACAO = ['.##.##.', '#rR#rr#', '#rrrrr#', '.#rrr#.', '..#r#..', '...#...']
const FOLHINHA = ['..###.', '.#Vv#.', '#Vvv#.', '#vv#..', '.##...']
/** O que ele traz na mão; os nomes são os de PRESENTES, em regras.js. */
const MIMOS = {
  folha: FOLHINHA,
  flor: ['.#p#.', '#pyp#', '.#p#.', '..v..', '.vv..'],
  pedrinha: ['......', '.####.', '#AAaa#', '#Aaaa#', '.####.'],
  cogumelo: ['.####.', '#rwrr#', '#rrrw#', '.#tt#.', '.#tt#.'],
  concha: ['.###..', '#pwp#.', '#wpwp#', '.#pw#.', '..##..'],
  pena: ['....##', '..#ww#', '.#wA#.', '#wA#..', '##....'],
  estrela: ['..#..', '##y##', '#yyy#', '.#y#.', '#y#y#'],
  semente: ['..##..', '.#tg#.', '#tggg#', '#tggg#', '.####.'],
}

/** Objetos por cima do boneco pronto: teclado, vassoura, corações, termômetro, folhas, mimo. */
function objetos(g, acao, q, mimo, F) {
  const X = PE_X
  const Y = PE_Y
  const k = F.k
  if (acao === 'digitar') carimbo(g, X - 3, Y - Math.round(17 * k) + 1, ['####################', '#cwcwcwcwcwcwcwcwcw#', '#wcwcwcwcwcwcwcwcwc#', '#ccwwwwwwwwwwwwwwcc#', '####################'], OBJETOS)
  else if (acao === 'varrer') {
    const ida = q % 4 < 2 ? 1 : 0
    const topo = Math.round(30 * k)
    for (let i = 0; i < topo - 5; i++) for (const e of [0, 1]) pintar(g, X + 14 * k + e + i * (ida ? 0.35 : 0.1), Y - topo + i, OBJETOS.g)
    carimbo(g, X + Math.round(14 * k) + (ida ? 5 : -1), Y - 6, ['.######.', '#yyyyyy#', '#y#y#y#y', '#y#y#y#y'], OBJETOS)
  } else if (acao === 'carinho') {
    const alto = Math.round(48 * k) + 4
    carimbo(g, X + 16, Y - alto - q % 8, CORACAO, OBJETOS)
    carimbo(g, X - 24, Y - alto + 6 - ((q + 4) % 8), CORACAO, OBJETOS)
  } else if (acao === 'resfriado') carimbo(g, X + 10, Y - Math.round(30 * k) - (F.bota ? 2 : 8), ['......##', '.....#r#', '....#w#.', '...#w#..', '..#w#...'], OBJETOS)
  else if (acao === 'malabar') {
    for (let i = 0; i < 3; i++) {
      const f = ((q / 8 + i / 3) % 1) * Math.PI
      carimbo(g, Math.round(X + Math.cos(f) * 17 - 2), Math.round(Y - 24 * k - Math.sin(f) * (20 + 18 * k)), FOLHINHA, OBJETOS)
    }
  } else if (acao === 'presente') carimbo(g, X + Math.round(17 * k) - 2, Y - Math.round(22 * k) - 7, MIMOS[mimo] ?? FOLHINHA, OBJETOS)
}

/**
 * Desenha um quadro. Devolve os pontos (Uint32Array de 72x72, 0 é vazio) e onde está
 * a mão do chicote, para a corda sair dela. Sempre virado para a direita: quem desenha
 * espelha, e por isso o olhar para trás dele é -1.
 */
export function desenhar(acao, q = 0, { fase = 'adulto', olhar, mimo } = {}) {
  const g = new Uint32Array(LADO * LADO)
  const F = CORPOS[fase] ?? CORPOS.adulto
  const j = juntas(acao, q)
  if (olhar) j.olhar = olhar
  ajustar(j, F)
  const m = F.m
  const pele = j.palido ? PALIDO : SEIVA
  const [SV, FO, CO, PA] = j.cinza
    ? [SEM_VIDA, SEM_VIDA, SEM_VIDA, SEM_VIDA]
    : [pele, j.palido ? MURCHA : FOLHA, F.colete ? COLETE : pele, F.flor ? DOURADO : PANO]
  const X = v => PE_X + v
  const Y = v => PE_Y - v
  const [qx, qy] = [X(j.quadril[0]), Y(j.quadril[1])]
  const [tx, ty] = [X(j.tronco[0]), Y(j.tronco[1])]
  const [cx, cy] = [X(j.cabeca[0]), Y(j.cabeca[1])]
  const [px, py] = [X(j.ponta[0]), Y(j.ponta[1])]

  // Cachecol ao vento, atrás de tudo: duas pontas em gomos.
  for (const [i, comp] of F.pano ? [[0, 15 * F.pano], [1, 11 * F.pano]] : []) {
    let ax = tx - 4
    let ay = ty - 5 + i * 2
    for (let k = 1; k <= 5; k++) {
      const bx = tx - 4 - (comp * k) / 5 * Math.min(1, 0.45 + Math.abs(j.vento) * 0.55)
      const by = ty - 5 + i * 3 + (1 - Math.min(1, Math.abs(j.vento))) * k * 2.2 - (j.vento > 1 ? k * 2 : 0) + S(j.onda * 1 - k * 1.1 + i) * k * 0.45
      parte(g, PA, ax, ay, 2.4 * m, bx, by, (2.2 - k * 0.15) * m, i ? -0.3 : 0)
      ax = bx
      ay = by
    }
  }

  braco(g, tx - 4 * m, ty - 2 * m, j.maoA, SV, !j.cruzado, F)
  perna(g, qx - 2 * m, qy, j.peA, CO, true, F)
  perna(g, qx + 2 * m, qy, j.peB, CO, false, F)
  // Tronco de colete, cinto e fivela.
  parte(g, CO, qx, qy - 1, (5.6 + (j.barriga ?? 0)) * m, tx, ty, 7 * m)
  if (F.colete) for (let i = -5; i <= 5; i++) {
    pintar(g, qx + i, qy - 2, COURO[2])
    pintar(g, qx + i, qy - 1, COURO[1])
  }
  if (F.colete) for (const [a, b] of [[1, -3], [2, -3], [3, -3], [1, -2], [3, -2], [1, -1], [2, -1], [3, -1]]) pintar(g, qx + a, qy + b, OURO)
  if (j.cruzado) braco(g, tx - 5 * m, ty - 2 * m, j.maoA, SV, false, F)

  // Crista de folhas e cabeça em gota, com a ponta jogada para trás.
  const abana = S(j.onda) * 1.2
  const crista = [[1, -9, 3.2], [-10, -3, 3], [8, -5, 2.8], [-6, -9, 2.6], [12, 1, 2.6]].slice(0, F.folhas).reverse()
  for (const [dx, dy, larg] of crista) folha(g, FO, px + 1, py + 3, px + dx, py + dy + (j.palido ? 7 : 0) + abana * 0.7, larg)
  parte(g, SV, cx, cy, F.cab, px, py + 3, 2)
  if (F.flor && !j.cinza) carimbo(g, Math.round(px) - 3, Math.round(py) - 1, ['..pp..', 'ppyypp', 'ppyypp', '..pp..'], OBJETOS)
  // Brilho de resina.
  carimbo(g, Math.round(cx) - 7, Math.round(cy) - 9, ['..oo', '.oo.', 'oo..', 'o...'], { o: SV[4] })
  // Gola do cachecol.
  if (F.pano) parte(g, PA, tx - 6 * m, ty - 5 * m, 2.6 * m, tx + 6 * m, ty - 5 * m, 2.6 * m)
  rosto(g, cx + 3, cy - 1, j, F)

  braco(g, tx + 4 * m, ty - 2 * m, j.maoB, SV, false, F)

  // Contorno em volta da figura inteira.
  const fora = []
  for (let y = 0; y < LADO; y++) {
    for (let x = 0; x < LADO; x++) {
      const i = y * LADO + x
      if (g[i]) continue
      if ((x && g[i - 1]) || (x < LADO - 1 && g[i + 1]) || (y && g[i - LADO]) || (y < LADO - 1 && g[i + LADO])) fora.push(i)
    }
  }
  for (const i of fora) g[i] = CONTORNO
  objetos(g, acao, q, mimo, F)
  return { px: g, maoX: X(j.maoB[0]), maoY: Y(j.maoB[1]) }
}
