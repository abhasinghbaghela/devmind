from dataclasses import dataclass

from app.services.ast_parser import ParsedSymbol

MAX_CHUNK_LINES = 80
OVERLAP_LINES = 15


@dataclass(frozen=True)
class CodeChunkData:
    """AST-aligned code slice ready to be embedded and stored in PostgreSQL."""

    file_path: str
    language: str
    symbol_name: str | None
    chunk_type: str
    start_line: int
    end_line: int
    content: str


def _format_chunk_content(
    file_path: str,
    language: str,
    symbol_name: str | None,
    chunk_type: str,
    start_line: int,
    end_line: int,
    lines: list[str],
) -> str:
    """Prefix code lines with file, symbol, and line metadata for better embeddings."""
    label = f"{chunk_type} {symbol_name}" if symbol_name else chunk_type
    header = (
        f"// File: {file_path} | Language: {language} | "
        f"{label} (lines {start_line}-{end_line})"
    )
    snippet = "\n".join(lines[start_line - 1 : end_line])
    return f"{header}\n{snippet}"


def _split_line_range(
    file_path: str,
    language: str,
    symbol_name: str | None,
    chunk_type: str,
    start_line: int,
    end_line: int,
    lines: list[str],
    max_lines: int = MAX_CHUNK_LINES,
    overlap: int = OVERLAP_LINES,
) -> list[CodeChunkData]:
    """Emit one chunk if within max_lines, otherwise split with overlapping windows."""
    total = end_line - start_line + 1
    if total <= max_lines:
        return [
            CodeChunkData(
                file_path=file_path,
                language=language,
                symbol_name=symbol_name,
                chunk_type=chunk_type,
                start_line=start_line,
                end_line=end_line,
                content=_format_chunk_content(
                    file_path,
                    language,
                    symbol_name,
                    chunk_type,
                    start_line,
                    end_line,
                    lines,
                ),
            )
        ]

    chunks: list[CodeChunkData] = []
    step = max(1, max_lines - overlap)
    cursor = start_line

    while cursor <= end_line:
        window_end = min(end_line, cursor + max_lines - 1)
        chunks.append(
            CodeChunkData(
                file_path=file_path,
                language=language,
                symbol_name=symbol_name,
                chunk_type=chunk_type,
                start_line=cursor,
                end_line=window_end,
                content=_format_chunk_content(
                    file_path,
                    language,
                    symbol_name,
                    chunk_type,
                    cursor,
                    window_end,
                    lines,
                ),
            )
        )
        if window_end == end_line:
            break
        cursor += step

    return chunks


def _select_non_overlapping_symbols(symbols: list[ParsedSymbol]) -> list[ParsedSymbol]:
    """Filter redundant nested helpers while preserving class headers and methods."""
    classes = [s for s in symbols if s.symbol_type == "class"]
    non_classes = [s for s in symbols if s.symbol_type != "class"]

    # Drop nested functions/arrows strictly inside another non-class symbol
    primary_non_classes: list[ParsedSymbol] = []
    for sym in non_classes:
        contained_in_parent = any(
            other is not sym
            and other.start_line <= sym.start_line
            and sym.end_line <= other.end_line
            for other in non_classes
        )
        if not contained_in_parent:
            primary_non_classes.append(sym)

    selected: list[ParsedSymbol] = list(primary_non_classes)

    for cls in classes:
        inner_symbols = [
            s
            for s in primary_non_classes
            if cls.start_line < s.start_line and s.end_line <= cls.end_line
        ]
        if not inner_symbols:
            selected.append(cls)
        else:
            # Keep only the class header up to the line before its first method
            first_inner_start = min(s.start_line for s in inner_symbols)
            header_end = max(cls.start_line, first_inner_start - 1)
            selected.append(
                ParsedSymbol(
                    name=cls.name,
                    symbol_type="class_header",
                    start_line=cls.start_line,
                    end_line=header_end,
                )
            )

    selected.sort(key=lambda item: (item.start_line, item.end_line))
    return selected


def chunk_source_file(
    file_path: str,
    language: str,
    content: str,
    symbols: list[ParsedSymbol],
    max_lines: int = MAX_CHUNK_LINES,
    overlap: int = OVERLAP_LINES,
) -> list[CodeChunkData]:
    """Break a source file into AST-aware chunks (or module windows as fallback)."""
    lines = content.splitlines()
    if not lines:
        return []

    total_lines = len(lines)
    if not symbols:
        return _split_line_range(
            file_path=file_path,
            language=language,
            symbol_name=None,
            chunk_type="module",
            start_line=1,
            end_line=total_lines,
            lines=lines,
            max_lines=max_lines,
            overlap=overlap,
        )

    selected = _select_non_overlapping_symbols(symbols)
    chunks: list[CodeChunkData] = []
    cursor = 1

    for sym in selected:
        safe_start = max(1, sym.start_line)
        safe_end = min(total_lines, sym.end_line)
        if safe_start > safe_end:
            continue

        # Index meaningful module-level code before this symbol (e.g., CORS / router wiring)
        if safe_start > cursor:
            gap_lines = lines[cursor - 1 : safe_start - 1]
            if any(line.strip() for line in gap_lines):
                chunks.extend(
                    _split_line_range(
                        file_path=file_path,
                        language=language,
                        symbol_name=None,
                        chunk_type="module",
                        start_line=cursor,
                        end_line=safe_start - 1,
                        lines=lines,
                        max_lines=max_lines,
                        overlap=overlap,
                    )
                )

        chunks.extend(
            _split_line_range(
                file_path=file_path,
                language=language,
                symbol_name=sym.name,
                chunk_type=sym.symbol_type,
                start_line=safe_start,
                end_line=safe_end,
                lines=lines,
                max_lines=max_lines,
                overlap=overlap,
            )
        )
        cursor = max(cursor, safe_end + 1)

    if cursor <= total_lines and any(line.strip() for line in lines[cursor - 1 : total_lines]):
        chunks.extend(
            _split_line_range(
                file_path=file_path,
                language=language,
                symbol_name=None,
                chunk_type="module",
                start_line=cursor,
                end_line=total_lines,
                lines=lines,
                max_lines=max_lines,
                overlap=overlap,
            )
        )

    return chunks
