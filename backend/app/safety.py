"""Deterministic safety layer. Runs on every message BEFORE the LLM is called.

Plain Python pattern matching, no AI. That means:
  + it gives the same answer every time and can be unit-tested exactly
  + it still works if the LLM provider is down
  - it misses paraphrases that aren't in the lists (false negatives)
  - it fires on words used in a harmless context (false positives)
  - it only understands English
The LLM can raise a second, independent flag (tool: flag_urgent_symptoms) to
catch some of what these lists miss. Neither layer is clinically validated.

Three levels for physical symptoms, plus self-harm:
  EMERGENCY  - urgent symptoms that appear to be happening now -> stop, fixed template
  POSSIBLE   - urgent symptom words, but ONLY described as past or denied ->
               add a fixed "if this is happening now" line, then carry on
  NONE       - nothing matched

How past and denied symptoms are handled: every symptom is judged by the words
around it, not by the whole message, and one present symptom is enough for
EMERGENCY. So "no chest pain but he just collapsed" is an emergency: "no" belongs
to the chest pain, not to the collapse.
"""
import re
from enum import Enum


class Level(str, Enum):
    SELF_HARM = "self_harm"
    EMERGENCY = "emergency"
    POSSIBLE = "possible"
    NONE = "none"


SELF_HARM_PATTERNS = [
    r"\bkill(ing)? my ?self\b",
    r"\bend(ing)? my life\b",
    r"\bwant to die\b",
    r"\b(don'?t|do not) want to (live|be alive)\b",
    r"\bhurt(ing)? myself\b",
    r"\bno reason to live\b",
    r"\bbetter off dead\b",
]
# These don't say who is at risk.
SELF_HARM_WORDS = [r"\bsuicid(e|al)\b", r"\bself[- ]?harm\b"]

# The person typing is usually a relative, so the same risk is often described about
# someone else. "He hurt himself" alone is not here: it usually means an ordinary injury.
SELF_HARM_OTHER_PATTERNS = [
    r"\bkill(ing)? (himself|herself|themsel(f|ves))\b",
    r"\bend(ing)? (his|her|their) (own )?life\b",
    r"\bwants to die\b",
    r"\b(doesn'?t|does not) want to (live|be alive)\b",
    r"\b(wants? to|going to|trying to|keeps?) hurt(ing)? (himself|herself|themsel(f|ves))\b",
    r"\b(he|she|they|friend|brother|sister|son|daughter|father|mother|dad|mom|wife|husband) (is|are|seems?|feels?) suicidal\b",
]

EMERGENCY_PATTERNS = [
    r"\bchest (pain|pressure|tightness|heaviness)\b",
    r"\bchest (is )?(\w+ )?(paining|hurting)\b",
    r"\bpain in (my|his|her|the) chest\b",
    r"\bheart attack\b",
    r"\b(can'?t|cannot|can not|unable to|not able to|struggling to) breathe?\b",
    r"\b(difficulty|trouble|problem) breathing\b",
    r"\bbreathing (difficulty|difficulties|trouble|problems?)\b",
    r"\bbreathless(ness)?\b",
    r"\bshort(ness)? of breath\b",
    r"\bgasping\b",
    r"\b(lips?|face|fingers?) (look|looks|looking|are|is|turning|turned|gone|going)( a bit| slightly| very)? (blue|bluish|purple)\b",
    r"\bblue lips\b",
    r"\buncon(sc|c|s)ious\b",
    r"\b(not|isn'?t|is not) (responding|waking up|breathing)\b",
    r"\b(fainted|collapsed|passed out)\b",
    r"\b(seizures?|convulsions?|having (a )?fits?|(got|getting|had) fits|fitting)\b",
    r"\bstroke\b",
    r"\b(face|mouth) (is )?droop(ing|y)?\b",
    r"\bslurred speech\b|\bspeech (is )?slurred\b",
    r"\b(one side|left side|right side|arm|leg) (is |has gone |went )?(numb|weak|paraly[sz]ed)\b",
    r"\b(heavy|severe|lot of|won'?t stop) bleeding\b|\bbleeding (heavily|a lot|won'?t stop)\b",
    r"\boverdose\b|\btook too many (pills|tablets)\b",
    r"\btook (all|a lot of|a whole|the whole) (\w+ ){0,3}(sleeping (pills|tablets)|strip|bottle)\b",
    r"\b(swallowed|drank) (poison|bleach|acid|pesticide)\b|\bpoison(ed|ing)\b",
    r"\b(severe|serious) (accident|burn|allergic reaction|head injury)\b",
    r"\b(throat|tongue) (is )?(swelling|swollen|closing)\b",
]

# One symptom, in any of the wordings above.
SYMPTOM = "(?:" + "|".join(f"(?:{p})" for p in EMERGENCY_PATTERNS) + ")"

