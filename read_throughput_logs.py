"""
Leitor de logs do omp-throughput-logger
Converte JSONL salvo pela extensão em CSV/JSON para análise
"""

import json
import os
import sys
from pathlib import Path
from typing import Dict, List, Optional
import pandas as pd


def read_throughput_logs(log_file: str = None) -> List[Dict]:
    """
    Lê logs salvos pela extensão throughput-logger
    
    Args:
        log_file: caminho para o arquivo JSONL (padrão: ~/.omp/throughput-logs/throughput.jsonl)
    
    Returns:
        Lista de dicts com os dados
    """
    if log_file is None:
        log_file = os.path.expandvars(r"%USERPROFILE%/.omp/throughput-logs/throughput.jsonl")
    
    if not os.path.exists(log_file):
        print(f"[ERROR] Arquivo não encontrado: {log_file}")
        print("[INFO] Instale e ative a extensão omp-throughput-logger primeiro")
        sys.exit(1)
    
    logs = []
    with open(log_file, 'r', encoding='utf-8') as f:
        for line_num, line in enumerate(f, 1):
            try:
                entry = json.loads(line.strip())
                logs.append(entry)
            except json.JSONDecodeError as e:
                print(f"[WARN] Linha {line_num}: JSON inválido - {e}", file=sys.stderr)
                continue
    
    return logs


def logs_to_dataframe(logs: List[Dict]) -> pd.DataFrame:
    """
    Converte logs em DataFrame do pandas
    
    Args:
        logs: lista de dicts dos logs
    
    Returns:
        DataFrame com dados estruturados
    """
    df = pd.DataFrame(logs)
    
    # Converter timestamp para datetime
    if 'timestamp' in df.columns:
        df['datetime'] = pd.to_datetime(df['timestamp'], unit='ms')
    
    # Calcular métricas derivadas
    if 'messageStartedAt' in df.columns and 'completedAt' in df.columns:
        df['duration_ms'] = df['completedAt'] - df['messageStartedAt']
        df['duration_sec'] = df['duration_ms'] / 1000.0
        
        # TPS de decode (excluindo TTFT)
        if 'firstTokenAt' in df.columns:
            df['ttft_ms'] = df['firstTokenAt'] - df['messageStartedAt']
            df['decode_duration_sec'] = (df['duration_ms'] - df['ttft_ms']) / 1000.0
            df['decode_tps'] = df['tokens'] / df['decode_duration_sec']
    
    return df


def export_to_csv(df: pd.DataFrame, output_path: str):
    """
    Exporta DataFrame para CSV
    
    Args:
        df: DataFrame a exportar
        output_path: caminho do CSV
    """
    df.to_csv(output_path, index=False)
    print(f"[OK] CSV exportado: {output_path}")


def export_to_json(df: pd.DataFrame, output_path: str):
    """
    Exporta DataFrame para JSON
    
    Args:
        df: DataFrame a exportar
        output_path: caminho do JSON
    """
    df.to_json(output_path, orient='records', indent=2)
    print(f"[OK] JSON exportado: {output_path}")


def analyze_logs(df: pd.DataFrame):
    """
    Análise básica dos logs
    
    Args:
        df: DataFrame com logs
    """
    print("\n=== Análise dos Logs ===")
    print(f"Total de mensagens: {len(df)}")
    
    if 'model' in df.columns:
        print(f"\nModelos únicos: {df['model'].nunique()}")
        print("\nPor modelo:")
        for model in df['model'].unique():
            count = len(df[df['model'] == model])
            print(f"  - {model}: {count} mensagens")
    
    if 'tps' in df.columns:
        print(f"\nTPS estatísticas:")
        print(f"  Média: {df['tps'].mean():.1f} t/s")
        print(f"  Mediana: {df['tps'].median():.1f} t/s")
        print(f"  Min: {df['tps'].min():.1f} t/s")
        print(f"  Max: {df['tps'].max():.1f} t/s")
        print(f"  Std: {df['tps'].std():.1f} t/s")
    
    if 'tokens' in df.columns:
        print(f"\nTokens gerados:")
        print(f"  Total: {df['tokens'].sum():,}")
        print(f"  Médio por mensagem: {df['tokens'].mean():.0f}")
        print(f"  Máximo: {df['tokens'].max():,}")
    
    if 'datetime' in df.columns:
        print(f"\nPeríodo:")
        print(f"  Início: {df['datetime'].min()}")
        print(f"  Fim: {df['datetime'].max()}")
        print(f"  Duração: {df['datetime'].max() - df['datetime'].min()}")


def main():
    """CLI para ler e analisar logs"""
    import argparse
    
    parser = argparse.ArgumentParser(
        description="Leitor de logs do omp-throughput-logger"
    )
    parser.add_argument(
        '--log-file',
        type=str,
        help='Arquivo JSONL de logs (padrão: ~/.omp/throughput-logs/throughput.jsonl)'
    )
    parser.add_argument(
        '--export-csv',
        type=str,
        help='Exportar para CSV'
    )
    parser.add_argument(
        '--export-json',
        type=str,
        help='Exportar para JSON'
    )
    parser.add_argument(
        '--analyze',
        action='store_true',
        help='Mostrar análise básica'
    )
    
    args = parser.parse_args()
    
    # Ler logs
    logs = read_throughput_logs(args.log_file)
    print(f"[OK] {len(logs)} entradas carregadas")
    
    if not logs:
        print("[WARN] Nenhum log encontrado")
        return
    
    # Converter para DataFrame
    df = logs_to_dataframe(logs)
    
    # Análise
    if args.analyze:
        analyze_logs(df)
    
    # Exports
    if args.export_csv:
        export_to_csv(df, args.export_csv)
    
    if args.export_json:
        export_to_json(df, args.export_json)
    
    # Mostrar primeiras linhas
    print("\n=== Primeiras 5 entradas ===")
    print(df.head())


if __name__ == '__main__':
    main()
