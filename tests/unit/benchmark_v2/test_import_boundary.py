from __future__ import annotations

import ast
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
V2_DIR = REPO_ROOT / "research" / "benchmark" / "v2"

FORBIDDEN_MODULES = {
    "stepfork.evaluation",
    "stepfork.replay",
    "stepfork.replay.plan",
    "stepfork.dependency.compare",
}
FORBIDDEN_NAMES = {"compare_traces_dependency_aware"}
ORACLE_MODULES = frozenset(
    {
        "__init__.py",
        "assertions.py",
        "cases.py",
        "effects.py",
        "evaluate.py",
        "models.py",
        "oracle.py",
        "simulator.py",
    }
)


def _oracle_files() -> list[Path]:
    files = sorted(path for path in V2_DIR.glob("*.py") if path.name in ORACLE_MODULES)
    assert {path.name for path in files} == ORACLE_MODULES
    return files


def _imported_modules_from_source(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    mods: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                mods.add(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            mods.add(node.module)
            # also capture `from x import compare_traces_dependency_aware`
            for alias in node.names:
                mods.add(f"{node.module}.{alias.name}")
    return mods


def _is_forbidden(mod: str) -> bool:
    if mod in FORBIDDEN_MODULES or mod in FORBIDDEN_NAMES:
        return True
    for fb in FORBIDDEN_MODULES:
        if mod == fb or mod.startswith(fb + "."):
            return True
    # direct forbidden function name import path
    return (
        mod.endswith(".compare_traces_dependency_aware")
        or mod == "compare_traces_dependency_aware"
    )


def test_oracle_source_has_no_forbidden_imports() -> None:
    offenders: list[str] = []
    for path in _oracle_files():
        for mod in _imported_modules_from_source(path):
            if _is_forbidden(mod):
                offenders.append(f"{path.name}: {mod}")
    assert not offenders, "forbidden imports found:\n" + "\n".join(offenders)


def test_oracle_source_has_no_forbidden_name_usage() -> None:
    # catches dynamic/string-based access attempts too
    offenders: list[str] = []
    for path in _oracle_files():
        text = path.read_text(encoding="utf-8")
        for name in FORBIDDEN_NAMES:
            if name in text:
                offenders.append(f"{path.name} contains forbidden name")
        for mod in [
            "stepfork.evaluation",
            "stepfork.replay",
            "stepfork.dependency.compare",
        ]:
            if mod in text:
                offenders.append(f"{path.name} contains {mod}")
    assert not offenders, "forbidden references found:\n" + "\n".join(offenders)


def test_loaded_oracle_modules_do_not_import_forbidden_modules() -> None:
    # Import oracle modules, then inspect sys.modules for forbidden entries.
    # This catches indirect imports pulled in by the oracle.
    # Clear any previously imported oracle modules to make the check local.
    for name in list(sys.modules):
        if name == "research.benchmark.v2" or name.startswith("research.benchmark.v2."):
            del sys.modules[name]

    # Ensure repo root is importable.
    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))

    before = set(sys.modules)
    import research.benchmark.v2.cases
    import research.benchmark.v2.evaluate
    import research.benchmark.v2.oracle
    import research.benchmark.v2.simulator  # noqa: F401

    newly_loaded = set(sys.modules) - before
    offenders = sorted(m for m in newly_loaded if _is_forbidden(m))
    assert not offenders, "forbidden modules loaded indirectly:\n" + "\n".join(
        offenders
    )


def test_evaluation_layer_imports_real_stepfork_apis() -> None:
    path = V2_DIR / "runner.py"
    text = path.read_text(encoding="utf-8")
    for module in (
        "stepfork.evaluation",
        "stepfork.replay",
        "stepfork.dependency",
    ):
        assert module in text
    assert "evaluate_bundle" in text
    assert "ReplaySession.from_trace" in text
    assert "compare_traces_dependency_aware" in text


def test_evaluation_layer_does_not_import_oracle_decisions() -> None:
    text = (V2_DIR / "runner.py").read_text(encoding="utf-8")
    for token in ("evaluate_case", "decide_", "V2.1_EXPECTED", "oracle.py"):
        assert token not in text
    assert "research.benchmark.v2.oracle" not in text
    assert "from research.benchmark.v2.evaluate" not in text


def test_oracle_package_does_not_depend_on_stepfork() -> None:
    for name in list(sys.modules):
        if name == "research.benchmark.v2" or name.startswith("research.benchmark.v2."):
            del sys.modules[name]
    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))

    before = set(sys.modules)
    import research.benchmark.v2.evaluate  # noqa: F401

    newly_loaded = set(sys.modules) - before
    stepfork_loaded = sorted(
        m for m in newly_loaded if m == "stepfork" or m.startswith("stepfork.")
    )
    assert not stepfork_loaded, (
        "oracle must not import stepfork (common-mode isolation):\n"
        + "\n".join(stepfork_loaded)
    )
