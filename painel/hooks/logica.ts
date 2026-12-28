// Lógica pura do painel: sem `$`, para os testes chamarem direto.
import type { Humor, Saude, TarefaSeiva, Tentativa, Vida } from '../types'
import { EXPLICA_SAUDE, FASES, JEITOS, NOME_JEITO, PRESENTES } from './regras.js'
import { ACOES, LADO, desenhar } from './sprite.js'

/** Igual ao STALE_MINUTES do estado_tarefa.py: running sem sinal por mais que isso é suspeita de queda. */
export const MINUTOS_SEM_SINAL = 15
/** Depois de terminar, tanto tempo parado vira sono. */
export const MS_ATE_DORMIR = 5 * 60 * 1000
/** estado.json maior que isso não é lido a cada volta (a foto da base antiga chegava a 23 MB). */
export const BYTES_MAX_ESTADO = 2 * 1024 * 1024

export type HumorVisto = Humor | 'dormindo'

/** O humor que o painel mostra: terminado ou ocioso há muito tempo vira sono. */
export function humorVisto(humor: Humor, desde: number, agora: number): HumorVisto {
  if ((humor === 'terminou' || humor === 'ocioso') && agora - desde > MS_ATE_DORMIR) return 'dormindo'
  return humor
}

export const ROTULO: Record<HumorVisto, string> = {
  ocioso: 'À toa',
  pensando: 'Pensando',
  trabalhando: 'Trabalhando',
  esperando: 'Esperando você',
  terminou: 'Terminou',
  erro: 'Deu erro',
  interrompido: 'Interrompido',
  compactando: 'Compactando o contexto',
  dormindo: 'Dormindo',
}

/** Cara em texto para o terminal, que não desenha Svg. */
export const CARA: Record<HumorVisto, string> = {
  ocioso: '(•‿•)',
  pensando: '(°ᴗ°)…',
  trabalhando: '(•̀ᴗ•́)و',
  esperando: '(•o•)!',
  terminou: '(^‿^)✓',
  erro: '(×_×)',
  interrompido: '(-_-)',
  compactando: '(>‿<)',
  dormindo: '(-‿-)zz',
}

export function duracao(ms: number): string {
  const s = Math.max(0, Math.floor(ms / 1000))
  if (s < 60) return s + ' s'
  const m = Math.floor(s / 60)
  if (m < 60) return m + ' min'
  return Math.floor(m / 60) + ' h ' + (m % 60) + ' min'
}

/** Barra de uso em texto, para onde não há Progress: "Contexto  ████░░░░░░ 40%". */
export function barraTexto(rotulo: string, pct: number, largura = 10): string {
  const cheio = Math.max(0, Math.min(largura, Math.round((pct / 100) * largura)))
  return rotulo.padEnd(14) + '█'.repeat(cheio) + '░'.repeat(largura - cheio) + ' ' + Math.round(pct) + '%'
}

const FEITA = /^(feita|pulada)\b/

type Etapa = { name?: string; status?: string }

/** Primeira etapa nem feita nem pulada, como o PROXIMA do progresso.sh; "concluída" se não sobra nenhuma. */
export function etapaAtual(etapas: Record<string, Etapa>): string {
  const chaves = Object.keys(etapas).sort((a, b) => Number(a) - Number(b))
  for (const n of chaves) {
    const s = etapas[n] ?? {}
    if (!FEITA.test(s.status ?? '')) {
      const status = (s.status ?? 'pendente').split(':')[0]
      return n + ' ' + (s.name ?? '') + (status === 'pendente' ? '' : ' · ' + status)
    }
  }
  return 'concluída'
}

type Tent = {
  agent?: string
  status?: string
  terminal?: unknown
  last_seen_at?: string
  started_at?: string
  model?: string | null
  model_category?: string | null
}

