import importlib.util
import asyncio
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
    def __init__(self, n):
        self.match_info = {"n": n}
        self.app = {"log": _Log(), "debug": False}
        self.rel_url = f"/rest/blocks/last/{n}"


def _load_blocks_module(monkeypatch):
    calls = []

    async def last_n_blocks(n, _app):
        calls.append(("last", n))
        return {"data": [n]}

    async def data_last_n_blocks(n, _app):
        calls.append(("data", n))
        return {"data": [n]}

    model = types.ModuleType("model")
    for name in (
        "blocks_daily",
        "blocks_last_n_hours",
        "data_blocks_daily",
        "blocks_data_last_n_hours",
    ):
        setattr(model, name, None)
    setattr(model, "last_n_blocks", last_n_blocks)
    setattr(model, "data_last_n_blocks", data_last_n_blocks)

    utils = types.ModuleType("utils")
    setattr(utils, "APIException", APIException)
    setattr(utils, "INTERNAL_SERVER_ERROR", 1)
    setattr(utils, "PARAMETER_ERROR", 2)
    setattr(utils, "DECODE_ERROR", 3)

    monkeypatch.setitem(sys.modules, "model", model)
    monkeypatch.setitem(sys.modules, "utils", utils)

    path = Path(__file__).parents[3] / "api" / "views" / "blocks.py"
    spec = importlib.util.spec_from_file_location("blocks_view_unit", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    setattr(module, "_test_calls", calls)
    return module


async def _json_response(response_coro):
    response = await response_coro
    return response.status, json.loads(response.text)


def test_last_block_count_rejects_non_positive_without_model_call(monkeypatch):
    module = _load_blocks_module(monkeypatch)

    for raw in ("0", "-1", "abc"):
        status, payload = asyncio.run(
            _json_response(module.get_last_n_blocks(_Request(raw)))
        )
        assert status == 400
        assert payload["error_code"] == 2
        assert "numeric and positive" in payload["message"]

    assert module._test_calls == []


def test_data_last_block_count_rejects_non_positive_without_model_call(monkeypatch):
    module = _load_blocks_module(monkeypatch)

    for raw in ("0", "-1", "abc"):
        status, payload = asyncio.run(
            _json_response(module.get_data_last_n_blocks(_Request(raw)))
        )
        assert status == 400
        assert payload["error_code"] == 2
        assert "numeric and positive" in payload["message"]

    assert module._test_calls == []


def test_valid_block_counts_still_call_model_with_cap(monkeypatch):
    module = _load_blocks_module(monkeypatch)

    status, payload = asyncio.run(
        _json_response(module.get_last_n_blocks(_Request("3")))
    )
    assert status == 200
    assert payload == {"data": [3]}

    status, payload = asyncio.run(
        _json_response(module.get_data_last_n_blocks(_Request("5000")))
    )
    assert status == 200
    assert payload == {"data": [2016]}

    assert module._test_calls == [("last", 3), ("data", 2016)]
