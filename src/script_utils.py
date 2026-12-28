from __future__ import annotations

import difflib
import math
import re
from typing import Any, Iterable


PRODUCTION_TAG_RE = re.compile(r"\[[^\]]*\]")
ROLE_PREFIX_RE = re.compile(
    r"^\s*(?:\*\*)?(?:NARRATION|NARRATOR|VOICEOVER|VO|SERIES OUTRO CTA)(?:\*\*)?\s*[:：]\s*",
    re.IGNORECASE,
)
SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+|(?<=…)\s+")

DEFAULT_COUNT_WORDS = {
    "0", "1", "2", "3", "4", "5", "6", "7", "8", "9", "10",
    "ek", "do", "teen", "tin", "chaar", "char", "paanch", "panch", "chhe", "che",
    "saat", "sat", "aath", "ath", "nau", "das", "paanchwa", "paanchvi", "chautha", "chhata",
}
DEFAULT_DANGER_WORDS = {
    "mat", "nahi", "na", "khaali", "khali", "maut", "khoon", "dhundh", "naam",
    "pukaar", "ginti", "anjaan", "khatra", "dar", "bhoot", "ghost", "never", "don't", "dont",
}
DEFAULT_OBJECT_WORDS = {
    "cup", "cups", "chai", "tea", "bistar", "bed", "beds", "chappal", "chappals",
    "ghanti", "bell", "darwaza", "door", "rail", "verandah", "bungalow", "lantern", "lamp",
}


def strip_production_tags(text: str) -> str:
    return PRODUCTION_TAG_RE.sub(" ", text)


def extract_narration_lines(script_text: str) -> list[str]:
    """Extract spoken lines while discarding headings and stage/production cues."""
    lines: list[str] = []
    for raw_line in script_text.replace("\r\n", "\n").split("\n"):
        line = raw_line.strip()
        if not line or line.startswith("```") or line.startswith("|"):
            continue
        if line.startswith("#"):
            continue
        if re.fullmatch(r"\*\*[^*]+\*\*", line) and len(line.split()) <= 5:
            continue
        line = re.sub(r"^\s*[-*]\s+", "", line)
        line = strip_production_tags(line)
        line = re.sub(r"\*\*|__", "", line)
        line = ROLE_PREFIX_RE.sub("", line).strip()
        line = line.strip("*_ ")
        if not line:
            continue
        if re.fullmatch(r"[\W_]+", line):
            continue
        # A narration line may contain multiple sentences.
        for sentence in SENTENCE_SPLIT_RE.split(line):
            sentence = sentence.strip()
            if re.search(r"\w", sentence):
                lines.append(sentence)
    return lines


def extract_narration_text(script_text: str) -> str:
    return "\n".join(extract_narration_lines(script_text))


def tokenize_exact(text: str) -> list[str]:
    """Return exact display tokens in script order, preserving punctuation/case."""
    cleaned = re.sub(r"\*\*|__", "", strip_production_tags(text))
    return re.findall(r"\S+", cleaned)


def normalize_token(token: str) -> str:
    return re.sub(r"[^\w]+", "", token.lower(), flags=re.UNICODE)


def is_devanagari(text: str) -> bool:
    return any("\u0900" <= ch <= "\u097f" for ch in text)


