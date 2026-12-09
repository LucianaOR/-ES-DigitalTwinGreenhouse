import { Component, useState, type ReactNode } from 'react'
import { Canvas } from '@react-three/fiber'
import { Html, OrbitControls } from '@react-three/drei'
import { GreenhouseScene } from './GreenhouseScene'
import RemoteControl from './RemoteControl'

export type ComponentId = 'dht' | 'lightSensor' | 'soilLeft' | 'soilRight' | 'fan' | 'led' | 'irrigation'
type Data = { device_id: string; temperature_c: number; air_humidity_pct: number; soil_left_pct: number; soil_right_pct: number; light_lux?: number; fan_commanded_on: boolean; light_commanded_on?: boolean; fan_mode?: 'auto' | 'manual'; data_source: 'real' | 'test' }
const labels: Record<ComponentId, string> = { dht: 'DHT22 · ar', lightSensor: 'BH1750 · luz', soilLeft: 'Solo esquerdo', soilRight: 'Solo direito', fan: 'Ventoinha', led: 'Fita LED', irrigation: 'Rega / reservatório' }
const fmt = (n: number | undefined, unit: string) => n === undefined ? 'Indisponível' : `${n.toFixed(1)} ${unit}`
const command = (b: boolean | undefined) => b === undefined ? 'Indisponível' : b ? 'Comandada ligada' : 'Comandada desligada'

class SceneBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false }
  static getDerivedStateFromError() { return { failed: true } }
  render() { return this.state.failed ? <div className="scene-fallback">Não foi possível iniciar o modelo 3D. A monitorização continua disponível abaixo.</div> : this.props.children }
}
function webglAvailable() {
  try { const c = document.createElement('canvas'); const gl = c.getContext('webgl2') || c.getContext('webgl'); if (!gl) return false; gl.getExtension('WEBGL_lose_context')?.loseContext(); return true } catch { return false }
}
export default function Greenhouse3D({ telemetry, current, warnings }: { telemetry: Data | null; current: boolean; warnings: string[] }) {
  const [selected, setSelected] = useState<ComponentId>('dht')
  const [view, setView] = useState(0)
  const [webgl] = useState(webglAvailable)
  const real = telemetry?.data_source === 'real' ? telemetry : null
  const descriptions: Record<ComponentId, string> = { dht: 'Monitoriza a temperatura e a humidade do ar.', lightSensor: 'Mede a luminosidade no interior da estufa.', soilLeft: 'Monitoriza a humidade no lado esquerdo do solo.', soilRight: 'Monitoriza a humidade no lado direito do solo.', fan: 'Ventilação comandada pelo sistema de controlo.', led: 'Iluminação comandada da estufa.', irrigation: 'Representação do circuito de rega.' }
  const content: Record<ComponentId, ReactNode> = {
    dht: <><p>Temperatura <strong>{fmt(real?.temperature_c, '°C')}</strong></p><p>Humidade relativa <strong>{fmt(real?.air_humidity_pct, '%')}</strong></p><p>{!current || !real ? 'Avisos indisponíveis sem leitura real recente.' : warnings.length ? `Avisos: ${warnings.map(w => ({temperature_high: 'temperatura elevada', temperature_critical: 'temperatura excessiva', humidity_low: 'humidade baixa', humidity_high: 'humidade elevada'} as Record<string,string>)[w] || w).join(', ')}` : 'Sem avisos ambientais.'}</p></>,
    lightSensor: <><p>Luminosidade <strong>{fmt(real?.light_lux, 'lux')}</strong></p><p>{real?.light_lux === undefined ? 'Medição indisponível' : current ? 'Medição recebida recentemente' : 'Última medição desatualizada'}</p></>,
    soilLeft: <><p>Humidade do solo <strong>{fmt(real?.soil_left_pct, '%')}</strong></p><p>Índice dependente da calibração.</p></>,
    soilRight: <><p>Humidade do solo <strong>{fmt(real?.soil_right_pct, '%')}</strong></p><p>Índice dependente da calibração.</p></>,
    fan: <><p><strong>{command(real?.fan_commanded_on)}</strong></p><p>Modo: {real?.fan_mode === 'auto' ? 'Automático' : real?.fan_mode === 'manual' ? 'Manual' : 'desconhecido — não enviado na telemetria'}</p>{real && !real.fan_mode && <p>A mensagem recebida não informa o modo. O firmware em execução pode diferir do código do projeto.</p>}</>,
    led: <p><strong>{command(real?.light_commanded_on)}</strong></p>,
    irrigation: <><p><strong>Indisponível</strong></p><p>Reservatório e mangueira representados conforme as fotografias. A bomba ainda não está integrada; não existe medição do nível de água.</p></>,
  }
  const markers: { id: ComponentId; position: [number, number, number]; text: string }[] = [
    { id: 'dht', position: [-.1, 2.15, -.9], text: `AR · ${fmt(real?.temperature_c, '°C')}` },
    { id: 'lightSensor', position: [.2, 1.7, -1], text: `LUZ · ${fmt(real?.light_lux, 'lux')}` },
    { id: 'soilLeft', position: [-1.52, 1.1, -.18], text: `SOLO E · ${fmt(real?.soil_left_pct, '%')}` },
    { id: 'soilRight', position: [1.52, 1.1, -.18], text: `SOLO D · ${fmt(real?.soil_right_pct, '%')}` },
  ]
  return <section className="twin-workspace" aria-labelledby="twin-title"><div className="workspace-heading"><div><p className="card-label">Monitorização / Estufa</p><h1 id="twin-title">Gémeo digital <span>01</span></h1></div><div className="workspace-state"><span className={`twin-badge ${current && real ? 'fresh' : 'stale'}`}>{!real ? 'Sem telemetria real' : current ? 'Telemetria recente' : 'Telemetria desatualizada'}</span><span>Feijão-comum · a aguardar sementeira</span></div></div>
    <div className="twin-layout"><div className="scene-wrap"><div className="scene-overlay"><div><span className="scene-kicker">ESTUFA FÍSICA / MODELO 3D</span><strong>Vista da instalação</strong></div><button className="view-reset" onClick={() => setView(v => v + 1)} type="button">↺ &nbsp; Repor vista</button></div>{webgl ? <SceneBoundary><Canvas key={view} camera={{ position: [7.6, 4.3, 10.5], fov: 35 }} dpr={[1, 1.7]} gl={{ antialias: true, alpha: false }} fallback={<div className="scene-fallback">WebGL indisponível neste navegador.</div>}><color attach="background" args={['#101c1b']} /><fog attach="fog" args={['#101c1b', 16, 32]}/><ambientLight intensity={1.3}/><directionalLight position={[5, 9, 6]} intensity={2.2}/><directionalLight position={[-5, 4, -4]} intensity={0.9}/><GreenhouseScene selected={selected} select={setSelected} fanOn={Boolean(current && real?.fan_commanded_on)} lightOn={Boolean(current && real?.light_commanded_on)}/>{markers.map(marker => <Html key={marker.id} position={marker.position} distanceFactor={10} zIndexRange={[10, 0]}><button type="button" className={`model-marker ${selected === marker.id ? 'selected' : ''} ${!current || !real ? 'dimmed' : ''}`} onClick={() => setSelected(marker.id)} aria-label={`Selecionar ${labels[marker.id]}: ${marker.text}${!current || !real ? ', dados indisponíveis ou desatualizados' : ''}`}><span />{marker.text}</button></Html>)}<OrbitControls makeDefault enablePan={false} minDistance={5} maxDistance={19} maxPolarAngle={Math.PI / 2.03} target={[0.55, 1.42, 0]}/></Canvas></SceneBoundary> : <div className="scene-fallback">WebGL indisponível neste navegador. Utilize a lista para consultar os componentes.</div>}<div className="scene-caption">◉ &nbsp; ARRASTE PARA RODAR <span> / </span> RODA DO RATO PARA APROXIMAR</div><div className="scene-note">{!real ? 'SEM DADOS REAIS' : current ? 'DADOS REAIS · RECEÇÃO RECENTE' : 'ÚLTIMOS DADOS · DESATUALIZADOS'}</div></div>
      <aside className="component-panel"><p className="card-label">Componente selecionado</p><h3>{labels[selected]}</h3><span className={`twin-badge ${current && real ? 'fresh' : 'stale'}`}>{!real ? 'Sem telemetria real' : current ? 'Dados reais recentes' : 'Dados desatualizados'}</span><p className="component-description">{descriptions[selected]}</p><div className="component-readings">{content[selected]}</div>{(selected === 'fan' || selected === 'led') && <><RemoteControl key={selected} kind={selected} deviceId={real?.device_id} current={Boolean(current && real)} /><p className="footnote">Estado comandado, sem confirmação física.</p></>}<p className="footnote">Cultura: a aguardar sementeira. As posições e dimensões são ilustrativas.</p></aside></div>
    <div className="component-picker" role="group" aria-label="Selecionar componente"><span className="picker-label">COMPONENTES <b> / 07</b></span>{(Object.keys(labels) as ComponentId[]).map(id => <button type="button" aria-pressed={selected === id} key={id} onClick={() => setSelected(id)}>{labels[id]}</button>)}</div>
  </section>
}
