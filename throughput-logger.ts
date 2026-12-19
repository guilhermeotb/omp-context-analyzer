/**
 * omp-throughput-logger
 * 
 * Extensão que intercepta os dados calculados pelo omp-throughput
 * e salva em disco para análise posterior.
 */

import { writeFileSync, appendFileSync, existsSync, mkdirSync } from "node:fs";
import { join } from "node:path";
import { homedir } from "node:os";

// Diretório de saída
const OUTPUT_DIR = join(homedir(), ".omp", "throughput-logs");
const LOG_FILE = join(OUTPUT_DIR, "throughput.jsonl");

// Garantir que o diretório existe
if (!existsSync(OUTPUT_DIR)) {
  mkdirSync(OUTPUT_DIR, { recursive: true });
}

interface ThroughputData {
  timestamp: number;
  sessionId: string;
  sessionLabel: string;
  role: "main" | "worker";
  model: string;
  thinkingLevel: string;
  phase: string;
  tps: number;
  tokens: number;
  totalTokens: number;
  messageStartedAt: number;
  firstTokenAt: number;
  completedAt?: number;
}

/**
 * Hook que é chamado quando uma mensagem completa é processada
 */
export function onMessageComplete(data: any) {
  const logEntry: ThroughputData = {
    timestamp: Date.now(),
    sessionId: data.sessionId,
    sessionLabel: data.label,
    role: data.role,
    model: data.model,
    thinkingLevel: data.thinkingLevel,
    phase: data.phase,
    tps: data.tps,
    tokens: data.messageTokens,
    totalTokens: data.totalTokens,
    messageStartedAt: data.messageStartedAt,
    firstTokenAt: data.firstTokenAt,
    completedAt: data.completedAt,
  };

  // Append ao arquivo JSONL (uma linha por mensagem)
  appendFileSync(LOG_FILE, JSON.stringify(logEntry) + "\n");
  
  console.log(`[throughput-logger] Saved: ${data.label} - ${data.tps.toFixed(1)} tps`);
}

/**
 * Hook que é chamado periodicamente durante o streaming
 * (opcional: para captures mais granulares)
 */
export function onStreamingUpdate(data: any) {
  // Uncomment para salvar também updates parciais
  /*
  const logEntry = {
    timestamp: Date.now(),
    type: "streaming_update",
    sessionId: data.sessionId,
    tps: data.tps,
    tokens: data.messageTokens,
  };
  appendFileSync(LOG_FILE, JSON.stringify(logEntry) + "\n");
  */
}

/**
 * Inicialização da extensão
 */
export function init(api: any) {
  console.log("[throughput-logger] Initialized");
  console.log(`[throughput-logger] Output: ${LOG_FILE}`);
  
  // Registrar hooks se a API permitir
  if (api.onMessageComplete) {
    api.onMessageComplete(onMessageComplete);
  }
  
  if (api.onStreamingUpdate) {
    api.onStreamingUpdate(onStreamingUpdate);
  }
}
