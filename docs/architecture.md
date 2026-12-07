# Arquitectura atual

O consumidor MQTT autenticado valida telemetria antes de a guardar em SQLite, com hora de receção UTC. A API Flask fornece a última leitura e consultas históricas limitadas; o frontend React apresenta a última leitura e gráficos apenas de dados reais. O modelo matemático e controlo remoto permanecem fora desta fase.
