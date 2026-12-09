# Contrato de telemetria MQTT — v1

Tópico de receção: `greentwin/v1/telemetry`.

Cada mensagem deve ser um objecto JSON UTF-8 com o seguinte formato:

```json
{
  "schema_version": 1,
  "device_id": "esp32-miniestufa-01",
  "temperature_c": 22.4,
  "air_humidity_pct": 61.5,
  "soil_left_pct": 48.0,
  "soil_right_pct": 51.2,
  "fan_commanded_on": false,
  "light_lux": 123.5,
  "light_commanded_on": false,
  "uptime_ms": 123456,
  "data_source": "real"
}
```

| Campo | Tipo e regras |
| --- | --- |
| `schema_version` | Inteiro, actualmente apenas `1`. |
| `device_id` | Texto não vazio, máximo 64 caracteres. |
| `temperature_c` | Número finito entre -40 e 85 °C. |
| `air_humidity_pct` | Número finito entre 0 e 100. |
| `soil_left_pct` | Número finito entre 0 e 100; índice relativo à calibração. |
| `soil_right_pct` | Número finito entre 0 e 100; índice relativo à calibração. |
| `fan_commanded_on` | Booleano. É telemetria recebida, não um comando remoto. |
| `fan_mode` | Opcional: `auto` ou `manual`, modo comunicado pelo firmware. Mensagens antigas podem omiti-lo. |
| `light_lux` | Opcional; número finito não negativo em lux. |
| `light_commanded_on` | Opcional; booleano, estado comandado da luz, sem confirmação física. |
| `uptime_ms` | Inteiro entre 0 e 2⁶⁴−1. |
| `boot_id` | Opcional em conjunto com `sample_seq`: texto não vazio até 64 caracteres, identifica a sessão de arranque. |
| `sample_seq` | Opcional em conjunto com `boot_id`: inteiro entre 0 e 2⁶⁴−1; identifica a aquisição na sessão. |
| `acquisition_uptime_ms` | Opcional; inteiro entre 0 e 2⁶⁴−1, tempo monotónico desde o arranque no início da aquisição, não uma data UTC. |
| `acquired_at` | Opcional; data ISO 8601 com fuso horário fornecida pelo dispositivo, normalizada para UTC. Não é inferida a partir da receção. |
| `data_source` | Obrigatoriamente `real` ou `test`. |

Mensagens inválidas, incompletas ou fora dos intervalos são registadas e descartadas; nunca substituem a última leitura válida. A origem `test` é obrigatória para publicações de teste e o frontend apresenta-a como tal.

Os campos novos são independentes e opcionais para compatibilidade; quando ausentes não aparecem na API. Valores `null` não são aceites. O firmware suspende a publicação se o DHT22 ou o BH1750 falhar e informa pela porta série; a última leitura válida acabará por ficar desatualizada. O ADC de solo não permite detetar todas as desconexões: os valores são índices calibrados, limitados a 0–100, sem confirmação da presença do sensor. Estados comandados não confirmam a atuação física.

A identidade `(device_id, data_source, boot_id, sample_seq)` distingue retransmissões de novas amostras. Conteúdos diferentes com a mesma identidade são rejeitados. Sem identidade são guardadas todas as mensagens válidas, incluindo possíveis retransmissões. O firmware cria uma sessão aleatória em cada arranque e incrementa a sequência por tentativa de aquisição, incluindo tentativas não publicadas. Não envia hora absoluta sem relógio sincronizado. As falhas DHT/BH1750 são indicadas na série e não publicadas; não existem eventos históricos de erro.
