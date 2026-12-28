// Pergunta ao Windows se o aplicativo Claude tem alguma janela aberta. Minimizada conta;
// fechada para perto do relógio, não. O aplicativo mantém vários processos sem janela,
// por isso procurar só pelo processo daria "aberto" quase sempre.
// Também diz se essa janela está na frente e onde ela fica; o título nunca é lido.
const FERRAMENTA = 0x80
const CONSULTA = 0x1000

function criarOlheiro() {
  const koffi = require('koffi')
  const u = koffi.load('user32.dll')
  const n = koffi.load('kernel32.dll')
  koffi.proto('int __stdcall CadaJanela(void *h, intptr_t l)')
  const EnumWindows = u.func('int __stdcall EnumWindows(CadaJanela *f, intptr_t l)')
  const IsWindowVisible = u.func('int __stdcall IsWindowVisible(void *h)')
  const GetWindowTextLengthW = u.func('int __stdcall GetWindowTextLengthW(void *h)')
  const GetWindowLongW = u.func('int32_t __stdcall GetWindowLongW(void *h, int i)')
  const GetWindowThreadProcessId = u.func('uint32_t __stdcall GetWindowThreadProcessId(void *h, _Out_ uint32_t *p)')
  koffi.struct('Lugar', { esq: 'int32_t', alto: 'int32_t', dir: 'int32_t', baixo: 'int32_t' })
  const GetForegroundWindow = u.func('void* __stdcall GetForegroundWindow()')
  const GetWindowRect = u.func('int __stdcall GetWindowRect(void *h, _Out_ Lugar *r)')
  const OpenProcess = n.func('void* __stdcall OpenProcess(uint32_t a, int b, uint32_t p)')
  const CloseHandle = n.func('int __stdcall CloseHandle(void *h)')
  const QueryFullProcessImageNameW = n.func('int __stdcall QueryFullProcessImageNameW(void *h, uint32_t f, _Out_ uint16_t *b, _Inout_ uint32_t *t)')

  const programa = pid => {
    const h = OpenProcess(CONSULTA, 0, pid)
    if (!h) return ''
    const letras = new Uint16Array(520)
    const tamanho = [letras.length]
    const ok = QueryFullProcessImageNameW(h, 0, letras, tamanho)
    CloseHandle(h)
    return ok ? String.fromCharCode(...letras.subarray(0, tamanho[0])) : ''
  }

  const doClaude = h => {
    const pid = [0]
    GetWindowThreadProcessId(h, pid)
    return /\\claude\.exe$/i.test(programa(pid[0]))
  }

  const aberto = () => {
    let achou = false
    EnumWindows(h => {
      if (!IsWindowVisible(h) || GetWindowTextLengthW(h) === 0 || GetWindowLongW(h, -20) & FERRAMENTA) return 1
      achou = doClaude(h)
      return achou ? 0 : 1
    }, 0)
    return achou
  }

  /** Lugar da janela do Claude, em pontos físicos, quando ela está na frente; senão, null. */
  let ultima = null
  let era = false
  const frente = () => {
    const h = GetForegroundWindow()
    if (!h) return null
    const id = koffi.address(h)
    if (id !== ultima) {
      ultima = id
      era = doClaude(h)
    }
    const r = {}
    return era && GetWindowRect(h, r) ? { x: r.esq, y: r.alto, width: r.dir - r.esq, height: r.baixo - r.alto } : null
  }
  return { aberto, frente }
}

module.exports = { criarOlheiro }
