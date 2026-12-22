"""An old database (created before the V1 columns existed) must upgrade in place."""
import sqlite3

from sqlalchemy import create_engine, text


def test_ensure_schema_upgrades_an_old_database(tmp_path, monkeypatch):
    path = tmp_path / "old.db"
    con = sqlite3.connect(path)
    con.executescript("""
        CREATE TABLE jobs (id INTEGER PRIMARY KEY, title VARCHAR(200));
        CREATE TABLE applications (id INTEGER PRIMARY KEY, job_id INTEGER);
        CREATE TABLE interview_sessions (id INTEGER PRIMARY KEY, token VARCHAR(64));
        CREATE TABLE interview_turns (id INTEGER PRIMARY KEY, session_id INTEGER);
        INSERT INTO jobs VALUES (1, 'Old job');
        INSERT INTO interview_turns VALUES (1, 1);
    """)
    con.commit()
    con.close()

    import app.main as main
    eng = create_engine(f"sqlite:///{path}")
    monkeypatch.setattr(main, "engine", eng)
    main._ensure_schema()
    main._ensure_schema()  # running twice is harmless

    with eng.connect() as c:
        job = c.execute(text("SELECT proctoring_level, verification_questions FROM jobs")).one()
        turn = c.execute(text("SELECT kind, claim FROM interview_turns")).one()
        cols = {r[1] for r in c.execute(text("PRAGMA table_info(applications)"))}
    assert tuple(job) == ("standard", 2)
    assert tuple(turn) == ("skill", "")
    assert {"screening_checks", "pipeline", "processing_run_id"} <= cols
