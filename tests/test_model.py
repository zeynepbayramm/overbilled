"""The real client against a small stand-in for the Ollama server."""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from conftest import call, record

from overbilled.agent import _as_message, _tools, audit_with_agent
from overbilled.config import Settings
from overbilled.model import LiteLLMModel, ModelError


@pytest.fixture
def ollama(monkeypatch):
    """Answers with prepared (status, message) pairs and keeps the requests."""
    monkeypatch.setattr("overbilled.model._RETRY_PAUSE_SECONDS", 0)
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    answers, requests = [], []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            if self.path != "/api/chat":  # LiteLLM may ask about the model first
                self.send_error(404)
                return
            requests.append(request)
            status, message = answers.pop(0)
            body = {"error": "crashed"}
            if status == 200:
                body = {
                    "model": "m",
                    "created_at": "2026-01-01T00:00:00Z",
                    "message": {"role": "assistant", "content": "", **message},
                    "done": True,
                    "done_reason": "stop",
                    "prompt_eval_count": 100,
                    "eval_count": 7,
                }
            data = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *_):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    settings = Settings(
        _env_file=None,
        model="ollama_chat/test-model",
        ollama_base_url=f"http://127.0.0.1:{server.server_port}",
    )
    yield settings, answers, requests
    server.shutdown()


def tool_message(name, **arguments):
    return {"tool_calls": [{"function": {"name": name, "arguments": arguments}}]}


def test_an_audit_through_the_real_client(ollama, auditor, case_of):
    settings, answers, requests = ollama
    case = case_of("plain")
    readings = [
        {"function": {"name": call.name, "arguments": json.loads(call.arguments)}}
        for call in record(auditor, case).tool_calls
    ]
    answers += [
        (200, tool_message("run_sql", query="SELECT 7 AS n")),
        (200, {"tool_calls": readings}),
    ]
    invoice = auditor.invoice(case.invoice_no)
    audit = audit_with_agent(LiteLLMModel(settings), invoice, auditor.ledger, auditor.book)
    assert audit.status == "completed", audit.error
    assert audit.steps[0].result == "n\n7"
    assert (audit.prompt_tokens, audit.completion_tokens) == (200, 14)

    first, second = requests
    assert first["options"]["num_ctx"] == settings.context_tokens
    assert first["think"] is False
    assert {tool["function"]["name"] for tool in first["tools"]} >= {"run_sql", "record_line"}
    past_call, result = second["messages"][-2:]
    assert past_call["tool_calls"][0]["function"]["arguments"] == {"query": "SELECT 7 AS n"}
    assert (result["role"], result["content"]) == ("tool", "n\n7")


def test_one_crash_is_survived_and_two_are_reported(ollama):
    settings, answers, _ = ollama
    question = [{"role": "user", "content": "hello"}]
    answers += [(500, {}), (200, {"content": "hi"})]
    assert LiteLLMModel(settings).reply(question, _tools("search")).text == "hi"
    answers += [(500, {}), (500, {})]
    with pytest.raises(ModelError):
        LiteLLMModel(settings).reply(question, _tools("search"))


def test_a_conversation_that_would_be_cut_is_refused(ollama):
    settings, _, requests = ollama
    messages = [{"role": "user", "content": "x" * 60_000}]
    messages.append(_as_message("", call("finish").tool_calls))
    with pytest.raises(ModelError, match="CONTEXT_TOKENS"):
        LiteLLMModel(settings).reply(messages, [])
    assert not requests
