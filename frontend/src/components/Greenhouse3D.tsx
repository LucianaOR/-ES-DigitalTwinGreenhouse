
import { useMemo, useRef, useState } from 'react'
import { Canvas, useFrame } from '@react-three/fiber'
import { OrbitControls, Html } from '@react-three/drei'
import * as THREE from 'three'

type Vec3 = [number, number, number]

type GreenhouseProps = {
  temperature?: number
  humidity?: number
  soilLeft?: number
  soilRight?: number
  luminosity?: number
  fanOn?: boolean
  lightOn?: boolean
  heaterOn?: boolean
  irrigationOn?: boolean
  source?: 'real' | 'test' | 'simulation'
  fresh?: boolean
}

type BoxProps = {
  position: Vec3
  size: Vec3
  color: string
  opacity?: number
  rotation?: Vec3
}

function Box({
  position,
  size,
  color,
  opacity = 1,
  rotation = [0, 0, 0]
}: BoxProps) {
  return (
    <mesh position={position} rotation={rotation}>
      <boxGeometry args={size} />
      <meshStandardMaterial
        color={color}
        transparent={opacity < 1}
        opacity={opacity}
        depthWrite={opacity === 1}
        roughness={0.65}
      />
    </mesh>
  )
}

// Formatação das medições ambientais

function format(value: number | undefined, unit: string) {
  return value === undefined
    ? 'Indisponível'
    : `${value.toFixed(1)} ${unit}`
}

// Etiquetas dos sensores

function SensorLabel({
  text,
  position,
  visible
}: {
  text: string
  position: Vec3
  visible: boolean
}) {
  if (!visible) return null

  return (
    <Html
      position={position}
      center
      style={{ pointerEvents: 'none' }}
    >
      <div className="sensor-label">
        {text}
      </div>
    </Html>
  )
}

// Tubos e cabos curvos

function Tube({
  points,
  radius,
  color,
  opacity = 1
}: {
  points: Vec3[]
  radius: number
  color: string
  opacity?: number
}) {
  const curve = useMemo(
    () => new THREE.CatmullRomCurve3(
      points.map(p => new THREE.Vector3(...p))
    ),
    [points]
  )

  return (
    <mesh>
      <tubeGeometry args={[curve, 48, radius, 10, false]} />
      <meshStandardMaterial
        color={color}
        transparent={opacity < 1}
        opacity={opacity}
        depthWrite={opacity === 1}
        roughness={0.25}
      />
    </mesh>
  )
}

// Terra com superfície irregular

function Soil() {
  const geometry = useMemo(() => {
    const geo = new THREE.PlaneGeometry(
      1.96,
      0.96,
      65,
      35
    )

    geo.rotateX(-Math.PI / 2)

    const positions = geo.attributes.position
    const colors: number[] = []

    for (let i = 0; i < positions.count; i++) {
      const x = positions.getX(i)
      const z = positions.getZ(i)

      const noise =
        Math.sin(x * 73 + z * 41) *
        Math.cos(z * 87 - x * 29)

      const height =
        0.025 * noise +
        0.012 * Math.sin(x * 19 + z * 13)

      positions.setY(i, height)

      const color = new THREE.Color('#51402b')
      color.multiplyScalar(0.75 + (noise + 1) * 0.25)

      colors.push(color.r, color.g, color.b)
    }

    geo.setAttribute(
      'color',
      new THREE.Float32BufferAttribute(colors, 3)
    )

    geo.computeVertexNormals()

    return geo
  }, [])

  return (
    <group>
      <Box
        position={[0, 0.12, 0]}
        size={[1.96, 0.14, 0.96]}
        color="#8c795b"
      />

      <Box
        position={[0, 0.25, 0]}
        size={[1.96, 0.16, 0.96]}
        color="#493925"
      />

      <mesh
        geometry={geometry}
        position={[0, 0.34, 0]}
      >
        <meshStandardMaterial
          vertexColors
          roughness={1}
          side={THREE.DoubleSide}
        />
      </mesh>
    </group>
  )
}

