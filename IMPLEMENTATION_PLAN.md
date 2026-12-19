# Plano de Implementação — omp-context-analyzer v2
## Foco: Model Benchmarking e Análise de Decaimento de Velocidade

## Objetivo Principal

Evoluir o script para gerar **relatórios comparativos de modelos** e **análises quantitativas de como o crescimento do contexto afeta a velocidade de decode**, especialmente nos primeiros tokens de uma resposta.

**Total estimado**: ~16-22 horas

---

## Análise do Problema

### Por que o contexto afeta a velocidade?

1. **Prefill (primeira passada)**: Modelo processa todo o prompt → mais tokens = mais lento
2. **Decode (geração)**: Cada token novo requer atenção sobre TODO o contexto → O(n²) em transformers
3. **Cache KV**: Modelos com cache eficiente mitigam, mas não eliminam o impacto

### O que queremos medir?

- **TTFT (Time to First Token)**: Quanto tempo até o primeiro token sair?
- **Decode TPS**: Tokens/segundo durante geração (excluindo prefill)
- **Curva de decaimento**: Como TPS cai conforme contexto cresce
- **Comparação entre modelos**: Qual modelo degrada menos?

---

## Fase 1: Extração de Dados Temporais Completos (3-4h)

### 1.1 Capturar TTFT e separar prefill vs decode
**Estimativa**: 2h  
**Prioridade**: Crítica

**Objetivo**: Calcular decode TPS real (excluindo tempo de prefill)

**Implementação**:
```python
def compute_temporal_metrics(messages):
    """
    Separar métricas em:
    - prefill_time: ttft (time to first token)
    - decode_time: duration - ttft
    - prefill_tps: input_tokens / (ttft / 1000)  [tokens processados por seg]
    - decode_tps: output_tokens / ((duration - ttft) / 1000)
    """
    results = []
    for msg in messages:
        if msg.ttft and msg.duration:
            prefill_sec = msg.ttft / 1000
            decode_sec = (msg.duration - msg.ttft) / 1000
            
            if prefill_sec > 0 and decode_sec > 0:
                results.append({
                    'timestamp': msg.timestamp,
                    'context_tokens': msg.input_tokens,
                    'output_tokens': msg.output_tokens,
                    'ttft': msg.ttft,
                    'prefill_tps': msg.input_tokens / prefill_sec,
                    'decode_tps': msg.output_tokens / decode_sec,
                    'effective_tps': msg.output_tokens / (msg.duration / 1000),
                })
    return results
```

**Métricas calculadas**:
- `ttft`: latência até primeiro token (ms)
- `prefill_tps`: velocidade de processamento do prompt
- `decode_tps`: velocidade de geração (métrica principal!)
- `effective_tps`: throughput end-to-end (inclui prefill)

**Arquivos afetados**:
- Modificado: `extract_data.py` ou novo `temporal_metrics.py`

---

### 1.2 Extrair metadados do modelo
**Estimativa**: 1-2h  
**Prioridade**: Crítica

**Objetivo**: Identificar qual modelo foi usado em cada mensagem

**Dados necessários** (já existem no stats.db):
- `model`: nome do modelo (ex: "claude-opus-4-5", "gpt-5.2")
- `provider`: anthropic, openai, etc
- `api`: messages, responses, etc

**Implementação**:
```python
def group_by_model(messages):
    """Agrupar mensagens por modelo para comparação"""
    from collections import defaultdict
    grouped = defaultdict(list)
    for msg in messages:
        grouped[msg.model].append(msg)
    return dict(grouped)
```

**Saída**:
```
Modelo: claude-opus-4-5 (245 mensagens)
  Contexto médio: 45,231 tokens
  Decode TPS médio: 52.3 t/s
  TTFT médio: 1,847 ms

Modelo: gpt-5.2 (189 mensagens)
  Contexto médio: 42,108 tokens
  Decode TPS médio: 61.7 t/s
  TTFT médio: 1,234 ms
```

---

## Fase 2: Análise de Decaimento por Contexto (4-5h)

### 2.1 Binagem de contexto e cálculo de TPS médio
**Estimativa**: 2h  
**Prioridade**: Crítica

