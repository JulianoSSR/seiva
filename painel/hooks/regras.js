// Regras do Broto: crescimento, saúde, memória, teclas e sorteio. Tudo puro, sem relógio
// nem arquivo, para o plugin, o programa da área de trabalho e os testes usarem igual.

// ---------------------------------------------------------------- crescimento
/** Fases, da menor para a maior, com o mínimo de linhas de código de cada uma. */
export const FASES = [
  { id: 'bebe', nome: 'Bebê', min: 0 },
  { id: 'crianca', nome: 'Criança', min: 2_000 },
  { id: 'jovem', nome: 'Jovem', min: 10_000 },
  { id: 'adulto', nome: 'Adulto', min: 50_000 },
  { id: 'mestre', nome: 'Mestre', min: 150_000 },
]

/** Posição em FASES que o projeto alcança com tantas linhas. */
export const faseDoProjeto = linhas => FASES.findLastIndex(f => linhas >= f.min)

const CODIGO = /\.(jsx?|tsx?|[cm]js|[cm]ts|py|sh|sql|css|scss|less|html|vue|svelte|astro|go|rs|java|kt|kts|swift|c|h|cc|cpp|hpp|cs|rb|php|dart|lua|ex|exs|scala|ps1)$/i
const FORA = /(^|\/)(node_modules|vendor|third_party|dist|build|out|coverage|generated|__generated__|\.next|\.venv|venv)\/|\.min\.|\.bundle\.|\.generated\.|\.d\.ts$|_pb2\.py$/i

/** Soma a saída de `git grep -zcI`: "caminho\0linhas" por linha, só arquivos versionados. */
export function contarLinhas(saida) {
  let total = 0
  for (const l of saida.split('\n')) {
    const [arq, n] = l.split('\0')
    if (n && CODIGO.test(arq) && !FORA.test(arq)) total += Number(n) || 0
  }
  return total
}

/** Código curto no lugar do caminho do projeto: a memória não guarda nome nenhum. */
export function codigo(raiz) {
  let a = 0x811c9dc5
  let b = 5381
  for (let i = 0; i < raiz.length; i++) {
    a = Math.imul(a ^ raiz.charCodeAt(i), 0x01000193)
    b = (Math.imul(b, 33) + raiz.charCodeAt(i)) | 0
  }
  return (a >>> 0).toString(36) + (b >>> 0).toString(36)
}

// ---------------------------------------------------------------- memória
export const JEITOS = ['curioso', 'dorminhoco', 'palhaco', 'valente']
export const NOME_JEITO = { curioso: 'curioso', dorminhoco: 'dorminhoco', palhaco: 'palhaço', valente: 'valente' }
export const PRESENTES = ['folha', 'flor', 'pedrinha', 'cogumelo', 'concha', 'pena', 'estrela', 'semente']
/** Um presente a cada tantos dias de uso. */
const DIAS_POR_PRESENTE = 3

/** Número do dia no calendário da pessoa. */
export function diaDe(ms) {
  const d = new Date(ms)
  return Math.round(Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()) / 86_400_000)
}

/**
 * Um passo na vida do Broto deste projeto. Recebe a memória (ou undefined) e os números do
 * projeto; devolve a memória nova e a novidade que ele deve mostrar, se houver.
 * Ele nasce bebê, sobe no máximo uma fase por dia de uso e nunca encolhe.
 */
export function viver(antes, { linhas, commits, dia, sorte }) {
  const linhasAgora = linhas ?? antes?.linhas ?? 0
  if (!antes) {
    const jeito = Math.floor(sorte * JEITOS.length) % JEITOS.length
    return { memoria: { fase: 0, jeito, dias: 1, dia, linhas: linhasAgora, commits: commits ?? 0, presentes: PRESENTES.map(() => 0) }, novidade: 'nasceu' }
  }
  const m = { ...antes, linhas: linhasAgora, commits: commits ?? antes.commits, presentes: PRESENTES.map((_, i) => antes.presentes?.[i] ?? 0) }
  let novidade = ''
  if (commits != null && commits > antes.commits) novidade = 'commit'
  if (dia > antes.dia) {
    m.dia = dia
    m.dias = antes.dias + 1
    // Ausência só rende festa na volta; não há castigo por descansar.
    if (dia - antes.dia > 1) novidade = 'voltou'
    if (m.dias % DIAS_POR_PRESENTE === 0) {
      // Só entre os que ele menos trouxe: a coleção completa antes de repetir.
      const menos = Math.min(...m.presentes)
      const faltam = m.presentes.flatMap((n, i) => (n === menos ? [i] : []))
      const qual = faltam[Math.floor(sorte * faltam.length) % faltam.length]
      m.presentes[qual]++
      novidade = 'presente-' + PRESENTES[qual]
    }
    if (faseDoProjeto(linhasAgora) > antes.fase) {
      m.fase = antes.fase + 1
      novidade = 'cresceu'
    }
  }
  return { memoria: m, novidade }
}

