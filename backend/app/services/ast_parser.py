from dataclasses import dataclass

import tree_sitter_javascript as ts_javascript
import tree_sitter_python as ts_python
import tree_sitter_typescript as ts_typescript
from tree_sitter import Language, Node, Parser


@dataclass(frozen=True)
class ParsedSymbol:
    """Represents a class, function, method, or interface extracted from an AST."""

    name: str
    symbol_type: str
    start_line: int
    end_line: int


# Build Tree-sitter Language objects once at module load
_LANGUAGES: dict[str, Language] = {
    "python": Language(ts_python.language()),
    "javascript": Language(ts_javascript.language()),
    "typescript": Language(ts_typescript.language_typescript()),
    "tsx": Language(ts_typescript.language_tsx()),
}

_JS_TS_DIRECT_NODES: dict[str, str] = {
    "function_declaration": "function",
    "generator_function_declaration": "function",
    "class_declaration": "class",
    "method_definition": "method",
    "interface_declaration": "interface",
    "type_alias_declaration": "type",
}


def _node_text(node: Node | None) -> str:
    """Decode a Tree-sitter node's UTF-8 slice into a Python string."""
    if node is None or node.text is None:
        return ""
    return node.text.decode("utf-8", errors="replace")


def _line_span(node: Node) -> tuple[int, int]:
    """Convert Tree-sitter 0-based row points into 1-based inclusive line numbers."""
    start_node = (
        node.parent
        if node.parent is not None and node.parent.type == "decorated_definition"
        else node
    )
    return start_node.start_point.row + 1, node.end_point.row + 1


def _collect_python_symbols(
    node: Node,
    symbols: list[ParsedSymbol],
    in_class: bool = False,
) -> None:
    """Depth-first traversal collecting Python classes, functions, and methods."""
    next_in_class = in_class

    if node.type == "class_definition":
        name = _node_text(node.child_by_field_name("name"))
        if name:
            start_line, end_line = _line_span(node)
            symbols.append(ParsedSymbol(name, "class", start_line, end_line))
        next_in_class = True
    elif node.type == "function_definition":
        name = _node_text(node.child_by_field_name("name"))
        if name:
            symbol_type = "method" if in_class else "function"
            start_line, end_line = _line_span(node)
            symbols.append(ParsedSymbol(name, symbol_type, start_line, end_line))
        # Nested functions inside a method are local functions, not class methods
        next_in_class = False

    for child in node.children:
        _collect_python_symbols(child, symbols, in_class=next_in_class)


def _collect_js_ts_symbols(node: Node, symbols: list[ParsedSymbol]) -> None:
    """Depth-first traversal collecting JS/TS functions, classes, methods, and types."""
    if node.type in _JS_TS_DIRECT_NODES:
        name = _node_text(node.child_by_field_name("name"))
        if name:
            start_line, end_line = _line_span(node)
            symbols.append(
                ParsedSymbol(name, _JS_TS_DIRECT_NODES[node.type], start_line, end_line)
            )
    elif node.type == "variable_declarator":
        name_node = node.child_by_field_name("name")
        value_node = node.child_by_field_name("value")
        if (
            name_node is not None
            and name_node.type == "identifier"
            and value_node is not None
            and value_node.type in {"arrow_function", "function_expression"}
        ):
            name = _node_text(name_node)
            if name:
                start_line, end_line = _line_span(node)
                symbols.append(ParsedSymbol(name, "function", start_line, end_line))

    for child in node.children:
        _collect_js_ts_symbols(child, symbols)


def parse_tree(content: str, language: str) -> Node | None:
    """Parse source code with Tree-sitter and return the root AST Node."""
    lang_obj = _LANGUAGES.get(language)
    if lang_obj is None or not content.strip():
        return None

    parser = Parser(lang_obj)
    return parser.parse(content.encode("utf-8")).root_node


def extract_symbols(content: str, language: str) -> list[ParsedSymbol]:
    """Parse source code with Tree-sitter and return sorted code symbols."""
    root_node = parse_tree(content, language)
    if root_node is None:
        return []

    symbols: list[ParsedSymbol] = []
    if language == "python":
        _collect_python_symbols(root_node, symbols)
    else:
        _collect_js_ts_symbols(root_node, symbols)

    symbols.sort(key=lambda item: (item.start_line, item.end_line))
    return symbols
