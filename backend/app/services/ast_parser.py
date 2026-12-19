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


@dataclass(frozen=True)
class ParsedFileAnalysis:
    """Combined AST extraction bundle produced in a single Tree-sitter parse."""

    symbols: list[ParsedSymbol]
    imports: list[str]
    branch_count: int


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

_PYTHON_BRANCH_NODES = frozenset({
    "if_statement",
    "elif_clause",
    "for_statement",
    "while_statement",
    "except_clause",
    "conditional_expression",
    "boolean_operator",
    "case_clause",
})

_JS_TS_BRANCH_NODES = frozenset({
    "if_statement",
    "for_statement",
    "for_in_statement",
    "while_statement",
    "do_statement",
    "catch_clause",
    "ternary_expression",
    "switch_case",
})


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


def _walk_python_ast(root_node: Node) -> ParsedFileAnalysis:
    """Collect symbols, imports, and branch counts in one Python AST traversal."""
    symbols: list[ParsedSymbol] = []
    imports: list[str] = []
    seen_imports: set[str] = set()
    branch_count = 0

    def add_import(name: str) -> None:
        cleaned = name.strip().strip("\"'")
        if cleaned and cleaned not in seen_imports:
            seen_imports.add(cleaned)
            imports.append(cleaned)

    stack: list[tuple[Node, bool]] = [(root_node, False)]
    while stack:
        node, in_class = stack.pop()
        next_in_class = in_class
        node_type = node.type

        if node_type in _PYTHON_BRANCH_NODES:
            branch_count += 1

        if node_type == "class_definition":
            name = _node_text(node.child_by_field_name("name"))
            if name:
                start_line, end_line = _line_span(node)
                symbols.append(ParsedSymbol(name, "class", start_line, end_line))
            next_in_class = True
        elif node_type == "function_definition":
            name = _node_text(node.child_by_field_name("name"))
            if name:
                symbol_type = "method" if in_class else "function"
                start_line, end_line = _line_span(node)
                symbols.append(ParsedSymbol(name, symbol_type, start_line, end_line))
            next_in_class = False
        elif node_type == "import_statement":
            for child in node.children:
                if child.type == "dotted_name":
                    add_import(_node_text(child))
                elif child.type == "aliased_import":
                    add_import(_node_text(child.child_by_field_name("name")))
        elif node_type == "import_from_statement":
            mod_node = node.child_by_field_name("module_name")
            if mod_node is not None:
                add_import(_node_text(mod_node))
            else:
                for child in node.children:
                    if child.type == "relative_import":
                        add_import(_node_text(child))
                        break

        # Push children in reverse order so DFS visits them left-to-right
        for child in reversed(node.children):
            stack.append((child, next_in_class))

    symbols.sort(key=lambda item: (item.start_line, item.end_line))
    return ParsedFileAnalysis(
        symbols=symbols,
        imports=imports,
        branch_count=branch_count,
    )


def _walk_js_ts_ast(root_node: Node) -> ParsedFileAnalysis:
    """Collect symbols, imports, and branch counts in one JS/TS/TSX AST traversal."""
    symbols: list[ParsedSymbol] = []
    imports: list[str] = []
    seen_imports: set[str] = set()
    branch_count = 0

    def add_import(name: str) -> None:
        cleaned = name.strip().strip("\"'")
        if cleaned and cleaned not in seen_imports:
            seen_imports.add(cleaned)
            imports.append(cleaned)

    stack: list[Node] = [root_node]
    while stack:
        node = stack.pop()
        node_type = node.type

        if node_type in _JS_TS_BRANCH_NODES:
            branch_count += 1
        elif node_type == "binary_expression":
            op_text = _node_text(node.child_by_field_name("operator"))
            if op_text in {"&&", "||", "??"}:
                branch_count += 1

        if node_type in _JS_TS_DIRECT_NODES:
            name = _node_text(node.child_by_field_name("name"))
            if name:
                start_line, end_line = _line_span(node)
                symbols.append(
                    ParsedSymbol(name, _JS_TS_DIRECT_NODES[node_type], start_line, end_line)
                )
        elif node_type == "variable_declarator":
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
        elif node_type in {"import_statement", "export_statement"}:
            source_node = node.child_by_field_name("source")
            if source_node is not None:
                add_import(_node_text(source_node))
        elif node_type == "call_expression":
            fn_node = node.child_by_field_name("function")
            args_node = node.child_by_field_name("arguments")
            if _node_text(fn_node) == "require" and args_node is not None:
                for arg in args_node.named_children:
                    if arg.type == "string":
                        add_import(_node_text(arg))
                        break

        for child in reversed(node.children):
            stack.append(child)

    symbols.sort(key=lambda item: (item.start_line, item.end_line))
    return ParsedFileAnalysis(
        symbols=symbols,
        imports=imports,
        branch_count=branch_count,
    )


def parse_tree(content: str, language: str) -> Node | None:
    """Parse source code with Tree-sitter and return the root AST Node."""
    lang_obj = _LANGUAGES.get(language)
    if lang_obj is None or not content.strip():
        return None

    parser = Parser(lang_obj)
    return parser.parse(content.encode("utf-8")).root_node


def analyze_source_file(content: str, language: str) -> ParsedFileAnalysis:
    """Parse a file once with Tree-sitter and extract symbols, imports, and branches."""
    root_node = parse_tree(content, language)
    if root_node is None:
        return ParsedFileAnalysis(symbols=[], imports=[], branch_count=0)

    if language == "python":
        return _walk_python_ast(root_node)
    return _walk_js_ts_ast(root_node)


def extract_symbols(content: str, language: str) -> list[ParsedSymbol]:
    """Parse source code with Tree-sitter and return sorted code symbols."""
    return analyze_source_file(content, language).symbols
