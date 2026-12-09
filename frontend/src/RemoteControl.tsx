import { useEffect, useState } from 'react'
import { controlHeaders, startControlSession } from './controlSession'
type Action = 'fan_auto' | 'fan_on' | 'fan_off' | 'light_on' | 'light_off'
export default function RemoteControl({ deviceId, current, kind }: { deviceId?: string; current: boolean; kind: 'fan' | 'led' }) {
  const [ready, setReady] = useState(false)
  const [status, setStatus] = useState('A verificar ligação local')
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    let active = true
    async function check() {
      try {
        if (!await startControlSession()) { if (active) { setReady(false); setStatus('Sessão local indisponível — inicie a aplicação pelo lançador local') }; return }
        const r = await fetch('/api/v1/control/status', { headers: controlHeaders() })
        if (!r.ok) throw new Error()
        const data = await r.json()
        if (active) { setReady(data.ready === true); setStatus(previous => previous === 'A verificar ligação local' || previous.startsWith('Sessão local') || previous === 'Serviço de comandos indisponível' ? (data.ready ? 'Dispositivo online · pronto para comandos' : 'Sistema de comandos ou dispositivo indisponível') : previous) }
      } catch { if (active) { setReady(false); setStatus('Serviço de comandos indisponível') } }
    }
    void check()
    const id = window.setInterval(() => void check(), 5000)
    return () => { active = false; window.clearInterval(id) }
  }, [])
  async function send(action: Action) {
    if (!ready || !current || !deviceId || busy) return
    setBusy(true); setStatus('A enviar comando')
    try {
      const command_id = crypto.randomUUID().replaceAll('-', '')
      const response = await fetch('/api/v1/control/commands', { method: 'POST', headers: controlHeaders(), body: JSON.stringify({ action, device_id: deviceId, command_id }) })
      const body = await response.json()
      if (!response.ok) throw new Error(body.error || 'Pedido recusado')
      setStatus('Pedido enviado · a aguardar confirmação')
      for (let i=0; i<15; i++) {
        await new Promise(resolve => window.setTimeout(resolve, 1000))
        const r = await fetch(`/api/v1/control/commands/${command_id}`, { headers: controlHeaders() })
        if (!r.ok) throw new Error('Erro ao consultar confirmação')
        const result = await r.json()
        if (result.status === 'accepted') { setStatus('Comando aceite pelo ESP32 · atuação física não confirmada'); return }
        if (result.status === 'rejected') { setStatus('Comando rejeitado pelo ESP32'); return }
        if (result.status === 'timeout' || result.status === 'send_failed') { setStatus('Comando expirado ou sem resposta'); return }
      }
      setStatus('Comando expirado ou sem resposta')
    } catch (e) { setStatus(e instanceof Error ? e.message : 'Erro no comando') } finally { setBusy(false) }
  }
  const buttons: [string, Action][] = kind === 'fan' ? [['Automático','fan_auto'],['Manual · ligar','fan_on'],['Manual · desligar','fan_off']] : [['Ligar LED','light_on'],['Desligar LED','light_off']]
  return <div className="control-preview"><p className="card-label">Controlo local · {!current ? 'indisponível' : ready ? 'disponível' : 'indisponível'}</p><div>{buttons.map(([label,action]) => <button key={action} type="button" disabled={!ready || !current || busy} onClick={() => void send(action)}>{label}</button>)}</div><p role="status">{!current ? 'Indisponível: sem telemetria real recente'  : status}</p></div>
}