// Ventoinha horizontal instalada na tampa

function Fan({ active }: { active: boolean }) {
  const blades = useRef<THREE.Group>(null)

  useFrame((_, delta) => {
    if (blades.current && active) {
      blades.current.rotation.y += delta * 12
    }
  })

  return (
    <group position={[-0.72, 1.4, -0.02]}>
      {/* Estrutura quadrada */}

      {[-0.17, 0.17].map(x => (
        <Box
          key={x}
          position={[x, 0, 0]}
          size={[0.035, 0.065, 0.37]}
          color="#242424"
        />
      ))}

      {[-0.17, 0.17].map(z => (
        <Box
          key={z}
          position={[0, 0, z]}
          size={[0.37, 0.065, 0.035]}
          color="#242424"
        />
      ))}

      <mesh rotation={[Math.PI / 2, 0, 0]}>
        <torusGeometry args={[0.145, 0.015, 12, 40]} />
        <meshStandardMaterial color="#333333" />
      </mesh>

      {/* Pás da ventoinha */}

      <group ref={blades}>
        {Array.from({ length: 7 }, (_, i) => (
          <group
            key={i}
            rotation={[0, i * Math.PI * 2 / 7, 0]}
          >
            <Box
              position={[0, 0, 0.085]}
              size={[0.06, 0.018, 0.13]}
              color="#626864"
              rotation={[0, 0.28, 0.15]}
            />
          </group>
        ))}

        <mesh>
          <cylinderGeometry args={[0.052, 0.052, 0.045, 32]} />
          <meshStandardMaterial color="#a5a9a7" />
        </mesh>
      </group>

      {/* Parafusos */}

      {[-0.15, 0.15].map(x =>
        [-0.15, 0.15].map(z => (
          <mesh key={`${x}-${z}`} position={[x, 0.04, z]}>
            <cylinderGeometry args={[0.012, 0.012, 0.012, 12]} />
            <meshStandardMaterial color="#b4b4b4" />
          </mesh>
        ))
      )}
    </group>
  )
}

// Tiras de iluminação LED

function GrowLight({
  position,
  active
}: {
  position: Vec3
  active: boolean
}) {
  return (
    <group position={position}>
      <Box
        position={[0, 0, 0]}
        size={[1.76, 0.022, 0.055]}
        color="#ded9cb"
      />

      {Array.from({ length: 24 }, (_, i) => (
        <mesh
          key={i}
          position={[-0.82 + i * 0.071, -0.017, 0]}
        >
          <boxGeometry args={[0.026, 0.012, 0.026]} />

          <meshStandardMaterial
            color={active ? '#ff65de' : '#d8d1b3'}
            emissive={active ? '#ff00c8' : '#000000'}
            emissiveIntensity={active ? 3 : 0}
          />
        </mesh>
      ))}

      {active && [-0.6, 0, 0.6].map(x => (
        <pointLight
          key={x}
          position={[x, -0.13, 0]}
          color="#f018ca"
          intensity={1.8}
          distance={1.8}
          decay={2}
        />
      ))}
    </group>
  )
}

// Sensor capacitivo de humidade do solo

function SoilSensor({
  position,
  label,
  tilt,
  showLabels
}: {
  position: Vec3
  label: string
  tilt: number
  showLabels: boolean
}) {
  return (
    <group position={position}>
      <group rotation={[0, 0, tilt]}>
        {/* Parte introduzida no solo */}

        <Box
          position={[0, -0.035, 0]}
          size={[0.064, 0.25, 0.018]}
          color="#202522"
        />

        {/* Placa eletrónica */}

        <Box
          position={[0, 0.13, 0]}
          size={[0.075, 0.12, 0.018]}
          color="#202a25"
        />

        {/* Componentes eletrónicos */}

        {Array.from({ length: 8 }, (_, i) => (
          <Box
            key={i}
            position={[
              i % 2 === 0 ? -0.02 : 0.02,
              0.09 + Math.floor(i / 2) * 0.025,
              0.013
            ]}
            size={[0.014, 0.009, 0.006]}
            color="#d0d0c8"
          />
        ))}

        <Box
          position={[0, 0.205, 0]}
          size={[0.055, 0.028, 0.025]}
          color="#eeeeee"
        />
      </group>

      <SensorLabel
        position={[0, 0.35, 0.08]}
        text={label}
        visible={showLabels}
      />
    </group>
  )
}

