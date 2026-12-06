"""
IA-Monitor - servidor local do dashboard
----------------------------------------
Faz polling de:
  1) GPU via `nvidia-smi` (utilização, VRAM, temperatura, power, clocks)
  2) Servidor(es) de IA — detecta qual está rodando e expõe os dois:
     - Strata (ex.: Qwen4) em http://127.0.0.1:8080 — /metrics em JSON
     - llama.cpp (llama-server) em http://127.0.0.1:1234 — /metrics Prometheus

Requisitos:
  pip install flask requests

Uso:
  python server.py
  Depois abra http://localhost:5150 no navegador (janela posicionada no
  monitor secundário 1920x480).

O llama.cpp precisa da flag --metrics; o Strata expõe /metrics JSON
nativamente. As URLs dos backends podem ser sobrescritas pelas variáveis
de ambiente IA_MONITOR_STRATA_URL e IA_MONITOR_LLAMA_URL (para teste).
"""

import os
import subprocess
import threading
import time
import requests
from flask import Flask, jsonify, send_from_directory

# ---- CONFIG ----
# URLs dos backends de IA (env vars permitem sobrescrever para teste).
# 127.0.0.1 literal e não "localhost": o getaddrinfo deste Windows resolve
# "localhost" como ::1 primeiro e conexões IPv6 loopback caem em timeout
# (~1,5s perdidos por probe; ~3,0s por tick com a porta do llama fechada).
STRATA_SERVER_URL = os.environ.get("IA_MONITOR_STRATA_URL", "http://127.0.0.1:8080")
LLAMA_SERVER_URL = os.environ.get("IA_MONITOR_LLAMA_URL", "http://127.0.0.1:1234")
POLL_INTERVAL_SECONDS = 1.0
DASHBOARD_PORT = 5150
HISTORY_LENGTH = 60  # pontos guardados para o mini-gráfico (1 por segundo = 60s)
MODEL_REFRESH_TICKS = 10  # re-busca o modelo a cada N polls (detecta troca de modelo)

app = Flask(__name__, static_folder="static")

SYSTEM_OFFLINE = {
    "cpu_pct": None, "ram_used": None, "ram_total": None,
    "disk_read_mbps": None, "disk_write_mbps": None,
    "pcie_rx_mbps": None, "pcie_tx_mbps": None,
}

state = {
    "gpu": {"online": False},
    "active": None,  # "strata" | "llamacpp" | None — qual servidor o painel apresenta
    "backends": {
        "strata": {"online": False},
        "llamacpp": {"online": False},
    },
    "system": dict(SYSTEM_OFFLINE),
    "gpu_history": [],
    "timestamp": 0,
}
lock = threading.Lock()


def poll_gpu():
    query = (
        "utilization.gpu,utilization.memory,memory.used,memory.total,"
        "temperature.gpu,power.draw,power.limit,clocks.sm,clocks.mem,fan.speed"
    )
    while True:
        try:
            out = subprocess.check_output(
                ["nvidia-smi", f"--query-gpu={query}", "--format=csv,noheader,nounits"],
                encoding="utf-8",
                timeout=2,
            )
            vals = [v.strip() for v in out.strip().split(",")]

            def safe_float(v):
                try:
                    return float(v)
                except ValueError:
                    return None

            gpu_data = {
                "online": True,
                "util_gpu": safe_float(vals[0]),
                "util_mem": safe_float(vals[1]),
                "vram_used": safe_float(vals[2]),
                "vram_total": safe_float(vals[3]),
                "temp": safe_float(vals[4]),
                "power_draw": safe_float(vals[5]),
                "power_limit": safe_float(vals[6]),
                "clock_sm": safe_float(vals[7]),
                "clock_mem": safe_float(vals[8]),
                "fan": safe_float(vals[9]),
            }
        except Exception as e:
            gpu_data = {"online": False, "error": str(e)}

        with lock:
            state["gpu"] = gpu_data
            if gpu_data.get("online"):
                state["gpu_history"].append(gpu_data.get("util_gpu") or 0)
                if len(state["gpu_history"]) > HISTORY_LENGTH:
                    state["gpu_history"].pop(0)
            state["timestamp"] = time.time()

        time.sleep(POLL_INTERVAL_SECONDS)


def parse_prometheus(text):
    """Parser simples para o formato de texto do Prometheus."""
    metrics = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.rsplit(" ", 1)
        if len(parts) != 2:
            continue
        key, value = parts
        key = key.split("{")[0]
        try:
            metrics[key] = float(value)
        except ValueError:
            continue
    return metrics


_llama_prev = None
_llama_last_tps = {"prompt": None, "predicted": None}


