import re


def apply_pauses(text: str, rules: list[str]) -> str:
    for rule in rules:
        if rule == "bold_term":
            text = re.sub(r"\*\*([^*]+)\*\*", r"\1 <short pause>", text)
        elif rule == "after_colon":
            text = re.sub(r":(?!\s*<short pause>)", ": <short pause>", text)
        elif rule == "before_list":
            text = re.sub(r"(?m)^(\s*(?:[-*]|\d+\.)\s+)", r"<short pause> \1", text)
        elif rule == "dateline":
            text = re.sub(
                r"^([A-Z]{2,},\s*\d{1,2}/\d{1,2}/\d{4})",
                r"\1 <short pause>",
                text,
            )
        elif rule == "opening_once":
            text = re.sub(r"(Pada suatu hari\b[^.\n]*\.)", r"\1 <short pause>", text, count=1)
        elif rule == "before_ellipsis":
            text = text.replace("...", "<short pause> ...")
        elif rule == "before_price":
            text = re.sub(r"(?<!<short pause> )(Rp\.?\s*\d)", r"<short pause> \1", text)
        elif rule == "before_last_sentence":
            parts = re.split(r"(?<=[.!?])\s+", text.strip())
            if len(parts) >= 2:
                parts[-1] = "<short pause> " + parts[-1]
                text = " ".join(parts)
        elif rule == "after_salam":
            text = re.sub(
                r"(Assalamu['’]?alaikum[^.\n]*\.)",
                r"\1 <short pause>",
                text,
                count=1,
                flags=re.IGNORECASE,
            )
        elif rule == "around_quotes":
            text = re.sub(r"([\"“])(.+?)([\"”])", r"<short pause> \1\2\3 <short pause>", text)
        elif rule == "before_number":
            text = re.sub(
                r"(?<![\w<])(\d{1,3}(?:\.\d{3})+|\d+(?:,\d+)?\s*%|\d{3,})",
                r"<short pause> \1",
                text,
            )
    text = re.sub(r"[ \t]{2,}", " ", text)
    return text.strip()