// Caixa eletrónica e sensor DHT22

function Electronics({
  temperature,
  humidity,
  showLabels
}: {
  temperature?: number
  humidity?: number
  showLabels: boolean
}) {
  return (
    <group position={[0, 0.98, -0.44]}>
      <Box
        position={[0, 0, 0]}
        size={[0.46, 0.29, 0.13]}
        color="#acb7b0"
      />

      <Box
        position={[0, 0, 0.075]}
        size={[0.43, 0.26, 0.025]}
        color="#c5cec8"
      />

      {/* Relevos da caixa */}

      {[-0.16, 0.16].map(x => (
        <Box
          key={x}
          position={[x, 0, 0.095]}
          size={[0.018, 0.22, 0.015]}
          color="#a0ada5"
        />
      ))}

      {/* Parafusos */}

      {[-0.19, 0.19].map(x =>
        [-0.105, 0.105].map(y => (
          <mesh
            key={`${x}-${y}`}
            position={[x, y, 0.095]}
            rotation={[Math.PI / 2, 0, 0]}
          >
            <cylinderGeometry args={[0.012, 0.012, 0.008, 12]} />
            <meshStandardMaterial color="#434b45" />
          </mesh>
        ))
      )}

      {/* Cabo do DHT22 */}

      <Tube
        points={[
          [0, 0.17, 0.12],
          [0, 0.06, 0.13],
          [0, -0.06, 0.13]
        ]}
        radius={0.005}
        color="#243d9e"
      />

      {/* Sensor DHT22 branco */}

      <Box
        position={[0, -0.13, 0.13]}
        size={[0.067, 0.11, 0.029]}
        color="#f4f4ef"
      />

      {/* Aberturas do sensor */}

      {Array.from({ length: 20 }, (_, i) => (
        <Box
          key={i}
          position={[
            -0.022 + (i % 4) * 0.015,
            -0.168 + Math.floor(i / 4) * 0.019,
            0.147
          ]}
          size={[0.007, 0.009, 0.002]}
          color="#8a938c"
        />
      ))}

      <SensorLabel
        position={[0, 0.19, 0.22]}
        text={`DHT22: ${format(temperature, '°C')} | ${format(humidity, '%')}`}
        visible={showLabels}
      />
    </group>
  )
}

// Garrafão exterior

function WaterReservoir({
  showLabels
}: {
  showLabels: boolean
}) {
  const profile = useMemo(() => {
    const points = [
      new THREE.Vector2(0, 0),
      new THREE.Vector2(0.16, 0),
      new THREE.Vector2(0.21, 0.06)
    ]

    for (let i = 0; i < 10; i++) {
      const y = 0.1 + i * 0.09

      points.push(
        new THREE.Vector2(0.22, y),
        new THREE.Vector2(0.205, y + 0.025),
        new THREE.Vector2(0.22, y + 0.045)
      )
    }

    points.push(
      new THREE.Vector2(0.2, 1.02),
      new THREE.Vector2(0.15, 1.14),
      new THREE.Vector2(0.075, 1.23),
      new THREE.Vector2(0.075, 1.27)
    )

    return points
  }, [])

  return (
    <group position={[1.34, 0.02, -0.12]}>
      <mesh>
        <latheGeometry args={[profile, 48]} />

        <meshStandardMaterial
          color="#c1d9e8"
          transparent
          opacity={0.32}
          depthWrite={false}
          roughness={0.18}
          metalness={0.08}
          side={THREE.DoubleSide}
        />
      </mesh>

      {/* Tampa azul */}

      <mesh position={[0, 1.29, 0]}>
        <cylinderGeometry args={[0.093, 0.093, 0.055, 32]} />
        <meshStandardMaterial color="#16469a" />
      </mesh>

      {/* Pega */}

      <mesh position={[0, 1.37, 0]}>
        <torusGeometry args={[0.12, 0.022, 12, 32]} />
        <meshStandardMaterial color="#174baf" />
      </mesh>

      <SensorLabel
        position={[0, 1.53, 0]}
        text="Reservatório de água"
        visible={showLabels}
      />
    </group>
  )
}