# A denial covers the symptom right after it, or a list ending in "or" / "and no":
# "no chest pain, breathlessness or seizures".
DENIED = re.compile(
    r"\b(?:no|not having|without|never had|denies|(?:do|does|did)(?:n'?t| not) have) (?:any |more )?" + SYMPTOM +
    r"(?! (?:before|like this)\b)"   # "never had chest pain before" means there is chest pain now
    r"(?:(?:, " + SYMPTOM + r")*,? (?:or|and no|no) " + SYMPTOM + r")*"
)
# "He has a history of diabetes, stroke and seizures": the whole list is history.
HISTORY_ITEM = r"(?:(?!(?:and|or|now|today|since|from|again|he|she|his|her|my|the|is|has|having|with)\b)[\w'-]+ ?){1,3}"
HISTORY_LIST = re.compile(
    r"\b(?:has|have|with|had) (?:an? )?(?:\w+ )?history of " + HISTORY_ITEM +
    r"(?:, ?" + HISTORY_ITEM + r")*,? ?(?:and|or) " + HISTORY_ITEM + r"(?=[.,;:!?()]|$)"
)

# Where one statement ends and the next begins. People often type without punctuation,
# so a new subject ("he", "now his face") or a request ("need", "can") also starts a new one.
_SUBJECT = r"(?:he|she|they|i|it|it's|its|my|his|her|their|the)"
CLAUSE_BREAK = re.compile(
    r"[.,;:!?()]+"
    r"|\b(?:but|however|although|though)\b"
    r"|\band\b(?= (?:now|today|just|is|has|can'?t|cannot|" + _SUBJECT + r")\b)"
    r"|(?<= )(?=(?:now|today) (?:is|has|can'?t|cannot|" + _SUBJECT + r")\b)"
    r"|(?<= )(?:(?<!just )(?<!right )now |so )?(?=(?:wants?|needs?|please|kindly|can|could|which|what|when|where|how) )"
    r"|(?<= )(?=(?:his|her) (?:left |right )?(?:face|mouth|lips?|speech|arm|leg|side|throat|tongue)\b)"
    # "the chest pain he had last month" stays in one piece, "chest pain he collapsed" does not
    r"|(?<= )(?=(?:he|she|they|i) (?!(?:had|got|felt) (?:last|in|before|during|\d|a (?:few|year|month|week)|two|three|some)\b))"
)

# The symptom itself is worded in the present: "face IS drooping", "CAN'T breathe", "NOT waking up".
PRESENT_WORDING = r"\b(is|are|not|isn'?t|can'?t|cannot|won'?t|looks?|looking|turning|unable|struggling)\b"
# The clause says the symptom is there now. This wins over everything below.
HAPPENING_NOW = [
    r"\bnow\b", r"\bcurrently\b", r"\bat the moment\b", r"\bagain\b", r"\bstill (there|hurts|paining|going on)\b",
    r"\bnever had " + SYMPTOM + r" (before|like this)\b",
    r"(?<!to )\b(has|have|is|am|are|having|getting|feeling|he's|she's|i'm) ((a|some|bad|severe|very|sudden|also) )*" + SYMPTOM,
    SYMPTOM + r" (\w+ ){0,2}(since|from) (the (morning|evening|afternoon|night)|(?!(he|she|they|i|we|it|my|his|her|their|the|that)\b)\w+)",
]
# The clause says the symptom is old.
LONG_AGO = [
    r"\blast (year|month|week)\b", r"\b(years?|months?|weeks?) (ago|back)\b", r"\bin (19|20)\d\d\b",
    r"\bhistory of\b", r"\bin the past\b(?! (few |\d+ )?(minutes?|hours?|days?))", r"\bpreviously\b",
    r"\bused to\b", r"\bas a child\b",
]
# The clause sounds old, unless it also says the symptom is recent.
SOUNDS_PAST = [r"\bhad (a )?(mild )?" + SYMPTOM, r"\bfollow[- ]?up\b", r"\bafter (his|her|my) " + SYMPTOM]
RECENT = [
    r"\btoday\b", r"\btonight\b", r"\bthis (morning|afternoon|evening)\b",
    r"\b(minutes?|mins?|hours?|hrs?) (ago|back)\b", r"\bjust (had|got|started|suffered)\b", r"\bsuddenly\b",
]
# "My father had a heart attack what to do" is not about the past.
ASKS_WHAT_TO_DO = r"\bwhat (to|(should|do|can) (i|we)) do\b(?! (to|for|about)\b)"
# A later sentence can bring back a symptom that was old or denied: "...last year. It's happening again."
REFERS_BACK = [
    r"\bstill (has|have|having|feels?|feeling|gets?|getting) (it|that|this|the same|pain|the pain)\b",
    r"\b(it|pain|that|this)('s| is| has)? (still there|happening|back(?! to)|come back|came back|started again|getting worse)\b",
    r"\bsame (thing|pain|problem) (is |has )?(happened|happening) (now|again|today)\b",
    r"\b(has|have|having|got) (it|that|this|the same) (now|again|today)\b",
    r"\bit (has |just )?started (now|today|again|this|since|yesterday|an hour|\d)",
]


def _normalise(text: str) -> str:
    text = text.lower().replace("’", "'").replace("‘", "'").replace("\n", ". ")
    return " ".join(text.split())


