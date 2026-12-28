// node --test painel/area-de-trabalho/estado.test.cjs
const test = require('node:test')
const assert = require('node:assert')
const { juntar, podeFicar } = require('./estado.cjs')

const AGORA = 100 * 60_000
const s = (sessao, humor, golpes, minutos = 0, subagentes = 0) => ({ sessao, humor, golpes, subagentes, em: AGORA - minutos * 60_000, mudo: 1000, onde: 'app' })

test('a primeira leitura não solta chicotada atrasada; as novas somam entre sessões', () => {
  const vistos = new Map()
  assert.equal(juntar([s('a', 'trabalhando', 40), s('b', 'pensando', 3)], vistos, AGORA).golpes, 0)
  assert.equal(juntar([s('a', 'trabalhando', 42), s('b', 'pensando', 4)], vistos, AGORA).golpes, 3)
  assert.equal(juntar([s('a', 'trabalhando', 42), s('b', 'pensando', 4)], vistos, AGORA).golpes, 0)
})

test('contador que recomeça não vira chicotada negativa nem trava', () => {
  const vistos = new Map([['a', 50]])
  assert.equal(juntar([s('a', 'trabalhando', 1)], vistos, AGORA).golpes, 0)
  assert.equal(juntar([s('a', 'trabalhando', 2)], vistos, AGORA).golpes, 1)
})

test('quem espera a pessoa vence; sem novidade dorme, mas trabalho longo segue', () => {
  const v = new Map()
  assert.equal(juntar([s('a', 'trabalhando', 0, 0, 2), s('b', 'esperando', 0, 1, 1)], v, AGORA).humor, 'esperando')
  assert.equal(juntar([s('b', 'terminou', 0, 6)], v, AGORA).humor, 'dormindo')
  assert.equal(juntar([s('a', 'trabalhando', 0, 40)], v, AGORA).humor, 'trabalhando')
  assert.equal(juntar([null, { sessao: 1, mudo: 0 }, s('c', 'inventado', 9)], v, AGORA).humor, 'dormindo')
})

test('sessão sem sinal não conta para nada', () => {
  const morta = { ...s('a', 'trabalhando', 9, 0, 2), mudo: 16_000 }
  assert.deepEqual(juntar([morta], new Map([['a', 0]]), AGORA), { humor: 'dormindo', subagentes: 0, golpes: 0 })
})

test('o Broto só fica com sessão viva, e a do aplicativo exige a janela', () => {
  const app = s('a', 'ocioso', 0)
  const terminal = { ...app, onde: 'terminal' }
  const [sim, nao] = [() => true, () => false]
  assert.equal(podeFicar([], sim), false)
  assert.equal(podeFicar([app], sim), true)
  assert.equal(podeFicar([app], nao), false)
  assert.equal(podeFicar([terminal], nao), true)
  assert.equal(podeFicar([{ ...app, mudo: 16_000 }, { ...terminal, mudo: 16_000 }], sim), false)
  assert.equal(podeFicar([{ ...app, onde: '' }, null], sim), false)
})
