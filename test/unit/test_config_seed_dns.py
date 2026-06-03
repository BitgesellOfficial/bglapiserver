import asyncio
import configparser
import importlib.util
import sys
import types
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]

BITGESELL_MAINNET_DNS_SEEDS = [
    "seed.satoshithefirst.com",
    "seed.vitalikthesecond.com",
    "seed.emmathethird.com",
]

BITCOIN_DNS_SEEDS = {
    "seed.bitcoin.sipa.be",
    "dnsseed.bluematt.me",
    "dnsseed.bitcoin.dashjr.org",
    "seed.bitcoinstats.com",
    "bitseed.xf2.org",
}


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

    spec = importlib.util.spec_from_file_location("node_main_seed_dns", REPO_ROOT / "node" / "main.py")
    node_main = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(node_main)
    return node_main


def _load_template_config():
    config = configparser.ConfigParser()
    loaded = config.read(REPO_ROOT / "config" / "bglapi-server.conf.template")

    assert loaded
    return config


def test_mainnet_template_uses_bitgesell_dns_seeds():
    config = _load_template_config()
    seeds = [
        seed.strip()
        for seed in config["NODE"]["seed_dns"].split(",")
        if seed.strip()
    ]

    assert seeds == BITGESELL_MAINNET_DNS_SEEDS
    assert not BITCOIN_DNS_SEEDS.intersection(seeds)


def test_node_app_uses_template_seed_dns_for_peer_discovery(monkeypatch):
    node_main = _load_node_main(monkeypatch)

    class FakeLog:
        def info(self, message):
            return None

    def close_scheduled_coroutine(coro):
        coro.close()
        return None

    async def run_seed_discovery():
        config = _load_template_config()
        seen_domains = []

        monkeypatch.setattr(node_main.signal, "signal", lambda *args: None)
        monkeypatch.setattr(node_main.asyncio, "ensure_future", close_scheduled_coroutine)

        app = node_main.App(FakeLog(), config)

        async def fake_resolve_domain(domain):
            seen_domains.append(domain)

        app.resolve_domain = fake_resolve_domain
        app.not_scanned_addresses = {}

        await app.get_seed_from_dns()

        assert app.seed_domain == BITGESELL_MAINNET_DNS_SEEDS
        assert seen_domains == BITGESELL_MAINNET_DNS_SEEDS

    asyncio.run(run_seed_discovery())
