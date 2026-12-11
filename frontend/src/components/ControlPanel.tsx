import { useState } from 'react'

type Actuator = 'fan' | 'light'

type Action = 'on' | 'off' | 'auto'

type CommandStatus =
  | 'idle'
  | 'pending'
  | 'confirmed'
  | 'rejected'
  | 'timeout'
  | 'failed'

type EquipmentState = Action | 'unknown'

const STATUS_LABELS: Record<CommandStatus, string> = {
  idle: 'Nenhum comando enviado',
  pending: 'A aguardar confirmação...',
  confirmed: 'Comando confirmado',
  rejected: 'Comando rejeitado',
  timeout: 'Comando não confirmado em 5 segundos',
  failed: 'Falha de comunicação',
}

function stateLabel(state: EquipmentState) {
  switch (state) {
    case 'on':
      return 'Ligado'
    case 'off':
      return 'Desligado'
    case 'auto':
      return 'Automático'
    default:
      return 'Desconhecido'
  }
}

function delay(ms: number) {
  return new Promise<void>(resolve => {
    window.setTimeout(resolve, ms)
  })
}

export default function ControlPanel() {
  const [fanState, setFanState] =
    useState<EquipmentState>('unknown')

  const [lightState, setLightState] =
    useState<EquipmentState>('unknown')

  const [status, setStatus] =
    useState<CommandStatus>('idle')

  const [busy, setBusy] = useState(false)

  const [lastCommand, setLastCommand] = useState('')

  const [error, setError] = useState('')

  const [commandId, setCommandId] = useState('')

  async function sendCommand(
    actuator: Actuator,
    action: Action
  ) {
    if (busy) return

    setBusy(true)
    setStatus('pending')
    setError('')
    setCommandId('')

    const equipment =
      actuator === 'fan'
        ? 'Ventoinha'
        : 'Iluminação LED'

    setLastCommand(
      `${equipment}: ${stateLabel(action)}`
    )

    function invalidateState() {
      if (actuator === 'fan') {
        setFanState('unknown')
      } else {
        setLightState('unknown')
      }
    }

    try {
      const response = await fetch(
        '/api/v1/commands/test',
        {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
          },
          body: JSON.stringify({
            actuator,
            action,
          }),
          signal: AbortSignal.timeout(4000),
        }
      )

      const data = await response.json()

      if (!response.ok) {
        throw new Error(
          data.error || 'Não foi possível enviar o comando.'
        )
      }

      const id = data.command.command_id

      if (typeof id !== 'string') {
        throw new Error('Identificador de comando inválido.')
      }

      setCommandId(id)

      // Consultar o backend até obter um estado final.
      for (let attempt = 0; attempt < 20; attempt++) {
        const check = await fetch(
          `/api/v1/commands/test/${encodeURIComponent(id)}`,
          {
            cache: 'no-store',
            signal: AbortSignal.timeout(2000),
          }
        )

        if (!check.ok) {
          throw new Error(
            'Não foi possível consultar o comando.'
          )
        }

        const result = await check.json()

        if (result.status === 'confirmed') {
          const confirmedState = result.ack?.state

          if (
            confirmedState !== action ||
            result.ack?.applied !== true
          ) {
            throw new Error('Confirmação inválida.')
          }

          if (actuator === 'fan') {
            setFanState(confirmedState)
          } else {
            setLightState(confirmedState)
          }

          setStatus('confirmed')
          return
        }

        if (
          result.status === 'timeout' ||
          result.status === 'rejected' ||
          result.status === 'failed'
        ) {
          invalidateState()
          setStatus(result.status)
          return
        }

        if (result.status !== 'pending') {
          throw new Error('Estado de comando desconhecido.')
        }

        await delay(350)
      }

      invalidateState()
      setStatus('failed')
      setError('Não foi possível determinar o estado final.')

    } catch (err) {
      invalidateState()
      setStatus('failed')

      setError(
        err instanceof Error
          ? err.message
          : 'Erro inesperado de comunicação.'
      )

    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="remote-control-panel">

      <div className="panel-heading">
        <div>
          <p className="card-label">
            Comunicação bidirecional
          </p>

          <h2>Controlo dos equipamentos</h2>
        </div>

        <span className="remote-test-badge">
          MODO DE TESTE
        </span>
      </div>

      <p className="footnote">
        Os comandos são enviados por MQTT para um
        dispositivo fictício. Nenhum equipamento
        físico é acionado neste modo.
      </p>

      <div className="remote-control-grid">

        <article className="remote-equipment">

          <p className="card-label">Ventilação</p>

          <h3>Ventoinha</h3>

          <p>Último estado confirmado:</p>

          <strong className="remote-state">
            {stateLabel(fanState)}
          </strong>

          <div className="remote-actions">

            <button
              type="button"
              disabled={busy}
              onClick={() => sendCommand('fan', 'on')}
            >
              Ligar
            </button>

            <button
              type="button"
              disabled={busy}
              onClick={() => sendCommand('fan', 'off')}
            >
              Desligar
            </button>

            <button
              type="button"
              disabled={busy}
              onClick={() => sendCommand('fan', 'auto')}
            >
              Automático
            </button>

          </div>

        </article>

        <article className="remote-equipment">

          <p className="card-label">
            Iluminação
          </p>

          <h3>Barras LED</h3>

          <p>Último estado confirmado:</p>

          <strong className="remote-state">
            {stateLabel(lightState)}
          </strong>

          <div className="remote-actions">

            <button
              type="button"
              disabled={busy}
              onClick={() => sendCommand('light', 'on')}
            >
              Ligar
            </button>

            <button
              type="button"
              disabled={busy}
              onClick={() => sendCommand('light', 'off')}
            >
              Desligar
            </button>

          </div>

        </article>

      </div>

      <div
        className={`remote-command-status ${status}`}
        aria-live="polite"
      >

        <p className="card-label">
          Estado do último comando
        </p>

        {lastCommand && <p>{lastCommand}</p>}

        <strong>{STATUS_LABELS[status]}</strong>

        {commandId && (
          <p className="remote-command-id">
            ID: {commandId}
          </p>
        )}

        {error && (
          <p className="remote-error">{error}</p>
        )}

      </div>

      <p className="footnote">
        O modo automático da ventoinha corresponde
        às regras locais do ESP32. A confirmação
        apresentada nesta fase é exclusivamente
        proveniente do simulador de comandos.
      </p>

    </section>
  )
}
