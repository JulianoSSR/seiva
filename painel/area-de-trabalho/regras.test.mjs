// node --test painel/area-de-trabalho/*.test.*
import test from 'node:test'
import assert from 'node:assert'
import * as R from '../hooks/regras.js'
import { ACOES, desenhar } from '../hooks/sprite.js'

const vida = (antes, linhas, dia, commits = 5) => R.viver(antes, { linhas, commits, dia, sorte: 0 })

test('os limites de cada fase', () => {
  const id = n => R.FASES[R.faseDoProjeto(n)].id
  assert.deepEqual([0, 1999, 2000, 9999, 10000, 49999, 50000, 149999, 150000].map(id), ['bebe', 'bebe', 'crianca', 'crianca', 'jovem', 'jovem', 'adulto', 'adulto', 'mestre'])
})

test('conta só código, sem dependência, gerado nem documento', () => {
  const saida = ['src/a.js\x0010', 'node_modules/x/b.js\x00999', 'web/dist/c.js\x00999', 'd.min.js\x00999', 'tipos.d.ts\x00999', 'README.md\x00999', 'package-lock.json\x00999', 'nome:com:dois.py\x005', ''].join('\n')
  assert.equal(R.contarLinhas(saida), 15)
})

test('nasce bebê mesmo em projeto enorme, sobe uma fase por dia e não encolhe', () => {
  let { memoria: m, novidade } = vida(undefined, 178_681, 100)
  assert.equal(novidade, 'nasceu')
  assert.equal(m.fase, 0)
  assert.equal(vida(m, 178_681, 100).memoria.fase, 0)
  const fases = []
  for (let d = 101; d <= 106; d++) fases.push((m = vida(m, 178_681, d).memoria).fase)
  assert.deepEqual(fases, [1, 2, 3, 4, 4, 4])
  assert.equal(vida(m, 10, 107).memoria.fase, 4)
})

test('descansar não custa nada; volta e commit novo rendem festa', () => {
  const m = vida(undefined, 100, 100).memoria
  const volta = vida(m, 100, 140)
  assert.equal(volta.novidade, 'voltou')
  assert.equal(volta.memoria.fase, m.fase)
  assert.equal(volta.memoria.dias, 2)
  assert.equal(vida(m, 100, 100, 6).novidade, 'commit')
  assert.equal(vida(m, 100, 100, 5).novidade, '')
  // Sem git na hora, fica o que ele já sabia.
  assert.deepEqual(R.viver(m, { linhas: null, commits: null, dia: 100, sorte: 0 }).memoria, m)
})

test('a coleção completa antes de repetir presente', () => {
  let m = vida(undefined, 0, 1).memoria
  for (let d = 2; d <= 24; d++) m = vida(m, 0, d).memoria
  assert.deepEqual(m.presentes, R.PRESENTES.map(() => 1))
})

test('o código do projeto não mostra o caminho e distingue projetos', () => {
  assert.match(R.codigo('/home/eu/loja'), /^[a-z0-9]+$/)
  assert.notEqual(R.codigo('/home/eu/loja'), R.codigo('/home/eu/loja2'))
})

test('saúde: adoece com três falhas ou turno falho, sara com três acertos ou dez minutos', () => {
  const passar = (tipos, c = R.SAO) => tipos.reduce((x, t) => R.sentir(x, t, 1000), c)
  const ver = (c, agora = 1000, uso = {}) => R.saude(c, uso, agora)
  assert.equal(ver(passar(['falha', 'falha'])), 'bem')
  assert.equal(ver(passar(['falha', 'falha', 'acerto', 'falha'])), 'bem')
  const doente = passar(['falha', 'falha', 'falha'])
  assert.equal(ver(doente), 'resfriado')
  assert.equal(ver(passar(['turno'])), 'resfriado')
  assert.equal(ver(passar(['acerto', 'acerto'], doente)), 'resfriado')
  assert.equal(ver(passar(['acerto', 'acerto', 'acerto'], doente)), 'bem')
  assert.equal(ver(doente, 1000 + R.MS_RESFRIADO), 'bem')
  assert.equal(ver(R.SAO, 0, { cincoHoras: 85 }), 'cansado')
  assert.equal(ver(doente, 1000, { cincoHoras: 100 }), 'cansado')
  assert.equal(ver(R.SAO, 0, { cincoHoras: 84, contexto: 90 }), 'cheio')
})

test('chicote só com agente em ação, e nunca enquanto espera a pessoa', () => {
  assert.equal(R.podeChicotear({ agindo: true, humor: 'trabalhando' }), true)
  assert.equal(R.podeChicotear({ agindo: true, humor: 'terminou' }), true) // subagente em segundo plano
  assert.equal(R.podeChicotear({ agindo: false, humor: 'trabalhando' }), false)
  assert.equal(R.podeChicotear({ agindo: true, humor: 'esperando' }), false)
})

test('teclas: seta vira olhar, ritmo e quantidade viram reação', () => {
  const t = R.criarTeclado()
  assert.deepEqual(t('cima', 0).olhar, [0, -1])
  assert.deepEqual(t('esquerda', 0).olhar, [-1, 0])
  assert.equal(t('enter', 0).reacao, 'enter')
  const rapido = Array.from({ length: 18 }, (_, i) => t('outra', 1000 + i * 100))
  assert.equal(rapido[16], null)
  assert.equal(rapido[17].reacao, 'digitar')
  const lento = R.criarTeclado()
  for (let i = 0; i < 40; i++) assert.equal(lento('outra', i * 200), null)
  const apaga = Array.from({ length: 10 }, (_, i) => lento('apaga', i * 100))
  assert.equal(apaga[8], null)
  assert.equal(apaga[9].reacao, 'varrer')
})

test('olhar até um ponto', () => {
  assert.deepEqual(R.olharPara(100, -100), [1, -1])
  assert.deepEqual(R.olharPara(-100, 5), [-1, 0])
  assert.deepEqual(R.olharPara(3, 60), [0, 1])
})

test('o sorteio nunca repete a última, nem com peso, e tudo aparece', () => {
  for (const pesos of [{}, ...Object.values(R.GOSTOS), { correr: 30 }]) {
    const tirar = R.criarSacola(R.PASSATEMPOS, pesos)
    const saiu = Array.from({ length: 400 }, tirar)
    assert.ok(saiu.every((x, i) => i === 0 || x !== saiu[i - 1]))
    assert.equal(new Set(saiu).size, R.PASSATEMPOS.length)
  }
})

test('todo quadro de toda ação, em toda fase, cabe na grade; o olhar muda o desenho', () => {
  for (const { id } of R.FASES) {
    for (const [acao, { n }] of Object.entries(ACOES)) {
      for (let q = 0; q < n; q++) assert.ok(desenhar(acao, q, { fase: id }).px.some(Boolean), id + acao)
    }
    const visto = [[0, 0], [0, -1], [0, 1], [1, 0]].map(olhar => desenhar('parado', 0, { fase: id, olhar }).px.join())
    assert.equal(new Set(visto).size, 4)
  }
})
