from app.services.blast_radius_service import (
    BlastRadiusFileInput,
    compute_blast_radius,
)


def test_compute_blast_radius_traverses_direct_and_transitive_callers() -> None:
    """Runs BFS across reverse edges to classify hop distances and impacted tests."""
    files = [
        BlastRadiusFileInput("1", "app/db.py", "python", 40, 65.0),
        BlastRadiusFileInput("2", "app/auth_service.py", "python", 50, 35.0),
        BlastRadiusFileInput("3", "app/api_auth.py", "python", 30, 15.0),
        BlastRadiusFileInput("4", "app/unrelated.py", "python", 20, 5.0),
        BlastRadiusFileInput("5", "tests/test_api_auth.py", "python", 25, 0.0),
        BlastRadiusFileInput("6", "tests/test_db.py", "python", 20, 0.0),
    ]
    # api_auth -> auth_service -> db; test_api_auth -> api_auth
    edges = [
        ("app/auth_service.py", "app/db.py"),
        ("app/api_auth.py", "app/auth_service.py"),
        ("tests/test_api_auth.py", "app/api_auth.py"),
    ]

    report = compute_blast_radius(
        ["app/db.py", "app/new_migration.py"],
        files,
        edges,
    )

    assert report.changed_files == ["app/db.py"]
    assert report.unmatched_paths == ["app/new_migration.py"]

    # Direct callers (hop 1): auth_service
    assert [(f.path, f.hop_distance, f.via_path) for f in report.direct_impacted] == [
        ("app/auth_service.py", 1, "app/db.py")
    ]
    # Transitive callers (hop >= 2): api_auth (hop 2), test_api_auth (hop 3)
    assert [(f.path, f.hop_distance) for f in report.transitive_impacted] == [
        ("app/api_auth.py", 2),
        ("tests/test_api_auth.py", 3),
    ]
    # test_db matched by stem, test_api_auth reached via graph edge
    assert report.impacted_tests == ["tests/test_api_auth.py", "tests/test_db.py"]
    assert report.total_impacted_files == 3
    assert report.risk_level == "high"
    assert report.affected_hotspots[0].path == "app/db.py"


def test_compute_blast_radius_handles_cycles_without_infinite_loop() -> None:
    """Terminates cleanly when changed files sit inside a dependency cycle."""
    files = [
        BlastRadiusFileInput("1", "app/a.py", "python", 10, 10.0),
        BlastRadiusFileInput("2", "app/b.py", "python", 10, 10.0),
        BlastRadiusFileInput("3", "app/c.py", "python", 10, 10.0),
    ]
    # a <-> b cycle, c imports b
    edges = [
        ("app/a.py", "app/b.py"),
        ("app/b.py", "app/a.py"),
        ("app/c.py", "app/b.py"),
    ]

    report = compute_blast_radius(["app/a.py"], files, edges)

    assert [f.path for f in report.direct_impacted] == ["app/b.py"]
    assert [f.path for f in report.transitive_impacted] == ["app/c.py"]
    assert report.total_impacted_files == 2