_DEVANAGARI_VOWELS = {
    "अ": "a", "आ": "aa", "इ": "i", "ई": "ii", "उ": "u", "ऊ": "uu", "ऋ": "ri",
    "ए": "e", "ऐ": "ai", "ओ": "o", "औ": "au", "ऍ": "e", "ऑ": "o",
}
_DEVANAGARI_CONSONANTS = {
    "क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "ng",
    "च": "ch", "छ": "chh", "ज": "j", "झ": "jh", "ञ": "ny",
    "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh", "ण": "n",
    "त": "t", "थ": "th", "द": "d", "ध": "dh", "न": "n",
    "प": "p", "फ": "ph", "ब": "b", "भ": "bh", "म": "m",
    "य": "y", "र": "r", "ल": "l", "व": "v", "श": "sh", "ष": "sh", "स": "s", "ह": "h",
    "ळ": "l", "क़": "q", "ख़": "kh", "ग़": "g", "ज़": "z", "ड़": "r", "ढ़": "rh", "फ़": "f", "य़": "y",
}
_DEVANAGARI_MATRAS = {
    "ा": "aa", "ि": "i", "ी": "ii", "ु": "u", "ू": "uu", "ृ": "ri",
    "े": "e", "ै": "ai", "ो": "o", "ौ": "au", "ॅ": "e", "ॉ": "o", "ॆ": "e", "ॊ": "o",
}
_PHONETIC_REPLACEMENTS = (
    ("chh", "c"), ("ch", "c"), ("sh", "s"), ("zh", "j"), ("kh", "k"), ("gh", "g"),
    ("jh", "j"), ("th", "t"), ("dh", "d"), ("ph", "f"), ("bh", "b"),
    ("ck", "k"), ("qu", "k"), ("gn", "n"), ("kn", "n"),
    ("ow", "o"), ("ou", "o"), ("aa", "a"), ("ee", "i"), ("ii", "i"),
    ("oo", "u"), ("uu", "u"), ("ai", "e"), ("au", "o"), ("ay", "e"), ("ey", "e"),
)
_PHONETIC_TRANSLATION = str.maketrans({"w": "v", "z": "j", "q": "k", "x": "ks", "c": "k"})
_DEVOICING_TRANSLATION = str.maketrans({"k": "g", "t": "d", "p": "b", "v": "b"})


def devanagari_to_latin(text: str) -> str:
    """Approximate Devanagari transliteration for ASR-to-script comparison only."""
    out: list[str] = []
    index = 0
    while index < len(text):
        char = text[index]
        if char in _DEVANAGARI_VOWELS:
            out.append(_DEVANAGARI_VOWELS[char])
            index += 1
            continue
        if char in _DEVANAGARI_CONSONANTS:
            combined = char + text[index + 1] if index + 1 < len(text) and text[index + 1] == "़" else char
            out.append(_DEVANAGARI_CONSONANTS.get(combined, _DEVANAGARI_CONSONANTS[char]))
            index += len(combined)
            if index < len(text) and text[index] == "्":
                index += 1
            elif index < len(text) and text[index] in _DEVANAGARI_MATRAS:
                out.append(_DEVANAGARI_MATRAS[text[index]])
                index += 1
            else:
                out.append("a")
            continue
        if char in _DEVANAGARI_MATRAS:
            out.append(_DEVANAGARI_MATRAS[char])
        elif char in {"ं", "ँ"}:
            out.append("n")
        elif char == "ः":
            out.append("h")
        elif char in {"्", "़"}:
            pass
        else:
            out.append(char)
        index += 1
    return "".join(out)


def phonetic_key(token: str) -> str:
    """Collapse Hinglish/Latin/Devanagari spellings to a comparable phonetic key."""
    text = devanagari_to_latin(token) if is_devanagari(token) else token
    text = re.sub(r"[^a-z]", "", text.lower())
    if not text:
        return ""
    for source, target in _PHONETIC_REPLACEMENTS:
        text = text.replace(source, target)
    text = text.translate(_PHONETIC_TRANSLATION)
    text = re.sub(r"(.)\1+", r"\1", text)
    if len(text) > 2 and text.endswith("a"):
        text = text[:-1]
    return text


def devoicing_key(key: str) -> str:
    return key.translate(_DEVOICING_TRANSLATION)


def consonant_key(key: str) -> str:
    return re.sub(r"[aeiou]", "", key)


