// node --test painel/area-de-trabalho/*.test.*
const test = require('node:test')
const assert = require('node:assert')
const { comparar } = require('./teclas.cjs')

const olhada = (extra = {}, ...apertadas) => ({ apertadas: Object.fromEntries(apertadas.map(a => [a, true])), vez: Object.fromEntries(apertadas.map(a => [a, 0])), ritmo: 1, x: 5, y: 5, botao: false, ...extra })

test('a seta avisa uma vez ao apertar e de novo se ficar segurada', () => {
  assert.deepEqual(comparar(olhada(), olhada({ ritmo: 2 }, 'cima'), 10), ['cima'])
  assert.deepEqual(comparar(olhada({}, 'cima'), olhada({}, 'cima'), 50), [])
  assert.deepEqual(comparar(olhada({}, 'cima'), olhada({}, 'cima'), 100), ['cima'])
  assert.deepEqual(comparar(olhada({}, 'enter'), olhada({}, 'enter'), 900), [])
})

test('qualquer outra tecla chega só como "outra"; soltar uma das seis não conta', () => {
  assert.deepEqual(comparar(olhada(), olhada({ ritmo: 2 }), 10), ['outra'])
  assert.deepEqual(comparar(olhada({}, 'cima'), olhada({ ritmo: 2 }), 10), [])
  assert.deepEqual(comparar(olhada(), olhada(), 10), [])
})

test('mexer ou clicar o mouse não vira digitação', () => {
  assert.deepEqual(comparar(olhada(), olhada({ ritmo: 2, x: 9 }), 10), [])
  assert.deepEqual(comparar(olhada(), olhada({ ritmo: 2, botao: true }), 10), [])
  assert.deepEqual(comparar(olhada({ botao: true }), olhada({ ritmo: 2 }), 10), [])
})
