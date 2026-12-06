"""Mock do llama.cpp server para teste manual do painel (variantes da UI).

Uso:  python tests/mock_llama.py [porta]     (default 1234)

/metrics devolve texto Prometheus com contadores que incrementam a cada
scrape: +137 prompt tokens / +1.0s e +54 predicted tokens / +1.0s, o que
faz o dashboard mostrar ~137 e ~54 tok/s a partir do 2º poll. Também expõe
requests_processing 1 e n_tokens_max 42000 (contexto "42.0K").
"""
import sys

from flask import Flask, Response, jsonify

app = Flask(__name__)

# Contadores incrementam a cada scrape (o delta por scrape vira tok/s)
_counters = {
    "llamacpp:prompt_tokens_total": 0,
    "llamacpp:prompt_seconds_total": 0.0,
    "llamacpp:tokens_predicted_total": 0,
    "llamacpp:tokens_predicted_seconds_total": 0.0,
}


@app.route("/metrics")
def metrics():
    _counters["llamacpp:prompt_tokens_total"] += 137
    _counters["llamacpp:prompt_seconds_total"] += 1.0
    _counters["llamacpp:tokens_predicted_total"] += 54
    _counters["llamacpp:tokens_predicted_seconds_total"] += 1.0
    lines = [f"{name} {value}" for name, value in _counters.items()]
    lines += [
        "llamacpp:requests_processing 1",
        "llamacpp:requests_deferred 0",
        "llamacpp:n_tokens_max 42000",
    ]
    return Response("\n".join(lines) + "\n", mimetype="text/plain")


@app.route("/v1/models")
def models():
    return jsonify({
        "data": [{
            "id": "qwen3-test.gguf",
            "object": "model",
            "owned_by": "llamacpp",
            "meta": {"n_ctx": 131072, "n_params": 27300000000, "ftype": "Q4_K"},
        }]
    })


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 1234
    app.run(host="127.0.0.1", port=port, debug=False)
