// Percebe que a pessoa está digitando, sem saber o quê. Pergunta ao Windows só duas coisas:
// se uma de seis teclas está apertada (setas, Enter e Backspace) e a hora da última atividade
// de teclado ou mouse. Não instala escuta, não lê letra e não guarda nada. Quem chama só
// pergunta com a janela do Claude na frente.
const SEIS = { cima: 0x26, baixo: 0x28, esquerda: 0x25, direita: 0x27, enter: 0x0d, apaga: 0x08 }
/** Tecla segurada conta de novo a cada tanto. */
const REPETE = 100

/**
 * Compara duas olhadas e diz que categorias avisar. `ritmo` é a hora da última atividade;
 * mudou sem o mouse ter mexido nem clicado, foi o teclado (a roda do mouse engana).
 */
function comparar(antes, agora, t) {
  const avisos = []
  let conhecida = false
  for (const nome of Object.keys(SEIS)) {
    if (agora.apertadas[nome] || antes.apertadas[nome]) conhecida = true
    if (!agora.apertadas[nome]) continue
    const nova = !antes.apertadas[nome]
    if (nova || (nome !== 'enter' && t - antes.vez[nome] >= REPETE)) {
      avisos.push(nome)
      agora.vez[nome] = t
    } else agora.vez[nome] = antes.vez[nome]
  }
  const mouse = agora.x !== antes.x || agora.y !== antes.y || agora.botao || antes.botao
  if (!conhecida && !mouse && agora.ritmo !== antes.ritmo) avisos.push('outra')
  return avisos
}

function criarTeclas() {
  const koffi = require('koffi')
  const u = koffi.load('user32.dll')
  koffi.struct('UltimaAtividade', { cbSize: 'uint32_t', dwTime: 'uint32_t' })
  const GetLastInputInfo = u.func('int __stdcall GetLastInputInfo(_Inout_ UltimaAtividade *p)')
  const GetAsyncKeyState = u.func('short __stdcall GetAsyncKeyState(int v)')
  let antes = null
  return {
    /** Avisos desde a última olhada; a primeira só marca o ponto de partida. */
    olhar(t, ponteiro, botao) {
      const info = { cbSize: 8, dwTime: 0 }
      GetLastInputInfo(info)
      const agora = { apertadas: {}, vez: {}, ritmo: info.dwTime, x: ponteiro.x, y: ponteiro.y, botao }
      for (const [nome, v] of Object.entries(SEIS)) agora.apertadas[nome] = (GetAsyncKeyState(v) & 0x8000) !== 0
      const avisos = antes ? comparar(antes, agora, t) : []
      antes = agora
      return avisos
    },
    esquecer() {
      antes = null
    },
  }
}

module.exports = { comparar, criarTeclas }
