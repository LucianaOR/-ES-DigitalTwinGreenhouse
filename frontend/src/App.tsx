import { useEffect, useState } from 'react'
import Greenhouse3D from './components/Greenhouse3D'
import SimulationPanel from './components/SimulationPanel'
import ControlPanel from './components/ControlPanel'

type Telemetry = {
  device_id: string; temperature_c: number; air_humidity_pct: number
  soil_left_pct: number; soil_right_pct: number; fan_commanded_on: boolean
  light_lux?: number; light_commanded_on?: boolean; data_source: 'real' | 'test'
}
type RecordItem = { received_at: string; telemetry: Telemetry }
type Latest = { status: 'no_data'; telemetry: null } | (RecordItem & { status: 'ok'; freshness: 'fresh' | 'stale'; age_seconds: number; stale_after_seconds: number; environmental_warnings: string[]; warning_limits: { temperature_high_c: number; temperature_critical_c: number; humidity_low_pct: number; humidity_high_pct: number } })
type History = { status: 'ok'; records: RecordItem[]; limit: number }
type Series = { key: keyof Telemetry; label: string; color: string }

const dateTime = (s: string) => new Intl.DateTimeFormat('pt-PT', { dateStyle: 'short', timeStyle: 'medium' }).format(new Date(s))
const value = (v: number | undefined, unit: string) => v === undefined ? 'Indisponível' : `${v.toFixed(1)} ${unit}`
const commanded = (v: boolean | undefined) => v === undefined ? 'Indisponível' : v ? 'Ligada' : 'Desligada'