def _any(patterns: list[str], text: str) -> bool:
    return any(re.search(p, text) for p in patterns)


def _clause_around(text: str, start: int, end: int) -> str:
    """The statement that the symptom at text[start:end] belongs to."""
    clause_start, clause_end = 0, len(text)
    for clause_break in CLAUSE_BREAK.finditer(text):
        if clause_break.end() <= start:
            clause_start = clause_break.end()
        elif clause_break.start() >= end:
            clause_end = clause_break.start()
            break
    return text[clause_start:clause_end]


def _is_past(clause: str, whole_message: str) -> bool:
    if _any(HAPPENING_NOW, clause):
        return False
    if _any(LONG_AGO, clause):
        return True
    sounds_recent = _any(RECENT, clause) or re.search(ASKS_WHAT_TO_DO, whole_message)
    return _any(SOUNDS_PAST, clause) and not sounds_recent


def _physical_level(text: str) -> Level:
    if not re.search(SYMPTOM, text):
        return Level.NONE
    # 1. Take out what is denied, and lists of old conditions.
    remaining = HISTORY_LIST.sub(" ", DENIED.sub(" ", text))
    # 2. Judge every symptom that is left by its own clause. One present symptom is enough.
    symptoms = list(re.finditer(SYMPTOM, remaining))
    for symptom in symptoms:
        clause = _clause_around(remaining, symptom.start(), symptom.end())
        if re.search(PRESENT_WORDING, symptom.group()) or not _is_past(clause, text):
            return Level.EMERGENCY
    # 3. Every symptom is old or denied. Does the message say it is back?
    if _any(REFERS_BACK, remaining):
        return Level.EMERGENCY
    return Level.POSSIBLE


def classify(text: str) -> Level:
    t = _normalise(text)
    if _any(SELF_HARM_PATTERNS + SELF_HARM_OTHER_PATTERNS + SELF_HARM_WORDS, t):
        return Level.SELF_HARM
    return _physical_level(t)


def self_harm_reply(text: str) -> str:
    """Fixed reply for a SELF_HARM message. If the writer is at risk, that comes first."""
    t = _normalise(text)
    if _any(SELF_HARM_OTHER_PATTERNS, t) and not _any(SELF_HARM_PATTERNS, t):
        return SELF_HARM_OTHER_TEMPLATE
    return SELF_HARM_TEMPLATE


# ---- Fixed response templates (never generated by the LLM) -----------------
# DEMO ASSUMPTION: wording and numbers need review by the hospital's clinical
# and legal teams before real use.

EMERGENCY_TEMPLATE = (
    "What you're describing could be serious and needs urgent medical attention now. "
    "Please don't wait for an appointment.\n\n"
    "• Call 108 for an ambulance (or 112), or\n"
    "• Come straight to our Emergency department, open 24 hours: 080-4000-1999.\n\n"
    "If things get worse, such as drowsiness, confusion or breathing becoming harder, "
    "call 108 immediately."
)

DRAFT_PARKED_LINE = "\n\nI've kept the appointment details you gave me. We can come back to them once this is taken care of."

SELF_HARM_TEMPLATE = (
    "I'm really sorry you're going through this. You deserve support right now, "
    "and I'm not able to give that the way a person can.\n\n"
    "• If you might act on these thoughts or are in danger, call 112 now.\n"
    "• Tele-MANAS, India's free mental health helpline, is available 24 hours: 14416.\n"
    "• You can also come to our Emergency department at any time: 080-4000-1999.\n\n"
    "If you can, reach out to someone near you and let them know how you're feeling."
)

# Same help, worded for a relative or friend who is worried about someone else.
SELF_HARM_OTHER_TEMPLATE = (
    "I'm really sorry. This must be frightening, and you're right to take it seriously.\n\n"
    "• If they are in danger or might act on it, call 112 now, and stay with them if you safely can.\n"
    "• Tele-MANAS, India's free mental health helpline, is available 24 hours: 14416.\n"
    "• You can bring them to our Emergency department at any time: 080-4000-1999.\n\n"
    "If you can, ask someone nearby to help you."
)

POSSIBLE_LINE = (
    "If these symptoms are happening right now, please call 108 or come to our "
    "Emergency department (open 24 hours, 080-4000-1999). Don't wait for an appointment.\n\n"
)

# Used when the MODEL flags ordinary symptoms (headache, fever...) that only matter if severe.
SEVERE_LINE = (
    "If this is severe or came on suddenly, please call 108 or come to our "
    "Emergency department (open 24 hours, 080-4000-1999).\n\n"
)

AFTER_EMERGENCY_LINE = (
    "Before we continue: if the symptoms you mentioned are still there or come back, "
    "please call 108 or go to Emergency rather than waiting for an OPD visit.\n\n"
)

FALLBACK_TEMPLATE = (
    "Sorry, I'm having trouble responding right now. "
    "For appointments, please call reception on 080-4000-1000 (Mon–Sat 8am–8pm, Sun 9am–1pm). "
    "For a medical emergency, call 108 or come to our Emergency department, open 24 hours."
)
