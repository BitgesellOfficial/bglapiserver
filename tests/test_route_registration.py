import ast
import importlib.util
import sys
import types
from pathlib import Path


def load_routes_module():
    routes_path = Path(__file__).parents[1] / "api" / "routes.py"
    tree = ast.parse(routes_path.read_text(), filename=str(routes_path))
    handlers = sorted({
        call.args[2].id
        for call in ast.walk(tree)
        if isinstance(call, ast.Call)
        and isinstance(call.func, ast.Attribute)
        and call.func.attr == "add_route"
        and len(call.args) >= 3
        and isinstance(call.args[2], ast.Name)
    })

    views = types.ModuleType("views")
    for handler in handlers:
        setattr(views, handler, object())
    setattr(views, "__all__", handlers)
    sys.modules["views"] = views

    spec = importlib.util.spec_from_file_location("routes_mod", routes_path)
    assert spec is not None
    assert spec.loader is not None
    routes_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(routes_mod)
    return routes_mod


class Router:
    def __init__(self):
        self.routes = []

    def add_route(self, method, path, handler):
        self.routes.append((method, path, handler))


class App(dict):
    def __init__(self, **options):
        super().__init__(**options)
        self.router = Router()


def test_transaction_routes_register_without_blocks_data():
    routes_mod = load_routes_module()
    app = App(
        block_filters=False,
        blocks_data=False,
        transaction=True,
        merkle_proof=True,
        blockchain_analytica=False,
        mempool_analytica=False,
        transaction_history=False,
        address_state=False,
    )

    routes_mod.setup_routes(app)
    paths = {route[1] for route in app.router.routes}

    assert "/rest/transaction/{tx_pointer}" in paths
    assert "/rest/transaction/hash/by/pointer/{tx_blockchain_pointer}" in paths
    assert "/rest/transaction/calculate/merkle_proof/{tx_pointer}" in paths
    assert "/rest/transaction/merkle_proof/{tx_pointer}" in paths
    assert "/rest/transactions/by/pointer/list" in paths
    assert "/rest/transactions/hash/by/blockchain/pointer/list" in paths
