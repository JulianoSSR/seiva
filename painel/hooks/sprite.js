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
}

// Juntas em relação ao chão: x para a frente, y para cima.
function juntas(acao, q) {
  const n = ACOES[acao].n
  const f = (q % n) / n
  const j = {
    quadril: [0, 12], tronco: [1, 21], cabeca: [2, 37], ponta: [-3, 55],
    peA: [-5, 0, 0], peB: [5, 0, 0], maoA: [-9, 14], maoB: [11, 15],
    olho: 'bravo', boca: 'firme', vento: 0.25 + 0.1 * S(f * TAU), onda: f * TAU, cinza: false,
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
      j.boca = 'grito'
      j.vento = 1
      break
    case 'esperar': {
      // Braços cruzados, batendo o pé.
      j.peB = [6, q % 4 < 2 ? 0 : 2, q % 4 < 2 ? 0 : 0.35]
      j.maoA = [7, 20]
      j.maoB = [-3, 19]
      j.cruzado = true
      j.olho = q % 8 === 7 ? 'fechado' : 'tela'
      break
    }
    case 'pensar':
      j.maoA = [-3, 18]
      j.maoB = [9, 25]
      j.cabeca[0] += 1
      j.cabeca[1] -= 1
      j.olho = q % 8 === 5 ? 'fechado' : 'cima'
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
        j.olho = 'tela'
        j.cinza = true
      }
      break
    }
  }
  return j
}

function perna(g, qx, qy, pe, tons, atras) {
  const [px, py, giro] = pe
  const x = PE_X + px
  const y = PE_Y - py
  // Joelho para a frente, no meio do caminho.
  const kx = (qx + x) / 2 + 2.2
  const ky = (qy + y - 4) / 2
  const luz = atras ? -0.35 : 0
  parte(g, tons, qx, qy, 3.4, kx, ky, 3, luz)
  parte(g, tons, kx, ky, 3, x - 1, y - 6, 2.8, luz)
  // Bota: cano e bico, com sola.
  const c = Math.cos(giro)
  const s = Math.sin(giro)
  parte(g, COURO, x - 1, y - 6, 3.4, x - 1, y - 3.4, 3.4, luz)
  parte(g, COURO, x - 1, y - 2.5, 3, x + 4 * c, y - 2.5 - 4 * s, 3, luz)
}

function braco(g, ox, oy, mao, tons, atras) {
  const x = PE_X + mao[0]
  const y = PE_Y - mao[1]
  const kx = (ox + x) / 2 - 1.5
  const ky = (oy + y) / 2 + 2
  const luz = atras ? -0.35 : 0
  parte(g, tons, ox, oy, 3, kx, ky, 2.6, luz)
  parte(g, tons, kx, ky, 2.6, x, y, 2.6, luz)
  parte(g, LUVA, x, y, 3.8, x, y, 3.8, luz)
}

function rosto(g, x, y, j) {
  const X = Math.round(x)
  const Y = Math.round(y)
  const cores = { '#': OLHO, o: BRANCO, m: BOCA, d: BRANCO, a: j.cinza ? SEM_VIDA[0] : SEIVA[0] }
  if (j.olho === 'fechado') carimbo(g, X - 3, Y + 1, ['####..####', '.##....##.'], cores)
  else if (j.olho === 'xis') carimbo(g, X - 3, Y - 2, ['#..#..#..#', '.##....##.', '.##....##.', '#..#..#..#'], cores)
  else {
    // Sobrancelha pesada caindo para o meio: cara de quem não está brincando.
    const pupila = j.olho === 'cima' ? ['.o##..o##.', '.o##..o##.', '.ooo..ooo.', '.ooo..ooo.'] : j.olho === 'tela' ? ['.oo#..#oo.', '.o##..##o.', '.o##..##o.', '.ooo..ooo.'] : ['.oo#..oo#.', '.o##..o##.', '.o##..o##.', '.ooo..ooo.']
    carimbo(g, X - 3, Y - 2, pupila, cores)
    carimbo(g, X - 3, Y - 4, j.olho === 'cima' ? ['.###..###.', '#........#'] : ['##......##', '.###..###.', '...#..#...'], cores)
  }
  const bocas = {
    firme: ['....##', '####..'],
    reta: ['.####.'],
    torta: ['.##...', '#..###'],
    grito: ['######', '#mmmm#', '.####.'],
    dentes: ['######', '#d#d##', '######'],
    riso: ['######', '#dddd#', '.#mm#.', '..##..'],
  }
  carimbo(g, X - 1, Y + 5, bocas[j.boca], cores)
}

