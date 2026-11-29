import pytest

from src.draft_checks import (MAX_DRAFT_CHARS, blocking_flags, clean_model_text, find_placeholders, hard_problems,
                              placeholder_flag, unverified_flag, unverified_items)

SOURCE = ("Prof. Nair <nair@riverton-tech.example>\nAssignment 3 reminder\n"
          "Assignment 3 is due on 3 December at 5 PM. See https://portal.riverton-tech.example/a3 or write to ta@riverton-tech.example.")
OK = "Dear Prof. Nair, thank you for the reminder about the assignment."


def test_clean_model_text_removes_fences_and_subject_line():
    assert clean_model_text("```text\nHello there\n```") == "Hello there"
    assert clean_model_text("Subject: Re: hi\n\nHello there") == "Hello there"
    assert clean_model_text("  Hello  ") == "Hello"
    assert clean_model_text(None) == ""


def test_placeholders_are_found_once_in_order():
    text = "Hi [YOUR NAME], call [PHONE_1] or [PHONE_1]. [CONFIRM DATE] [1] [see below] [x]"
    assert find_placeholders(text) == ["YOUR NAME", "PHONE_1", "CONFIRM DATE"]


def test_good_text_has_no_hard_problems():
    assert hard_problems(OK, SOURCE) == []


@pytest.mark.parametrize("text", ["", "ok", "x" * (MAX_DRAFT_CHARS + 1)])
def test_length_problems(text):
    assert hard_problems(text, SOURCE)


@pytest.mark.parametrize("claim", [
    "I have attached the report.", "I've attached my notes.", "Please find attached my CV.", "Please find the enclosed form.",
    "Attached is the signed copy.", "I'm attaching the screenshots.", "I am attaching the file.",
])
def test_attachment_claims_are_rejected(claim):
    assert any("attach" in p for p in hard_problems(f"Dear Prof, {claim} Regards", SOURCE))


@pytest.mark.parametrize("fine", ["Thank you for the attached schedule.", "Could you resend the attachment?",
                                  "I could not open the attached file."])
def test_mentioning_the_senders_attachment_is_fine(fine):
    assert hard_problems(f"Dear Prof, {fine} Regards", SOURCE) == []


def test_new_links_and_addresses_are_rejected_but_known_ones_pass():
    assert any("link" in p for p in hard_problems("Dear Prof, see https://evil.example/pay now.", SOURCE))
    assert any("email address" in p for p in hard_problems("Dear Prof, mail me at me@gmail.example please.", SOURCE))
    assert hard_problems("Dear Prof, I opened https://portal.riverton-tech.example/a3 and will write to ta@riverton-tech.example.", SOURCE) == []


def test_unverified_numbers_and_dates():
    assert unverified_items("I can meet on 7 January at 4 PM.", SOURCE) == ["7", "4", "January"]
    assert unverified_items("I will submit by 3 December, 5 PM.", SOURCE) == []


def test_unverified_ignores_placeholders_list_markers_and_the_word_may():
    text = "Call [PHONE_1] or [ACCOUNT_2].\n1. First point\n2) Second point\nI may reply later."
    assert unverified_items(text, SOURCE) == []


def test_weekday_not_in_source_is_flagged():
    assert unverified_items("See you on Friday.", SOURCE) == ["Friday"]
    assert unverified_items("See you on Friday.", SOURCE + " friday") == []


def test_flag_builders_and_blocking_flags():
    flags = placeholder_flag(["A", "B"]) + unverified_flag(["7"]) + ["no_analysis"]
    assert flags == ["placeholders:A,B", "unverified:7", "no_analysis"]
    assert blocking_flags(flags) == ["placeholders:A,B", "unverified:7"]
    assert placeholder_flag([]) == [] and unverified_flag([]) == []
