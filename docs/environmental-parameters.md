# Parâmetros ambientais

A cultura planeada é feijão-comum; a estufa aguarda sementeira. Não existem ainda parâmetros matemáticos identificados, modelos biológicos ou previsões.

- Controlo local: `firmware/GreenTwinESP32/fan_control.h` define 27 °C para ligar e 25 °C para desligar, mantendo o estado na banda intermédia ou perante falha DHT. Alterar estes valores exige compilar e carregar o firmware.
- Avisos informativos: `backend/app/environment.py` define as referências experimentais configuráveis de temperatura (30 e 35 °C) e humidade relativa (50–70%). A edição exige reiniciar o backend. Não são valores ótimos universais nem diagnósticos. Não comandam equipamentos.
- A atualidade é calculada a partir da receção no backend; `TELEMETRY_STALE_AFTER_SECONDS` define o prazo (60 s por defeito). Avisos só usam mensagens reais, válidas e recentes. O relógio do servidor e do navegador deve estar correto. A receção recente não garante o instante de aquisição caso haja atraso na rede.

Não existe configuração pelo dashboard nem controlo remoto MQTT; alterar os avisos não altera o ESP32. A bomba não tem tomada inteligente e não é controlada.
