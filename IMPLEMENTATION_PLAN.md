# Plano de Implementação — omp-context-analyzer v2

## Visão Geral

Evolução do script atual para suportar múltiplas fontes de dados, exportação estruturada, métricas avançadas e melhor organização de saída.

**Total estimado**: ~14-18 horas de desenvolvimento

---

## Fase 1: Infraestrutura de Dados (3-4h)

### 1.1 Suportar JSONL como fonte de dados alternativa
**Estimativa**: 2-3h  
**Prioridade**: Alta

**Objetivo**: Permitir análise de sessões não registradas no stats.db

**Implementação**:
- Criar módulo `data_sources.py` com classes:
  - `SQLiteSource`: leitura atual do stats.db
  - `JSONLSource`: parsing de `~/.omp/agent/sessions/**/*.jsonl`
- Interface comum: `list_sessions()`, `fetch_messages(session_id)`
- Flag `--source {sqlite,jsonl,auto}` (padrão: auto = tenta sqlite primeiro)
- Fallback automático: se sessão não existe no sqlite, busca no JSONL

**Métricas disponíveis no JSONL**:
```json
{
  "usage": {
    "input": 1100,
    "output": 372,
    "cacheRead": 13254,
    "cacheWrite": 0,
    "totalTokens": 14726
  },
  "duration": 230578.85,
  "ttft": 226216.81,
  "model": "llama.cpp/...",
  "provider": "llama.cpp",
  "api": "openai-responses"
}
```

**Arquivos afetados**:
- Novo: `data_sources.py`
- Modificado: `extract_data.py` (refatorar para usar interface)

**Testes**:
- Comparar resultados sqlite vs jsonl para mesma sessão
- Validar parsing de JSONL com diferentes estruturas (message types)

---

### 1.2 Adicionar filtro explícito por session-id
**Estimativa**: 30min  
**Prioridade**: Alta

**Objetivo**: Permitir busca direta por ID de sessão (útil para automação)

**Implementação**:
```bash
python extract_data.py --session-id "01a093bb-86af-700e-914b-db75df3e4ea9"
```

- Match parcial: `--session-id-prefix "01a093bb"`
- Combina com `--source` para buscar em ambas as fontes

**Arquivos afetados**:
- Modificado: `extract_data.py` (argparse + lógica de busca)

---

## Fase 2: Exportação Estruturada (2-3h)

### 2.1 Exportar resultados em múltiplos formatos
**Estimativa**: 2h  
**Prioridade**: Média

**Objetivo**: Gerar dados analisados além dos gráficos PNG

**Formatos**:
1. **CSV**: tabela plana com todas as mensagens
   ```csv
   timestamp,session,input_tokens,output_tokens,tps,duration,model
   1789185041,session1,1100,372,1.61,230578,model1
   ```

2. **JSON**: estrutura aninhada por sessão
   ```json
   {
     "sessions": [
       {
         "id": "session1",
         "messages": [...],
         "summary": {
           "total_messages": 246,
           "context_growth": 92920,
           "avg_tps": 49.2
         }
       }
     ]
   }
   ```

3. **Markdown**: relatório com tabelas e estatísticas
   ```markdown
   ## Sessão 2026-12-17
   
   | Métrica | Valor |
   |---------|-------|
   | Mensagens | 246 |
   | Contexto inicial | 13,929 |
   | Contexto pico | 106,849 |
   | TPS médio | 49.2 |
   ```

**Implementação**:
- Novo módulo `exporters.py`:
  - `export_csv(data, path)`
  - `export_json(data, path)`
  - `export_markdown(data, path)`
- Flag `--export {csv,json,md,all}` (padrão: nenhum)
- Flag `--output-dir <path>` para configurar diretório de saída

**Arquivos afetados**:
- Novo: `exporters.py`
- Modificado: `extract_data.py`

---

## Fase 3: Melhorias nos Gráficos (2-3h)

### 2.2 Corrigir rótulo do eixo temporal
**Estimativa**: 15min  
**Prioridade**: Alta

**Problema atual**: Timestamps Unix absolutos mostrados como "Tempo (s)"

**Solução**:
- Opção 1: Tempo relativo (segundos desde primeira mensagem)
  ```
  0s, 10s, 20s, ...
  ```
- Opção 2: Timestamp UTC explícito
  ```
  2026-12-17 00:19, 00:20, ...
  ```
- Flag `--time-format {relative,utc}` (padrão: relative)

