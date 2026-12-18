"""Analyze omp context growth and throughput from stats.db.

Usage:
    python extract_data.py                  # interactive session picker
    python extract_data.py --list           # list sessions
    python extract_data.py --session 3      # pick session #3
    python extract_data.py --filter 2026-12 # filter by string
    python extract_data.py --all            # all sessions combined
"""

import argparse
import os
import sqlite3
import sys
from datetime import datetime

try:
    import matplotlib.pyplot as plt
    import numpy as np
except ImportError:
    print("Install deps first:  pip install matplotlib numpy")
    sys.exit(1)

DB_PATH = os.path.expandvars(r"%USERPROFILE%/.omp/stats.db")
OUTPUT_DIR = os.path.expandvars(r"%USERPROFILE%/Desktop")


def get_db():
    if not os.path.exists(DB_PATH):
        print(f"Database not found: {DB_PATH}")
        print("Run omp at least once to create it.")
        sys.exit(1)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def list_sessions(conn):
    rows = conn.execute(
        """
        SELECT session_file,
               COUNT(*) as msg_count,
               MIN(timestamp) as first_ts,
               MAX(timestamp) as last_ts,
               MAX(input_tokens) as max_context
        FROM messages
        GROUP BY session_file
        ORDER BY last_ts DESC
        """
    ).fetchall()

    print(f"\n{'#':>3}  {'Session':<55} {'Msgs':>5}  {'Date':<13} {'Max Ctx':>9}")
    print("-" * 92)
    for i, r in enumerate(rows):
        name = os.path.basename(r["session_file"])
        date = datetime.fromtimestamp(r["first_ts"] / 1000).strftime("%m-%d %H:%M")
        print(
            f"{i+1:3d}  {name[:55]:<55} {r['msg_count']:5d}  {date:<13} {r['max_context']:>9,}"
        )
    return rows


def fetch_messages(conn, where="1=1", params=()):
    return conn.execute(
        f"""
        SELECT timestamp, input_tokens, output_tokens, total_tokens, duration
        FROM messages
        WHERE {where} AND duration IS NOT NULL AND duration > 0
        ORDER BY timestamp ASC
        """,
        params,
    ).fetchall()


def compute(rows):
    ts = [r["timestamp"] / 1000 for r in rows]
    inp = [r["input_tokens"] for r in rows]
    out = [r["output_tokens"] for r in rows]
    tps = [
        r["output_tokens"] / (r["duration"] / 1000.0) if r["duration"] > 0 else 0
        for r in rows
    ]
    return ts, inp, out, tps


def chart_time_series(ts, inp, tps, title, out_path):
    fig, ax1 = plt.subplots(figsize=(14, 6))

    c1 = "tab:blue"
    ax1.set_xlabel("Tempo (s)", fontsize=12)
    ax1.set_ylabel("Contexto (tokens)", color=c1, fontsize=12)
    ax1.fill_between(ts, inp, alpha=0.3, color=c1)
    ax1.plot(ts, inp, color=c1, linewidth=2, label="Contexto (input tokens)")
    ax1.tick_params(axis="y", labelcolor=c1)
    ax1.grid(True, alpha=0.3)

    ax2 = ax1.twinx()
    c2 = "tab:red"
    ax2.set_ylabel("Throughput (t/s)", color=c2, fontsize=12)
    ax2.plot(ts, tps, color=c2, linewidth=1.5, alpha=0.8, label="TPS")
    ax2.tick_params(axis="y", labelcolor=c2)

    h1, l1 = ax1.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax1.legend(h1 + h2, l1 + l2, loc="upper left")
    ax1.set_title(title, fontsize=14, fontweight="bold")
    plt.tight_layout()
    plt.savefig(out_path, dpi=150)
    plt.close()
    print(f"  Saved: {out_path}")


