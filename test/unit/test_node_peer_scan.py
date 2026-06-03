import ast
import asyncio
import importlib.util
import sys
import types
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]


def _expr_name(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return f"{_expr_name(node.value)}.{node.attr}"
    if isinstance(node, ast.Constant):
        return repr(node.value)
    return ast.unparse(node)


def _scan_address_function():
    tree = ast.parse((REPO_ROOT / "node" / "main.py").read_text())
    for node in ast.walk(tree):
        if isinstance(node, ast.AsyncFunctionDef) and node.name == "scan_address":
            return node
    raise AssertionError("scan_address function not found")


def _module(name, **attrs):
    module = types.ModuleType(name)
    for attr_name, value in attrs.items():
        setattr(module, attr_name, value)
    return module


def _load_node_main(monkeypatch):
    monkeypatch.syspath_prepend(str(REPO_ROOT / "node"))
    monkeypatch.delitem(sys.modules, "utils", raising=False)
    monkeypatch.setitem(sys.modules, "colorlog", _module("colorlog"))
    monkeypatch.setitem(sys.modules, "pybgl", _module("pybgl", LRU=object))
    monkeypatch.setitem(sys.modules, "setproctitle", _module("setproctitle", setproctitle=lambda name: None))
    monkeypatch.setitem(sys.modules, "uvloop", _module("uvloop", install=lambda: None))
    monkeypatch.setitem(sys.modules, "protocol", _module("protocol", Bitcoin=object))
    monkeypatch.setitem(sys.modules, "asyncpg", _module("asyncpg"))
    monkeypatch.setitem(sys.modules, "aiodns", _module("aiodns"))
    monkeypatch.setitem(sys.modules, "aiosocks", _module("aiosocks", Socks5Addr=lambda host, port: (host, port)))

    spec = importlib.util.spec_from_file_location("node_main_runtime", REPO_ROOT / "node" / "main.py")
    node_main = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(node_main)
    return node_main


def test_scan_address_uses_bitcoin_peer_class_with_db_and_network_options():
    scan_address = _scan_address_function()
    calls = [node for node in ast.walk(scan_address) if isinstance(node, ast.Call)]
    bitcoin_calls = [
        call
        for call in calls
        if isinstance(call.func, ast.Name) and call.func.id == "Bitcoin"
    ]
    stale_calls = [
        call
        for call in calls
        if isinstance(call.func, ast.Name) and call.func.id == "BitcoinProtocol"
    ]

    assert not stale_calls
    assert len(bitcoin_calls) == 1

    call = bitcoin_calls[0]
    assert [_expr_name(arg) for arg in call.args] == [
        "address",
        "port",
        "self.network",
        "self.db_pool",
        "self.log",
    ]
    assert {keyword.arg: _expr_name(keyword.value) for keyword in call.keywords} == {
        "testnet": "self.testnet",
        "block_interval": "self.block_interval",
        "proxy": "proxy",
    }


def test_scan_address_instantiates_peer_and_logs_handshake_failure(monkeypatch):
    node_main = _load_node_main(monkeypatch)
    calls = []
    offline_reports = []

    class FakeLog:
        def __init__(self):
            self.debug_messages = []

        def debug(self, message):
            self.debug_messages.append(message)

    class FakeBitcoin:
        def __init__(self, address, port, network, db_pool, log, **kwargs):
            loop = asyncio.get_running_loop()
            self.handshake = loop.create_future()
            self.handshake.set_exception(RuntimeError("handshake failed"))
            self.addresses_received = loop.create_future()
            self.addresses = []
            calls.append(
                {
                    "address": address,
                    "port": port,
                    "network": network,
                    "db_pool": db_pool,
                    "log": log,
                    "kwargs": kwargs,
                }
            )

        def __del__(self):
            return None

    class FakeModel:
        async def report_offline(self, address, db_pool):
            offline_reports.append((address, db_pool))

    async def run_scan():
        network = {"port": 7777}
        db_pool = object()
        log = FakeLog()
        app = object.__new__(node_main.App)
        app.network = network
        app.db_pool = db_pool
        app.log = log
        app.testnet = True
        app.block_interval = 30.0
        app.scanning_addresses = {"192.0.2.1": {"address": "192.0.2.1", "port": 7777}}
        app.scanned_addresses = set()
        app.not_scanned_addresses = {}
        app.scan_threads = 1
        app.online_nodes = 0
        app.loop = asyncio.get_running_loop()

        node_main.Bitcoin = FakeBitcoin
        node_main.model = FakeModel()

        await node_main.App.scan_address(app, "192.0.2.1", 7777)

        assert calls == [
            {
                "address": "192.0.2.1",
                "port": 7777,
                "network": network,
                "db_pool": db_pool,
                "log": log,
                "kwargs": {"testnet": True, "block_interval": 30.0, "proxy": None},
            }
        ]
        assert offline_reports == [("192.0.2.1", db_pool)]
        assert app.scan_threads == 0
        assert app.scanning_addresses == {}
        assert app.scanned_addresses == {"192.0.2.1"}
        assert any("RuntimeError" in message for message in log.debug_messages)

    asyncio.run(run_scan())
