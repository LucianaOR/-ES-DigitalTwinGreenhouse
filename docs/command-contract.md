
# GreenTwin — Contrato de comandos MQTT

## Versão

Versão 1 do protocolo de comandos.

## Tópicos

- greentwin/v1/telemetry
- greentwin/v1/commands
- greentwin/v1/ack

## Comandos

Cada comando contém:

- schema_version: versão do protocolo.
- command_id: identificador único do comando.
- device_id: identificador do dispositivo de destino.
- actuator: equipamento a controlar.
- action: ação solicitada.

## Equipamentos previstos

- fan: ventoinha.
- light_1: primeira barra LED.
- light_2: segunda barra LED.

## Ações

- on: ligar equipamento.
- off: desligar equipamento.

## Confirmações

Cada confirmação contém:

- schema_version
- command_id
- device_id
- actuator
- applied
- state

## Estados dos comandos

- pending: aguarda confirmação.
- confirmed: estado solicitado aplicado.
- rejected: comando rejeitado.
- timeout: confirmação não recebida em 5 segundos.
- failed: falha no envio.

## Segurança operacional

- Não encaminhar comandos ambientais da simulação
  para a estufa física.
- Não publicar comandos como mensagens retidas.
- Validar o dispositivo de destino.
- Rejeitar comandos inválidos ou expirados.
- Impedir a execução repetida do mesmo comando.
- Distinguir estados solicitados de estados aplicados.
- Preservar as regras de segurança do ESP32.
- Definir um comportamento seguro perante perda
  de comunicação.
- Restringir a publicação de comandos a clientes
  autorizados.

## Limitações

A confirmação do ESP32 representa o estado aplicado
à saída de controlo, não uma verificação independente
do funcionamento físico do equipamento.

O sistema de rega permanece exclusivamente virtual
até existir um circuito físico de comando adequado.
