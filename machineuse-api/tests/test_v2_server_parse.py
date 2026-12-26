"""Regression tests for #10: v2_server.py must parse.

These tests use only the standard library and parse the module with
``ast`` instead of importing it, so they run even when the module's
runtime dependencies are unavailable.
"""

import ast
from pathlib import Path

V2_SERVER = (
    Path(__file__).resolve().parents[1] / "machineuse" / "api" / "v2_server.py"
)


def _tree():
    return ast.parse(V2_SERVER.read_text(encoding="utf-8"), filename=str(V2_SERVER))


def _function(name):
    for node in ast.walk(_tree()):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            return node
    raise AssertionError(f"{name} not found in v2_server.py")


def _parameter_names(name):
    return [arg.arg for arg in _function(name).args.args]


def test_v2_server_parses():
    tree = _tree()
    assert isinstance(tree, ast.Module)
    assert tree.body


def test_revive_instance_request_comes_before_instance_id():
    names = _parameter_names("revive_instance")
    assert names.index("request") < names.index("instance_id")


def test_create_snapshot_request_comes_before_instance_id():
    names = _parameter_names("create_snapshot")
    assert names.index("request") < names.index("instance_id")
