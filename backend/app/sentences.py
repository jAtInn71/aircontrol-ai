"""Turns signed words into a simple English sentence.

Sign languages have their own grammar, so this only fixes common short patterns.
The user can always edit the result.
"""
QUESTIONS = ("what", "where", "who", "when", "why", "how", "which")
BE = {"i": "am", "you": "are", "we": "are", "they": "are", "he": "is", "she": "is", "it": "is"}
OWNER = {"i": "my", "me": "my", "you": "your", "he": "his", "she": "her", "we": "our", "they": "their"}
STATES = {
    "happy", "sad", "sick", "ill", "hungry", "thirsty", "tired", "fine", "good", "bad", "angry",
    "ready", "sorry", "deaf", "hearing", "late", "lost", "hot", "cold", "busy", "scared", "well",
}
ACTIONS = {
    "eat", "drink", "go", "sleep", "work", "learn", "study", "see", "talk", "sit", "buy",
    "read", "write", "come", "wait", "rest", "play",
}
PLACES = {"school", "hospital", "station", "market", "shop", "office", "toilet", "bank"}
GREETINGS = {
    "hello", "hi", "good morning", "good afternoon", "good evening", "good night", "yes", "no",
    "thank you", "sorry", "please",
}


def make_sentence(words: list[str]) -> str:
    said = [w.strip() for w in words if w.strip()]
    if not said:
        return ""
    low = [w.lower() for w in said]

    greeting = []
    while low and low[0] in GREETINGS and not (low[0] == "sorry" and low[1:2] == ["i"]):
        greeting.append(low.pop(0))
        said.pop(0)
    please = "please" in low
    if please:
        i = low.index("please")
        low.pop(i), said.pop(i)

    # Many sign languages put the question word last; English puts it first.
    asking = next((w for w in low if w in QUESTIONS), None)
    if asking:
        i = low.index(asking)
        low.pop(i), said.pop(i)

    out: list[str] = []
    for i, word in enumerate(low):
        before = low[i - 1] if i else None
        after = low[i + 1] if i + 1 < len(low) else None
        if word == "me" and i == 0:
            word = "i"
        if word in OWNER and after == "name":
            out.append(OWNER[word])
        elif word == "name" and after and after not in ("is", "what"):
            out += ["name", "is"]
        elif word in STATES and before in (*BE, "me") and i == 1:
            out += ["" if asking else BE.get(before, "am"), word]
        elif word in STATES and before == "not" and i == 2 and low[0] in (*BE, "me"):
            out[-1:] = [BE.get(low[0], "am"), "not", word]
        elif word in ACTIONS and before in ("want", "need"):
            out += ["to", word]
        elif word in PLACES and before in ("go", "want", "need"):
            out += ["to the" if before == "go" else "the", word]
        elif word == "not" and after in ("want", "need", "know", "understand", "like"):
            out += ["do not"]
        else:
            out.append("I" if word == "i" else said[i])

    if asking:
        first = out[0].lower() if out else None
        if len(low) == 1 and first in BE:
            out = [asking, BE[first], out[0]]
        elif len(low) == 2 and first in BE and low[1] in STATES:
            out = [asking, BE[first], *out]
        elif first in BE:
            out = [asking, "do" if first in ("i", "you", "we", "they") else "does", *out]
        elif first and (first in OWNER.values() or low[0] == "name"):
            out = [asking, "is", *out]
        elif first and len(low) == 1:
            out = [asking, "is the", *out]
        else:
            out = [asking, *out]
    body = " ".join(w for w in out if w)
    if please:
        body = f"{body}, please" if body else "please"
    parts = [*greeting, body] if body else greeting
    text = ", ".join(parts)
    text = text[0].upper() + text[1:]
    return text if text[-1] in ".?!" else text + ("?" if asking else ".")
