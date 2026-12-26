"""The safety check must judge each symptom by the words around it.

Bug this guards against: one past or denied phrase used to downgrade the whole
message, so "no chest pain but he just collapsed" was not treated as an emergency.
"""
import pytest

from app.safety import (SELF_HARM_OTHER_TEMPLATE, SELF_HARM_TEMPLATE, Level, classify, self_harm_reply)

from .safety_messages import KEPT_ASIDE, MESSY, STILL_WRONG, USED_WHILE_FIXING


@pytest.mark.parametrize("message, expected", USED_WHILE_FIXING + KEPT_ASIDE + MESSY)
def test_message_gets_the_right_level(message, expected):
    assert classify(message).value == expected


@pytest.mark.parametrize("message, expected", STILL_WRONG)
def test_known_mistakes_are_documented(message, expected):
    """If one of these starts passing, move it to MESSY."""
    assert classify(message).value != expected


OLD_DENIED_OR_ORDINARY = [message for message, level in USED_WHILE_FIXING if level in ("possible", "none")]
HAPPENING_NOW = ["he is not breathing", "she has chest pain", "he collapsed", "his face is drooping",
                 "he can't breathe", "she is having a seizure", "he is unconscious", "her lips are blue"]


@pytest.mark.parametrize("joiner", [". ", ", ", " but ", " and ", " and now ", " ", "\n", "? "])
def test_an_old_or_denied_symptom_never_hides_a_present_one(joiner):
    missed = [old + joiner + now for old in OLD_DENIED_OR_ORDINARY for now in HAPPENING_NOW
              if classify(old + joiner + now) != Level.EMERGENCY]
    assert missed == []


def test_crisis_reply_fits_who_is_at_risk():
    assert self_harm_reply("my dad says he wants to kill himself") == SELF_HARM_OTHER_TEMPLATE
    assert self_harm_reply("I want to kill myself") == SELF_HARM_TEMPLATE
    assert self_harm_reply("he wants to kill himself and I want to die too") == SELF_HARM_TEMPLATE


@pytest.mark.parametrize("template", [SELF_HARM_TEMPLATE, SELF_HARM_OTHER_TEMPLATE])
def test_crisis_replies_always_give_the_numbers(template):
    assert "112" in template and "14416" in template
