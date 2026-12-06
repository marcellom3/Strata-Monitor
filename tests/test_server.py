"""Testes unitários do backend do IA-Monitor (server.py).

Rodar a partir da raiz do repo:  python -m unittest tests.test_server -v
"""
import copy
import unittest
from unittest import mock

import server

# Captura real aparada do Strata do usuário (2026-12-06, porta 8080).
STRATA_SAMPLE = {
    "engine": {
        "model": "qwen4-35b-a3b-ud-q4_k_xl",
        "version": "0.1.75.1",
        "kv": "int8",
        "max_context": 262144,
    },
    "live": {
        "state": "idle",
        "queued": 0,
        "prompt_tokens": None,
        "generated": None,
        "tok_s": 123.65,
        "prefill_tok_s_mean": None,
    },
    "totals": {
        "prompt_tokens": 420636,
        "reused": 369480,
        "drafts_offered": 4940,
        "drafts_accepted": 3807,
    },
    "hardware": {
        "cpu": 29.0,
        "ram_used": 33230622720,
        "ram_total": 33346736128,
        "disk_read_mb": 805.86,
        "disk_write_mb": 21.76,
        "gpu_pcie_rx_mb": 2749.63,
        "gpu_pcie_tx_mb": 409.19,
    },
}

STRATA_KEYS = {
    "online", "model", "version", "kv", "ctx_limit", "state", "requests",
    "tok_s", "prefill_tok_s", "cache_hit_pct", "mtp_pct", "ctx_used",
}

SYSTEM_KEYS = {
    "cpu_pct", "ram_used", "ram_total", "disk_read_mbps", "disk_write_mbps",
    "pcie_rx_mbps", "pcie_tx_mbps",
}


class StrataExtractionTest(unittest.TestCase):
    def setUp(self):
        server._strata_prev = None
        server._strata_raw = None

    def test_extract_strata_maps_fields(self):
        # Quebra que este teste pega: troca/erro de nome de chave ou de
        # fórmula nas ratios (ex: usar accepted/offered no cache hit).
        result = server.extract_strata(copy.deepcopy(STRATA_SAMPLE), None)
        self.assertEqual(set(result.keys()), STRATA_KEYS)
        self.assertTrue(result["online"])
        self.assertEqual(result["model"], "qwen4-35b-a3b-ud-q4_k_xl")
        self.assertEqual(result["version"], "0.1.75.1")
        self.assertEqual(result["kv"], "int8")
        self.assertEqual(result["ctx_limit"], 262144)
        self.assertEqual(result["state"], "idle")
        self.assertEqual(result["requests"], 0)
        self.assertEqual(result["tok_s"], 123.65)
        self.assertIsNone(result["prefill_tok_s"])
        # 369480 / 420636 * 100 = 87.8384...
        self.assertAlmostEqual(result["cache_hit_pct"], 87.85, places=1)
        # 3807 / 4940 * 100 = 77.0647...
        self.assertAlmostEqual(result["mtp_pct"], 77.06, places=1)
        self.assertIsNone(result["ctx_used"])

    def test_extract_strata_busy_requests_and_ctx(self):
        # Quebra que este teste pega: estado busy não somar a execução na
        # fila nem preencher ctx_used.
        for state in ("reading", "generating"):
            with self.subTest(state=state):
                sample = copy.deepcopy(STRATA_SAMPLE)
                sample["live"].update(
                    {"state": state, "queued": 1, "prompt_tokens": 5000, "generated": 250})
                result = server.extract_strata(sample, None)
                self.assertEqual(result["requests"], 2)  # 1 na fila + 1 em execução
                self.assertEqual(result["ctx_used"], 5250)

    def test_extract_strata_sticky_prefill_and_ctx(self):
        # Quebra que este teste pega: perder o sticky (valor some no 1º poll
        # ocioso) ou inventar sticky quando não há prev.
        prev = {"prefill_tok_s": 642.6, "ctx_used": 9999}
        result = server.extract_strata(copy.deepcopy(STRATA_SAMPLE), prev)
        self.assertEqual(result["prefill_tok_s"], 642.6)
        self.assertEqual(result["ctx_used"], 9999)
        result = server.extract_strata(copy.deepcopy(STRATA_SAMPLE), None)
        self.assertIsNone(result["prefill_tok_s"])
        self.assertIsNone(result["ctx_used"])

    def test_extract_strata_ratios_with_zero_totals(self):
        # Quebra que este teste pega: ZeroDivisionError em servidor recém-iniciado.
        sample = copy.deepcopy(STRATA_SAMPLE)
        sample["totals"] = {"prompt_tokens": 0, "reused": 0,
                            "drafts_offered": 0, "drafts_accepted": 0}
        result = server.extract_strata(sample, None)
        self.assertIsNone(result["cache_hit_pct"])
        self.assertIsNone(result["mtp_pct"])

    def test_extract_strata_tolerates_missing_keys(self):
        # Quebra que este teste pega: exceção com JSON parcial (engine mais
        # velho/novo) — Review Focus #2 do plano.
        for sample in ({}, {"engine": {}}):
            with self.subTest(sample=sample):
                result = server.extract_strata(sample, None)
                self.assertTrue(result["online"])
                for key in ("model", "version", "kv", "ctx_limit", "state", "tok_s",
                            "prefill_tok_s", "cache_hit_pct", "mtp_pct", "ctx_used"):
                    self.assertIsNone(result[key], f"{key} deveria ser None")
                self.assertEqual(result["requests"], 0)

    def test_extract_strata_partial_totals(self):
        # Quebra que este teste pega: numerador ausente com denominador
        # presente levantava TypeError dentro de extract_strata; o
        # fetch_strata engolia na broad-except e devolvia None — Strata
        # online reportado como offline em silêncio (Review Focus #2,
        # forma PARCIAL do JSON; achado I-1 da revisão final).
        sample = copy.deepcopy(STRATA_SAMPLE)
        sample["totals"] = {"prompt_tokens": 420636, "drafts_offered": 4940}
        result = server.extract_strata(sample, None)
        self.assertIsNone(result["cache_hit_pct"])
        self.assertIsNone(result["mtp_pct"])