function VirtualHeater({
  active,
  showLabels
}: {
  active: boolean
  showLabels: boolean
}) {
  return (
    <group position={[0.72, 0.94, -0.39]}>

      {/* Suporte do indicador virtual */}

      <Box
        position={[0, 0, 0]}
        size={[0.22, 0.12, 0.055]}
        color="#252525"
      />

      {/* Indicador vermelho: aquecedor ligado */}

      <mesh position={[-0.055, 0, 0.04]}>
        <sphereGeometry args={[0.025, 20, 20]} />

        <meshStandardMaterial
          color={active ? '#ff3333' : '#451818'}
          emissive={active ? '#ff2200' : '#000000'}
          emissiveIntensity={active ? 3 : 0}
        />
      </mesh>

      {/* Indicador verde: aquecedor desligado */}

      <mesh position={[0.055, 0, 0.04]}>
        <sphereGeometry args={[0.025, 20, 20]} />

        <meshStandardMaterial
          color={!active ? '#33ff66' : '#183e20'}
          emissive={!active ? '#00ff44' : '#000000'}
          emissiveIntensity={!active ? 2 : 0}
        />
      </mesh>

      {active && (
        <pointLight
          position={[0, 0, 0.15]}
          color="#ff3300"
          intensity={1.5}
          distance={1}
        />
      )}

      <SensorLabel
        position={[0, 0.17, 0.1]}
        text={
          active
            ? 'Aquecedor virtual: ligado'
            : 'Aquecedor virtual: desligado'
        }
        visible={showLabels}
      />

    </group>
  )
}



function WaterDrops() {
  const drops = useRef<THREE.Group>(null)

  useFrame(({ clock }) => {
    if (!drops.current) return

    drops.current.children.forEach((drop, i) => {
      const progress =
        (clock.elapsedTime * 2.5 + i * 0.21) % 1

      drop.position.y = 0.34 - progress * 0.055

      drop.scale.setScalar(
        1 - progress * 0.4
      )
    })
  })

  return (
    <group ref={drops}>
      {[-0.8, -0.4, 0, 0.4, 0.8].map(x =>
        [0, 1, 2].map(i => (
          <mesh
            key={`${x}-${i}`}
            position={[x, 0.34 - i * 0.018, 0.35]}
          >
            <sphereGeometry args={[0.009, 12, 12]} />

            <meshStandardMaterial
              color="#70cfff"
              emissive="#2288cc"
              emissiveIntensity={0.6}
              transparent
              opacity={0.85}
              roughness={0.1}
            />
          </mesh>
        ))
      )}
    </group>
  )
}


// Sistema de rega

function Irrigation({
  active = false
}: {
  active?: boolean
}) {
  return (
    <group>
      {/* Tubo principal */}

      <Tube
        points={[
          [-0.9, 0.44, 0.32],
          [-0.6, 0.42, 0.35],
          [0, 0.4, 0.37],
          [0.55, 0.4, 0.35],
          [0.88, 0.45, 0.28],
          [0.96, 0.66, 0.16],
          [0.98, 1.05, 0.08],
          [1.12, 1.2, -0.08],
          [1.34, 1.18, -0.12]
        ]}
        radius={0.029}
        color="#689ed0"
        opacity={0.65}
      />

      {/* Gotejadores vermelhos */}

      {[-0.8, -0.4, 0, 0.4, 0.8].map(x => (
        <group key={x} position={[x, 0.35, 0.35]}>
          <mesh>
            <cylinderGeometry args={[0.025, 0.025, 0.055, 16]} />
            <meshStandardMaterial color="#bb241e" />
          </mesh>

          <mesh position={[0, 0.035, 0]}>
            <cylinderGeometry args={[0.028, 0.028, 0.025, 16]} />
            <meshStandardMaterial color="#202020" />
          </mesh>
        </group>
      ))}

      {active && <WaterDrops />}

    </group>
  )
}

