"""Upgrading a Stage 3/4 (schema v1) database to v2 must keep every row."""
import json
import sqlite3

from src import database
from src.database import Database
from src.repositories import Repositories


def make_v1_database(path):
    conn = sqlite3.connect(path)
    conn.executescript(database.SCHEMA_V1)
    conn.execute("PRAGMA user_version = 1")
    conn.execute("INSERT INTO emails (email_id, sender, subject, body, received_at, tags, imported_at) "
                 "VALUES ('EM001','a@b.example','S','B','2026-11-02 09:00','','2026-11-02T09:00:00')")
    conn.execute("INSERT INTO analyses (email_id, category, priority, urgency_score, sentiment, summary, "
                 "needs_reply, confidence, reason, provider, model, created_at) "
                 "VALUES ('EM001','Academic','High',70,'Neutral','old summary',1,0.8,'old reason','mock','m1','2026-11-02T09:00:00')")
    conn.commit()
    conn.close()


def test_v1_database_upgrades_to_current_version_and_keeps_data(tmp_path):
    path = tmp_path / "old.db"
    make_v1_database(path)
    repos = Repositories.open(path)
    assert Database(path).schema_version() == max(v for v, _ in database.MIGRATIONS) >= 2
    old = repos.analyses.get_latest("EM001")
    assert old.summary == "old summary" and old.category == "Academic" and old.needs_reply is True
    assert old.intent == "" and old.urgency_reason == "" and old.review_reasons == [] and old.prompt_version == ""
    assert repos.emails.count() == 1


def test_old_rows_do_not_block_new_analyses_with_a_prompt_version(tmp_path):
    from src.analyzer import EmailAnalyzer
    from tests.analysis_helpers import ScriptedProvider, good_reply
    path = tmp_path / "old.db"
    make_v1_database(path)
    repos = Repositories.open(path)
    outcome = EmailAnalyzer(repos, ScriptedProvider([good_reply()], model="m1")).analyze_email("EM001")
    assert outcome.status == "created"                           # old row has prompt_version '' so it is not a duplicate
    assert len(repos.analyses.list_for_email("EM001")) == 2


def test_upgrade_is_idempotent(tmp_path):
    path = tmp_path / "old.db"
    make_v1_database(path)
    Repositories.open(path)
    Repositories.open(path)
    assert Repositories.open(path).analyses.count() == 1


def test_new_columns_and_index_exist(repos):
    with repos.db.connect() as conn:
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(analyses)")}
        idx = {r["name"] for r in conn.execute("PRAGMA index_list(analyses)")}
    assert {"intent", "urgency_reason", "review_reasons", "prompt_version"} <= cols
    assert "idx_analyses_dedupe" in idx
