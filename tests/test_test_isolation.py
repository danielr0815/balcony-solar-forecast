"""Enforce independent test modules and lightweight portable collection."""

import ast
from collections import deque
from importlib.util import resolve_name
from pathlib import Path


def _imports(tree, *, module_scope_only=False):
    # Imports are statements. Expressions and their descendants cannot contain
    # them, so the breadth-first scan needs only statements and body holders.
    pending = deque(tree.body)
    while pending:
        node = pending.popleft()
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            yield node
        if module_scope_only and isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        pending.extend(child for child in ast.iter_child_nodes(node)
                       if isinstance(child, (ast.stmt, ast.ExceptHandler, ast.match_case)))


def _test_module_imports(test_root: Path):
    paths = sorted(test_root.rglob("*.py"))
    relative_paths = {path: path.relative_to(test_root.parent) for path in paths}
    modules = {
        ".".join(relative_paths[path].with_suffix("").parts)
        for path in paths
        if path.match("test_*.py") or path.match("*_test.py")
    }
    # Pytest can also place a test module's directory on sys.path.
    modules |= {module.rsplit(".", 1)[-1] for module in modules}

    for path in paths:
        relative = relative_paths[path]
        package = ".".join(relative.parent.parts)
        tree = ast.parse(path.read_bytes(), filename=str(path))
        for node in _imports(tree):
            if isinstance(node, ast.Import):
                targets = [alias.name for alias in node.names]
            else:
                module = node.module or ""
                if node.level:
                    try:
                        module = resolve_name("." * node.level + module, package)
                    except ImportError:
                        continue
                targets = [module, *(f"{module}.{alias.name}" for alias in node.names)]
            for target in targets:
                if target in modules:
                    yield relative, node.lineno, target


def test_test_modules_are_not_imported():
    violations = list(_test_module_imports(Path(__file__).parent))
    assert not violations, "Move shared code to tests/helpers/:\n" + "\n".join(
        f"{path}:{line} imports {target}" for path, line, target in violations
    )


def test_portable_collection_defers_recorder_imports():
    root = Path(__file__).parent
    components = "homeassistant.components"
    recorder = f"{components}.recorder"
    violations = []
    for path in sorted(root.rglob("*.py")):
        if path.is_relative_to(root / "integration"):
            continue
        source = path.read_bytes()
        if components.encode() not in source or b"recorder" not in source:
            continue
        for node in _imports(ast.parse(source), module_scope_only=True):
            if isinstance(node, ast.ImportFrom):
                targets = [node.module or "", *(f"{node.module}.{alias.name}" for alias in node.names)]
            else:
                targets = [alias.name for alias in node.names]
            if any(target == recorder or target.startswith(f"{recorder}.") for target in targets):
                violations.append(f"{path.relative_to(root)}:{node.lineno}")
    assert not violations, "Move Recorder imports into the functions that use them:\n" + "\n".join(violations)


def test_import_guard_detects_test_modules(tmp_path):
    root = tmp_path / "tests"
    core = root / "core"
    core.mkdir(parents=True)
    (core / "test_source.py").write_text("", encoding="utf-8")
    (core / "legacy_test.py").write_text("", encoding="utf-8")
    (core / "test_consumer.py").write_text(
        "import tests.core.test_source as first\n"
        "from tests.core import legacy_test\n"
        "from .test_source import fixture\n"
        "from . import test_source as second\n"
        "def use_fixture():\n"
        "    from test_source import fixture\n"
        "    from ..helpers.data import fixture\n",
        encoding="utf-8",
    )
    helpers = root / "helpers"
    helpers.mkdir()
    (helpers / "data.py").write_text("", encoding="utf-8")
    (helpers / "builder.py").write_text(
        "from ..core.test_source import fixture\n",
        encoding="utf-8",
    )

    assert sorted(_test_module_imports(root)) == [
        (Path("tests/core/test_consumer.py"), 1, "tests.core.test_source"),
        (Path("tests/core/test_consumer.py"), 2, "tests.core.legacy_test"),
        (Path("tests/core/test_consumer.py"), 3, "tests.core.test_source"),
        (Path("tests/core/test_consumer.py"), 4, "tests.core.test_source"),
        (Path("tests/core/test_consumer.py"), 6, "test_source"),
        (Path("tests/helpers/builder.py"), 1, "tests.core.test_source"),
    ]


def test_import_guard_keeps_breadth_first_order_for_compound_bodies(tmp_path):
    root = tmp_path / "tests"
    root.mkdir()
    (root / "test_source.py").touch()
    relative = Path("tests/test_consumer.py")
    source = """\
import test_source
@decorate(some_expression(with_arguments))
class Scope:
    async def consumer(self):
        async with connection:
            async for row in connection:
                try:
                    match row:
                        case {"value": value}:
                            if value:
                                from . import test_source
                        case _:
                            import test_source
                except* ValueError:
                    from tests.test_source import example
                else:
                    import test_source
                finally:
                    import test_source
            else:
                import test_source
if check:
    while ok:
        import test_source
    else:
        import test_source
else:
    with connection:
        import test_source
"""
    (tmp_path / relative).write_text(source, encoding="utf-8")
    order = [node.lineno for node in ast.walk(ast.parse(source))
             if isinstance(node, (ast.Import, ast.ImportFrom))]
    assert list(_test_module_imports(root)) == [
        (relative, line, "tests.test_source" if line in {11, 15} else "test_source")
        for line in order
    ]
