import importlib.util
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]


def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_config_flag_enabled_maps_node_flags():
    for path, name in [
        (REPO_ROOT / "node" / "utils.py", "node_utils"),
        (REPO_ROOT / "test" / "spv_node" / "utils.py", "spv_node_utils"),
    ]:
        utils = load_module(path, name)

        assert utils.config_flag_enabled("1") is True
        assert utils.config_flag_enabled("0") is False
        assert utils.config_flag_enabled(" 1 ") is True
        assert utils.config_flag_enabled(" 0 ") is False


def test_node_apps_use_shared_testnet_flag_parser():
    expected = 'self.testnet = config_flag_enabled(config["NODE"]["testnet"])'

    for source in [
        REPO_ROOT / "node" / "main.py",
        REPO_ROOT / "test" / "spv_node" / "main.py",
    ]:
        text = source.read_text()

        assert expected in text
        assert 'config["NODE"]["testnet"] != "1"' not in text
