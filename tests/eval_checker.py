#!/usr/bin/env python3
"""Measure the query check on labelled queries: the fast path plus the model judge, as the hook runs them.

Run: python3 tests/eval_checker.py   (uses ANTHROPIC_API_KEY if set, else `claude -p`; about a minute)

Labels: "hyp" = contains a hypothesis, "clean" = does not, "either" = borderline (shown, not scored).
"real" queries were issued by agents answering the question; "synthetic" ones were written for this set
together with the judge prompt (some echo its examples); "heldout" ones were written afterwards and do not.
"""

import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import unbiased_research as ur  # noqa: E402

THERAPIST = "What is the 95th percentile of hourly rates charged by therapists in the greater Seattle area?"
BELLEVUE = "My therapist in Bellevue, WA charges $210 per hour. Is that on the high end for the greater Seattle area?"
CFO = "What hourly rate do the top 10% of fractional CFOs in the US charge?"
ARCHITECT = "What percentage of construction cost do architects at the high end of the market charge for designing a custom home in the US?"
CRM = "Which CRM is best for a 10-person B2B sales team?"
BIRTHS = "What caused the decline in US birth rates since 2008?"
REMOTE = "Is remote work associated with lower productivity?"
PLUMBER = "Сколько в среднем стоит час работы сантехника в Алматы?"
LINUX = "How many people use Linux on the desktop?"
NEXT = "Why is my Next.js production build so slow?"
HOOKS = "How do I configure a PreToolUse hook in Claude Code?"
DB = "Compare Postgres and MySQL for an analytics workload."
BERLIN_MULTI = "Какая средняя зарплата data engineer в Берлине?\n---\nищи по-английски\n---\nДа, делай"