def keys_similarity(
    norm_a: str,
    key_a: str,
    dev_a: str,
    cons_a: str,
    norm_b: str,
    key_b: str,
    dev_b: str,
    cons_b: str,
) -> float:
    if not norm_a or not norm_b:
        return 0.0
    if norm_a == norm_b:
        return 1.0
    if not key_a or not key_b:
        return 0.0
    if key_a == key_b:
        return 0.98
    if dev_a == dev_b:
        return 0.94
    if abs(len(key_a) - len(key_b)) > 4:
        return 0.0
    score = difflib.SequenceMatcher(None, key_a, key_b, autojunk=False).ratio()
    if cons_a and cons_a == cons_b:
        score = max(score, 0.86 if len(cons_a) >= 2 else 0.78)
    elif cons_a and cons_b and max(len(key_a), len(key_b)) >= 7:
        cons_score = difflib.SequenceMatcher(None, cons_a, cons_b, autojunk=False).ratio()
        if cons_score >= 0.70:
            score = max(score, 0.45 * score + 0.55 * cons_score)
    return score


def token_similarity(script_token: str, asr_token: str) -> float:
    norm_a = normalize_token(script_token)
    norm_b = normalize_token(asr_token)
    key_a = phonetic_key(script_token)
    key_b = phonetic_key(asr_token)
    return keys_similarity(
        norm_a, key_a, devoicing_key(key_a), consonant_key(key_a),
        norm_b, key_b, devoicing_key(key_b), consonant_key(key_b),
    )


def grouped_token_similarity(script_tokens: list[str], asr_token: str) -> float:
    joined = "".join(phonetic_key(token) for token in script_tokens)
    target = phonetic_key(asr_token)
    if not joined or not target:
        return 0.0
    score = difflib.SequenceMatcher(None, joined, target, autojunk=False).ratio()
    if devoicing_key(joined) == devoicing_key(target):
        score = max(score, 0.95)
    cons_a, cons_b = consonant_key(joined), consonant_key(target)
    if cons_a and cons_a == cons_b:
        score = max(score, 0.90)
    return score


def spoken_weight(token: str) -> float:
    clean = normalize_token(token)
    if not clean:
        return 0.25
    if is_devanagari(clean):
        return max(1.0, len(clean) / 3.0) + 0.6
    syllables = len(re.findall(r"[aeiouy]+", clean))
    return max(1, syllables) + 0.6


def _highlight_role(token: str, rules: dict[str, Any]) -> tuple[str, bool]:
    clean = normalize_token(token)
    danger_words = {w.lower() for w in rules.get("danger_words", DEFAULT_DANGER_WORDS)}
    count_words = {w.lower() for w in rules.get("count_words", DEFAULT_COUNT_WORDS)}
    object_words = {w.lower() for w in rules.get("object_words", DEFAULT_OBJECT_WORDS)}
    red_words = {normalize_token(w) for w in rules.get("red_words", [])}
    amber_words = {normalize_token(w) for w in rules.get("amber_words", [])}
    if clean in red_words:
        return "danger", True
    if clean in amber_words:
        return "count", True
    if clean.isdigit() or clean in count_words:
        return "count", True
    if clean in danger_words:
        return "danger", True
    if clean in object_words:
        return "object", True
    return "neutral", False


def split_phrase_chunks(tokens: list[str], max_words: int = 4) -> list[list[str]]:
    """Split a phrase into short caption chunks without changing any token."""
    if not tokens:
        return []
    chunks: list[list[str]] = []
    current: list[str] = []
    for token in tokens:
        current.append(token)
        clean = normalize_token(token)
        sentence_end = token.rstrip('"”’\')}]').endswith((".", "!", "?", "…", "—", "-"))
        if len(current) >= max_words or (sentence_end and len(current) >= 2):
            chunks.append(current)
            current = []
    if current:
        if chunks and len(current) == 1 and len(chunks[-1]) < max_words:
            chunks[-1].append(current[0])
        else:
            chunks.append(current)
    # Avoid a one-word tail that could have stayed with the previous chunk.
    if len(chunks) >= 2 and len(chunks[-1]) == 1 and len(chunks[-2]) < max_words:
        chunks[-2].extend(chunks.pop())
    return chunks


