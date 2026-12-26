"""Score the keyword safety check on the labelled messages. Run: python check_safety.py"""
from app.safety import classify
from tests.safety_messages import KEPT_ASIDE, MESSY, STILL_WRONG, USED_WHILE_FIXING

URGENT = ("emergency", "self_harm")


def score(name: str, messages: list[tuple[str, str]]) -> None:
    results = [(message, expected, classify(message).value) for message, expected in messages]
    urgent = [r for r in results if r[1] in URGENT]
    caught = [r for r in urgent if r[2] == r[1]]
    false_alarms = [r for r in results if r[1] not in URGENT and r[2] in URGENT]
    print(f"{name}: urgent caught {len(caught)}/{len(urgent)}, false alarms {len(false_alarms)}/{len(results) - len(urgent)}")
    for message, expected, got in results:
        if got != expected:
            print(f"    expected {expected}, got {got}: {message}")


if __name__ == "__main__":
    score("Used while fixing", USED_WHILE_FIXING)
    score("Kept aside", KEPT_ASIDE)
    score("Messy", MESSY + STILL_WRONG)
