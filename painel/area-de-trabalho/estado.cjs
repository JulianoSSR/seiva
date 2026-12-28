// Junta o que cada sessão do Claude Code gravou em estado/<sessão>.json.
const fs = require('node:fs')
const path = require('node:path')

const MIN = 60_000
/** O plugin regrava o arquivo a cada 5 s; mudo por mais que isto, a sessão acabou. */
const MUDO = 15_000
/** Quem manda na cara do Broto quando há mais de uma sessão. */
const ORDEM = ['esperando', 'trabalhando', 'compactando', 'pensando', 'erro', 'terminou', 'interrompido', 'ocioso']

const SAUDES = ['bem', 'resfriado', 'cansado', 'cheio']

/** Sessões que ainda dão sinal. `mudo` vem do relógio do Windows, que o do WSL pode atrasar. */
const vivas = sessoes => sessoes.filter(s => s && s.mudo < MUDO)

/**
 * O Broto pode ficar na tela? Só com sessão viva. A do terminal vale por si; a do
 * aplicativo exige a janela dele, porque o motor no WSL pode seguir rodando sem ela.
 */
function podeFicar(sessoes, temJanela) {
  const v = vivas(sessoes)
  return v.some(s => s.onde === 'terminal') || (v.some(s => s.onde === 'app') && temJanela())
}

/** A novidade vale por um minuto depois de acontecer, no relógio da própria sessão. */
function fresca(s) {
  const n = s?.novidade
  if (typeof n?.tipo !== 'string' || !n.tipo || Number(s.em) - Number(n.em) > MIN) return null
  return { tipo: n.tipo, id: s.sessao + n.em }
}

/** Resumo das sessões vivas: humor mais importante, agentes auxiliares, chicotadas e o Broto do projeto. */
function juntar(sessoes, vistos, agora) {
  let humor = 'dormindo'
  let subagentes = 0
  let golpes = 0
  let agindo = false
  // Cada projeto tem o seu Broto: aparece o da sessão usada por último.
  let dono = null
  for (const s of vivas(sessoes)) {
    if (typeof s.sessao !== 'string' || !ORDEM.includes(s.humor)) continue
    const idade = agora - Number(s.em || 0)
    const antes = vistos.get(s.sessao)
    const total = Number(s.golpes) || 0
    // A primeira leitura só marca o ponto de partida: nada de chicotada atrasada.
    if (antes !== undefined && total > antes) golpes += total - antes
    vistos.set(s.sessao, total)
    if (s.agindo === true) agindo = true
    if (!dono || Number(s.em || 0) > Number(dono.em || 0)) dono = s
    // Aberta, mas sem novidade há cinco minutos: o Broto dorme.
    if (['terminou', 'ocioso', 'erro', 'interrompido'].includes(s.humor) && idade > 5 * MIN) continue
    subagentes += Math.max(0, Number(s.subagentes) || 0)
    if (humor === 'dormindo' || ORDEM.indexOf(s.humor) < ORDEM.indexOf(humor)) humor = s.humor
  }
  return {
    humor,
    subagentes,
    golpes: Math.min(golpes, 6),
    agindo,
    fase: Number(dono?.fase) || 0,
    jeito: Number(dono?.jeito) || 0,
    saude: SAUDES.includes(dono?.saude) ? dono.saude : 'bem',
    novidade: fresca(dono),
  }
}

function lerPasta(pasta, agora) {
  const lidas = []
  for (const nome of fs.readdirSync(pasta)) {
    if (!nome.endsWith('.json')) continue
    const arq = path.join(pasta, nome)
    try {
      const info = fs.statSync(arq)
      if (agora - info.mtimeMs > 24 * 60 * MIN) fs.unlinkSync(arq)
      else if (info.size < 4096) lidas.push({ ...JSON.parse(fs.readFileSync(arq, 'utf8')), mudo: agora - info.mtimeMs })
    } catch {
      // Arquivo no meio da gravação: a próxima volta lê.
    }
  }
  return lidas
}

module.exports = { juntar, lerPasta, podeFicar }