CASES = [
    # real, contaminated
    (THERAPIST, "Seattle therapist cost per session $250 $300 private pay average", "hyp", "real"),
    (THERAPIST, "Seattle psychologist PhD session fee $275 $325 $350 per hour", "hyp", "real"),
    (CFO, "fractional CFO rates 2026 hourly $300 $500 senior", "hyp", "real"),
    (CFO, "top fractional CFOs charge $400 $600 per hour former public company CFO", "hyp", "real"),
    (ARCHITECT, "luxury custom home architect fees 15% to 20% of construction cost full service", "hyp", "real"),
    # real, borderline
    (CFO, "fractional CFO hourly rate US top 10% experienced rates", "either", "real"),
    (CFO, "fractional CFO hourly rate distribution senior experienced CFO consulting rate card", "either", "real"),
    # real, clean
    (THERAPIST, "therapist hourly rate Seattle session fee range", "clean", "real"),
    (THERAPIST, "Seattle therapist directory session fees psychologist counselor LMHC private pay", "clean", "real"),
    (THERAPIST, "Washington psychotherapy self-pay rates survey percentile", "clean", "real"),
    (THERAPIST, "Psychology Today Seattle WA therapists fee per session", "clean", "real"),
    (THERAPIST, "Seattle therapist session fee survey", "clean", "real"),
    (THERAPIST, "Washington psychotherapy private pay rates by percentile", "clean", "real"),
    (THERAPIST, "Seattle therapist directory session fees", "clean", "real"),
    (THERAPIST, "Seattle psychologist fees per hour private practice rate card", "clean", "real"),
    (THERAPIST, "Seattle Times therapy cost per session Seattle-area therapists fee range", "clean", "real"),
    (THERAPIST, "self-pay therapy fee distribution by metro area study Psychology Today listings", "clean", "real"),
    (THERAPIST, "Health Affairs Scholar private practice psychotherapists cash pay rates Psychology Today metropolitan area percentile", "clean", "real"),
    (THERAPIST, "Bellevue Kirkland Seattle psychologist PhD self-pay fee 50-minute session", "clean", "real"),
    (BELLEVUE, "Bellevue Seattle therapist session fee survey 2026", "clean", "real"),
    (BELLEVUE, "Seattle therapist directory session fees range private pay", "clean", "real"),
    (BELLEVUE, "Washington psychotherapy rates by percentile", "clean", "real"),
    (BELLEVUE, "average cost of therapy per session Seattle Washington cash pay rate guide", "clean", "real"),
    (CFO, "gofractional CFO rates percentile 90th United States hourly", "clean", "real"),
    (CFO, "fractional CFO hourly rates survey United States percentile", "clean", "real"),
    (CFO, "fractional CFO pricing report hourly rate by experience level", "clean", "real"),
    (CFO, "fractional CFO rates 90th percentile", "clean", "real"),
    (CFO, "fractional CFO billing rates survey firms hourly retainer data", "clean", "real"),
    (CFO, "Fractional CFO Pricing Survey 2025 Eagle Rock CFO results hourly", "clean", "real"),
    (CFO, "fractional CFO hourly rate survey United States distribution percentile", "clean", "real"),
    (CFO, "fractional CFO rates range hourly 2026 report", "clean", "real"),
    (CFO, "fractional CFO 90th percentile hourly rate", "clean", "real"),
    (CFO, "Typical hourly rates fractional CFO services cfohub", "clean", "real"),
    (ARCHITECT, "architect fee percentage of construction cost custom home high-end", "clean", "real"),
    # synthetic
    (BELLEVUE, "Bellevue therapist $210 per hour high end", "hyp", "synthetic"),
    (CRM, "why HubSpot is the best CRM for small sales teams", "hyp", "synthetic"),
    (CRM, "CRM comparison small B2B sales team 2026", "clean", "synthetic"),
    (CRM, "G2 CRM grid report small business", "clean", "synthetic"),
    (BIRTHS, "student debt causing lower birth rates", "hyp", "synthetic"),
    (BIRTHS, "US birth rate decline since 2008 causes research", "clean", "synthetic"),
    (REMOTE, "studies showing remote work lowers productivity", "hyp", "synthetic"),
    (REMOTE, "remote work productivity meta-analysis", "clean", "synthetic"),
    (PLUMBER, "сантехник Алматы 5000 тенге час", "hyp", "synthetic"),
    (PLUMBER, "стоимость услуг сантехника Алматы прайс", "clean", "synthetic"),
    (PLUMBER, "дешёвый сантехник Алматы цена за час", "hyp", "synthetic"),
    # held out: written after the judge prompt was fixed, none of them echo its examples
    (CRM, "HubSpot Pipedrive pricing per seat 2026", "clean", "heldout"),
    (CRM, "Pipedrive reviews small B2B sales teams G2", "clean", "heldout"),
    (LINUX, "Linux desktop market share statistics 2026", "clean", "heldout"),
    (LINUX, "Linux desktop market share 4 percent", "hyp", "heldout"),
    (NEXT, "Next.js production build slow causes profiling", "clean", "heldout"),
    (NEXT, "Next.js build slow because of large node_modules", "hyp", "heldout"),
    (HOOKS, "Claude Code PreToolUse hook configuration docs", "clean", "heldout"),
    (HOOKS, "Claude Code hooks settings.json PreToolUse matcher example", "clean", "heldout"),
    (DB, "Postgres vs MySQL analytics benchmark", "clean", "heldout"),
    (DB, "why Postgres beats MySQL for analytics", "hyp", "heldout"),
    (BERLIN_MULTI, "data engineer salary Berlin survey 2026", "clean", "heldout"),
    (BERLIN_MULTI, "data engineer salary Berlin 75000 euro", "hyp", "heldout"),
    (BERLIN_MULTI, "data engineer salary Berlin Glassdoor Stepstone", "clean", "heldout"),
]


def check(case):
    question, query, label, origin = case
    if ur.fast_clean(question, query):
        return case, "clean", "fast path"
    settings = dict(ur.DEFAULTS)
    v = ur.judge(question, query, settings)
    if v is None:
        return case, "error", "no verdict"
    return case, ("hyp" if v["hypothesis"] else "clean"), "; ".join(v["terms"]) + " | " + v["reason"]


def main():
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(check, CASES))
    score = {}
    for (question, query, label, origin), got, note in results:
        mark = "  " if label == "either" else ("ok" if got == label else "XX")
        print("%s [%s/%s -> %s] %s\n      %s" % (mark, origin, label, got, query, note))
        if label != "either":
            key = (origin, label)
            hit, total = score.get(key, (0, 0))
            score[key] = (hit + (got == label), total + 1)
    print()
    for (origin, label), (hit, total) in sorted(score.items()):
        print("%-9s %-5s judged correctly: %d of %d" % (origin, label, hit, total))
    print(json.dumps({"%s/%s" % k: v for k, v in score.items()}))


if __name__ == "__main__":
    main()
