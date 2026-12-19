import pytest

from app.services import ast_parser
from app.services.ast_parser import ParsedSymbol, analyze_source_file, extract_symbols


def test_extract_python_classes_methods_and_decorated_functions() -> None:
    """Extracts Python classes, methods, standalone functions, and decorator spans."""
    source = (
        "class AuthService:\n"
        "    def login(self, email: str) -> bool:\n"
        "        return True\n"
        "\n"
        "@decorator\n"
        "def helper() -> int:\n"
        "    return 42\n"
    )

    symbols = extract_symbols(source, "python")

    assert symbols == [
        ParsedSymbol("AuthService", "class", 1, 3),
        ParsedSymbol("login", "method", 2, 3),
        ParsedSymbol("helper", "function", 5, 7),
    ]


def test_extract_javascript_functions_arrows_and_classes() -> None:
    """Extracts JS function declarations, arrow functions, classes, and methods."""
    source = (
        "function greet(name) {\n"
        "  return name;\n"
        "}\n"
        "const add = (a, b) => a + b;\n"
        "class Repo {\n"
        "  fetch() { return []; }\n"
        "}\n"
    )

    symbols = extract_symbols(source, "javascript")

    assert symbols == [
        ParsedSymbol("greet", "function", 1, 3),
        ParsedSymbol("add", "function", 4, 4),
        ParsedSymbol("Repo", "class", 5, 7),
        ParsedSymbol("fetch", "method", 6, 6),
    ]


def test_extract_tsx_interfaces_types_and_components() -> None:
    """Extracts TypeScript interfaces, type aliases, and JSX components."""
    source = (
        "interface Props {\n"
        "  title: string;\n"
        "}\n"
        "type Status = 'ok' | 'err';\n"
        "export function Card({ title }: Props) {\n"
        "  return <div>{title}</div>;\n"
        "}\n"
    )

    symbols = extract_symbols(source, "tsx")

    assert symbols == [
        ParsedSymbol("Props", "interface", 1, 3),
        ParsedSymbol("Status", "type", 4, 4),
        ParsedSymbol("Card", "function", 5, 7),
    ]


def test_unsupported_or_empty_returns_empty_list() -> None:
    """Gracefully returns [] for empty code or unsupported languages."""
    assert extract_symbols("", "python") == []
    assert extract_symbols("# Markdown", "markdown") == []


def test_analyze_source_file_parses_once_for_symbols_imports_and_branches(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Extracts symbols, imports, and branch count in a single parse_tree call."""
    parse_calls = 0
    real_parse_tree = ast_parser.parse_tree

    def spy_parse_tree(content: str, language: str):
        nonlocal parse_calls
        parse_calls += 1
        return real_parse_tree(content, language)

    monkeypatch.setattr(ast_parser, "parse_tree", spy_parse_tree)

    py_src = (
        "import os\n"
        "from app.auth import verify\n\n"
        "def run(x):\n"
        "    if x > 0 and verify(x):\n"
        "        return True\n"
        "    return False\n"
    )
    analysis = analyze_source_file(py_src, "python")

    assert parse_calls == 1
    assert analysis.imports == ["os", "app.auth"]
    assert analysis.branch_count == 2
    assert analysis.symbols == [ParsedSymbol("run", "function", 4, 7)]
    assert any(c.caller_name == "run" and c.callee_name == "verify" for c in analysis.calls)

    tsx_src = (
        "import { ChatPanel } from './ChatPanel'\n"
        "export function Explorer() {\n"
        "  helper()\n"
        "  return <div><ChatPanel /></div>\n"
        "}\n"
    )
    tsx_analysis = analyze_source_file(tsx_src, "tsx")
    tsx_callees = {(c.caller_name, c.callee_name) for c in tsx_analysis.calls}
    assert ("Explorer", "helper") in tsx_callees
    assert ("Explorer", "ChatPanel") in tsx_callees
