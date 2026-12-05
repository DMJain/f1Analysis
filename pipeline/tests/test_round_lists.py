from f1pipeline import runs, storage


def test_older_attempts_leave_the_stopped_list_and_a_cancel_never_hides_a_rounds_results(tmp_path):
    db = tmp_path / "f1.sqlite3"
    storage.migrate(db)
    with storage.connect(db) as conn:
        conn.execute("PRAGMA foreign_keys = OFF")  # no calendar rows needed here
        for i, (rnd, version, status) in enumerate([(1, 1, "failed"), (1, 2, "needs_review"), (1, 3, "cancelled"), (2, 1, "failed")], 1):
            conn.execute("INSERT INTO runs (id, season, round, version, reason, status, doc_sha256, numbers_sha256, created_at, provider, model)"
                         " VALUES (?, 2021, ?, ?, 'new', ?, 'd', 'n', '2026-01-01', 'p', 'm')", (i, rnd, version, status))
    with storage.connect(db) as conn:
        assert [r["id"] for r in runs.snapshot(conn)["stopped"]] == [3, 4]
        assert [r["id"] for r in runs.list_runs(conn)] == [3, 2, 1, 4]
        assert {n: r["id"] for n, r in runs.latest_by_round(conn, 2021).items()} == {1: 2, 2: 4}