def fetch_llama():
    """Consulta /metrics do llama-server.

    Neste build do llama.cpp:
      - os gauges `*_tokens_seconds` ficam sempre em 0;
      - os contadores `*_tokens_total` / `*_seconds_total` só são
        atualizados no /metrics ao final de cada requisição (não em tempo
        real — `n_decode_total` sim atualiza em tempo real, mas não é
        tokens/s com spec-decode).
    Por isso os tokens/s são derivados do delta dos contadores entre duas
    amostras, e o último valor medido é mantido (sticky) para o card não
    voltar a "--" no meio de uma geração.
    """
    global _llama_prev
    try:
        r = requests.get(f"{LLAMA_SERVER_URL}/metrics", timeout=1.5)
        r.raise_for_status()
        m = parse_prometheus(r.text)

        cur = {
            "prompt_tokens": m.get("llamacpp:prompt_tokens_total"),
            "prompt_secs": m.get("llamacpp:prompt_seconds_total"),
            "predicted_tokens": m.get("llamacpp:tokens_predicted_total"),
            "predicted_secs": m.get("llamacpp:tokens_predicted_seconds_total"),
        }

        if _llama_prev is not None:
            if None not in (cur["prompt_tokens"], cur["prompt_secs"],
                            _llama_prev["prompt_tokens"], _llama_prev["prompt_secs"]):
                d_tok = cur["prompt_tokens"] - _llama_prev["prompt_tokens"]
                d_sec = cur["prompt_secs"] - _llama_prev["prompt_secs"]
                if d_tok >= 0 and d_sec > 1e-9:
                    _llama_last_tps["prompt"] = d_tok / d_sec
            if None not in (cur["predicted_tokens"], cur["predicted_secs"],
                            _llama_prev["predicted_tokens"], _llama_prev["predicted_secs"]):
                d_tok = cur["predicted_tokens"] - _llama_prev["predicted_tokens"]
                d_sec = cur["predicted_secs"] - _llama_prev["predicted_secs"]
                if d_tok >= 0 and d_sec > 1e-9:
                    _llama_last_tps["predicted"] = d_tok / d_sec
        # Servidor reiniciou (contador zerou)? A referência é atualizada
        # para `cur` no final; o guard `d_tok >= 0` acima já ignora o delta.
        _llama_prev = cur

        prompt_tps = _llama_last_tps["prompt"]
        predicted_tps = _llama_last_tps["predicted"]

        # Fallback para versões do llama.cpp em que os gauges funcionam
        # (neste build eles ficam sempre em 0)
        if prompt_tps is None:
            prompt_tps = m.get("llamacpp:prompt_tokens_seconds") or None
        if predicted_tps is None:
            predicted_tps = m.get("llamacpp:predicted_tokens_seconds") or None

        return {
            "online": True,
            "prompt_tps": prompt_tps,
            "predicted_tps": predicted_tps,
            "requests_processing": m.get("llamacpp:requests_processing"),
            "requests_deferred": m.get("llamacpp:requests_deferred"),
            # Contexto em uso (tokens de prompt + geração observados)
            "ctx_used": m.get("llamacpp:n_tokens_max"),
        }
    except Exception:
        return {"online": False}


def fetch_model():
    """Busca o modelo carregado e o limite de contexto via /v1/models.

    O nome vem do campo `id` do primeiro item; `n_ctx` é o tamanho máximo
    de contexto que o modelo foi inicializado com.
    """
    try:
        r = requests.get(f"{LLAMA_SERVER_URL}/v1/models", timeout=1.5)
        r.raise_for_status()
        data = r.json()
        models = data.get("data") or []
        if not models:
            return {"name": "", "ctx_limit": None}
        first = models[0]
        meta = first.get("meta") or {}
        return {
            "name": first.get("id") or first.get("name") or "",
            "ctx_limit": meta.get("n_ctx"),
            "n_params": meta.get("n_params"),
            "ftype": meta.get("ftype"),
        }
    except Exception:
        return None


# ---- STRATA ----
_strata_prev = None  # último resultado de extract_strata (fonte do sticky)
_strata_raw = None   # último JSON bruto do /metrics (fonte do bloco system)
_llama_model = {"name": "", "ctx_limit": None, "n_params": None, "ftype": None}

_BUSY_STATES = ("reading", "generating")