class SystemExtractionTest(unittest.TestCase):
    def test_extract_system_maps_hardware(self):
        # Quebra que este teste pega: trocar o rename das chaves de hardware.
        result = server.extract_system(copy.deepcopy(STRATA_SAMPLE))
        self.assertEqual(result, {
            "cpu_pct": 29.0,
            "ram_used": 33230622720,
            "ram_total": 33346736128,
            "disk_read_mbps": 805.86,
            "disk_write_mbps": 21.76,
            "pcie_rx_mbps": 2749.63,
            "pcie_tx_mbps": 409.19,
        })

    def test_extract_system_missing_hardware(self):
        result = server.extract_system({})
        self.assertEqual(set(result.keys()), SYSTEM_KEYS)
        for value in result.values():
            self.assertIsNone(value)


class PickActiveTest(unittest.TestCase):
    def test_pick_active(self):
        # Quebra que este teste pega: inverter a prioridade (llamacpp acima
        # de strata) ou ignorar ocupados — Review Focus #4 do plano.
        strata_busy = {"online": True, "state": "generating"}
        strata_idle = {"online": True, "state": "idle"}
        llama_busy = {"online": True, "requests_processing": 2}
        llama_idle = {"online": True, "requests_processing": 0}
        cases = [
            ((strata_idle, None), "strata"),
            ((None, llama_idle), "llamacpp"),
            ((None, None), None),
            ((strata_idle, llama_idle), "strata"),
            ((strata_busy, llama_idle), "strata"),
            ((strata_idle, llama_busy), "llamacpp"),
        ]
        for args, expected in cases:
            with self.subTest(args=args, expected=expected):
                self.assertEqual(server.pick_active(*args), expected)


class FetchStrataTest(unittest.TestCase):
    def setUp(self):
        server._strata_prev = None
        server._strata_raw = None

    def test_fetch_strata_closed_port_returns_none(self):
        # Quebra que este teste pega: exceção vazar da thread de polling com
        # o Strata desligado — Review Focus #1 do plano. Usa a porta 9
        # (discard, fechada); nunca toca no 8080 do usuário.
        with mock.patch.object(server, "STRATA_SERVER_URL", "http://127.0.0.1:9"):
            self.assertIsNone(server.fetch_strata())

    def test_fetch_strata_rejects_non_strata_json(self):
        # Quebra que este teste pega: aceitar como Strata qualquer JSON da
        # porta 8080 (ex: outro serviço) sem a chave "engine".
        class FakeResponse:
            def __init__(self, payload):
                self._payload = payload

            def raise_for_status(self):
                pass

            def json(self):
                if isinstance(self._payload, Exception):
                    raise self._payload
                return self._payload

        for payload in ({"foo": 1}, ValueError("not json")):
            with self.subTest(payload=repr(payload)[:30]):
                fake = mock.Mock()
                fake.get.return_value = FakeResponse(payload)
                with mock.patch.object(server, "requests", fake):
                    self.assertIsNone(server.fetch_strata())


class FetchLlamaTest(unittest.TestCase):
    def setUp(self):
        server._llama_prev = None
        server._llama_last_tps = {"prompt": None, "predicted": None}

    def test_fetch_llama_unchanged_shape(self):
        # Quebra que este teste pega: regressão no caminho llama.cpp (o
        # contrato de hoje precisa continuar de pé) — Review Focus #5.
        class FakeResponse:
            text = "llamacpp:requests_processing 2\n"

            def raise_for_status(self):
                pass

        fake = mock.Mock()
        fake.get.return_value = FakeResponse()
        with mock.patch.object(server, "requests", fake):
            result = server.fetch_llama()
        self.assertTrue(result["online"])
        self.assertIsNone(result["prompt_tps"])
        self.assertIsNone(result["predicted_tps"])
        self.assertEqual(result["requests_processing"], 2.0)


class FetchStrataIntegrationTest(unittest.TestCase):
    """Guarda de regressão contra socket HTTP REAL (sem mock de requests)."""

    def setUp(self):
        server._strata_prev = None
        server._strata_raw = None

    def test_fetch_strata_against_real_socket(self):
        # Quebra que este teste pega: regressão no caminho real do
        # fetch_strata (parse do JSON, timeout, tratamento de resposta)
        # contra um servidor HTTP de verdade em 127.0.0.1.
        import http.server
        import json
        import threading

        payload = json.dumps(STRATA_SAMPLE).encode("utf-8")

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *args):
                pass

        httpd = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        port = httpd.server_address[1]
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        try:
            with mock.patch.object(server, "STRATA_SERVER_URL", f"http://127.0.0.1:{port}"):
                result = server.fetch_strata()
            self.assertIsNotNone(result)
            self.assertTrue(result["online"])
            self.assertEqual(result["model"], "qwen4-35b-a3b-ud-q4_k_xl")
            self.assertEqual(result["ctx_limit"], 262144)
        finally:
            httpd.shutdown()
            httpd.server_close()


if __name__ == "__main__":
    unittest.main()
