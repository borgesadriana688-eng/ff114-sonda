# Sonda 1.114 (Render)

Servico HTTP que responde /live/* e registra TODA requisicao do cliente.

- GET /health
- GET /__log    -> tudo que o cliente pediu
- GET /__clear  -> limpa o log

Configure o cliente com localConfig.json apontando para
https://ff114-sonda.onrender.com/live/
