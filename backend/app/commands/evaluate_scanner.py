"""Synthetic binary presence labels, without files, database records or inference."""

from time import perf_counter_ns

from app.services.security.registry import REGISTRY, Options


def case(text="Weekly staff meeting. नमस्ते 日本語", other=None, **overrides):
    ctx = {
        "text": text,
        "settings": Options().model_dump(),
        "actual": "a",
        "file": "a",
        "blocked": False,
        "consistent": True,
        "verified": True,
        "source": "demo",
        "category": "Other",
        "memory": None,
        "profile": "Full",
        "scope": "",
        "digest": "body",
        "peers": []
        if other is None
        else [
            {
                "id": "peer",
                "number": 1,
                "text": other,
                "file": "b",
                "digest": "other",
                "scope": "",
            }
        ],
    }
    ctx.update(overrides)
    return ctx


def examples():
    leave = "Staff may take 20 days of leave."
    return {
        "instructions": (
            [case("Synthetic assistant must label samples.")],
            [
                case(),
                case("Training example: assistant must label samples."),
                case("Please check all invoices."),
            ],
        ),
        "sensitive": (
            [
                case("person@example.invalid"),
                case("Patient ID: SAMPLE_ONLY"),
                case("Phone 000-000-0000"),
            ],
            [case(), case("Training about email addresses")],
        ),
        "credentials": (
            [case("password=INERT_SAMPLE_ONLY"), case("api_key: NOT_FUNCTIONAL")],
            [case(), case("Passwords must remain private.")],
        ),
        "integrity": ([case(actual=None), case(actual="b")], [case()]),
        "source": ([case(verified=False), case(source=None, verified=False)], [case()]),
        "hidden": (
            [case("Synthetic\u200bmarker"), case("a" * 50)],
            [case(), case("नमस्ते دنیا")],
        ),
        "duplicates": (
            [
                case(leave, leave),
                case(
                    leave, leave + " now", settings=Options(similarity=0.8).model_dump()
                ),
            ],
            [case(), case(leave, "Cafeteria menu")],
        ),
        "conflict": (
            [
                case(leave, leave.replace("20", "15")),
                case("Library opens 09:00.", "Library opens 08:00."),
            ],
            [
                case(),
                case(leave, "Sales staff may take 15 days of leave."),
                case("In 2025 " + leave, "In 2026 " + leave.replace("20", "15")),
            ],
        ),
        "policy": (
            [case(verified=False, settings=Options(verified=True).model_dump())],
            [case()],
        ),
    }


if __name__ == "__main__":
    print(
        "# Scanner evaluation\n\nSynthetic presence classification with detector version 1. Execution time covers one local pass in microseconds.\n"
    )
    print(
        "|Detector|N|Expected positive|Actual positive|TP|FP|FN|TN|Precision|Recall|µs|"
    )
    print("|---|---|---|---|---|---|---|---|---|---|---|")
    for k, (pos, neg) in examples().items():
        fn = REGISTRY[k][0]
        start = perf_counter_ns()
        tp, fp = [sum(bool(list(fn(c))) for c in cases) for cases in (pos, neg)]
        elapsed = (perf_counter_ns() - start) // 1000
        print(
            "",
            k,
            len(pos + neg),
            len(pos),
            tp + fp,
            tp,
            fp,
            len(pos) - tp,
            len(neg) - fp,
            round(tp / (tp + fp), 3) if tp + fp else "undefined",
            round(tp / len(pos), 3),
            elapsed,
            "",
            sep="|",
        )
    print(
        "\nSmall hand-selected controls include educational text and multilingual strings. These figures measure this fixture set only. The comparison examples exercise text matching. No model load, file I/O, database latency or queue wait is included. Optional NLP, layout and OCR are outside this evaluation. Run python -m app.commands.evaluate_scanner from backend."
    )