**Implementação**:
```python
def format_time_axis(timestamps, format="relative"):
    if format == "relative":
        return [(t - timestamps[0]) for t in timestamps]
    else:
        return [datetime.fromtimestamp(t).strftime("%H:%M") for t in timestamps]
```

---

### 2.3 Separar timelines por sessão no modo --all
**Estimativa**: 45min  
**Prioridade**: Média

**Problema atual**: `--all` mistura linhas do tempo de sessões diferentes

**Solução**:
- Gerar um gráfico por sessão (não misturar)
- Ou subplot vertical: uma linha temporal por sessão
- Flag `--all-mode {separate,combined}` (padrão: separate)

**Implementação**:
```python
if args.all and args.all_mode == "separate":
    for session_id, data in group_by_session(messages):
        chart_time_series(data, title=f"Sessão {session_id}")
```

---

## Fase 4: Métricas Avançadas (3-4h)

### 4.1 Usar colunas adicionais do stats.db
**Estimativa**: 1-2h  
**Prioridade**: Média

**Colunas disponíveis mas ignoradas**:
- `ttft`: Time to first token (ms)
- `stop_reason`: success, error, cancelled
- `error_message`: descrição de erros
- `cache_read_tokens`, `cache_write_tokens`: uso de cache
- `model`, `provider`, `api`: identificação do modelo
- `cost_input`, `cost_output`, `cost_total`: custos

**Implementação**:
1. **Análise de TTFT** (time to first token):
   - Gráfico: TTFT vs contexto
   - Estatísticas: média, p50, p95, p99
   
2. **Análise de erros**:
   - Contar mensagens com `stop_reason != 'success'`
   - Listar erros mais comuns
   - Destacar no gráfico temporal (marcadores vermelhos)

3. **Análise de cache**:
   - % de tokens servidos do cache
   - Economia estimada (cache_read_tokens vs input_tokens)

4. **Breakdown por modelo**:
   - Se múltiplos modelos na sessão, separar por modelo
   - Comparar TPS entre modelos

**Novo módulo**: `metrics.py`
```python
def analyze_ttft(messages):
    return {
        "mean": np.mean([m.ttft for m in messages]),
        "p50": np.percentile(...),
        "p95": np.percentile(...),
    }

def analyze_errors(messages):
    return {
        "total_errors": len([m for m in messages if m.stop_reason != 'success']),
        "by_reason": Counter(m.stop_reason for m in messages),
    }
```

**Arquivos afetados**:
- Novo: `metrics.py`
- Modificado: `extract_data.py` (integrar novas métricas)

---

### 4.2 Distinguir throughput efetivo vs decode TPS
**Estimativa**: 1h  
**Prioridade**: Alta

**Problema atual**: `output_tokens / duration` mistura:
- Tempo de processamento do prompt (prefill)
- Tempo de geração (decode)
- Latência de rede

**Solução**: Separar em duas métricas:

1. **Throughput efetivo** (end-to-end):
   ```
   throughput = output_tokens / (duration / 1000)
   ```
   Já calculado atualmente.

2. **Decode TPS** (apenas geração):
   ```
   decode_tps = output_tokens / ((duration - ttft) / 1000)
   ```
   Remove o tempo de prefill.

**Implementação**:
```python
def compute_tps(messages):
    effective = []
    decode = []
    for m in messages:
        dur_sec = m.duration / 1000
        if dur_sec > 0:
            effective.append(m.output_tokens / dur_sec)
        
        decode_sec = (m.duration - m.ttft) / 1000
        if decode_sec > 0:
            decode.append(m.output_tokens / decode_sec)
    
    return effective, decode
```

**Gráficos**:
- Adicionar linha tracejada para decode TPS no gráfico temporal
- Scatter plot com opção `--tps-metric {effective,decode,both}`

---

## Fase 5: Configuração e UX (1-2h)

### 5.1 Configurar diretório de saída
**Estimativa**: 30min  
**Prioridade**: Alta

**Problema atual**: Saída fixa no Desktop

**Solução**:
```bash
python extract_data.py --output-dir "C:/Users/Guilherme/Reports"
```

- Flag `--output-dir <path>`
- Criar diretório se não existir
- Padrão: continua sendo Desktop

**Implementação**:
```python
parser.add_argument("--output-dir", type=str, 
                    default=os.path.expandvars(r"%USERPROFILE%/Desktop"))
args = parser.parse_args()
os.makedirs(args.output_dir, exist_ok=True)
```

