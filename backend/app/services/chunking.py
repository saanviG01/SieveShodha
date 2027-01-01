from bisect import bisect_right

from nltk.tokenize import WordPunctTokenizer

from .extraction import Invalid
from .fingerprint import sha


def chunks(text, sections, size=500, overlap=75, strategy="Structure"):
    if not 0 <= overlap < size:
        raise Invalid("Invalid token overlap.")
    spans = list(WordPunctTokenizer().span_tokenize(text))
    starts = [s["start"] for s in sections]
    i = 0
    while i < len(spans):
        j = min(i + size, len(spans))
        if j < len(spans) and strategy == "Structure":
            candidates = range(j, max(i + overlap, i + size * 2 // 3), -1)
            j = next(
                (
                    k
                    for k in candidates
                    if "\n\n" in text[spans[k - 1][1] : spans[k][0]]
                ),
                None,
            ) or next(
                (k for k in candidates if text[spans[k - 1][1] - 1] in ".!?。"), j
            )
        a, b = spans[i][0], spans[j - 1][1]
        first = sections[bisect_right(starts, a) - 1]
        last = sections[bisect_right(starts, b - 1) - 1]
        body = text[a:b]
        yield dict(
            body=body,
            sha256=sha(body),
            tokens=j - i,
            words=len(body.split()),
            start=a,
            end=b,
            first_page=first["page"],
            last_page=last["page"],
            first_section=first["position"],
            last_section=last["position"],
            heading=first["heading"],
        )
        if j == len(spans):
            break
        i = j - overlap
