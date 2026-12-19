"""
Extrator otimizado de métricas do omp
Extrai APENAS os campos necessários para benchmarking
"""

import json
import os
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional
import sqlite3


def extract_from_sqlite(db_path: str, session_filter: str = None) -> List[Dict]:
    """
    Extrai métricas do stats.db (já indexado, rápido)
    
    Args:
        db_path: caminho para stats.db
        session_filter: filtro opcional por sessão
    
    Returns:
        Lista de dicts com métricas essencial
    """
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    
    query = """
        SELECT 
            timestamp,
            session_file,
            model,
            provider,
            input_tokens,
            output_tokens,
            duration,
            ttft,
            stop_reason
        FROM messages
        WHERE duration IS NOT NULL 
          AND duration > 0
          AND ttft IS NOT NULL
    """
    
    params = []
    if session_filter:
        query += " AND session_file LIKE ?"
        params.append(f"%{session_filter}%")
    
    query += " ORDER BY timestamp ASC"
    
    rows = conn.execute(query, params).fetchall()
    conn.close()
    
    return [dict(row) for row in rows]


def extract_from_jsonl_streaming(file_path: str) -> List[Dict]:
    """
    Extrai métricas de JSONL usando streaming (não carrega tudo na memória)
    
    Args:
        file_path: caminho para arquivo .jsonl
    
    Returns:
        Lista de dicts com métricas essencial
    """
    results = []
    
    with open(file_path, 'r', encoding='utf-8') as f:
        for line_num, line in enumerate(f, 1):
            try:
                entry = json.loads(line)
                
                # Só processar mensagens com usage
                if entry.get('type') != 'message':
                    continue
                
                msg = entry.get('message', {})
                usage = msg.get('usage')
                
                if not usage:
                    continue
                
                # Extrair apenas campos necessários
                result = {
                    'timestamp': entry.get('timestamp'),
                    'input_tokens': usage.get('input'),
                    'output_tokens': usage.get('output'),
                    'duration': msg.get('duration'),
                    'ttft': msg.get('ttft'),
                    'model': msg.get('model'),
                    'provider': msg.get('provider'),
                    'session_file': str(file_path),
                    'line_num': line_num,
                }
                
                # Validar campos críticos
                if result['input_tokens'] is None or result['output_tokens'] is None:
                    continue
                
                if result['duration'] is None or result['duration'] <= 0:
                    continue
                
                results.append(result)
                
            except json.JSONDecodeError as e:
                print(f"[WARN] Line {line_num}: JSON inválido - {e}", file=sys.stderr)
                continue
            except Exception as e:
                print(f"[ERROR] Line {line_num}: {e}", file=sys.stderr)
                continue
    
    return results


def compute_metrics(messages: List[Dict]) -> List[Dict]:
    """
    Calcula métricas derivadas (decode_tps, prefill_tps)
    
    Args:
        messages: lista de mensagens com campos básicos
    
    Returns:
        Lista com métricas calculadas adicionadas
    """
    enriched = []
    
    for msg in messages:
        if not msg.get('duration') or not msg.get('ttft'):
            continue
        
        duration_sec = msg['duration'] / 1000.0
        ttft_sec = msg['ttft'] / 1000.0
        decode_sec = duration_sec - ttft_sec
        
        if decode_sec <= 0:
            continue
        
        enriched_msg = msg.copy()
        enriched_msg['decode_tps'] = msg['output_tokens'] / decode_sec
        enriched_msg['prefill_tps'] = msg['input_tokens'] / ttft_sec if ttft_sec > 0 else 0
        enriched_msg['effective_tps'] = msg['output_tokens'] / duration_sec
        
        enriched.append(enriched_msg)
    
    return enriched


def export_minimal_csv(messages: List[Dict], output_path: str):
    """
    Exporta CSV mínimo (apenas campos essenciais)
    
    Args:
        messages: mensagens com métricas calculadas
        output_path: caminho do CSV de saída
    """
    import csv
    
    # Campos essenciais apenas
    fields = [
        'timestamp',
        'session_file',
        'model',
        'input_tokens',
        'output_tokens',
        'ttft',
        'duration',
        'decode_tps',
        'prefill_tps',
        'effective_tps',
    ]
    
    with open(output_path, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction='ignore')
        writer.writeheader()
        writer.writerows(messages)
    
    print(f"[OK] CSV exportado: {output_path}")


def main():
    """CLI para extração rápida"""
    import argparse
    
    parser = argparse.ArgumentParser(
        description="Extrai métricas do omp de forma otimizada"
    )
    parser.add_argument(
        '--source', 
        choices=['sqlite', 'jsonl', 'auto'], 
        default='auto',
        help='Fonte de dados (auto = tenta sqlite primeiro)'
    )
    parser.add_argument(
        '--session', 
        type=str, 
        help='Filtro de sessão (substring do nome)'
    )
    parser.add_argument(
        '--output', 
        type=str, 
        default='metrics.csv',
        help='Arquivo CSV de saída'
    )
    parser.add_argument(
        '--stats', 
        action='store_true',
        help='Mostrar estatísticas da extração'
    )
    
    args = parser.parse_args()
    
    start_time = time.time()
    
    # Determinar fonte
    if args.source == 'auto':
        db_path = os.path.expandvars(r"%USERPROFILE%/.omp/stats.db")
        if os.path.exists(db_path):
            args.source = 'sqlite'
        else:
            args.source = 'jsonl'
    
    # Extrair dados
    if args.source == 'sqlite':
        db_path = os.path.expandvars(r"%USERPROFILE%/.omp/stats.db")
        print(f"[INFO] Extraindo de: {db_path}")
        messages = extract_from_sqlite(db_path, args.session)
    else:
        # Para JSONL, precisaríamos do arquivo específico
        print("[INFO] Fonte JSONL requer arquivo específico", file=sys.stderr)
        sys.exit(1)
    
    extract_time = time.time() - start_time
    
    # Calcular métricas
    start_time = time.time()
    enriched = compute_metrics(messages)
    metrics_time = time.time() - start_time
    
    # Exportar
    start_time = time.time()
    export_minimal_csv(enriched, args.output)
    export_time = time.time() - start_time
    
    # Estatísticas
    if args.stats:
        print(f"\n=== Estatísticas ===")
        print(f"Mensagens extraídas: {len(messages)}")
        print(f"Mensagens com métricas válidas: {len(enriched)}")
        print(f"Taxa de sucesso: {len(enriched)/len(messages)*100:.1f}%")
        print(f"\n=== Tempos ===")
        print(f"Extração: {extract_time:.2f}s")
        print(f"Cálculo de métricas: {metrics_time:.2f}s")
        print(f"Exportação: {export_time:.2f}s")
        print(f"Total: {extract_time + metrics_time + export_time:.2f}s")


if __name__ == '__main__':
    main()
