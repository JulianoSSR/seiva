// Liga a janela ao processo principal: só recebe avisos, nunca pede nada ao sistema.
const { contextBridge, ipcRenderer } = require('electron')

contextBridge.exposeInMainWorld('broto', {
  ao: (canal, fn) => {
    if (['clique', 'estado', 'ajuste', 'tecla', 'ponteiro', 'janela'].includes(canal)) ipcRenderer.on(canal, (_, dado) => fn(dado))
  },
  pronto: () => ipcRenderer.send('pronto'),
})