// ---------------------------------------------------------------- saúde
export const MS_RESFRIADO = 10 * 60_000
export const SAO = { falhas: 0, acertos: 0, doenteDesde: 0 }

/** Três falhas seguidas, ou um turno que falhou, resfriam; três acertos seguidos curam. */
export function sentir(corpo, tipo, agora) {
  if (tipo === 'acerto') {
    const acertos = corpo.acertos + 1
    return { falhas: 0, acertos, doenteDesde: acertos >= 3 ? 0 : corpo.doenteDesde }
  }
  const falhas = corpo.falhas + 1
  return { falhas, acertos: 0, doenteDesde: tipo === 'turno' || falhas >= 3 ? agora : corpo.doenteDesde }
}

/** Como ele está: resfriado passa sozinho em dez minutos; os outros dois seguem o uso da conta. */
export function saude(corpo, uso, agora) {
  // Cansado vem antes: no limite da conta os turnos falham, e a causa é o uso.
  if ((uso.cincoHoras ?? 0) >= 85) return 'cansado'
  if (corpo.doenteDesde && agora - corpo.doenteDesde < MS_RESFRIADO) return 'resfriado'
  if ((uso.contexto ?? 0) >= 85) return 'cheio'
  return 'bem'
}

export const EXPLICA_SAUDE = {
  bem: '',
  resfriado: 'Resfriado: houve falhas seguidas. Sara com três ações certas ou em 10 minutos.',
  cansado: 'Cansado: o uso de 5 horas passou de 85%. Melhora quando o uso baixar.',
  cheio: 'Barriga cheia: o contexto passou de 85%. Melhora ao compactar ou abrir outra sessão.',
}

// ---------------------------------------------------------------- chicote
/** Só há chicotada com ação de agente em andamento, e nunca enquanto ele espera a pessoa. */
export const podeChicotear = ({ agindo, humor }) => agindo === true && humor !== 'esperando'

// ---------------------------------------------------------------- olhar e teclas
export const SETAS = { cima: [0, -1], baixo: [0, 1], esquerda: [-1, 0], direita: [1, 0] }

/** Direção do olhar até um ponto, a partir dos olhos: -1, 0 ou 1 em cada eixo. */
export const olharPara = (dx, dy) => [Math.abs(dx) > 14 ? Math.sign(dx) : 0, Math.abs(dy) > 20 ? Math.sign(dy) : 0]

/**
 * Transforma categorias de tecla em reação. Guarda só horários dos últimos segundos, na
 * memória: não sabe que letra foi e nada sai daqui.
 */
export function criarTeclado() {
  let toques = []
  let apagadas = []
  return (tipo, agora) => {
    if (SETAS[tipo]) return { olhar: SETAS[tipo] }
    if (tipo === 'enter') {
      toques = []
      return { reacao: 'enter' }
    }
    if (tipo === 'apaga') {
      apagadas = [...apagadas.filter(t => agora - t < 3000), agora]
      if (apagadas.length < 10) return null
      apagadas = []
      return { reacao: 'varrer' }
    }
    // O Windows avisa ao apertar e ao soltar: 18 avisos em 2 s são umas nove teclas.
    toques = [...toques.filter(t => agora - t < 2000), agora]
    return toques.length >= 18 ? { reacao: 'digitar' } : null
  }
}

// ---------------------------------------------------------------- variedade
/**
 * Sorteio de sacola: sai tudo antes de repetir, e a primeira da sacola nova nunca é a
 * última da velha. `pesos` põe mais cópias do que combina com o jeito dele.
 */
export function criarSacola(itens, pesos = {}, acaso = Math.random) {
  let sacola = []
  let ultima = null
  return () => {
    if (!sacola.length) {
      sacola = itens.flatMap(i => Array(pesos[i] ?? 1).fill(i))
      for (let i = sacola.length - 1; i > 0; i--) {
        const j = Math.floor(acaso() * (i + 1))
        ;[sacola[i], sacola[j]] = [sacola[j], sacola[i]]
      }
    }
    let k = sacola.findIndex(i => i !== ultima)
    if (k < 0) {
      if (itens.length < 2) k = 0
      else {
        sacola = []
        const outros = itens.filter(i => i !== ultima)
        return (ultima = outros[Math.floor(acaso() * outros.length)])
      }
    }
    return (ultima = sacola.splice(k, 1)[0])
  }
}

/** O que ele faz sozinho e quanto cada jeito prefere. */
export const PASSATEMPOS = ['passear', 'correr', 'plataforma', 'espiar', 'janela', 'dancar', 'malabar', 'cochilar']
export const GOSTOS = {
  curioso: { espiar: 3, janela: 2, passear: 2 },
  dorminhoco: { cochilar: 3, janela: 2 },
  palhaco: { dancar: 3, malabar: 3 },
  valente: { correr: 3, plataforma: 3 },
}
export const DESVIOS = ['pular', 'abaixar', 'inclinar', 'fugir']