/**
 * Desenha um quadro. Devolve os pontos (Uint32Array de 72x72, 0 é vazio) e onde está
 * a mão do chicote, para a corda sair dela. Sempre olhando para a direita.
 */
export function desenhar(acao, q = 0) {
  const g = new Uint32Array(LADO * LADO)
  const j = juntas(acao, q)
  const [SV, FO, CO, PA] = j.cinza ? [SEM_VIDA, SEM_VIDA, SEM_VIDA, SEM_VIDA] : [SEIVA, FOLHA, COLETE, PANO]
  const X = v => PE_X + v
  const Y = v => PE_Y - v
  const [qx, qy] = [X(j.quadril[0]), Y(j.quadril[1])]
  const [tx, ty] = [X(j.tronco[0]), Y(j.tronco[1])]
  const [cx, cy] = [X(j.cabeca[0]), Y(j.cabeca[1])]
  const [px, py] = [X(j.ponta[0]), Y(j.ponta[1])]

  // Cachecol ao vento, atrás de tudo: duas pontas em gomos.
  for (const [i, comp] of [[0, 15], [1, 11]]) {
    let ax = tx - 4
    let ay = ty - 5 + i * 2
    for (let k = 1; k <= 5; k++) {
      const bx = tx - 4 - (comp * k) / 5 * Math.min(1, 0.45 + Math.abs(j.vento) * 0.55)
      const by = ty - 5 + i * 3 + (1 - Math.min(1, Math.abs(j.vento))) * k * 2.2 - (j.vento > 1 ? k * 2 : 0) + S(j.onda * 1 - k * 1.1 + i) * k * 0.45
      parte(g, PA, ax, ay, 2.4, bx, by, 2.2 - k * 0.15, i ? -0.3 : 0)
      ax = bx
      ay = by
    }
  }

  braco(g, tx - 4, ty - 2, j.maoA, SV, !j.cruzado)
  perna(g, qx - 2, qy, j.peA, CO, true)
  perna(g, qx + 2, qy, j.peB, CO, false)
  // Tronco de colete, cinto e fivela.
  parte(g, CO, qx, qy - 1, 5.6, tx, ty, 7)
  for (let i = -5; i <= 5; i++) {
    pintar(g, qx + i, qy - 2, COURO[2])
    pintar(g, qx + i, qy - 1, COURO[1])
  }
  for (const [a, b] of [[1, -3], [2, -3], [3, -3], [1, -2], [3, -2], [1, -1], [2, -1], [3, -1]]) pintar(g, qx + a, qy + b, OURO)
  if (j.cruzado) braco(g, tx - 5, ty - 2, j.maoA, SV, false)

  // Crista de folhas e cabeça em gota, com a ponta jogada para trás.
  const abana = S(j.onda) * 1.2
  folha(g, FO, px + 1, py + 3, px - 11, py + 1 + abana, 3)
  folha(g, FO, px + 1, py + 3, px + 6, py - 7 + abana * 0.5, 3)
  folha(g, FO, px + 1, py + 3, px - 5, py - 6 + abana, 2.8)
  parte(g, SV, cx, cy, 11.4, px, py + 3, 2)
  // Brilho de resina.
  carimbo(g, Math.round(cx) - 7, Math.round(cy) - 9, ['..oo', '.oo.', 'oo..', 'o...'], { o: SV[4] })
  // Gola do cachecol.
  parte(g, PA, tx - 6, ty - 5, 2.6, tx + 6, ty - 5, 2.6)
  rosto(g, cx + 3, cy - 1, j)

  braco(g, tx + 4, ty - 2, j.maoB, SV, false)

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
  return { px: g, maoX: X(j.maoB[0]), maoY: Y(j.maoB[1]) }
}
