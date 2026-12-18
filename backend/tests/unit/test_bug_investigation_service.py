import uuid

from app.models.code_file import CodeFile
from app.services.bug_investigation_service import (
    LLMBugInvestigationOutput,
    LLMSuspectLocation,
    extract_traceback_clues,
    match_clues_to_files,
    verify_suspect_locations,
)


def test_extract_traceback_clues_handles_python_and_js_frames() -> None:
    """Extracts file paths and line numbers from Python tracebacks and JS stack frames."""
    trace = (
        'Traceback (most recent call last):\n'
        '  File "/workspace/backend/app/api/chat.py", line 42, in send_message\n'
        '    return run()\n'
        '  at CodeExplorer (frontend/src/components/CodeExplorer.tsx:118:12)\n'
    )
    clues = extract_traceback_clues(trace, hint_file_path="app/services/rag_service.py")

    pairs = [(c.raw_path, c.line_number) for c in clues]
    assert ("app/services/rag_service.py", None) in pairs
    assert ("/workspace/backend/app/api/chat.py", 42) in pairs
    assert ("frontend/src/components/CodeExplorer.tsx", 118) in pairs


def test_match_clues_to_files_resolves_host_prefixed_paths() -> None:
    """Resolves absolute container/host paths back to repository-relative CodeFiles."""
    f_chat = CodeFile(
        id=uuid.uuid4(),
        repo_id=uuid.uuid4(),
        path="app/api/chat.py",
        language="python",
        loc=60,
        content="pass\n",
    )
    clues = extract_traceback_clues('  File "/opt/render/app/api/chat.py", line 17, in fn')
    matched = match_clues_to_files(clues, [f_chat])

    assert len(matched) == 1
    assert matched[0][0].path == "app/api/chat.py"
    assert matched[0][1] == 17


def test_verify_suspect_locations_drops_nonexistent_files_and_bad_lines() -> None:
    """Drops hallucinated file paths/lines and clamps valid suspect spans."""
    f_engine = CodeFile(
        id=uuid.uuid4(),
        repo_id=uuid.uuid4(),
        path="app/engine.py",
        language="python",
        loc=12,
        content="pass\n" * 12,
    )
    raw = LLMBugInvestigationOutput(
        likely_root_cause="Division by zero when count is 0.",
        confidence="high",
        suspect_locations=[
            LLMSuspectLocation(
                file_path="app/ghost.py",
                start_line=1,
                end_line=3,
                reason="Hallucinated file",
            ),
            LLMSuspectLocation(
                file_path="app/engine.py",
                start_line=99,
                end_line=105,
                reason="Line out of range",
            ),
            LLMSuspectLocation(
                file_path="app/engine.py",
                start_line=4,
                end_line=50,
                reason="Unchecked denominator",
            ),
        ],
        investigation_steps=["Check input divisor", ""],
        suggested_fix="Guard against count == 0.",
    )

    verified = verify_suspect_locations(raw, {"app/engine.py": f_engine})

    assert verified.confidence == "high"
    assert verified.investigation_steps == ["Check input divisor"]
    assert len(verified.suspect_locations) == 1
    loc = verified.suspect_locations[0]
    assert loc.file_id == str(f_engine.id)
    assert loc.file_path == "app/engine.py"
    assert loc.start_line == 4
    assert loc.end_line == 12
