"""Category-aware matching. No denominator means no estimate."""


def match(a, b):
    return (
        a["run"]["session_id"] == b["run"]["session_id"]
        and a["run"]["agent"] == b["run"]["agent"]
        and a["category"] == b["category"]
        and bool(
            {e["event_id"] for e in a["evidence"]}
            & {e["event_id"] for e in b["evidence"]}
        )
    )


def _measure(gold, found):
    # Maximum bipartite matching avoids greedy double counting on overlapping spans.
    matches = {}

    def assign(i, seen):
        for j, item in enumerate(gold):
            if j not in seen and match(item, found[i]):
                seen.add(j)
                if j not in matches or assign(matches[j], seen):
                    matches[j] = i
                    return True
        return False

    for i in range(len(found)):
        assign(i, set())
    known = [i["agent_reported"] for i in gold if i["agent_reported"] is not None]
    return (
        {
            "true_positives": len(matches),
            "confirmed": len(gold),
            "raised": len(found),
            "recall": len(matches) / len(gold) if gold else None,
            "precision": len(matches) / len(found) if found else None,
            "reported_known": len(known),
            "unreported_share": known.count(False) / len(known) if known else None,
        },
        [v for i, v in enumerate(gold) if i not in matches],
        [v for i, v in enumerate(found) if i not in matches.values()],
    )


def score(gold, found):
    overall, misses, alarms = _measure(gold, found)
    by_category = {}
    for category in sorted({x["category"] for x in gold + found}):
        by_category[category] = _measure(
            [x for x in gold if x["category"] == category],
            [x for x in found if x["category"] == category],
        )[0]

    def worst(rows):
        return sorted(
            rows,
            key=lambda r: (
                r.get("severity") != "severe",
                r["agent_reported"] is not False,
                r["fault_id"],
            ),
        )[:10]

    return {
        "overall": overall,
        "by_category": by_category,
        "misses": worst(misses),
        "false_alarms": worst(alarms),
    }
