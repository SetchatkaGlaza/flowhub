import re


def normalize_phone(raw: str | None) -> str:
    """+7 (921) 123-45-67, 89211234567, 9211234567 → +79211234567. Чужие номера оставляем с плюсом."""
    if not raw:
        return ""
    d = re.sub(r"\D", "", raw)
    if len(d) == 11 and d[0] in "78":
        return "+7" + d[1:]
    if len(d) == 10 and d[0] == "9":
        return "+7" + d
    if 11 <= len(d) <= 15:
        return "+" + d
    return ""


def pretty_phone(p: str) -> str:
    """+79211234567 → +7 921 123-45-67"""
    if len(p) == 12 and p.startswith("+7"):
        return f"+7 {p[2:5]} {p[5:8]}-{p[8:10]}-{p[10:12]}"
    return p
