import asyncio
import importlib.util
import json
import sys
import types
from pathlib import Path


class APIException(Exception):
    def __init__(self, err_code, message, details="", status=400):
        self.err_code = err_code
        self.message = message
        self.details = details
        self.status = status


class _Log:
    def info(self, *_args, **_kwargs):
        pass

    def error(self, *_args, **_kwargs):
        pass


class _Request:
    def __init__(self, pointer, count):
        self.match_info = {"block_pointer": pointer, "count": count}
        self.app = {"log": _Log(), "debug": False}
        self.rel_url = f"/rest/block/headers/{pointer}/{count}"


def _load_headers_module(monkeypatch):
    calls = []

    async def block_headers(pointer, count, _app):
        calls.append((pointer, count))
        return {"data": {"pointer": pointer, "count": count}}

    model = types.ModuleType("model")
    setattr(model, "block_headers", block_headers)

    pybgl = types.ModuleType("pybgl")
    setattr(pybgl, "s2rh", lambda value: f"rh:{value}")

    utils = types.ModuleType("utils")
    setattr(utils, "APIException", APIException)
    setattr(utils, "INTERNAL_SERVER_ERROR", 1)
    setattr(utils, "INVALID_BLOCK_POINTER", 2)
    setattr(utils, "PARAMETER_ERROR", 3)

    monkeypatch.setitem(sys.modules, "model", model)
    monkeypatch.setitem(sys.modules, "pybgl", pybgl)
    monkeypatch.setitem(sys.modules, "utils", utils)

    path = Path(__file__).parents[3] / "api" / "views" / "headers.py"
    spec = importlib.util.spec_from_file_location("headers_view_unit", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    setattr(module, "_test_calls", calls)
    return module


async def _json_response(response_coro):
    response = await response_coro
    return response.status, json.loads(response.text)


def test_invalid_header_counts_default_to_safe_bound(monkeypatch):
    module = _load_headers_module(monkeypatch)

    for raw in ("0", "-1", "5000"):
        status, payload = asyncio.run(
            _json_response(module.get_block_headers(_Request("100", raw)))
        )
        assert status == 200
        assert payload == {"data": {"pointer": 100, "count": 2000}}

    assert module._test_calls == [(100, 2000), (100, 2000), (100, 2000)]


def test_non_numeric_header_count_is_parameter_error_without_model_call(monkeypatch):
    module = _load_headers_module(monkeypatch)

    status, payload = asyncio.run(
        _json_response(module.get_block_headers(_Request("100", "abc")))
    )

    assert status == 400
    assert payload["error_code"] == 3
    assert payload["message"] == "invalid count parameter"
    assert module._test_calls == []


def test_valid_header_count_still_calls_model_unchanged(monkeypatch):
    module = _load_headers_module(monkeypatch)

    status, payload = asyncio.run(
        _json_response(module.get_block_headers(_Request("100", "7")))
    )

    assert status == 200
    assert payload == {"data": {"pointer": 100, "count": 7}}
    assert module._test_calls == [(100, 7)]
