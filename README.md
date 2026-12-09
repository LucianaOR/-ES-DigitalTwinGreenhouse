# GreenTwin — Digital Twin Greenhouse

O GreenTwin é um projeto de monitorização de uma estufa física com ESP32 e representação interativa em 3D. A telemetria segue por MQTT para um backend Flask, que guarda as leituras e as disponibiliza a um dashboard React. A aplicação apresenta as condições ambientais, o histórico e o controlo local da ventoinha e da iluminação.

## Hardware utilizado

- ESP32-WROOM-32.
- DHT22 para temperatura e humidade relativa do ar.
- BH1750 para luminosidade.
- Dois sensores capacitivos de humidade do solo, esquerdo e direito.
- Módulo de relés, ventoinha e iluminação LED de cultivo.
- Aquário de vidro, terra no fundo, reservatório de água e tubagem de rega.
- Cabos e componentes de montagem e alimentação.

O reservatório e a tubagem são representados no modelo; não existe medição de nível nem controlo remoto de bomba de rega. As dimensões do modelo são ilustrativas.

## Arquitetura

```text
Sensores → ESP32 → MQTT → Flask / SQLite → React → gémeo digital 3D
Dashboard → Flask → MQTT → ESP32 → relés → ventoinha / iluminação
```

O ESP32 publica telemetria; o backend valida e regista as leituras. O dashboard consulta a leitura mais recente e o histórico. Os comandos são enviados através do backend e o ESP32 responde com aceitação ou rejeição. A aceitação e os estados apresentados são estados comandados: não constituem confirmação física de que o atuador funcionou.

## Tecnologias

- Arduino C++ e bibliotecas para ESP32, DHT22, BH1750 e MQTT.
- Python, Flask e paho-mqtt; broker MQTT compatível, como Mosquitto.
- SQLite para persistência local.
- React, TypeScript, Vite, Three.js e React Three Fiber.

## Funcionalidades

- Aquisição de temperatura, humidade do ar, humidade do solo e luminosidade.
- Monitorização de telemetria recente e indicação de dados desatualizados.
- Modelo 3D com seleção de componentes e dados associados.
- Histórico de leituras reais e gráficos por período.
- Avisos ambientais informativos, baseados nas referências configuradas no backend.
- Controlo local da ventoinha em modo automático ou manual e da iluminação LED.

## Instalação e execução

É necessário Python 3, Node.js com npm, um broker MQTT acessível ao ESP32 e ao backend, e a ferramenta Arduino configurada para ESP32. Instale as bibliotecas indicadas pelos `#include` do firmware: DHT, BH1750, PubSubClient e ArduinoJson, além do suporte ESP32 para Arduino.

Na raiz do projeto:

```sh
python3 -m venv backend/.venv
backend/.venv/bin/python -m pip install -r backend/requirements.txt
npm --prefix frontend ci
```

Configure o broker MQTT com autenticação e permissões adequadas. O backend usa `MQTT_HOST` (por omissão, loopback), `MQTT_PORT` (por omissão, 1883), `MQTT_USERNAME` e `MQTT_PASSWORD`. Configure os valores localmente, sem os guardar no repositório. O lançador pede as credenciais MQTT em falta num terminal interativo; em execução não interativa devem estar previamente definidas. `TELEMETRY_DB_PATH` permite escolher a base SQLite; `TELEMETRY_STALE_AFTER_SECONDS` controla o limiar de desatualização.

No diretório `firmware/GreenTwinESP32`, crie localmente um ficheiro `config.h` ignorado pelo Git, com as seguintes definições preenchidas para a sua instalação:

```cpp
#pragma once
#define WIFI_SSID "<nome-da-rede>"
#define WIFI_PASSWORD "<password-wifi>"
#define MQTT_HOST "<endereco-do-broker>"
#define MQTT_PORT 1883
#define MQTT_USERNAME "<utilizador-mqtt>"
#define MQTT_PASSWORD "<password-mqtt>"
#define DEVICE_ID "<identificador-unico>"
```

Compile e carregue `GreenTwinESP32.ino` no ESP32. Os pinos e a polaridade dos relés estão definidos no firmware e devem corresponder à montagem física. O ESP32 e o backend devem usar o mesmo broker e as permissões adequadas aos tópicos do projeto.

Para iniciar o backend e o dashboard com sessão de controlo local:

```sh
backend/.venv/bin/python scripts/start_local.py
```

O lançador usa as portas locais 5001 e 5173, abre o navegador e mantém os serviços ativos até `Ctrl+C`. O controlo depende de uma sessão local válida, serviço de comandos pronto e telemetria real recente. Um arranque separado de Flask e Vite permite monitorizar, mas não estabelece automaticamente essa sessão. Mais detalhes em [estado do controlo](docs/remote-control-status.md).

Para validar:

```sh
backend/.venv/bin/python -m pytest -q backend/tests
npm --prefix frontend run build
```

## Estrutura do repositório

- `firmware/` — código ESP32 e testes da lógica de ventilação.
- `backend/` — API Flask, MQTT, persistência e testes.
- `frontend/` — dashboard React e visualização 3D.
- `docs/` — arquitetura, contrato de telemetria e notas operacionais.
- `scripts/` — lançador local.
- `simulation/` — recursos de simulação disponíveis no projeto.

## Estado e limitações

O controlo remoto da bomba e a medição do nível de água não estão implementados. A leitura do solo depende de calibração e os avisos ambientais são referências experimentais, não diagnósticos. Dados antigos ou de teste não devem ser interpretados como condições atuais da estufa. A geometria e as proporções do modelo são ilustrativas. Para segurança e condições de disponibilidade do controlo, consulte a documentação em `docs/`.

## Autoria e créditos

Projeto desenvolvido pelos colaboradores do repositório [original do grupo](https://github.com/LucianaOR/-ES-DigitalTwinGreenhouse). O histórico Git preserva as contribuições registadas, incluindo as de Luciana Rocha e Formigajoao43. As atribuições específicas de tarefas não estão documentadas no repositório.