**Objetivo**: Ver como decode TPS varia com tamanho do contexto

**Implementação**:
```python
def analyze_context_decay(messages, bins=20):
    """
    Dividir contexto em faixas e calcular TPS médio por faixa
    
    Returns:
        bins: centros das faixas de contexto
        decode_tps_means: TPS médio por faixa
        counts: número de mensagens por faixa
    """
    contexts = [m.input_tokens for m in messages]
    decode_tps = [m.decode_tps for m in messages]
    
    # Criar bins adaptativos
    min_ctx, max_ctx = min(contexts), max(contexts)
    bin_edges = np.linspace(min_ctx, max_ctx, bins + 1)
    bin_centers = (bin_edges[:-1] + bin_edges[1:]) / 2
    
    # Calcular média por bin
    bin_tps_means = []
    bin_counts = []
    for i in range(bins):
        mask = (contexts >= bin_edges[i]) & (contexts < bin_edges[i+1])
        if mask.sum() > 0:
            bin_tps_means.append(np.mean(decode_tps[mask]))
            bin_counts.append(mask.sum())
        else:
            bin_tps_means.append(None)
            bin_counts.append(0)
    
    return bin_centers, bin_tps_means, bin_counts
```

**Gráfico gerado**:
```
Decode TPS vs Context Size
    ^
 80 |    *
    |   * *
 60 |  *   *
    | *     *
 40 |*       *
    +-----------------> Context (tokens)
    0   20k  40k  60k  80k  100k
```

**Análise**:
- Identificar ponto de inflexão (onde TPS cai mais rápido)
- Calcular taxa de decaimento: `(TPS_max - TPS_min) / (context_max - context_min)`

---

### 2.2 Análise de TTFT vs contexto
**Estimativa**: 1h  
**Prioridade**: Alta

**Objetivo**: Medir impacto do contexto na latência inicial

**Implementação**:
```python
def analyze_ttft_vs_context(messages):
    """
    TTFT geralmente cresce linearmente ou quadraticamente com contexto
    """
    contexts = np.array([m.input_tokens for m in messages])
    ttfts = np.array([m.ttft for m in messages])
    
    # Regressão linear
    slope, intercept = np.polyfit(contexts, ttfts, 1)
    
    # Regressão quadrática (se contexto grande)
    if max(contexts) > 50000:
        coeffs = np.polyfit(contexts, ttfts, 2)
        quadratic = True
    else:
        quadratic = False
    
    return {
        'linear_slope': slope,
        'linear_intercept': intercept,
        'quadratic': quadratic,
        'quadratic_coeffs': coeffs if quadratic else None,
    }
```

**Interpretação**:
- **Linear**: TTFT cresce proporcionalmente ao contexto
- **Quadrático**: Attention O(n²) dominando (contexto muito grande)

---

### 2.3 Detecção de cold start vs warm cache
**Estimativa**: 1-2h  
**Prioridade**: Média

**Objetivo**: Identificar se contexto grande é primeira vez ou reuso

**Heurística**:
```python
def detect_cache_warmth(messages):
    """
    Se contexto anterior era similar mas TTFT caiu → cache quente
    """
    # Ordenar por timestamp
    messages = sorted(messages, key=lambda m: m.timestamp)
    
    cache_events = []
    for i in range(1, len(messages)):
        prev, curr = messages[i-1], messages[i]
        
        # Mesmo modelo, contexto similar, mas TTFT caiu muito
        if (prev.model == curr.model and
            abs(curr.input_tokens - prev.input_tokens) < 1000 and
            curr.ttft < prev.ttft * 0.7):  # TTFT caiu 30%+
            cache_events.append({
                'timestamp': curr.timestamp,
                'context': curr.input_tokens,
                'ttft_before': prev.ttft,
                'ttft_after': curr.ttft,
                'improvement': (prev.ttft - curr.ttft) / prev.ttft,
            })
    
    return cache_events
```

**Uso**: Excluir mensagens com cache frio da análise de decaimento

---

## Fase 3: Geração de Reports Comparativos (4-5h)

### 3.1 Relatório Markdown com tabelas comparativas
**Estimativa**: 2h  
**Prioridade**: Crítica

