# Guia de Instalação — omp-throughput-logger

## Visão Geral

A extensão `omp-throughput-logger` intercepta os dados calculados pelo `omp-throughput` e salva em disco, permitindo análise posterior dos dados de throughput.

## Pré-requisitos

- [omp](https://github.com/anthropics/omp) instalado
- [omp-throughput](https://github.com/kajeagentspi/omp-throughput) instalado (opcional, mas recomendado)

## Instalação

### 1. Copiar a extensão para o diretório de plugins do omp

```bash
# Criar diretório de plugins se não existir
mkdir -p ~/.omp/plugins

# Copiar a extensão
cp throughput-logger.ts ~/.omp/plugins/
```

### 2. Reiniciar o omp

```bash
# Parar omp se estiver rodando
# Iniciar novamente
omp
```

### 3. Verificar se a extensão foi carregada

Ao iniciar o omp, você deve ver:

```
[throughput-logger] Initialized
[throughput-logger] Output: C:\Users\SeuUsuario\.omp\throughput-logs\throughput.jsonl
```

## Uso

### Durante o uso normal do omp

A extensão salva automaticamente cada mensagem processada:

```
[throughput-logger] Saved: session-123 - 45.2 tps
[throughput-logger] Saved: session-123 - 52.1 tps
[throughput-logger] Saved: session-456 - 38.7 tps
```

### Ler e analisar os logs

```bash
# Análise básica
python read_throughput_logs.py --analyze

# Exportar para CSV
python read_throughput_logs.py --export-csv throughput.csv

# Exportar para JSON
python read_throughput_logs.py --export-json throughput.json

# Tudo junto
python read_throughput_logs.py --analyze --export-csv throughput.csv
```

## Formato dos Dados

Cada linha do arquivo JSONL contém:

```json
{
  "timestamp": 1789185041158,
  "sessionId": "01a093bb-86af-700e-914b-db75df3e4ea9",
  "sessionLabel": "explore-repo",
  "role": "main",
  "model": "anthropic/claude-opus-4-5",
  "thinkingLevel": "high",
  "phase": "complete",
  "tps": 45.2,
  "tokens": 1234,
  "totalTokens": 56789,
  "messageStartedAt": 1789185000000,
  "firstTokenAt": 1789185001234,
  "completedAt": 1789185027456
}
```

## Análise com pandas

```python
import pandas as pd
from read_throughput_logs import read_throughput_logs, logs_to_dataframe

# Carregar logs
logs = read_throughput_logs()
df = logs_to_dataframe(logs)

# Filtrar por modelo
claude = df[df['model'].str.contains('claude')]

# Análise de decaimento por contexto
# (precisa de dados de contexto do stats.db)
```

## Estrutura do Arquivo de Saída

```
~/.omp/
├── throughput-logs/
│   └── throughput.jsonl    # Logs salvos pela extensão
├── stats.db                # Banco de dados do omp
└── plugins/
    └── throughput-logger.ts
```

## Limitações

1. **Depende da API do omp**: A extensão precisa de acesso aos hooks `onMessageComplete` e `onStreamingUpdate`. Se a API não expuser esses hooks, será necessário adaptar.

2. **Dados em tempo real**: A extensão salva dados conforme as mensagens são processadas, não retroativamente.

3. **Tamanho do arquivo**: Logs podem crescer rapidamente. Use rotação se necessário:
   ```bash
   # Rotacionar logs manualmente
   mv ~/.omp/throughput-logs/throughput.jsonl ~/.omp/throughput-logs/throughput-$(date +%Y%m%d).jsonl
   ```

## Alternativa: Usar stats.db diretamente

Se a extensão não funcionar, você pode usar o `stats.db` que já existe:

```bash
python fast_extractor.py --stats --output metrics.csv
```

O `stats.db` já contém a maioria dos dados necessários (input_tokens, output_tokens, duration, ttft).

## Troubleshooting

### "Extensão não carregou"

Verifique:
1. O arquivo está em `~/.omp/plugins/`?
2. O omp foi reiniciado?
3. Há erros no console ao iniciar?

### "Nenhum log salvo"

Verifique:
1. O omp está processando mensagens?
2. O diretório `~/.omp/throughput-logs/` foi criado?
3. Há permissões de escrita?

### "Erro ao ler logs"

```bash
# Verificar se o arquivo existe
ls -lh ~/.omp/throughput-logs/throughput.jsonl

# Ver conteúdo
head ~/.omp/throughput-logs/throughput.jsonl
```

## Próximos Passos

1. Testar a extensão com uma sessão real
2. Gerar gráficos a partir dos logs
3. Comparar com dados do stats.db
4. Criar relatório automático
