import pathlib
import sys
import types
import importlib.util

import pytest


ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "api"))

class PybglStub(types.ModuleType):
    def __getattr__(self, name):
        if name == "s2rh":
            return lambda value: bytes.fromhex(value)
        return lambda *args, **kwargs: None


pybgl = PybglStub("pybgl")
sys.modules.setdefault("pybgl", pybgl)

aiohttp = types.ModuleType("aiohttp")
aiohttp.web = types.SimpleNamespace(json_response=lambda *args, **kwargs: None)
sys.modules.setdefault("aiohttp", aiohttp)

model = types.ModuleType("model")
model.tx_by_pointers_opt_tx = None
model.tx_hash_by_pointers = None
sys.modules.setdefault("model", model)

from utils import JSON_DECODE_ERROR, PARAMETER_ERROR

spec = importlib.util.spec_from_file_location(
    "transactions_under_test",
    ROOT / "api" / "views" / "transactions.py",
)
transactions = importlib.util.module_from_spec(spec)
spec.loader.exec_module(transactions)
_parse_transaction_pointer_list = transactions._parse_transaction_pointer_list


def test_transaction_pointer_list_limit_reports_parameter_error():
    with pytest.raises(Exception) as err:
        _parse_transaction_pointer_list(["1:0"] * 101, 100)

    assert err.value.err_code == PARAMETER_ERROR
    assert err.value.message == "only 100 transactions per request limit"


def test_transaction_hash_pointer_list_limit_reports_actual_limit():
    with pytest.raises(Exception) as err:
        _parse_transaction_pointer_list(["1:0"] * 501, 500)

    assert err.value.err_code == PARAMETER_ERROR
    assert err.value.message == "only 500 transactions per request limit"


def test_transaction_pointer_list_rejects_non_list_json():
    with pytest.raises(Exception) as err:
        _parse_transaction_pointer_list({"pointer": "1:0"}, 100)

    assert err.value.err_code == JSON_DECODE_ERROR
    assert err.value.message == "invalid transaction pointers list"


def test_transaction_pointer_list_parses_pointers_and_hashes():
    tx_hash = "00" * 32

    pointers, hashes = _parse_transaction_pointer_list(["2:3", tx_hash], 100, allow_hashes=True)

    assert pointers == [(2 << 39) + (3 << 20)]
    assert hashes == [bytes.fromhex(tx_hash)]
