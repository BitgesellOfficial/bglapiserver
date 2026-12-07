"""Regression tests for block-filter lookups without a node or PostgreSQL.

Load the actual async functions from source by AST to avoid importing the
unavailable native pybgl extension or needing a live chain in unit tests.
"""
import ast
import asyncio
import base64
from pathlib import Path
import time
import unittest

MODULE = Path(__file__).resolve().parents[3] / "api" / "model" / "block_filters.py"


class APIException(Exception):
    def __init__(self, code, message, status=400):
        super().__init__(message)
        self.err_code = code
        self.status = status


class FakeConnection:
    def __init__(self, stop_height, rows=None):
        self.stop_height = stop_height
        self.rows = rows or []
        self.fetch_calls = []

    async def prepare(self, query):
        return self

    async def fetchval(self, *args):
        return self.stop_height

    async def fetch(self, query, *args):
        self.fetch_calls.append((query, args))
        if "height = ANY($1)" in query:
            heights = set(args[0])
            return [row for row in self.rows if row["height"] in heights]
        return list(self.rows)


class FakePool:
    def __init__(self, conn):
        self.conn = conn

    def acquire(self):
        return self

    async def __aenter__(self):
        return self.conn

    async def __aexit__(self, exc_type, exc, tb):
        return False


def functions():
    tree = ast.parse(MODULE.read_text(encoding="utf-8"), filename=str(MODULE))
    names = {"block_filters_headers", "block_filters_batch_headers", "block_filters"}
    defs = [node for node in tree.body if isinstance(node, ast.AsyncFunctionDef)
            and node.name in names]
    assert len(defs) == len(names), "Missing source functions"
    scope = {
        "APIException": APIException, "PARAMETER_ERROR": 5, "NOT_FOUND": 0,
        "time": time, "base64": base64,
        "merkle_root": lambda parts: b"".join(parts)[:32],
    }
    exec(compile(ast.Module(body=defs, type_ignores=[]), str(MODULE), "exec"), scope)
    return scope


class BlockFilterBoundaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fns = functions()

    def call(self, name, stop, start=1, rows=None):
        conn = FakeConnection(stop, rows)
        app = {"db_pool": FakePool(conn)}
        func = self.fns[name]
        return conn, func(1, start, bytes.fromhex("12" * 32), None, app)

    def test_unknown_stop_hash_uses_404_not_type_error(self):
        for method in ("block_filters_headers", "block_filters_batch_headers",
                       "block_filters"):
            with self.subTest(method=method):
                conn, coroutine = self.call(method, None)
                with self.assertRaises(APIException) as raised:
                    asyncio.run(coroutine)
                self.assertEqual(raised.exception.status, 404)
                self.assertEqual(raised.exception.err_code, 0)
                self.assertEqual(conn.fetch_calls, [])

    def test_batch_aligns_to_thousand_boundaries_without_extra_factor(self):
        rows = [{"type": 1, "hash": b"a" * 32, "height": 3000},
                {"type": 1, "hash": b"b" * 32, "height": 4000}]
        conn, coroutine = self.call("block_filters_batch_headers", 4000,
                                    start=2501, rows=rows)
        result = asyncio.run(coroutine)
        self.assertEqual(len(conn.fetch_calls), 1)
        heights = conn.fetch_calls[0][1][0]
        self.assertEqual(heights, [3000, 4000])
        self.assertEqual(result["data"]["headers"], [b"a" * 32, b"b" * 32])

    def test_batch_excludes_boundaries_after_stop_height(self):
        rows = [{"type": 1, "hash": b"future" * 5 + b"!", "height": 3000}]
        conn, coroutine = self.call("block_filters_batch_headers", 2900,
                                    start=2501, rows=rows)
        with self.assertRaises(APIException) as raised:
            asyncio.run(coroutine)
        self.assertEqual(raised.exception.status, 404)
        self.assertEqual(conn.fetch_calls[0][1][0], [])

    def test_valid_header_query_still_returns_root(self):
        rows = [{"type": 1, "hash": b"h" * 32, "height": 10}]
        conn, coroutine = self.call("block_filters_headers", 10,
                                    start=10, rows=rows)
        result = asyncio.run(coroutine)
        self.assertEqual(result["data"]["headers"], [b"h" * 32])
        self.assertEqual(conn.fetch_calls[0][1], (10, 10, [1]))

    def test_valid_filter_query_still_returns_base64(self):
        rows = [{"type": 1, "filter": b"\x01\x02", "height": 10}]
        conn, coroutine = self.call("block_filters", 10, start=10, rows=rows)
        result = asyncio.run(coroutine)
        self.assertEqual(result["data"]["filters"], [{1: "AQI="}])
        self.assertEqual(conn.fetch_calls[0][1], (10, 10, [1]))

    def test_headers_limit_preserved(self):
        conn, coroutine = self.call("block_filters_headers", 2100, start=100)
        with self.assertRaises(APIException) as raised:
            asyncio.run(coroutine)
        self.assertEqual((raised.exception.err_code, raised.exception.status), (5, 400))
        self.assertEqual(conn.fetch_calls, [])

    def test_filters_limit_preserved(self):
        conn, coroutine = self.call("block_filters", 1100, start=100)
        with self.assertRaises(APIException) as raised:
            asyncio.run(coroutine)
        self.assertEqual((raised.exception.err_code, raised.exception.status), (5, 400))
        self.assertEqual(conn.fetch_calls, [])


if __name__ == "__main__":
    unittest.main()