def extract_strata(m, prev):
    """Mapeia o JSON de /metrics do Strata para o contrato do backend.

    Tolerante a chaves ausentes (engine mais velho/novo): ausente vira
    None. `prev` é o último resultado (ou None) e sustenta o sticky de
    prefill_tok_s e ctx_used, que só existem com requisição em andamento.
    """
    eng = m.get("engine") or {}
    live = m.get("live") or {}
    totals = m.get("totals") or {}
    state_str = live.get("state")
    busy = state_str in _BUSY_STATES

    prompt_tokens = totals.get("prompt_tokens")
    offered = totals.get("drafts_offered")
    reused = totals.get("reused")
    accepted = totals.get("drafts_accepted")
    live_prompt = live.get("prompt_tokens")
    live_gen = live.get("generated")
    if busy and live_prompt is not None and live_gen is not None:
        ctx_used = live_prompt + live_gen
    elif prev:
        ctx_used = prev.get("ctx_used")
    else:
        ctx_used = None

    prefill = live.get("prefill_tok_s_mean")
    if prefill is None and prev:
        prefill = prev.get("prefill_tok_s")

    return {
        "online": True,
        "model": eng.get("model"),
        "version": eng.get("version"),
        "kv": eng.get("kv"),
        "ctx_limit": eng.get("max_context"),
        "state": state_str,
        "requests": (live.get("queued") or 0) + (live.get("waiting") or 0)
                    + (1 if busy else 0),
        "tok_s": live.get("tok_s"),
        "prefill_tok_s": prefill,
        "cache_hit_pct": (reused / prompt_tokens * 100)
                        if (prompt_tokens and reused is not None) else None,
        "mtp_pct": (accepted / offered * 100)
                   if (offered and accepted is not None) else None,
        "ctx_used": ctx_used,
    }


def extract_system(m):
    """Mapeia o bloco hardware do JSON do Strata (RAM/CPU do sistema
    inteiro; disk/PCIe como taxas em MB/s). Ausente vira None."""
    hw = m.get("hardware") or {}
    return {
        "cpu_pct": hw.get("cpu"),
        "ram_used": hw.get("ram_used"),
        "ram_total": hw.get("ram_total"),
        "disk_read_mbps": hw.get("disk_read_mb"),
        "disk_write_mbps": hw.get("disk_write_mb"),
        "pcie_rx_mbps": hw.get("gpu_pcie_rx_mb"),
        "pcie_tx_mbps": hw.get("gpu_pcie_tx_mb"),
    }


def pick_active(strata, llamacpp):
    """Qual backend o painel apresenta. Dois online: vence o que estiver
    gerando; empate → strata. Nenhum online → None."""
    if strata is None and llamacpp is None:
        return None
    if strata is None:
        return "llamacpp"
    if llamacpp is None:
        return "strata"
    strata_busy = strata.get("state") in _BUSY_STATES
    llama_busy = (llamacpp.get("requests_processing") or 0) > 0
    if strata_busy and not llama_busy:
        return "strata"
    if llama_busy and not strata_busy:
        return "llamacpp"
    return "strata"


def fetch_strata():
    """Consulta /metrics do Strata (JSON). None se offline ou se a resposta
    não parecer Strata (exigimos a chave "engine")."""
    global _strata_prev, _strata_raw
    try:
        r = requests.get(f"{STRATA_SERVER_URL}/metrics", timeout=1.5)
        r.raise_for_status()
        data = r.json()
        if not isinstance(data, dict) or "engine" not in data:
            return None
        result = extract_strata(data, _strata_prev)
        _strata_prev = result
        _strata_raw = data
        return result
    except Exception:
        return None


def poll_backends():
    """Sonda os dois backends de IA e publica o estado unificado."""
    global _llama_model
    tick = 0
    while True:
        strata = fetch_strata()
        llama = fetch_llama()
        # Re-busca o modelo do llama.cpp periodicamente (detecta troca de modelo)
        if tick % MODEL_REFRESH_TICKS == 0:
            model = fetch_model()
            if model is not None:
                _llama_model = model
        with lock:
            state["backends"]["strata"] = strata if strata is not None else {"online": False}
            if llama.get("online"):
                state["backends"]["llamacpp"] = {**llama, "model": _llama_model}
            else:
                state["backends"]["llamacpp"] = {"online": False}
            if strata is not None:
                state["system"] = extract_system(_strata_raw)
            else:
                state["system"] = dict(SYSTEM_OFFLINE)
            state["active"] = pick_active(strata, llama if llama.get("online") else None)
        tick += 1
        time.sleep(POLL_INTERVAL_SECONDS)


@app.route("/api/stats")
def api_stats():
    with lock:
        return jsonify(state)


@app.route("/")
def index():
    return send_from_directory("static", "index.html")


if __name__ == "__main__":
    threading.Thread(target=poll_gpu, daemon=True).start()
    threading.Thread(target=poll_backends, daemon=True).start()
    print(f"Dashboard rodando em http://localhost:{DASHBOARD_PORT}")
    app.run(host="127.0.0.1", port=DASHBOARD_PORT, debug=False)
