"""Automated tests for the synthetic dataset (Stage 2)."""
import sys

import pandas as pd
import pytest

from src import config
from src.constants import DEFAULT_CATEGORIES, PRIORITY_LEVELS
from src.dataset_quality import coverage_counts, load_dataset, run_checks

# data/ is not a package, so make generate_dataset importable for these tests.
sys.path.insert(0, str(config.DATA_DIR))
import generate_dataset  # noqa: E402

CSV_PATH = config.DATA_DIR / "emails.csv"


@pytest.fixture(scope="module")
def df():
    assert CSV_PATH.exists(), "Run: python data/generate_dataset.py"
    return load_dataset(CSV_PATH)


# ---------- the committed dataset ----------

def test_dataset_passes_all_quality_checks(df):
    assert run_checks(df) == []


def test_has_at_least_100_emails(df):
    assert len(df) >= 100


def test_all_nine_categories_present(df):
    assert set(df["true_category"]) == set(DEFAULT_CATEGORIES)


def test_all_four_priorities_present(df):
    assert set(df["true_priority"]) == set(PRIORITY_LEVELS)


def test_required_columns_exist(df):
    for col in ("email_id", "sender", "subject", "body", "true_category",
                "true_priority", "needs_reply", "is_ambiguous"):
        assert col in df.columns


def test_ids_are_unique_and_sequential(df):
    assert df["email_id"].is_unique
    assert df["email_id"].iloc[0] == "EM001"
    assert df["email_id"].iloc[-1] == f"EM{len(df):03d}"


def test_variety_requirements_met(df):
    cov = coverage_counts(df)
    assert cov["long (>= 150 words)"] >= 8
    assert cov["simple (<= 30 words)"] >= 20
    assert cov["ambiguous"] >= 10
    assert cov["urgent"] >= 8
    assert cov["spam / suspicious"] >= 10
    assert cov["no reply needed"] >= 20


def test_no_real_email_domains(df):
    text = " ".join(df["sender"] + " " + df["body"])
    assert "gmail.com" not in text and "yahoo.com" not in text and "outlook.com" not in text


# ---------- reproducibility ----------

def test_generation_is_deterministic():
    a = generate_dataset.build_dataframe()
    b = generate_dataset.build_dataframe()
    pd.testing.assert_frame_equal(a, b)


def test_csv_on_disk_matches_generator(df):
    fresh = generate_dataset.build_dataframe()
    fresh["needs_reply"] = fresh["needs_reply"].astype(bool)
    fresh["is_ambiguous"] = fresh["is_ambiguous"].astype(bool)
    pd.testing.assert_frame_equal(df.reset_index(drop=True), fresh.reset_index(drop=True))


# ---------- the checker itself must catch problems ----------

def _broken(df, changes):
    bad = df.copy()
    for (row, col), value in changes.items():
        bad.loc[row, col] = value
    return bad


def test_checker_detects_invalid_category(df):
    bad = _broken(df, {(0, "true_category"): "Newsletters"})
    assert any("Invalid true_category" in p for p in run_checks(bad))


def test_checker_detects_duplicate_body(df):
    bad = df.copy()
    bad.loc[1, "body"] = bad.loc[0, "body"]
    problems = run_checks(bad)
    assert any("Duplicate body" in p or "Near-duplicate" in p for p in problems)


def test_checker_detects_real_looking_domain(df):
    bad = _broken(df, {(0, "sender"): "Someone <someone@realcompany.com>"})
    assert any("not a reserved test domain" in p for p in run_checks(bad))


def test_checker_detects_too_few_emails(df):
    assert any("emails; at least" in p for p in run_checks(df.head(50)))


def test_checker_detects_bad_ambiguity_label(df):
    idx = df.index[df["is_ambiguous"] == True][0]  # noqa: E712
    bad = _broken(df, {(idx, "alt_category"): ""})
    assert any("alt_category" in p for p in run_checks(bad))


def test_checker_detects_spam_with_reply_flag(df):
    idx = df.index[df["true_category"] == "Spam / Suspicious"][0]
    bad = _broken(df, {(idx, "needs_reply"): True})
    assert any("spam should not need a reply" in p for p in run_checks(bad))