// Modelo completo da miniestufa

function GreenhouseModel({
  showLid,
  showLabels,
  showGlass,
  ...props
}: GreenhouseProps & {
  showLid: boolean
  showLabels: boolean
  showGlass: boolean
}) {
  const fanActive = props.fresh === true && props.fanOn === true

  const lightActive = props.fresh === true && props.lightOn === true

  return (
    <group>
      {/* Base do aquário */}

      <Box
        position={[0, 0.045, 0]}
        size={[2.1, 0.09, 1.1]}
        color="#171918"
      />

      <Soil />

      {/* Vidro */}

      {showGlass && (
        <group>
          {[-0.52, 0.52].map(z => (
            <Box
              key={z}
              position={[0, 0.71, z]}
              size={[2.04, 1.25, 0.012]}
              color="#c1e0e5"
              opacity={0.09}
            />
          ))}

          {[-1.02, 1.02].map(x => (
            <Box
              key={x}
              position={[x, 0.71, 0]}
              size={[0.012, 1.25, 1.04]}
              color="#c1e0e5"
              opacity={0.09}
            />
          ))}
        </group>
      )}

      {/* Junções verticais */}

      {[-1.02, 1.02].map(x =>
        [-0.52, 0.52].map(z => (
          <Box
            key={`${x}-${z}`}
            position={[x, 0.71, z]}
            size={[0.022, 1.25, 0.022]}
            color="#222625"
          />
        ))
      )}

      {/* Tampa superior */}

      {showLid && (
        <group>
          {/* Tampa dividida para deixar abertura na ventoinha */}

          <Box
            position={[0.28, 1.35, 0]}
            size={[1.56, 0.07, 1.1]}
            color="#202221"
          />

          <Box
            position={[-0.98, 1.35, 0]}
            size={[0.16, 0.07, 1.1]}
            color="#202221"
          />

          {[-0.37, 0.37].map(z => (
            <Box
              key={z}
              position={[-0.72, 1.35, z]}
              size={[0.36, 0.07, 0.36]}
              color="#202221"
            />
          ))}

          {/* Pega central da tampa */}

          <Box
            position={[0.1, 1.395, 0.23]}
            size={[0.28, 0.025, 0.14]}
            color="#121413"
          />

          <Box
            position={[0.1, 1.42, 0.23]}
            size={[0.23, 0.035, 0.025]}
            color="#343836"
          />
        </group>
      )}

      {/* Moldura superior */}

      {[-0.53, 0.53].map(z => (
        <Box
          key={z}
          position={[0, 1.29, z]}
          size={[2.12, 0.09, 0.055]}
          color="#202221"
        />
      ))}

      {[-1.03, 1.03].map(x => (
        <Box
          key={x}
          position={[x, 1.29, 0]}
          size={[0.055, 0.09, 1.08]}
          color="#202221"
        />
      ))}

      <Fan active={fanActive} />

      <GrowLight
        position={[0, 1.27, 0.25]}
        active={lightActive}
      />

      <GrowLight
        position={[0, 1.27, -0.25]}
        active={lightActive}
      />

      {/* Calhas brancas traseiras */}

      <Box
        position={[0, 0.62, -0.45]}
        size={[1.8, 0.065, 0.06]}
        color="#dddcd3"
      />

      <Box
        position={[-0.88, 0.83, -0.45]}
        size={[0.06, 0.9, 0.06]}
        color="#dddcd3"
      />

      <Box
        position={[0, 1.16, -0.45]}
        size={[1.8, 0.06, 0.06]}
        color="#dddcd3"
      />

      <Electronics
        temperature={props.temperature}
        humidity={props.humidity}
        showLabels={showLabels}
      />

      {/* BH1750 */}

      <Box
        position={[0.05, 0.67, -0.42]}
        size={[0.085, 0.018, 0.055]}
        color="#245ab0"
      />

      <Box
        position={[0.05, 0.684, -0.42]}
        size={[0.018, 0.007, 0.018]}
        color="#d9d8bd"
      />

      <SensorLabel
        position={[0.08, 0.55, 0.24]}
        text={`BH1750: ${format(props.luminosity, 'lux')}`}
        visible={showLabels}
      />

      {/* Sensores de solo */}

      <SoilSensor
        position={[-0.53, 0.35, 0.05]}
        tilt={-0.18}
        label={`Solo E: ${format(props.soilLeft, '%')}`}
        showLabels={showLabels}
      />

      <SoilSensor
        position={[0.63, 0.35, 0.05]}
        tilt={0.12}
        label={`Solo D: ${format(props.soilRight, '%')}`}
        showLabels={showLabels}
      />

      {/* Cabos dos sensores */}

      {['#c92929', '#e7bf31', '#202020'].map((color, i) => (
        <group key={color}>
          <Tube
            points={[
              [-0.64 + i * 0.009, 0.65, -0.41],
              [-0.47 + i * 0.009, 0.65, -0.24],
              [-0.48 + i * 0.009, 0.56, 0.05]
            ]}
            radius={0.005}
            color={color}
          />

          <Tube
            points={[
              [0.64 + i * 0.009, 0.65, -0.41],
              [0.6 + i * 0.009, 0.65, -0.2],
              [0.61 + i * 0.009, 0.56, 0.05]
            ]}
            radius={0.005}
            color={color}
          />
        </group>
      ))}

      {/* Cabos da caixa eletrónica */}

      {['#bf2323', '#222222', '#b62929'].map((color, i) => (
        <Tube
          key={i}
          points={[
            [-0.22, 0.99 + i * 0.025, -0.35],
            [-0.52, 0.84 + i * 0.025, -0.35],
            [-0.78, 0.91 + i * 0.025, -0.36],
            [-0.85, 1.23, -0.4]
          ]}
          radius={0.007}
          color={color}
        />
      ))}

      <Irrigation
        active={
            props.source === 'simulation'
            && props.irrigationOn === true
        }
        />

      <WaterReservoir showLabels={showLabels} />

      {props.source === 'simulation' && (
        <VirtualHeater
            active={props.heaterOn === true}
            showLabels={showLabels}
        />
        )}

      {/* Identificação da ventoinha */}

      <SensorLabel
        position={[-0.72, 1.61, 0]}
        text={
          !props.fresh || props.fanOn === undefined
            ? 'Ventoinha: estado desconhecido'
            : props.fanOn
              ? 'Ventoinha: ligada'
              : 'Ventoinha: desligada'
        }
        visible={showLabels}
      />
    </group>
  )
}

