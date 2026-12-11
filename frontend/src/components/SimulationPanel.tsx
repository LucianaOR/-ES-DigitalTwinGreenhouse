
import { useEffect, useState } from 'react'
import Greenhouse3D from './Greenhouse3D'

type SimulationPoint = {
  minute: number
  temperature_c: number
}

type SimulationResult = {
  status: string
  duration_minutes: number
  initial_temperature: number
  final_temperature: number
  minimum_temperature: number
  maximum_temperature: number
  results: SimulationPoint[]
}

type SimulationProps = {
  initialTemperature?: number
}

export default function SimulationPanel({
  initialTemperature
}: SimulationProps) {

  const [temperature, setTemperature] = useState(
    initialTemperature !== undefined
      && initialTemperature >= 5
      && initialTemperature <= 50
      ? initialTemperature
      : 24
  )

  const [outside, setOutside] = useState(20)
  const [duration, setDuration] = useState(30)

  const [fanOn, setFanOn] = useState(false)
  const [lightOn, setLightOn] = useState(true)
  const [heaterOn, setHeaterOn] = useState(false)
  const [irrigationOn, setIrrigationOn] = useState(false)

  const [result, setResult] =
    useState<SimulationResult | null>(null)

  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [simulationMinute, setSimulationMinute] =
  useState(0)

const [playing, setPlaying] = useState(false)

useEffect(() => {
  if (!playing || !result) return

  if (simulationMinute >= result.duration_minutes) {
    setPlaying(false)
    return
  }

  const timer = window.setTimeout(() => {
    setSimulationMinute(minute =>
      Math.min(
        minute + 1,
        result.duration_minutes
      )
    )
  }, 400)

  return () => window.clearTimeout(timer)

}, [playing, result, simulationMinute])

  function resetResult() {
    setResult(null)
    setError('')
    setPlaying(false)
    setSimulationMinute(0)
  }

  async function runSimulation() {
    setLoading(true)
    setError('')
    setResult(null)
    setPlaying(false)
    setSimulationMinute(0)

    try {
      const response = await fetch('/api/v1/simulation', {
        method: 'POST',

        headers: {
          'Content-Type': 'application/json'
        },

        body: JSON.stringify({
          initial_temperature: temperature,
          outside_temperature: outside,
          duration_minutes: duration,
          fan_on: fanOn,
          light_on: lightOn,
          heater_on: heaterOn
        })
      })

      const data = await response.json()

      if (!response.ok) {
        throw new Error(
          data.error || 'Não foi possível executar a simulação.'
        )
      }

      setResult(data)
      setSimulationMinute(0)
        setPlaying(true)

    } catch (error) {
      setError(
        error instanceof Error
          ? error.message
          : 'Erro de comunicação com o backend.'
      )

    } finally {
      setLoading(false)
    }
  }

  function resetSimulation() {
    setTemperature(
      initialTemperature !== undefined
        && initialTemperature >= 5
        && initialTemperature <= 50
        ? initialTemperature
        : 24
    )

    setOutside(20)
    setDuration(30)
    setFanOn(false)
    setLightOn(true)
    setHeaterOn(false)
    setIrrigationOn(false)
    resetResult()
  }

  return (
    <>
      <section className="telemetry-panel">

        <div className="panel-heading">
          <div>
            <p className="card-label">
              Ambiente virtual
            </p>

            <h2>Simulação ambiental</h2>
          </div>

          <span className="data-source test">
            Modo de simulação
          </span>
        </div>

        <p className="footnote">
          As alterações realizadas neste modo não
          acionam equipamentos físicos.
        </p>

        <fieldset
          className="simulation-fieldset"
          disabled={loading}
        >

          {/* Condições iniciais */}

          <h3>Condições da simulação</h3>

          <div className="simulation-inputs">

            <label>
              Temperatura interior inicial
              <strong>{temperature.toFixed(1)} °C</strong>

              <input
                type="range"
                min={5}
                max={50}
                step={0.5}
                value={temperature}
                onChange={e => {
                  setTemperature(Number(e.target.value))
                  resetResult()
                }}
              />
            </label>

            <label>
              Temperatura exterior
              <strong>{outside.toFixed(1)} °C</strong>

              <input
                type="range"
                min={5}
                max={40}
                step={0.5}
                value={outside}
                onChange={e => {
                  setOutside(Number(e.target.value))
                  resetResult()
                }}
              />
            </label>

            <label>
              Duração da simulação

              <select
                value={duration}
                onChange={e => {
                  setDuration(Number(e.target.value))
                  resetResult()
                }}
              >
                <option value={30}>30 minutos</option>
                <option value={60}>60 minutos</option>
                <option value={120}>120 minutos</option>
              </select>
            </label>

          </div>

          {/* Equipamentos virtuais */}

          <h3>Controlo dos equipamentos</h3>

          <div className="actuator-grid">

            <Actuator
              name="Ventoinha"
              description="Ventilação virtual"
              active={fanOn}
              onChange={() => {
                setFanOn(!fanOn)
                resetResult()
              }}
            />

            <Actuator
              name="Iluminação LED"
              description="Iluminação de crescimento"
              active={lightOn}
              onChange={() => {
                setLightOn(!lightOn)
                resetResult()
              }}
            />

            <Actuator
              name="Aquecedor"
              description="Aquecimento exclusivamente virtual"
              active={heaterOn}
              onChange={() => {
                setHeaterOn(!heaterOn)
                resetResult()
              }}
            />
            <Actuator
                name="Sistema de rega"
                description="Rega virtual por gotejamento"
                active={irrigationOn}
                onChange={() => {
                    setIrrigationOn(!irrigationOn)
                }}
                />

          </div>

          <div className="simulation-actions">

            <button
              type="button"
              className="simulation-primary"
              onClick={runSimulation}
            >
              Executar simulação
            </button>

            <button
              type="button"
              onClick={resetSimulation}
            >
              Repor parâmetros
            </button>

          </div>

        </fieldset>

        {loading && (
          <p role="status">A executar simulação...</p>
        )}

        {error && (
          <p className="simulation-error" role="alert">
            {error}
          </p>
        )}

        
{result && (
  <>
    <SimulationChart result={result} />

    <div className="simulation-player">

      <div className="panel-heading">
        <div>
          <p className="card-label">
            Evolução temporal
          </p>

          <h3>Reprodução da simulação</h3>
        </div>

        <span className="data-source simulation">
          Minuto {simulationMinute}
          {' / '}
          {result.duration_minutes}
        </span>
      </div>

      <div className="simulation-current">

        <span>Temperatura virtual atual</span>

        <strong>
          {(
            result.results[simulationMinute]
              ?.temperature_c ?? temperature
          ).toFixed(2)} °C
        </strong>

      </div>

      <input
        type="range"
        aria-label="Minuto da simulação"
        min={0}
        max={result.duration_minutes}
        step={1}
        value={simulationMinute}
        onChange={e => {
          setPlaying(false)
          setSimulationMinute(
            Number(e.target.value)
          )
        }}
      />

      <div className="simulation-actions">

        <button
          type="button"
          className="simulation-primary"
          onClick={() => {
            if (
              simulationMinute >=
              result.duration_minutes
            ) {
              setSimulationMinute(0)
              setPlaying(true)
            } else {
              setPlaying(!playing)
            }
          }}
        >
          {playing
            ? 'Pausar'
            : simulationMinute >=
                result.duration_minutes
              ? 'Repetir'
              : 'Reproduzir'}
        </button>

        <button
          type="button"
          onClick={() => {
            setPlaying(false)
            setSimulationMinute(0)
          }}
        >
          Voltar ao início
        </button>

        <button
          type="button"
          onClick={() => {
            setPlaying(false)

            setSimulationMinute(
              result.duration_minutes
            )
          }}
        >
          Ir para o fim
        </button>

      </div>

      <p className="footnote">
        Reprodução acelerada dos resultados
        calculados pelo modelo térmico.
      </p>

    </div>
  </>
)}


        <p className="footnote">
          Modelo térmico simplificado com parâmetros
          provisórios, ainda não calibrados
          experimentalmente. Os resultados são
          estimativas e não medições reais.
        </p>

      </section>

      {/* Modelo 3D exclusivamente virtual */}

      <Greenhouse3D
        temperature={
            result?.results[simulationMinute]
            ?.temperature_c ?? temperature
        }
        fanOn={fanOn}
        lightOn={lightOn}
        heaterOn={heaterOn}
        irrigationOn={irrigationOn}
        source="simulation"
        fresh={true}
        />

    </>
  )
}