**Objetivo**: Gerar relatório legível comparando modelos

**Estrutura**:
```markdown
# Benchmark de Modelos — omp-context-analyzer

**Período**: 2026-12-01 a 2026-12-18  
**Total de mensagens**: 1,247  
**Modelos analisados**: 3

## Resumo Executivo

| Modelo | Mensagens | Contexto Médio | Decode TPS | TTFT Médio | Degradação |
|--------|-----------|----------------|------------|------------|------------|
| claude-opus-4-5 | 456 | 45,231 | 52.3 t/s | 1,847 ms | -18% |
| gpt-5.2 | 389 | 42,108 | 61.7 t/s | 1,234 ms | -12% |
| llama.cpp/local | 402 | 38,945 | 28.4 t/s | 3,210 ms | -31% |

**Vencedor**: gpt-5.2 (melhor equilíbrio velocidade/latência)

## Análise de Decaimento por Contexto

### claude-opus-4-5
![Decay Curve](charts/claude-opus-4-5_decay.png)

- **Ponto de inflexão**: ~60k tokens
- **Taxa de decaimento**: -0.3 t/s por 1k tokens
- **Melhor performance**: 0-20k tokens (58.2 t/s médio)
- **Pior performance**: 80k+ tokens (42.1 t/s médio)

### gpt-5.2
![Decay Curve](charts/gpt-5-2_decay.png)

- **Ponto de inflexão**: ~75k tokens
- **Taxa de decaimento**: -0.15 t/s por 1k tokens
- **Melhor performance**: 0-30k tokens (65.8 t/s médio)
- **Pior performance**: 80k+ tokens (58.3 t/s médio)

## TTFT vs Contexto

| Contexto | claude TTFT | gpt TTFT | Ratio |
|----------|-------------|----------|-------|
| 0-10k | 890 ms | 612 ms | 1.45x |
| 10-30k | 1,450 ms | 987 ms | 1.47x |
| 30-50k | 2,180 ms | 1,543 ms | 1.41x |
| 50k+ | 3,421 ms | 2,310 ms | 1.48x |

**Conclusão**: claude tem TTFT ~1.45x maior que gpt em todas as faixas

## Recomendações

1. **Para contexto pequeno (<30k)**: gpt-5.2 é 18% mais rápido
2. **Para contexto médio (30-60k)**: gpt-5.2 ainda leva vantagem (15%)
3. **Para contexto grande (>60k)**: claude degrada menos (-18% vs -12%)
4. **Para latência crítica**: gpt-5.2 tem TTFT 33% menor

## Metodologia

- **Decode TPS**: output_tokens / (duration - ttft)
- **TTFT**: time to first token (ms)
- **Decaimento**: variação percentual de TPS do melhor ao pior contexto
- **Período de análise**: últimas 30 dias de histórico
```

**Implementação**:
```python
def generate_report(models_data, output_path):
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write("# Benchmark de Modelos\n\n")
        
        # Resumo executivo
        f.write("## Resumo Executivo\n\n")
        f.write("| Modelo | Mensagens | Decode TPS | TTFT | Degradação |\n")
        f.write("|--------|-----------|------------|------|------------|\n")
        
        for model, data in models_data.items():
            f.write(f"| {model} | {data['count']} | {data['decode_tps']:.1f} | "
                   f"{data['ttft']:.0f} ms | {data['decay']:.1f}% |\n")
        
        # Análise por modelo
        for model, data in models_data.items():
            f.write(f"\n## {model}\n\n")
            f.write(f"![Decay](charts/{model}_decay.png)\n\n")
            f.write(f"- Ponto de inflexão: {data['inflection']:,} tokens\n")
            f.write(f"- Taxa de decaimento: {data['decay_rate']:.2f} t/s por 1k tokens\n")
```

---

### 3.2 Exportar CSV para análise externa
**Estimativa**: 1h  
**Prioridade**: Alta

**Objetivo**: Permitir análise no Excel/pandas

**Estrutura CSV**:
```csv
timestamp,session,model,provider,context_tokens,output_tokens,ttft_ms,prefill_tps,decode_tps,effective_tps,stop_reason
1789185041,session1,claude-opus-4-5,anthropic,45231,1234,1847,24.5,52.3,48.7,success
1789185102,session1,gpt-5.2,openai,42108,1567,1234,34.2,61.7,58.3,success
```

