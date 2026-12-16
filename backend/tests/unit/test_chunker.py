from app.services.ast_parser import ParsedSymbol
from app.services.chunker import chunk_source_file


def test_chunk_source_file_captures_module_gaps_and_functions() -> None:
    """Captures top-level module code alongside AST function chunks."""
    source = (
        "import os\n"
        "APP_NAME = 'DevMind'\n"
        "\n"
        "def greet():\n"
        "    return APP_NAME\n"
    )
    symbols = [ParsedSymbol("greet", "function", 4, 5)]

    chunks = chunk_source_file("app/main.py", "python", source, symbols)

    assert [(c.chunk_type, c.symbol_name, c.start_line, c.end_line) for c in chunks] == [
        ("module", None, 1, 3),
        ("function", "greet", 4, 5),
    ]
    assert "// File: app/main.py | Language: python | function greet (lines 4-5)" in chunks[1].content


def test_chunk_source_file_avoids_nested_duplication() -> None:
    """Keeps class header + methods and drops redundant nested helpers."""
    source = (
        "class Value:\n"
        "    '''Scalar value'''\n"
        "    def __add__(self, other):\n"
        "        def _backward():\n"
        "            return 1\n"
        "        return _backward()\n"
        "    def relu(self):\n"
        "        return 0\n"
    )
    symbols = [
        ParsedSymbol("Value", "class", 1, 8),
        ParsedSymbol("__add__", "method", 3, 6),
        ParsedSymbol("_backward", "function", 4, 5),
        ParsedSymbol("relu", "method", 7, 8),
    ]

    chunks = chunk_source_file("engine.py", "python", source, symbols)

    assert [(c.chunk_type, c.symbol_name, c.start_line, c.end_line) for c in chunks] == [
        ("class_header", "Value", 1, 2),
        ("method", "__add__", 3, 6),
        ("method", "relu", 7, 8),
    ]


def test_chunk_source_file_splits_long_functions_with_overlap() -> None:
    """Oversized functions split into overlapping windows that retain context headers."""
    lines = ["def big_fn():"] + [f"    x_{i} = {i}" for i in range(1, 20)]
    source = "\n".join(lines) + "\n"
    symbols = [ParsedSymbol("big_fn", "function", 1, 20)]

    chunks = chunk_source_file(
        "big.py",
        "python",
        source,
        symbols,
        max_lines=10,
        overlap=3,
    )

    assert [(c.start_line, c.end_line) for c in chunks] == [
        (1, 10),
        (8, 17),
        (15, 20),
    ]
    assert all("function big_fn" in c.content for c in chunks)


def test_chunk_source_file_handles_no_symbols_and_empty_text() -> None:
    """Falls back to module chunking when AST symbols are absent and handles empty files."""
    assert chunk_source_file("empty.py", "python", "", []) == []

    chunks = chunk_source_file("config.py", "python", "PORT = 8000\nDEBUG = True\n", [])
    assert len(chunks) == 1
    assert chunks[0].chunk_type == "module"
    assert chunks[0].start_line == 1
    assert chunks[0].end_line == 2
