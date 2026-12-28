// Responde "sim" ou "nao": o aplicativo Claude tem janela aberta agora?
// O plugin roda isto e termina na hora, para saber quando trazer o Broto de volta.
process.stdout.write(require('./claude-aberto.cjs').criarOlheiro().aberto() ? 'sim' : 'nao')