/** Lê o estado.json de uma tarefa; texto inválido vira null, sem quebrar o painel. */
export function lerEstado(nome: string, texto: string, mexidaEm: number, agora: number): TarefaSeiva | null {
  let estado: { stages?: Record<string, Etapa>; attempts?: Record<string, Tent> }
  try {
    estado = JSON.parse(texto)
  } catch {
    return null
  }
  if (!estado || typeof estado !== 'object' || !estado.stages) return null
  const tentativas: Tentativa[] = []
  for (const [id, a] of Object.entries(estado.attempts ?? {})) {
    if (a.terminal != null) continue
    if (a.status !== 'running' && a.status !== 'interrompida') continue
    const visto = Date.parse(a.last_seen_at ?? a.started_at ?? '')
    const minutos = Number.isFinite(visto) ? Math.floor((agora - visto) / 60000) : 0
    const situacao =
      a.status === 'interrompida' ? 'interrompida' : minutos > MINUTOS_SEM_SINAL ? 'sem-sinal' : 'rodando'
    tentativas.push({
      id,
      agente: a.agent ?? '?',
      categoria: a.model_category ?? '',
      modelo: a.model ?? '',
      situacao,
      minutos,
    })
  }
  return { nome, etapa: etapaAtual(estado.stages), tentativas, parcial: false, mexidaEm }
}

/** Para estado.json grande demais: as etapas saem da tabela do progresso.md, sem tentativas. */
export function lerProgresso(nome: string, texto: string, mexidaEm: number): TarefaSeiva | null {
  const etapas: Record<string, Etapa> = {}
  for (const linha of texto.split('\n')) {
    const m = /^\|\s*(\d+)\s+([^|]*?)\s*\|\s*([^|]*?)\s*\|/.exec(linha)
    if (m?.[1]) etapas[m[1]] = { name: m[2] ?? '', status: m[3] ?? '' }
  }
  if (Object.keys(etapas).length === 0) return null
  return { nome, etapa: etapaAtual(etapas), tentativas: [], parcial: true, mexidaEm }
}

/** Abertas primeiro, depois as mais recentes; concluídas só se mexidas nas últimas 24 h. */
export function ordenar(tarefas: TarefaSeiva[], agora: number, limite = 4): TarefaSeiva[] {
  return tarefas
    .filter(t => t.etapa !== 'concluída' || agora - t.mexidaEm < 24 * 3600 * 1000)
    .sort((a, b) => {
      const aberta = Number(b.etapa !== 'concluída') - Number(a.etapa !== 'concluída')
      return aberta || b.mexidaEm - a.mexidaEm
    })
    .slice(0, limite)
}

const ACAO: Record<HumorVisto, string> = {
  ocioso: 'parado',
  pensando: 'pensar',
  trabalhando: 'correr',
  esperando: 'esperar',
  terminou: 'vencer',
  erro: 'erro',
  interrompido: 'sentar',
  compactando: 'pensar',
  dormindo: 'dormir',
}

/** Um quadro do sprite como caminhos de SVG, um por cor, juntando pontos vizinhos da mesma linha. */
function caminhos(px: Uint32Array): string {
  const porCor = new Map<number, string>()
  for (let y = 0; y < LADO; y++) {
    for (let x = 0; x < LADO; ) {
      const c = px[y * LADO + x] ?? 0
      let fim = x + 1
      while (fim < LADO && px[y * LADO + fim] === c) fim++
      if (c) porCor.set(c, (porCor.get(c) ?? '') + `M${x} ${y}h${fim - x}v1h${x - fim}z`)
      x = fim
    }
  }
  let tudo = ''
  for (const [c, d] of porCor) {
    const hex = [c & 255, (c >> 8) & 255, (c >> 16) & 255].map(v => v.toString(16).padStart(2, '0')).join('')
    tudo += `<path fill="#${hex}" d="${d}"/>`
  }
  return tudo
}