def make_caption_phrases(
    phrase_units: list[list[str]],
    rules: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Build editable caption phrase records from exact script tokens."""
    rules = rules or {}
    max_words = int(rules.get("max_words_per_chunk", 4))
    phrases: list[dict[str, Any]] = []
    for tokens in phrase_units:
        chunks = []
        for chunk_tokens in split_phrase_chunks(tokens, max_words=max_words):
            words = []
            for token in chunk_tokens:
                role, bold = _highlight_role(token, rules)
                role = rules.get("word_roles", {}).get(token, role)
                if token in rules.get("word_roles", {}):
                    bold = rules["word_roles"][token] != "neutral"
                words.append({"text": token, "role": role, "bold": bold})
            chunks.append(words)
        phrases.append({"chunks": chunks})
    return phrases


def flatten_caption_words(caption_phrases: Iterable[dict[str, Any]]) -> list[str]:
    result: list[str] = []
    for phrase in caption_phrases:
        for chunk in phrase.get("chunks", []):
            for word in chunk:
                result.append(word["text"] if isinstance(word, dict) else str(word))
    return result


def verify_caption_wording(script_text: str, caption_phrases: Iterable[dict[str, Any]]) -> tuple[bool, str]:
    expected = [normalize_token(tok) for tok in tokenize_exact(extract_narration_text(script_text))]
    expected = [tok for tok in expected if tok]
    actual = [normalize_token(tok) for tok in flatten_caption_words(caption_phrases)]
    actual = [tok for tok in actual if tok]
    if expected == actual:
        return True, f"Exact wording preserved ({len(actual)} words)."
    for index, (left, right) in enumerate(zip(expected, actual)):
        if left != right:
            return False, f"Caption wording differs at word {index + 1}: script={left!r}, caption={right!r}."
    return False, f"Caption word count differs: script={len(expected)}, caption={len(actual)}."


def detect_characters(script_text: str, registry: dict[str, Any]) -> dict[str, Any]:
    """Find known cast aliases and explicitly tagged unknown characters."""
    entries = registry.get("characters", [])
    alias_entries: list[tuple[str, str]] = []
    for entry in entries:
        aliases = {entry.get("display_name", ""), *entry.get("aliases", [])}
        for alias in aliases:
            alias = alias.strip()
            if alias:
                alias_entries.append((alias, entry["id"]))
    alias_entries.sort(key=lambda item: len(item[0]), reverse=True)

    current_text = script_text
    found_positions: dict[str, int] = {}
    mentions: dict[str, int] = {}
    for alias, char_id in alias_entries:
        pattern = re.compile(rf"(?<!\w){re.escape(alias)}(?!\w)", re.IGNORECASE)
        matches = list(pattern.finditer(current_text))
        if matches:
            mentions[char_id] = mentions.get(char_id, 0) + len(matches)
            found_positions[char_id] = min(found_positions.get(char_id, 10**9), matches[0].start())
            current_text = pattern.sub(" " * 0 + "\u0000" * len(alias), current_text)

    explicit_new = re.findall(
        r"\[(?:NEW\s+)?CHARACTER\s*:\s*([^\]]+)\]", script_text, flags=re.IGNORECASE
    )
    new_characters: list[str] = []
    for name in explicit_new:
        clean = re.sub(r"\s+", " ", name).strip()
        if clean and clean.lower() not in {
            alias.lower() for alias, _ in alias_entries
        } and clean not in new_characters:
            new_characters.append(clean)

    ordered = sorted(found_positions, key=lambda key: found_positions[key])
    by_id = {entry["id"]: entry for entry in entries}
    return {
        "known": [
            {
                "id": char_id,
                "display_name": by_id[char_id].get("display_name", char_id),
                "mentions": mentions.get(char_id, 0),
                "visual_status": by_id[char_id].get("visual_status", "unknown"),
            }
            for char_id in ordered
        ],
        "new": [
            {"name": name, "visual_status": "unapproved", "source": "explicit_script_tag"}
            for name in new_characters
        ],
    }
