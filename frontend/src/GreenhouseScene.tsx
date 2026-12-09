import { useMemo, useRef } from 'react'
import { useFrame, type ThreeEvent } from '@react-three/fiber'
import { CatmullRomCurve3, Color, DoubleSide, Float32BufferAttribute, PlaneGeometry, Vector3, type Group } from 'three'
import { greenhouse as g } from './greenhouseConfig'
import type { ComponentId } from './Greenhouse3D'

type Point = [number, number, number]
const { width: w, height: h, depth: d, soilDepth: soil } = g

function Cable({ points, color, radius = .018, transparent = false }: { points: Point[]; color: string; radius?: number; transparent?: boolean }) {
  const curve = useMemo(() => new CatmullRomCurve3(points.map(p => new Vector3(...p))), [points])
  return <mesh><tubeGeometry args={[curve, 48, radius, 8, false]}/><meshPhysicalMaterial color={color} roughness={transparent ? .2 : .7} transparent={transparent} opacity={transparent ? .68 : 1} metalness={0} /></mesh>
}
function Soil() {
  const geometry = useMemo(() => {
    const geo = new PlaneGeometry(w-.17, d-.17, 72, 32)
    geo.rotateX(-Math.PI/2)
    const pos = geo.attributes.position
    const colors: number[] = []
    const color = new Color()
    for (let i=0; i<pos.count; i++) {
      const x=pos.getX(i), z=pos.getZ(i)
      const mounds = .09*Math.sin(x*3.1+z*2.7)*Math.sin(z*4.8-x*.8) + .035*Math.sin(x*17+z*21) + .018*Math.sin(x*43-z*39)
      pos.setY(i, soil + mounds)
      const shade = .85 + .15*Math.sin(x*24+z*19)*Math.sin(z*31-x*8)
      color.setRGB(.095*shade, .072*shade, .046*shade)
      colors.push(color.r,color.g,color.b)
    }
    geo.setAttribute('color', new Float32BufferAttribute(colors, 3))
    geo.computeVertexNormals()
    return geo
  }, [])
  return <><mesh position={[0,soil/2,0]}><boxGeometry args={[w-.16,soil,d-.16]}/><meshStandardMaterial color="#33271c" roughness={1}/></mesh><mesh geometry={geometry}><meshStandardMaterial vertexColors roughness={1} side={DoubleSide}/></mesh></>
}
function Sensor({ side, selected, onClick }: { side: -1 | 1; selected: boolean; onClick: (e: ThreeEvent<MouseEvent>) => void }) {
  return <group position={[side*1.52,soil+.17,-.18]} rotation={[0,0,side*.18]} onClick={onClick}>
    <mesh position={[0,-.08,0]}><boxGeometry args={[.15,.62,.045]}/><meshStandardMaterial color="#1a211e" roughness={.75}/></mesh>
    <mesh position={[0,.22,.025]}><boxGeometry args={[.21,.27,.055]}/><meshStandardMaterial color={selected ? '#9ebfa6' : '#263c36'} roughness={.7}/></mesh>
    {[0,1,2].map(i => <mesh key={i} position={[-.06+i*.06,.25,.06]}><boxGeometry args={[.025,.035,.01]}/><meshStandardMaterial color="#c3c4b8" metalness={.5}/></mesh>)}
    <mesh position={[0,.19,.06]}><boxGeometry args={[.07,.06,.015]}/><meshStandardMaterial color="#141b19"/></mesh>
  </group>
}
function FanRotor({ active }: { active: boolean }) {
  const rotor = useRef<Group>(null)
  useFrame((_, delta) => { if (active && rotor.current) rotor.current.rotation.y += Math.min(delta, .05) * 5 })
  return <group ref={rotor}>{[0,1,2,3,4].map(i => <mesh key={i} position={[0,.055,0]} rotation={[0,i*Math.PI*2/5,0]}><boxGeometry args={[.12,.02,.53]}/><meshStandardMaterial color={active ? '#8bb8ac' : '#7b8380'} metalness={.35} roughness={.5}/></mesh>)}<mesh position={[0,.07,0]} rotation={[-Math.PI/2,0,0]}><circleGeometry args={[.1,24]}/><meshStandardMaterial color="#afb4b1" metalness={.5}/></mesh></group>
}
export function GreenhouseScene({ selected, select, fanOn, lightOn }: { selected: ComponentId; select: (id: ComponentId) => void; fanOn: boolean; lightOn: boolean }) {
  const choose = (id: ComponentId) => (e: ThreeEvent<MouseEvent>) => { e.stopPropagation(); select(id) }
  const accent = (id: ComponentId, base: string) => selected === id ? '#a4bfaa' : base
  return <group>
    <mesh position={[0,-.17,0]} rotation={[-Math.PI/2,0,0]}><circleGeometry args={[7.6,64]}/><meshStandardMaterial color="#142520" roughness={1}/></mesh>
    <mesh position={[0,-.155,0]} rotation={[-Math.PI/2,0,0]}><ringGeometry args={[5.2,5.22,96]}/><meshBasicMaterial color="#36534a" transparent opacity={.32}/></mesh>
    {/* Base, tampa opaca e vidro do aquário. */}
    <mesh position={[0,-.05,0]}><boxGeometry args={[w+.13,.18,d+.13]}/><meshStandardMaterial color="#151718" roughness={.58}/></mesh>
    <mesh position={[0,h+.08,0]}><boxGeometry args={[w+.14,.26,d+.14]}/><meshStandardMaterial color="#17191a" roughness={.5} metalness={.12}/></mesh>
    <mesh position={[0,h-.08,0]}><boxGeometry args={[w+.17,.13,d+.17]}/><meshStandardMaterial color="#222526" roughness={.48}/></mesh>
    {[-w/2,w/2].flatMap(x => [-d/2,d/2].map(z => <mesh key={`${x}-${z}`} position={[x,h/2,z]}><boxGeometry args={[.065,h,.065]}/><meshStandardMaterial color="#1b1d1d" metalness={.25} roughness={.5}/></mesh>))}
    {[-d/2,d/2].map(z => <mesh key={z} position={[0,h/2,z]} raycast={() => null} renderOrder={2}><boxGeometry args={[w,h,.018]}/><meshPhysicalMaterial color="#b5d8d2" transparent opacity={.11} roughness={.08} metalness={.18} depthWrite={false} side={DoubleSide}/></mesh>)}
    {[-w/2,w/2].map(x => <mesh key={x} position={[x,h/2,0]} raycast={() => null} renderOrder={2}><boxGeometry args={[.018,h,d]}/><meshPhysicalMaterial color="#b5d8d2" transparent opacity={.13} roughness={.08} metalness={.12} depthWrite={false} side={DoubleSide}/></mesh>)}
    {lightOn && <pointLight position={[0,h-.3,0]} color="#ffe0a2" intensity={4} distance={5}/>}
    <Soil/>
    {[-w/2,w/2].flatMap(x => [-d/2,d/2].map(z => <mesh key={`glass-edge-${x}-${z}`} position={[x,h/2,z]}><boxGeometry args={[.018,h,.018]}/><meshBasicMaterial color="#a3c6b8" transparent opacity={.45}/></mesh>))}
    {/* Calha branca traseira, caixa de controlo e sensor de luz. */}
    <mesh position={[0,1.52,-d/2+.11]}><boxGeometry args={[4.7,.12,.12]}/><meshStandardMaterial color="#c7ccc7" roughness={.7}/></mesh>
    <mesh position={[-w/2+.32,1.53,-d/2+.12]}><boxGeometry args={[.10,2.7,.13]}/><meshStandardMaterial color="#babfba"/></mesh>
    <group position={[-.1,2.48,-d/2+.19]}>
      <mesh><boxGeometry args={[1.15,.72,.23]}/><meshStandardMaterial color="#aab1ae" roughness={.78}/></mesh>
      <mesh position={[0,0,.13]}><boxGeometry args={[.98,.56,.03]}/><meshStandardMaterial color="#b9bfba" roughness={.8}/></mesh>
      {[-.47,.47].flatMap(x => [-.23,.23].map(y => <mesh key={`${x}-${y}`} position={[x,y,.15]}><sphereGeometry args={[.025,8,8]}/><meshStandardMaterial color="#6e7772"/></mesh>))}
    </group>
    <group position={[-.1,1.99,-d/2+.31]} onClick={choose('dht')}><mesh><boxGeometry args={[.13,.27,.09]}/><meshStandardMaterial color={accent('dht','#e3e3dc')} roughness={.8}/></mesh>{[-.07,-.03,.01,.05,.09].map(y => <mesh key={y} position={[0,y,.048]}><boxGeometry args={[.09,.012,.008]}/><meshStandardMaterial color="#676e69"/></mesh>)}</group>
    <Cable points={[[-.1,2.2,-1],[-.1,2.13,-.94],[-.1,2.1,-.91]]} color="#171a18" radius={.01}/>
    <group position={[.08,1.63,-d/2+.13]} onClick={choose('lightSensor')}><mesh><boxGeometry args={[.2,.12,.08]}/><meshStandardMaterial color={accent('lightSensor','#284d5d')}/></mesh><mesh position={[0,.015,.045]}><boxGeometry args={[.07,.055,.01]}/><meshStandardMaterial color="#1a1e1e"/></mesh></group>
    {/* Sensores no solo e fios até à calha. */}
    <Sensor side={-1} selected={selected==='soilLeft'} onClick={choose('soilLeft')}/><Sensor side={1} selected={selected==='soilRight'} onClick={choose('soilRight')}/>
    {([-1,1] as const).flatMap(side => ['#c5a43a','#9f3025','#232521'].map((wire,i) => <Cable key={`${side}-${wire}`} points={[[side*1.52+i*.018,soil+.41,-.18],[side*1.48+i*.018,1.27,-.55],[side*1.42+i*.018,1.6,-1.05],[side*1.17,1.66,-1.08]]} color={wire} radius={.009}/>))}
    {['#b33b30','#171b19','#8d2b24'].map((wire,i) => <Cable key={wire} points={[[-.65,2.5+i*.06,-1],[-1.2,2.38+i*.08,-1.05],[-1.9,2.5+i*.1,-1.08],[-2.25,2.9,-1.05]]} color={wire} radius={.012}/>)}
    {/* Mangueira frontal e gotejadores: representação sem estado de bomba. */}
    <group onClick={choose('irrigation')}><Cable points={[[-2.35,.96,.58],[-1.45,.9,.72],[-.4,.85,.77],[.7,.82,.8],[1.6,.87,.79],[2.43,1.1,.69],[2.82,1.3,.62],[3.1,1.75,.28],[3.24,2.12,-.2]]} color={selected==='irrigation'?'#9acccc':'#5686a6'} radius={.07} transparent/>{[-1.9,-.9,.15,1.25,2.05].map(x => <group key={x} position={[x,.78,.76]}><mesh><cylinderGeometry args={[.055,.055,.17,12]}/><meshStandardMaterial color="#1d2020"/></mesh><mesh position={[0,-.1,0]}><cylinderGeometry args={[.09,.075,.08,12]}/><meshStandardMaterial color="#a51f1d"/></mesh></group>)}</group>
    {/* Garrafão exterior translúcido: volume representativo, sem inferir nível. */}
    <group position={[3.35,1.15,-.25]} onClick={choose('irrigation')}><mesh><cylinderGeometry args={[.49,.53,2.18,32]}/><meshPhysicalMaterial color={accent('irrigation','#a9c5d0')} transparent opacity={.3} roughness={.15} metalness={.02} depthWrite={false}/></mesh><mesh position={[0,1.14,0]}><cylinderGeometry args={[.16,.47,.23,32]}/><meshPhysicalMaterial color="#9fbec8" transparent opacity={.4} roughness={.2}/></mesh><mesh position={[0,1.31,0]}><cylinderGeometry args={[.16,.16,.12,24]}/><meshStandardMaterial color="#294b79"/></mesh>{[-.7,-.4,-.1,.2,.5,.8].map(y => <mesh key={y} position={[0,y,0]} rotation={[Math.PI/2,0,0]}><torusGeometry args={[.5,.018,8,32]}/><meshStandardMaterial color="#a4bbc1" transparent opacity={.6}/></mesh>)}</group>
    {/* Ventoinha quadrada na tampa e linhas LED por baixo da tampa. */}
    <group position={[-1.65,h+.24,-.05]} onClick={choose('fan')}><mesh><boxGeometry args={[.83,.08,.83]}/><meshStandardMaterial color={accent('fan','#202425')} roughness={.55}/></mesh><mesh position={[0,.047,0]} rotation={[-Math.PI/2,0,0]}><circleGeometry args={[.32,32]}/><meshStandardMaterial color="#111617"/></mesh><FanRotor active={fanOn}/></group>
    {[-.7,.35].map(z => <group key={z} position={[0,h-.17,z]} onClick={choose('led')}><mesh><boxGeometry args={[4.5,.055,.1]}/><meshStandardMaterial color={accent('led','#c8c8bc')} roughness={.65}/></mesh>{[-1.8,-1.2,-.6,0,.6,1.2,1.8].map(x => <mesh key={x} position={[x,-.03,0]}><boxGeometry args={[.09,.008,.055]}/><meshStandardMaterial color={lightOn ? "#fff1c1" : "#d6d1bc"} emissive={lightOn ? "#ffcf70" : "#000000"} emissiveIntensity={lightOn ? 1.8 : 0}/></mesh>)}</group>)}
  </group>
}
