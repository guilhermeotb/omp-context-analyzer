# omp-context-analyzer

Ferramenta para analisar o crescimento do contexto e a velocidade de geração (tokens/segundo) das sessões do [omp](https://github.com/anthropics/omp), extraindo dados do banco local `stats.db` e gerando gráficos PNG.

## Visão geral

O omp registra cada mensagem processada em `~/.omp/stats.db` (SQLite). Este projeto extrai esses dados e gera dois tipos de gráficos para cada sessão:

| Gráfico | Eixo X | Eixo Y | Descrição |
|---------|--------|--------|-----------|
| **Linha temporal** | Tempo (s) | Contexto + TPS | Curva de crescimento do contexto com TPS sobreposto |
| **Scatter plot** | Contexto (tokens) | TPS (t/s) | Velocidade vs tamanho do contexto, com curva de média por faixa |

## Pré-requisitos

- **omp** instalado e usado ao menos uma vez (cria o `stats.db` automaticamente)
- **Python 3.8+**

## Instalação

```bash
# Clonar o repositório
git clone https://github.com/guilhermeotb/omp-context-analyzer.git
cd omp-context-analyzer

# Instalar dependências
pip install -r requirements.txt
```

## Uso

### 1. Listar sessões disponíveis

```bash
python extract_data.py --list
```

Saída exemplo:

```
  #  Session                                                Msgs  Date          Max Ctx
--------------------------------------------------------------------------------------------
  1  2026-12-17T03-18-20-405Z_01a28202-...                   254  12-17 00:19   106,849
  2  2026-12-16T01-00-14-305Z_01a27c5d-...                    98  12-15 22:01    34,313
  3  2026-12-08T06-36-49-772Z_01a2545e-...                    96  12-08 03:37    84,341
```

### 2. Gerar gráficos

```bash
# Modo interativo (escolhe sessão pelo número da lista)
python extract_data.py

# Sessão específica pelo número da lista
python extract_data.py --session 1

# Filtrar por nome ou data (busca substring)
python extract_data.py --filter "2026-12-17"

# Todas as sessões combinadas (para ver tendências gerais)
python extract_data.py --all
```

### 3. Saída

Os gráficos são salvos automaticamente no **Desktop** como PNG:

- `ctx_tps_<sessão>.png` — gráfico de linha temporal (contexto + TPS)
- `ctx_vs_tps_<sessão>.png` — scatter plot (contexto vs velocidade)

O script também imprime um resumo estatístico:

```
==================================================
  2026-12-17T03-18-20-405Z_01a28202-...
==================================================
  Mensagens:      246
  Contexto init:  13,929 tokens
  Contexto pico:  106,849 tokens
  Contexto final: 284 tokens
  TPS médio:      49.2 t/s
  TPS min/max:    0.0 / 85.7 t/s
==================================================
```

## Como funciona

### Fonte de dados

O omp salva cada mensagem em `~/.omp/stats.db`, tabela `messages`:

| Campo | Tipo | Descrição |
|-------|------|-----------|
| `session_file` | TEXT | Caminho do arquivo da sessão (agrupador) |
| `timestamp` | INTEGER | Momento da mensagem (ms epoch) |
| `input_tokens` | INTEGER | Tokens de entrada (contexto enviado ao modelo) |
| `output_tokens` | INTEGER | Tokens gerados pelo modelo |
| `duration` | REAL | Duração da requisição (ms) |

### Cálculo do TPS

O throughput (tokens por segundo) é calculado como:

```
TPS = output_tokens / (duration / 1000)
```

Isso representa quantos tokens o modelo gerou por segundo durante aquela requisição.

### Gráficos gerados

**1. Linha temporal (contexto + TPS)**

Mostra a evolução do contexto ao longo do tempo, com o TPS sobreposto:
- **Eixo esquerdo (azul)**: tamanho do contexto (input tokens)
- **Eixo direito (vermelho)**: throughput (tokens/segundo)
- A área azul preenchida mostra o crescimento do contexto

**2. Scatter plot (contexto vs velocidade)**

Relação entre tamanho do contexto e velocidade de geração:
- **Eixo X**: contexto (input tokens)
- **Eixo Y**: TPS (tokens/segundo)
- **Pontos roxos**: cada mensagem individual
- **Linha vermelha**: média de TPS por faixa de contexto (25 bins)

Este gráfico ajuda a identificar se sessões com contexto maior tendem a ser mais lentas ou mais rápidas.

## Estrutura do projeto

```
omp-context-analyzer/
├── extract_data.py      # Script principal (CLI)
├── requirements.txt     # Dependências (matplotlib, numpy)
├── README.md           # Este arquivo
└── .gitignore          # Ignora PNGs gerados e cache
```

## Dependências

- **matplotlib**: geração dos gráficos
- **numpy**: cálculo da curva de média por bins

Instalação manual se necessário:

```bash
pip install matplotlib numpy
```

## Solução de problemas

**"Database not found"**

O omp precisa ser executado ao menos uma vez para criar o `stats.db`. Execute qualquer comando do omp e tente novamente.

**"No data found"**

A sessão selecionada pode não ter mensagens com `duration > 0`. Tente outra sessão ou use `--all`.

**Gráficos não aparecem no Desktop**

Verifique se a pasta Desktop existe: `%USERPROFILE%/Desktop`

## Diferença entre omp-throughput e omp-context-analyzer

| | omp-throughput | omp-context-analyzer |
|---|---|---|
| **Tipo** | Extensão do omp | Script Python standalone |
| **Quando** | Tempo real (durante sessão) | Pós-análise (depois da sessão) |
| **Onde mostra** | Interface do omp (painel) | Arquivos PNG no Desktop |
| **Salva dados** | Não (apenas memória) | Não (lê do stats.db) |
| **Persistência** | Sessão atual | Histórico completo |

O **omp-throughput** mostra TPS ao vivo enquanto você trabalha.  
O **omp-context-analyzer** analisa sessões passadas e gera gráficos para relatório.

## Contribuindo

Pull requests são bem-vindos! Para mudanças maiores, abra uma issue primeiro.

## License

MIT License — sinta-se livre para usar, modificar e distribuir.

## Links

- [omp](https://github.com/anthropics/omp) — O coding agent que gera os dados
- [omp-throughput](https://github.com/kajeagentspi/omp-throughput) — Extensão de throughput em tempo real
- [matplotlib](https://matplotlib.org/) — Biblioteca de gráficos