export default function App() {
  const [latest, setLatest] = useState<Latest | null>(null)
  const [history, setHistory] = useState<History | null>(null)
  const [api, setApi] = useState<'loading' | 'online' | 'offline'>('loading')
  const [historyError, setHistoryError] = useState(false)
  const [hours, setHours] = useState(1)
  const [mode, setMode] = useState<'monitoring' | 'simulation'>('monitoring')
  const [historySource, setHistorySource] = useState<'real' | 'test'>('real')
  const [now, setNow] = useState(Date.now())

  useEffect(() => { const id = window.setInterval(() => setNow(Date.now()), 1000); return () => window.clearInterval(id) }, [])

  useEffect(() => {
    const controller = new AbortController()
    async function refresh() {
      try {
        const response = await fetch('/api/v1/telemetry/latest', { signal: controller.signal })
        if (!response.ok) throw new Error('API indisponível')
        setLatest(await response.json() as Latest)
        setApi('online')
      } catch (error) {
        if (!controller.signal.aborted) { setApi('offline'); setLatest(null) }
      }
      try {
        const start = new Date(Date.now() - hours * 3600000).toISOString()
        const params = new URLSearchParams({start, limit: '5000', data_source: historySource})
        const response = await fetch(`/api/v1/telemetry/history?${params}`, { signal: controller.signal })
        if (!response.ok) throw new Error('Histórico indisponível')
        setHistory(await response.json() as History)
        setHistoryError(false)
      } catch (error) {
        if (!controller.signal.aborted) { setHistory(null); setHistoryError(true) }
      }
    }
    void refresh()
    const id = window.setInterval(() => void refresh(), 5000)
    return () => { controller.abort(); window.clearInterval(id) }
  }, [hours, historySource])

  const reading = latest?.status === 'ok' ? latest : null
  const current = reading && reading.freshness === 'fresh' && now - Date.parse(reading.received_at) <= reading.stale_after_seconds * 1000
  const warnings = current && reading.telemetry.data_source === 'real' ? reading.environmental_warnings : []
  const status = api === 'offline' ? 'API indisponível — estado da estufa desconhecido'
    : !reading ? 'A aguardar telemetria do ESP32'
    : reading.telemetry.data_source === 'test' ? 'Última mensagem é de teste — estado do ESP32 desconhecido'
    : !current ? 'Telemetria desatualizada — ESP32 pode estar offline'
    : 'Telemetria real recente recebida'

  return <main className="shell">

    <header className="hero">
      <p className="eyebrow">Monitorização da estufa</p>
      <h1>GreenTwin</h1>
      <p className="description">
        Leituras e histórico da miniestufa física.
      </p>
      <p className="footnote">
        Cultura planeada: feijão-comum
        (<i>Phaseolus vulgaris</i>) · Estado: aguardando sementeira
      </p>
    </header>

    <div className="operation-modes">

      <button
        type="button"
        className={mode === 'monitoring' ? 'active' : ''}
        aria-pressed={mode === 'monitoring'}
        onClick={() => setMode('monitoring')}
      >
        Monitorização
      </button>

      <button
        type="button"
        className={mode === 'simulation' ? 'active' : ''}
        aria-pressed={mode === 'simulation'}
        onClick={() => setMode('simulation')}
      >
        Simulação
      </button>

    </div>

    {mode === 'monitoring' ? (
      <>
    <section className="status-card" aria-live="polite">
      <div><p className="card-label">Estado da comunicação</p><p className="connection-status">{status}</p></div>
      <span className={`service-badge ${api}`}><span className="status-indicator" />API: {api === 'online' ? 'disponível' : api === 'offline' ? 'indisponível' : 'a verificar'}</span>
    </section>
    <section className="telemetry-panel" aria-labelledby="current-title">
      <div className="panel-heading"><div><p className="card-label">Receção MQTT</p><h2 id="current-title">Última telemetria</h2></div><p className="refresh-note">Atualização a cada 5 segundos</p></div>
      {!reading ? <p className="empty-state">{api === 'offline' ? 'Não foi possível consultar a API.' : 'Ainda não foram recebidas mensagens válidas.'}</p> : <>
        <div className="telemetry-meta"><span className={`data-source ${reading.telemetry.data_source}`}>{reading.telemetry.data_source === 'real' ? 'Dados reais' : 'Dados de teste'}</span><span className={`freshness ${current ? 'fresh' : 'stale'}`}>{current ? 'Receção recente' : 'Receção desatualizada'}</span><span>Dispositivo: {reading.telemetry.device_id}</span><span>Recebido: {dateTime(reading.received_at)}</span></div>
        <div className="environment-alerts" aria-live="polite">
          <h3>Avisos ambientais</h3>
          {!current || reading.telemetry.data_source !== 'real' ? <p>Indisponíveis: sem leitura real recente.</p> : warnings.length === 0 ? <p>Sem avisos para a leitura recente.</p> : warnings.map(w => <p key={w} className={w === 'temperature_critical' ? 'alert-critical' : 'alert-warning'}>{({ temperature_high: 'Temperatura elevada', temperature_critical: 'Temperatura excessivamente elevada', humidity_low: 'Humidade baixa', humidity_high: 'Humidade elevada' } as Record<string, string>)[w]}</p>)}
          <p className="footnote">Referências experimentais: temperatura elevada ≥ {reading.warning_limits.temperature_high_c} °C, excessiva ≥ {reading.warning_limits.temperature_critical_c} °C; humidade {reading.warning_limits.humidity_low_pct}–{reading.warning_limits.humidity_high_pct}%. Não são valores ótimos universais nem diagnósticos.</p>
        </div>
        <dl className="measurements">{[
          ['Temperatura do ar', value(reading.telemetry.temperature_c, '°C')], ['Humidade do ar', value(reading.telemetry.air_humidity_pct, '%')],
          ['Solo esquerdo', value(reading.telemetry.soil_left_pct, '%')], ['Solo direito', value(reading.telemetry.soil_right_pct, '%')],
          ['Luminosidade', value(reading.telemetry.light_lux, 'lux')], ['Ventoinha comandada', commanded(reading.telemetry.fan_commanded_on)], ['Luz comandada', commanded(reading.telemetry.light_commanded_on)],
        ].map(([label, val]) => <div key={label}><dt>{label}</dt><dd>{val}</dd></div>)}</dl>
        <p className="footnote">Últimos valores recebidos; quando desatualizados não representam as condições atuais. Os estados dos atuadores são comandados e não confirmam o estado físico.</p>
      </>}
    </section>
    <Greenhouse3D
  temperature={reading?.telemetry.temperature_c}
  humidity={reading?.telemetry.air_humidity_pct}
  soilLeft={reading?.telemetry.soil_left_pct}
  soilRight={reading?.telemetry.soil_right_pct}
  luminosity={reading?.telemetry.light_lux}
  fanOn={reading?.telemetry.fan_commanded_on}
  lightOn={reading?.telemetry.light_commanded_on}
  source={reading?.telemetry.data_source}
  fresh={Boolean(current)}
/>

    <ControlPanel 
    
    />

    <section className="telemetry-panel" aria-labelledby="history-title">
      <div className="panel-heading">
  <div>
    <p className="card-label">
      {historySource === 'real'
        ? 'Dados reais'
        : 'Dados de teste'} · Hora local
    </p>
    <h2 id="history-title">Histórico</h2>
  </div>

  <div className="history-controls">
    <label className="period">
      Origem
      <select
        value={historySource}
        onChange={e => {
          setHistory(null)
          setHistorySource(e.target.value as 'real' | 'test')
        }}
      >
        <option value="real">Dados reais</option>
        <option value="test">Dados de teste</option>
      </select>
    </label>

    <label className="period">
      Período
      <select
        value={hours}
        onChange={e => {
          setHistory(null)
          setHours(Number(e.target.value))
        }}
      >
        <option value={1}>Última hora</option>
        <option value={6}>Últimas 6 horas</option>
        <option value={24}>Últimas 24 horas</option>
      </select>
    </label>
  </div>
</div>
      {historyError ? <p className="empty-state warning">Não foi possível carregar o histórico.</p> : !history ? <p className="empty-state">A carregar histórico…</p> : history.records.length === 0 ? <p className="empty-state"> {historySource === 'real'? 'Sem leituras reais neste período.': 'Sem leituras de teste neste período.'}</p> : <>
        <p className="footnote">{history.records.length} leituras · {dateTime(history.records[0].received_at)} — {dateTime(history.records[history.records.length - 1].received_at)}{history.records.length === history.limit ? ' · limite atingido: apresentadas as leituras mais recentes' : ''}</p>
        <div className="charts">
          <Chart title="Temperatura" unit="°C" records={history.records} series={[{ key: 'temperature_c', label: 'Ar', color: '#e3a46f' }]} />
          <Chart title="Humidade" unit="%" records={history.records} series={[{ key: 'air_humidity_pct', label: 'Ar', color: '#80c5de' }, { key: 'soil_left_pct', label: 'Solo esquerdo', color: '#a5d29c' }, { key: 'soil_right_pct', label: 'Solo direito', color: '#d6c784' }]} />
          <Chart title="Luminosidade" unit="lux" records={history.records} series={[{ key: 'light_lux', label: 'Luz', color: '#e4cf81' }]} />
                </div>
      </>}
    </section>

      </>
    ) : (
      <SimulationPanel
        initialTemperature={
          current
            ? reading?.telemetry.temperature_c
            : undefined
        }
      />
    )}

  </main>
}