def chart_scatter(inp, tps, title, out_path):
    fig, ax = plt.subplots(figsize=(14, 6))
    ax.scatter(inp, tps, alpha=0.4, s=15, c="tab:purple", label="Mensagens")

    # Binned mean curve
    lo, hi = min(inp), max(inp)
    if hi > lo:
        bins = np.linspace(lo, hi, 25)
        centers, means = [], []
        arr_i, arr_t = np.array(inp), np.array(tps)
        for i in range(len(bins) - 1):
            mask = (arr_i >= bins[i]) & (arr_i < bins[i + 1])
            if mask.sum() > 0:
                centers.append((bins[i] + bins[i + 1]) / 2)
                means.append(np.mean(arr_t[mask]))
        if centers:
            ax.plot(centers, means, "r-o", linewidth=2, markersize=4,
                    label="Média por faixa de contexto")

    ax.set_xlabel("Contexto (input tokens)", fontsize=12)
    ax.set_ylabel("Throughput (t/s)", fontsize=12)
    ax.set_title(title, fontsize=14, fontweight="bold")
    ax.legend()
    ax.grid(True, alpha=0.3)
    plt.tight_layout()
    plt.savefig(out_path, dpi=150)
    plt.close()
    print(f"  Saved: {out_path}")


def print_summary(inp, tps, label=""):
    print(f"\n{'='*50}")
    print(f"  {label}")
    print(f"{'='*50}")
    print(f"  Mensagens:      {len(inp)}")
    print(f"  Contexto init:  {inp[0]:,} tokens")
    print(f"  Contexto pico:  {max(inp):,} tokens")
    print(f"  Contexto final: {inp[-1]:,} tokens")
    print(f"  TPS médio:      {np.mean(tps):.1f} t/s")
    print(f"  TPS min/max:    {np.min(tps):.1f} / {np.max(tps):.1f} t/s")
    print(f"{'='*50}\n")


def main():
    parser = argparse.ArgumentParser(description="omp context & throughput analyzer")
    parser.add_argument("--list", action="store_true", help="List sessions")
    parser.add_argument("--session", type=int, help="Session number from --list")
    parser.add_argument("--filter", type=str, help="Filter sessions by string")
    parser.add_argument("--all", action="store_true", help="All sessions combined")
    args = parser.parse_args()

    conn = get_db()

    if args.list or (not args.session and not args.filter and not args.all):
        sessions = list_sessions(conn)
        if not args.session and not args.filter and not args.all:
            choice = input("\nPick session number (or q to quit): ").strip()
            if choice.lower() == "q" or not choice:
                conn.close()
                return
            args.session = int(choice)
            sessions = [sessions[args.session - 1]]
        else:
            conn.close()
            return

    # Fetch data
    if args.all:
        rows = fetch_messages(conn)
        ts, inp, out, tps = compute(rows)
        label = "ALL SESSIONS"
    elif args.session:
        all_sessions = list_sessions(conn)
        if args.session < 1 or args.session > len(all_sessions):
            print(f"Invalid session number. Pick 1-{len(all_sessions)}")
            conn.close()
            return
        sf = all_sessions[args.session - 1]["session_file"]
        rows = fetch_messages(conn, "session_file = ?", (sf,))
        ts, inp, out, tps = compute(rows)
        label = os.path.basename(sf)[:40]
    elif args.filter:
        rows = fetch_messages(conn, "session_file LIKE ?", (f"%{args.filter}%",))
        ts, inp, out, tps = compute(rows)
        label = f"filter:{args.filter}"
    else:
        conn.close()
        return

    conn.close()

    if not rows:
        print("No data found.")
        return

    # Generate charts
    safe_label = label.replace(" ", "_").replace(":", "-")[:30]
    chart_time_series(
        ts, inp, tps,
        f"Contexto + TPS — {label}",
        os.path.join(OUTPUT_DIR, f"ctx_tps_{safe_label}.png"),
    )
    chart_scatter(
        inp, tps,
        f"Contexto vs Velocidade — {label}",
        os.path.join(OUTPUT_DIR, f"ctx_vs_tps_{safe_label}.png"),
    )
    print_summary(inp, tps, label)


if __name__ == "__main__":
    main()