---

### 5.2 Modo verbose e logging
**Estimativa**: 45min  
**Prioridade**: Baixa

**Objetivo**: Debug e transparência

**Implementação**:
- Flag `--verbose` ou `-v`
- Log de cada passo:
  ```
  [INFO] Conectando ao banco: C:/Users/Guilherme/.omp/stats.db
  [INFO] Buscando mensagens da sessão: 01a093bb...
  [INFO] Encontradas 246 mensagens
  [INFO] Calculando TPS médio: 49.2
  [INFO] Salvando gráfico: ctx_tps_session1.png
  ```

- Usar módulo `logging` do Python

---

## Fase 6: Testes e Documentação (2-3h)

### 6.1 Testes automatizados
**Estimativa**: 1-2h  
**Prioridade**: Média

**Testes.unitários**:
- `test_data_sources.py`: validar parsing sqlite e jsonl
- `test_metrics.py`: calcular TPS, TTFT, erros
- `test_exporters.py`: gerar CSV/JSON/MD e validar formato

**Testes de integração**:
- Criar stats.db temporário com dados fake
- Executar script completo
- Validar saída (gráficos + exports)

**Framework**: `pytest`

**Arquivos**:
- Novo: `tests/test_data_sources.py`
- Novo: `tests/test_metrics.py`
- Novo: `tests/test_exporters.py`
- Novo: `tests/conftest.py` (fixtures)

---

### 6.2 Atualizar README
**Estimativa**: 1h  
**Prioridade**: Alta

**Seções a adicionar**:
- Novas flags (`--session-id`, `--source`, `--export`, `--output-dir`, `--time-format`)
- Exemplos de uso para cada caso
- Seção "Métricas Disponíveis" explicando effective vs decode TPS
- Seção "Formatos de Exportação" com exemplos
- Troubleshooting expandido

---

## Resumo de Estimativas

| Fase | Descrição | Estimativa | Prioridade |
|------|-----------|------------|------------|
| 1.1 | JSONL como fonte de dados | 2-3h | Alta |
| 1.2 | Filtro --session-id | 30min | Alta |
| 2.1 | Export CSV/JSON/MD | 2h | Média |
| 3.1 | Corrigir rótulo temporal | 15min | Alta |
| 3.2 | Separar timelines --all | 45min | Média |
| 4.1 | Métricas avançadas (TTFT, erros, cache) | 1-2h | Média |
| 4.2 | Effective vs decode TPS | 1h | Alta |
| 5.1 | Configurar output-dir | 30min | Alta |
| 5.2 | Modo verbose | 45min | Baixa |
| 6.1 | Testes automatizados | 1-2h | Média |
| 6.2 | Atualizar README | 1h | Alta |
| **Total** | | **11-15h** | |

---

## Ordem de Implementação Sugerida

**Sprint 1 (alta prioridade, 4-5h)**:
1. Corrigir rótulo temporal (3.1)
2. Configurar output-dir (5.1)
3. Filtro --session-id (1.2)
4. Effective vs decode TPS (4.2)

**Sprint 2 (funcionalidades principais, 4-6h)**:
5. JSONL como fonte de dados (1.1)
6. Export CSV/JSON/MD (2.1)
7. Atualizar README (6.2)

**Sprint 3 (melhorias, 3-4h)**:
8. Métricas avançadas (4.1)
9. Separar timelines --all (3.2)
10. Modo verbose (5.2)

**Sprint 4 (qualidade, 1-2h)**:
11. Testes automatizados (6.1)

---

## Riscos e Dependências

**Riscos**:
- JSONL pode ter estrutura variável entre versões do omp → precisa parsing robusto
- Métricas dependem de dados completos (ttft pode ser null em alguns casos)
- Export MD pode ficar muito grande para sessões com milhares de mensagens → precisa limit

**Dependências externas**:
- Nenhuma nova dependência além de `pytest` para testes
- Manter compatibilidade com Python 3.8+

---

## Critérios de Aceite

- [ ] Script suporta sqlite e jsonl
- [ ] Export funciona em CSV, JSON e MD
- [ ] Gráficos mostram tempo relativo ou UTC corretamente
- [ ] Métricas de TTFT e decode TPS disponíveis
- [ ] Testes cobrem >80% do código
- [ ] README documenta todas as novas features
- [ ] Retrocompatibilidade mantida (flags antigas funcionam)