/** À toa ou depois de terminar, a saúde aparece na pose. Trabalhando, a pose é a do trabalho. */
function acaoDoPainel(h: HumorVisto, saude: Saude): string {
  return saude !== 'bem' && (h === 'ocioso' || h === 'terminou') ? saude : (ACAO[h] ?? 'parado')
}

const prontos = new Map<string, string>()

/** O Broto do painel: o mesmo sprite da área de trabalho, em até oito quadros trocados por SMIL. */
export function broto(h: HumorVisto, fase = 0, saude: Saude = 'bem'): string {
  const acao = acaoDoPainel(h, saude)
  const id = FASES[fase]?.id ?? 'bebe'
  const chave = acao + id
  const pronto = prontos.get(chave)
  if (pronto) return pronto
  const { n, fps } = ACOES[acao] ?? { n: 1, fps: 8 }
  let quadros = ''
  for (let q = 0; q < n; q++) {
    // Sem animação, só o primeiro quadro fica visível.
    const vez = Array.from({ length: n }, (_, k) => (k === q ? 1 : 0)).join(';')
    quadros += `<g opacity="${q === 0 ? 1 : 0}"><animate attributeName="opacity" calcMode="discrete" values="${vez}" dur="${n / fps}s" repeatCount="indefinite"/>${caminhos(desenhar(acao, q, { fase: id }).px)}</g>`
  }
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${LADO} ${LADO}" width="144" height="144" shape-rendering="crispEdges">${quadros}</svg>`
  prontos.set(chave, svg)
  return svg
}

/**
 * De onde a pessoa usa a sessão: o aplicativo, ou um terminal ou editor. Vazio quando
 * ninguém a vê, como num `claude -p`: aí não há Broto. O app só entra em `telas` quando
 * desenha algo do plugin; por isso vale também a `entrada`, que diz quem iniciou a sessão.
 */
export function ondeRoda(telas: readonly string[], entrada = ''): 'app' | 'terminal' | '' {
  if (telas.includes('terminal') || telas.includes('vscode')) return 'terminal'
  return telas.includes('desktop') || entrada === 'claude-desktop' ? 'app' : ''
}

/** As linhas do painel sobre a vida do Broto: fase, convivência, saúde e coleção. */
export function contarVida(v: Vida): string[] {
  const m = v.memoria
  if (!m) return []
  const fase = FASES[m.fase]
  const proxima = FASES[m.fase + 1]
  const n = (x: number) => x.toLocaleString('pt-BR')
  let cresce = ''
  if (proxima) cresce = m.linhas >= proxima.min ? ' · cresce no próximo dia de uso' : ' · ' + proxima.nome + ' com ' + n(proxima.min)
  const linhas = [
    (fase?.nome ?? '') + ' · ' + n(m.linhas) + (m.linhas === 1 ? ' linha' : ' linhas') + ' de código' + cresce,
    'Jeito: ' + NOME_JEITO[JEITOS[m.jeito] ?? 'curioso'] + ' · ' + m.dias + (m.dias === 1 ? ' dia juntos' : ' dias juntos'),
  ]
  if (v.saude !== 'bem') linhas.push(EXPLICA_SAUDE[v.saude])
  const tem = PRESENTES.flatMap((nome, i) => (m.presentes[i] ? [nome + (m.presentes[i] > 1 ? ' ×' + m.presentes[i] : '')] : []))
  if (tem.length) linhas.push('Presentes: ' + tem.join(', '))
  return linhas
}

/** O que o programa da área de trabalho lê, um arquivo por sessão. */
export type Recado = {
  sessao: string
  onde: 'app' | 'terminal'
  humor: Humor
  subagentes: number
  /** Ações de agente desde o começo da sessão. */
  golpes: number
  /** Há ação de agente em andamento agora. */
  agindo: boolean
  fase: number
  jeito: number
  saude: Saude
  novidade: { tipo: string; em: number }
  /** Última atividade. */
  em: number
}

export const recado = (r: Recado): string => JSON.stringify({ v: 3, ...r })