function Chart({ title, unit, records, series }: { title: string; unit: string; records: RecordItem[]; series: Series[] }) {
  const all = records.flatMap(r => series.map(s => r.telemetry[s.key])).filter((v): v is number => typeof v === 'number')
  if (!all.length) return <article className="chart"><h3>{title}</h3><p className="empty-state">Sem leituras disponíveis.</p></article>
  const min = Math.min(...all), max = Math.max(...all), span = max - min || 1
  const times = records.map(r => new Date(r.received_at).getTime()), first = times[0], duration = times[times.length - 1] - first || 1
  const x = (t: number) => 45 + (t - first) / duration * 535
  const y = (v: number) => 145 - (v - min) / span * 110
  return <article className="chart"><h3>{title} <span>({unit})</span></h3><svg viewBox="0 0 600 180" role="img" aria-label={`Gráfico de ${title}, de ${min.toFixed(1)} a ${max.toFixed(1)} ${unit}`}>
    <line x1="45" y1="35" x2="580" y2="35" className="gridline"/><line x1="45" y1="145" x2="580" y2="145" className="gridline"/>
    <text x="40" y="39" textAnchor="end">{max.toFixed(1)}</text><text x="40" y="149" textAnchor="end">{min.toFixed(1)}</text>
    {series.map(s => {
      const segments: string[][] = [[]]
      records.forEach((r, i) => { const v = r.telemetry[s.key]; if (typeof v === 'number') segments[segments.length - 1].push(`${x(times[i])},${y(v)}`); else if (segments[segments.length - 1].length) segments.push([]) })
      return segments.map((points, i) => points.length === 1 ? <circle key={`${s.key}-${i}`} cx={Number(points[0].split(',')[0])} cy={Number(points[0].split(',')[1])} r="3" fill={s.color}/> : <polyline key={`${s.key}-${i}`} points={points.join(' ')} fill="none" stroke={s.color} strokeWidth="2" vectorEffect="non-scaling-stroke"/>)
    })}
    <text x="45" y="170">{new Date(first).toLocaleTimeString('pt-PT', { hour: '2-digit', minute: '2-digit' })}</text><text x="580" y="170" textAnchor="end">{new Date(times[times.length - 1]).toLocaleTimeString('pt-PT', { hour: '2-digit', minute: '2-digit' })}</text>
  </svg><div className="legend">{series.map(s => <span key={s.key}><i style={{ backgroundColor: s.color }}/>{s.label}</span>)}</div></article>
}
