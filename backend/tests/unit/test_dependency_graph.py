from app.services.dependency_graph import (
    DependencyEdge,
    build_dependency_analysis,
    build_mermaid_diagram,
    count_branch_nodes,
)


def test_count_branch_nodes_python_and_ts() -> None:
    """Counts conditional and loop AST branch points accurately."""
    py_code = (
        "def check(x, items):\n"
        "    if x > 0 and x < 10:\n"
        "        for item in items:\n"
        "            if item:\n"
        "                return True\n"
        "    return False\n"
    )
    ts_code = (
        "export function check(a: boolean, b: boolean) {\n"
        "  if (a && b) {\n"
        "    return a ? 1 : 0;\n"
        "  }\n"
        "  return 0;\n"
        "}\n"
    )

    assert count_branch_nodes(py_code, "python") == 4
    assert count_branch_nodes(ts_code, "typescript") == 3


def test_extract_and_resolve_python_and_tsx_dependencies() -> None:
    """Resolves internal Python/TSX imports while ignoring external libraries."""
    files = [
        ("app/main.py", "python", 10, "from fastapi import FastAPI\nfrom app.auth import login\n"),
        ("app/auth.py", "python", 20, "from .deps import get_db\n"),
        ("app/deps.py", "python", 15, "def get_db():\n    if True:\n        return None\n"),
        ("src/App.tsx", "tsx", 12, "import React from 'react'\nimport { Card } from './Card'\n"),
        ("src/Card.tsx", "tsx", 8, "export function Card() { return <div /> }\n"),
    ]

    edges, metrics, cycles = build_dependency_analysis(files)

    edge_pairs = {(e.source_path, e.target_path) for e in edges}
    assert edge_pairs == {
        ("app/main.py", "app/auth.py"),
        ("app/auth.py", "app/deps.py"),
        ("src/App.tsx", "src/Card.tsx"),
    }
    assert cycles == []
    assert metrics["app/deps.py"].in_degree == 1
    assert metrics["app/main.py"].out_degree == 1
    assert metrics["app/deps.py"].hotspot_score > 0


def test_find_cycles_detects_circular_imports() -> None:
    """3-color DFS detects circular dependencies and avoids duplicate cycle rotations."""
    files = [
        ("a.py", "python", 5, "import b\n"),
        ("b.py", "python", 5, "import a\n"),
        ("c.py", "python", 5, "import a\n"),
    ]

    _, _, cycles = build_dependency_analysis(files)

    assert len(cycles) == 1
    assert set(cycles[0]) == {"a.py", "b.py"}


def test_build_mermaid_diagram_formats_edges() -> None:
    """Generates clean Mermaid flowchart syntax from directed dependency edges."""
    diagram = build_mermaid_diagram(
        [DependencyEdge("app/main.py", "app/auth.py", "app.auth")]
    )

    assert diagram.startswith("flowchart LR")
    assert 'n0["app/main.py"] --> n1["app/auth.py"]' in diagram
    assert "No internal module imports detected" in build_mermaid_diagram([])