// Componente principal

export default function Greenhouse3D(
  props: GreenhouseProps
) {
  const [showLid, setShowLid] = useState(true)
  const [showLabels, setShowLabels] = useState(true)
  const [showGlass, setShowGlass] = useState(true)
  const [cameraKey, setCameraKey] = useState(0)

  return (
    <section
      className="telemetry-panel"
      aria-labelledby="twin-title"
    >
      <div className="panel-heading">
        <div>
          <p className="card-label">
            Representação digital da miniestufa
          </p>

          <h2 id="twin-title">Digital Twin 3D</h2>
        </div>

        <span className={`data-source ${props.source ?? ''}`}>
          {props.source === 'simulation'
            ? 'Simulação virtual'
            : props.source === 'test'
                ? 'Dados de teste'
                : props.source === 'real'
                ? 'Dados reais'
                : 'Sem dados'}
        </span>
      </div>

      {/* Controlos da representação 3D */}

      <div className="twin-controls">
        <button
          type="button"
          className={!showLid ? 'active' : ''}
          onClick={() => setShowLid(!showLid)}
        >
          {showLid ? 'Ocultar tampa' : 'Mostrar tampa'}
        </button>

        <button
          type="button"
          className={!showGlass ? 'active' : ''}
          onClick={() => setShowGlass(!showGlass)}
        >
          {showGlass ? 'Ocultar vidro' : 'Mostrar vidro'}
        </button>

        <button
          type="button"
          className={!showLabels ? 'active' : ''}
          onClick={() => setShowLabels(!showLabels)}
        >
          {showLabels
            ? 'Ocultar etiquetas'
            : 'Mostrar etiquetas'}
        </button>

        <button
          type="button"
          onClick={() => setCameraKey(k => k + 1)}
        >
          Repor câmara
        </button>
      </div>

      {/* Ambiente tridimensional */}

      <div className="twin-canvas">
        <Canvas
          key={cameraKey}
          camera={{
            position: [1.8, 1.65, 3.5],
            fov: 40
          }}
          dpr={[1, 1.5]}
        >
          <color
            attach="background"
            args={['#101714']}
          />

          <ambientLight intensity={1.5} />

          <hemisphereLight
            args={['#d7e8ef', '#59432d', 1]}
          />

          <directionalLight
            position={[4, 6, 5]}
            intensity={2}
          />

          <directionalLight
            position={[-3, 2, -3]}
            intensity={0.7}
          />

          <GreenhouseModel
            {...props}
            showLid={showLid}
            showGlass={showGlass}
            showLabels={showLabels}
          />

          <gridHelper
            args={[10, 25, '#365444', '#26352e']}
          />

          <OrbitControls
            target={[0.22, 0.73, 0]}
            enableDamping
            minDistance={2}
            maxDistance={10}
            maxPolarAngle={Math.PI / 2}
          />
        </Canvas>
      </div>

      {/* Estados comandados */}

      <div className="twin-status">
        {props.source === 'simulation' && (
        <span className="twin-state">
            Rega virtual:{' '}
            <strong>
            {props.irrigationOn
                ? 'Ligada'
                : 'Desligada'}
            </strong>
        </span>
        )}
        {props.source === 'simulation' && (
        <span className="twin-state">
            Aquecedor virtual:{' '}
            <strong>
            {props.heaterOn ? 'Ligado' : 'Desligado'}
            </strong>
        </span>
        )}

        <span className="twin-state">
          Ventoinha comandada:{' '}
          <strong>
            {!props.fresh || props.fanOn === undefined
              ? 'Desconhecida'
              : props.fanOn
                ? 'Ligada'
                : 'Desligada'}
          </strong>
        </span>

        <span className="twin-state">
          Iluminação comandada:{' '}
          <strong>
            {!props.fresh || props.lightOn === undefined
              ? 'Desconhecida'
              : props.lightOn
                ? 'Ligada'
                : 'Desligada'}
          </strong>
        </span>
      </div>

      <p className="footnote">
        Arrasta com o rato para rodar a estufa.
        Utiliza o scroll para aproximar ou afastar.
        Os controlos acima permitem observar o interior.
      </p>

      <p className="footnote">
        {props.source === 'simulation'
        ? 'Representação de um cenário virtual. '
        : !props.fresh
            ? 'Dados indisponíveis ou desatualizados. '
            : 'Representação baseada na última telemetria. '}

        {props.source === 'simulation'
  ? 'Todos os equipamentos apresentados neste modo são virtuais. Nenhum comando é enviado à estufa física.'
  : 'Os estados comandados não confirmam a atuação física dos equipamentos. O sistema de rega é apresentado apenas como representação visual.'}
      </p>
    </section>
  )
}
