import configparser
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


def test_mainnet_template_uses_bitgesell_dns_seeds():
    config = configparser.ConfigParser()
    loaded = config.read(REPO_ROOT / "config" / "bglapi-server.conf.template")

    assert loaded
    seeds = [
        seed.strip()
        for seed in config["NODE"]["seed_dns"].split(",")
        if seed.strip()
    ]

    assert seeds == BITGESELL_MAINNET_DNS_SEEDS
    assert not BITCOIN_DNS_SEEDS.intersection(seeds)
