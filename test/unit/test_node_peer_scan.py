import ast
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