// Cartões de controlo dos equipamentos

function Actuator({
  name,
  description,
  active,
  onChange
}: {
  name: string
  description: string
  active: boolean
  onChange: () => void
}) {
  return (
    <article className="actuator-card">

      <h4>{name}</h4>

      <p className="footnote">
        {description}
      </p>

      <span className={
        active
          ? 'actuator-state on'
          : 'actuator-state off'
      }>
        {active ? 'Ligado' : 'Desligado'}
      </span>

      <button
        type="button"
        aria-pressed={active}
        className={
          active
            ? 'actuator-button on'
            : 'actuator-button off'
        }
        onClick={onChange}
      >
        {active ? 'Desligar' : 'Ligar'}
      </button>

    </article>
  )
}

// Gráfico da evolução térmica prevista

function SimulationChart({
  result
}: {
  result: SimulationResult
}) {

  const values = result.results.map(
    point => point.temperature_c
  )

  const min = Math.min(...values) - 0.5
  const max = Math.max(...values) + 0.5
  const span = max - min

  const points = result.results.map(point => {
    const x = 50 +
      point.minute / result.duration_minutes * 530

    const y = 200 -
      (point.temperature_c - min) / span * 170

    return `${x},${y}`
  }).join(' ')

  return (
    <div className="simulation-results">

      <h3>Resultados da simulação</h3>

      <div className="simulation-summary">

        <div>
          <span>Temperatura inicial</span>
          <strong>
            {result.initial_temperature.toFixed(1)} °C
          </strong>
        </div>

        <div>
          <span>Temperatura final estimada</span>
          <strong>
            {result.final_temperature.toFixed(1)} °C
          </strong>
        </div>

        <div>
          <span>Variação de temperatura</span>
          <strong>
            {(result.final_temperature -
              result.initial_temperature).toFixed(2)} °C
          </strong>
        </div>

      </div>

      <div className="chart">

        <h3>Evolução prevista da temperatura</h3>

        <svg
          viewBox="0 0 600 245"
          role="img"
          aria-label="Gráfico da simulação térmica"
        >

          {Array.from({ length: 5 }, (_, i) => {
            const value = min + span * i / 4
            const y = 200 - i * 170 / 4

            return (
              <g key={i}>
                <line
                  x1={50}
                  y1={y}
                  x2={580}
                  y2={y}
                  className="gridline"
                />

                <text
                  x={42}
                  y={y + 4}
                  textAnchor="end"
                >
                  {value.toFixed(1)}°
                </text>
              </g>
            )
          })}

          <polyline
            points={points}
            fill="none"
            stroke="#e3a46f"
            strokeWidth={2.5}
          />

          <text x={50} y={225}>
            0 min
          </text>

          <text
            x={580}
            y={225}
            textAnchor="end"
          >
            {result.duration_minutes} min
          </text>

        </svg>

      </div>
    </div>
  )
}