**Implementação**:
```python
def export_csv(data, path):
    import csv
    with open(path, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=data[0].keys())
        writer.writeheader()
        writer.writerows(data)
```

---

### 3.3 Gráficos comparativos
**Estimativa**: 1-2h  
**Prioridade**: Alta

**Gráficos gerados**:

1. **Decode TPS vs Contexto** (todos os modelos no mesmo plot)
2. **TTFT vs Contexto** (linhas separadas por modelo)
3. **Heatmap**: Modelo × Faixa de Contexto → TPS médio
4. **Box plot**: Distribuição de TPS por modelo

**Implementação**:
```python
def plot_model_comparison(models_data, output_dir):
    fig, axes = plt.subplots(2, 2, figsize=(16, 12))
    
    # Plot 1: Decode TPS vs Contexto
    ax = axes[0, 0]
    for model, data in models_data.items():
        ax.plot(data['context_bins'], data['decode_tps'], label=model, linewidth=2)
    ax.set_xlabel('Contexto (tokens)')
    ax.set_ylabel('Decode TPS')
    ax.legend()
    ax.grid(True, alpha=0.3)
    
    # Plot 2: TTFT vs Contexto
    ax = axes[0, 1]
    for model, data in models_data.items():
        ax.plot(data['context_bins'], data['ttft'], label=model)
    ax.set_xlabel('Contexto (tokens)')
    ax.set_ylabel('TTFT (ms)')
    ax.legend()
    
    # Plot 3: Heatmap
    ax = axes[1, 0]
    # ... heatmap implementation
    
    # Plot 4: Box plot
    ax = axes[1, 1]
    models = list(models_data.keys())
    tps_data = [models_data[m]['all_tps'] for m in models]
    ax.boxplot(tps_data, labels=models)
    ax.set_ylabel('Decode TPS')
    
    plt.tight_layout()
    plt.savefig(os.path.join(output_dir, 'model_comparison.png'), dpi=150)
```

---

## Fase 4: Filtros e Configurações (2-3h)

### 4.1 Filtro por modelo
**Estimativa**: 30min  
**Prioridade**: Alta

```bash
# Analisar apenas um modelo
python extract_data.py --model "claude-opus-4-5"

# Excluir um modelo
python extract_data.py --exclude-model "gpt-4"

# Comparar dois modelos específicos
python extract_data.py --compare "claude-opus-4-5,gpt-5.2"
```

---

### 4.2 Filtro por período
**Estimativa**: 30min  
**Prioridade**: Média

```bash
# Últimos 7 dias
python extract_data.py --days 7

# Período específico
python extract_data.py --start 2026-12-01 --end 2026-12-18
```

---

### 4.3 Configurar faixas de contexto
**Estimativa**: 30min  
**Prioridade**: Média

```bash
# Definir bins customizados
python extract_data.py --context-bins "0,10000,20000,50000,100000"

# Ou número de bins
python extract_data.py --num-bins 30
```

---

## Fase 5: Testes e Validação (3-4h)

### 5.1 Testes com dados sintéticos
**Estimativa**: 2h  
**Prioridade**: Alta

**Criar dados fake para validar**:
```python
def create_test_data():
    """Gerar dados sintéticos com known decay"""
    import random
    
    messages = []
    for i in range(1000):
        context = random.randint(1000, 100000)
        # Simular decay: TPS = 60 - 0.0002 * context
        expected_tps = 60 - 0.0002 * context + random.gauss(0, 2)
        
        messages.append({
            'input_tokens': context,
            'output_tokens': 500,
            'duration': 500 / expected_tps * 1000,
            'ttft': context * 0.05,  # TTFT linear com contexto
        })
    
    return messages
```

**Validar**:
- Script detecta o decay correto
- Gráficos fazem sentido
- Relatório compara modelos corretamente

---

### 5.2 Validação com dados reais
**Estimativa**: 1-2h  
**Prioridade**: Alta

**Testar com**:
- Sessão real com 500+ mensagens
- Múltiplos modelos na mesma sessão
- Contexto variando de 1k a 100k tokens

