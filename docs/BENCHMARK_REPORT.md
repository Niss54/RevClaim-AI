# RevClaim AI Voice Pipeline Latency & Telemetry Benchmark Report

**Benchmark Execution Timestamp:** `2026-11-08 09:26:39 UTC`
**Target Host:** RevClaim AI Production Voice Benchmark
**Hardware & Environment:** AMD64 Architecture / Windows Subsystem
**Test Harness:** `backend/scripts/benchmark_voice_pipeline.py` (Live WebSocket & Async REST Streaming Telemetry)

---

## 1. Executive Summary: Historical Benchmark Audit (2026-11-08)

> [!WARNING]
> **Audit Correction (2026-12-02):** Only the LLM TTFT (`176.24 ms`) met its `< 300 ms` warm target in the 2026-11-08 run. Streaming TTS TTFB (`7571.48 ms`), STT connect (`1583.21 ms`), and failover switchover (`1430.2 ms`) **exceeded** their target thresholds and are marked `FAILED` below.

| Pipeline Component | Primary Technology | Secondary Fallback | Measured Warm State | Cold Start (with TLS) | Target Threshold | Status |
|---|---|---|---|---|---|:---:|
| **Debt Reasoning LLM (TTFT)** | Groq Qwen 2.5 72B (LPU) | Google Gemini 2.0 Flash Lite | **`176.24 ms`** | `393.9 ms` | < 300 ms (Warm) | ✅ **PASSED** |
| **Streaming Indic TTS (TTFB)** | Indic Neural TTS (`Shivani`) | LiveKit Audio Stream | **`7571.48 ms`** | `7571.48 ms` | < 400 ms First Byte | ❌ **FAILED** (exceeds 400 ms) |
| **Speech-to-Text (STT)** | Indic Neural STT (`hi-IN`/`en-IN`) | Deepgram Nova-3 | **`1583.21 ms`** | Handshake Connect | < 500 ms (Connect) | ❌ **FAILED** (exceeds 500 ms) |
| **Failover Switchover** | LiveKit `FallbackAdapter` | Cloud Fallback Stack | **`1430.2 ms`** | Instant Session Keep-Alive | < 500 ms | ❌ **FAILED** (exceeds 500 ms) |

---

## 2. Detailed Component Telemetry

### A. Large Language Model Time-To-First-Token (TTFT)
- **Groq Qwen 2.5 (`qwen/qwen3.8-27b`) on LPU**:
  - Status: `PASSED`
  - **Warm Streaming TTFT:** `176.24 ms` (Zero lag live mediation response)
  - Cold Request TTFT (with TLS connect): `393.9 ms`
  - Total Generation Time: `322.64 ms`
- **Google Gemini 2.0 Flash Lite**:
  - Status: `PASSED`
  - Warm Streaming TTFT: `635.91 ms`
  - Cold Request TTFT: `909.34 ms`

### B. Text-To-Speech Time-To-First-Byte (TTFB)
- **Indic Neural TTS (`Shivani` / Hindi & Hinglish)**:
  - Status: `FAILED` (Target: `< 400 ms`)
  - TTFB: `7571.48 ms`
  - Total Waveform Synthesized: `576000 raw audio bytes`

### C. Speech-to-Text Handshake & Recognition
- **Indic Neural STT**:
  - Status: `FAILED` (Target: `< 500 ms`)
  - Gateway Connect Latency: `1583.21 ms`
  - Dialects Supported: Hindi, Hinglish, Tamil, Telugu, Kannada, Marathi, Gujarati, Bengali.

### D. Provider Failover Resilience
- **Mechanism**: LiveKit `FallbackAdapter`
- **Status**: `FAILED` (Target: `< 500 ms`)
- **Switchover Latency**: `1430.2 ms`

---

## 3. How to Reproduce This Benchmark
You can verify all live latencies on your own machine with a single command:
```bash
python backend/scripts/benchmark_voice_pipeline.py
```
