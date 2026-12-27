"""tools/chat_demo.py debug output: shows why the provider failed, never the key.

Loads the module without running main(), so the real .env is never read and nothing is sent.
"""

import importlib.util
import socket
from pathlib import Path
from types import MappingProxyType, SimpleNamespace

import pytest
from pydantic import SecretStr

from manzoor_agents import IntakeAgent, ServiceUnavailable
from manzoor_agents.llm import GeminiProvider
from manzoor_rules import JOURNEYS_DIR, load_journey, load_messages

KEY = "AIza-TEST-not-a-real-key-789"
DEMO = Path(__file__).resolve().parents[1] / "tools" / "chat_demo.py"


@pytest.fixture(scope="module")
def demo():
    spec = importlib.util.spec_from_file_location("chat_demo", DEMO)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*args, **kwargs):
        raise AssertionError("tests must not touch the network")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)


class FailingModels:
    def generate_content(self, **kwargs):
        raise PermissionError(f"403 API key {KEY} was rejected")


def test_debug_line_shows_error_type_and_scrubbed_message_not_the_key(demo) -> None:
    pack = JOURNEYS_DIR / "gst_registration_proprietorship"
    journey = load_journey(pack)
    llm = GeminiProvider(SecretStr(KEY), "gemini-test", SimpleNamespace(models=FailingModels()))
    result = IntakeAgent(journey, load_messages(pack, journey), llm).run(lambda q: "wife")
    assert isinstance(result, ServiceUnavailable)

    line = demo.service_debug_line(result, SecretStr(KEY))
    assert "LLMError" in line and "PermissionError" in line
    assert "403 API key ********** was rejected" in line
    assert "premises_type" in line
    assert KEY not in line


def test_debug_line_masks_the_key_even_if_a_provider_did_not(demo) -> None:
    result = ServiceUnavailable(
        "in_sez", MappingProxyType({}), 0, "text", f"LLMError: leaked {KEY}"
    )
    line = demo.service_debug_line(result, SecretStr(KEY))
    assert KEY not in line and "leaked **********" in line


def test_debug_line_with_no_key_configured(demo) -> None:
    result = ServiceUnavailable("in_sez", MappingProxyType({}), 0, "text", "LLMError: boom")
    assert "LLMError: boom" in demo.service_debug_line(result, SecretStr(""))