**Checklist**:
- [ ] Decode TPS calculado corretamente
- [ ] TTFT extraído do stats.db
- [ ] Gráficos mostram tendência esperada
- [ ] Relatório gerado sem erros
- [ ] CSV exportado pode ser aberto no Excel

---

## Fase 6: Documentação (2-3h)

### 6.1 README com exemplos de benchmarking
**Estimativa**: 1h  
**Prioridade**: Alta

**Seções**:
- "Como fazer benchmark de modelos"
- "Interpretando gráficos de decaimento"
- "Exemplo: claude vs gpt em contexto grande"
- "Troubleshooting: dados insuficientes"

---

### 6.2 Guia de interpretação
**Estimativa**: 1h  
**Prioridade**: Média

**Explicar**:
- O que é "ponto de inflexão"
- Como calcular taxa de decaimento
- Quando usar effective_tps vs decode_tps
- Significado de TTFT alto/baixo

---

## Resumo de Estimativas

| Fase | Descrição | Estimativa | Prioridade |
|------|-----------|------------|------------|
| 1.1 | Capturar TTFT e separar prefill/decode | 2h | Crítica |
| 1.2 | Extrair metadados do modelo | 1-2h | Crítica |
| 2.1 | Binagem de contexto e TPS médio | 2h | Crítica |
| 2.2 | Análise TTFT vs contexto | 1h | Alta |
| 2.3 | Detecção cold start vs warm cache | 1-2h | Média |
| 3.1 | Relatório Markdown comparativo | 2h | Crítica |
| 3.2 | Export CSV | 1h | Alta |
| 3.3 | Gráficos comparativos | 1-2h | Alta |
| 4.1 | Filtro por modelo | 30min | Alta |
| 4.2 | Filtro por período | 30min | Média |
| 4.3 | Configurar faixas de contexto | 30min | Média |
| 5.1 | Testes com dados sintéticos | 2h | Alta |
| 5.2 | Validação com dados reais | 1-2h | Alta |
| 6.1 | README com exemplos | 1h | Alta |
| 6.2 | Guia de interpretação | 1h | Média |
| **Total** | | **16-22h** | |

---

## Ordem de Implementação

**Sprint 1: Métricas Fundamentais (5-6h)**
1. Capturar TTFT e separar prefill/decode (1.1)
2. Extrair metadados do modelo (1.2)
3. Binagem de contexto e TPS médio (2.1)
4. Filtro por modelo (4.1)

**Sprint 2: Relatórios (4-5h)**
5. Relatório Markdown comparativo (3.1)
6. Gráficos comparativos (3.3)
7. Export CSV (3.2)

**Sprint 3: Análises Avançadas (3-4h)**
8. Análise TTFT vs contexto (2.2)
9. Detecção cold start vs warm cache (2.3)
10. Filtro por período (4.2)

**Sprint 4: Qualidade (4-6h)**
11. Testes com dados sintéticos (5.1)
12. Validação com dados reais (5.2)
13. README e documentação (6.1, 6.2)

---

## Critérios de Aceite

- [ ] Decode TPS calculado corretamente (excluindo TTFT)
- [ ] Gráficos mostram curva de decaimento clara
- [ ] Relatório compara 2+ modelos lado a lado
- [ ] CSV exportado pode ser analisado no Excel
- [ ] Filtros por modelo e período funcionam
- [ ] Testes cobrem casos extremos (contexto 1k, 100k+)
- [ ] README tem exemplo de benchmark completo

---

## Métricas de Sucesso

**Para validar que o script funciona**:
1. Identificar modelo com menor degradação em contexto grande
2. Quantificar impacto: "modelo X degrada 18% vs modelo Y degrada 12%"
3. Identificar ponto ótimo de contexto para cada modelo
4. Gerar relatório que um leigo entende

**Exemplo de output esperado**:
```
Conclusão: Para contextos >60k tokens, gpt-5.2 mantém 88% da velocidade
enquanto claude mantém apenas 82%. Para latência crítica (TTFT < 2s),
gpt-5.2 é 1.45x mais rápido em todas as faixas de contexto.
```
