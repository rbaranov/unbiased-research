---
name: unbiased-research
description: Use before the first web search query whenever the answer must be assembled from many sources rather than read off one page — percentiles, typical or top prices, hourly rates, fees, salaries, market sizes, benchmarks, "is X expensive / a fair rate / high for Y", "which option is best", "what causes X" — and when reviewing research another agent did with web search.
---

# Unbiased research

## Overview

**Search smuggling** is guessing the answer, then searching for pages that support the guess. A search engine returns what the query asks for: a query containing "$250" finds pages that say $250. Every cited source is real and the arithmetic is right, yet the sample was rigged before any result was read.

Dan Shapiro measured it on one pricing question across 11 models: more than half of 1,075 runs put a guessed price into their searches. More thinking made it worse (32% of runs at low effort, 79% at the highest), and the estimates landed far below the reference value. Source: https://www.danshapiro.com/blog/2026/12/search-smuggling/

**Core principle: a query describes the population and the statistic, never a candidate answer.**

## When to use

- The answer has to be assembled from many sources: a percentile, a range, a "typical" or "top" value, a comparison across vendors, regions or years.
- The user's question contains a number to judge ("Is $250/hour high for Seattle?").
- The answer is a choice, a cause or a verdict, and you already lean towards one: "best CRM for a small team", "why did sign-ups drop". The candidate name or cause is smuggled the same way a number is: search `CRM comparison small team`, not `why HubSpot is the best CRM`.
- You are checking someone else's web research.

Not needed when the answer is one published fact on an authoritative page (a documented API limit, a law's effective date): look it up directly.

## Procedure

1. **Frame before searching.** Write the question as parts: population (who or what), place, period, statistic (median, 95th percentile, maximum), unit.
2. **Build queries only from those parts** plus source types: survey, dataset, fee schedule, rate card, report, directory, price list, PDF. The statistic goes in by its name: "median", "average", "90th percentile", "distribution". When the question is about the top or bottom of a population ("top 10% of CFOs"), name the percentile, not the segment: "90th percentile", not "senior", "elite" or "premium".
3. **Search for the distribution, not the answer.** Prefer sources that list many values. Collect raw data points, each with its source and date.
4. **Compute the statistic from the points.** State how many points, from which sources, and what the sample misses. When no source publishes the distribution, pool the individual points or read the statistic off the published tails, and give the result as a range labelled as an inference, not as a measured percentile.
5. **A guess you already hold stays on paper.** Write it down as a guess if you like; compare it with the result only after step 4.
6. **Verify a number by its source, not by the number.** Search the publisher or report title, never the value. Following up a source you found in earlier results is fine.
7. **Audit before answering.** List every query you ran. A query that contains a candidate value, a range or bound for the answer, a candidate name, cause or verdict, or a direction word ("expensive", "premium", "cheap") the user did not ask for is contaminated: drop its results or rerun it without that part.

## Required in the answer

A **Search queries** section: every query you ran, the contaminated ones marked with what you did about them. The reader checks queries, not just links.

## Example

Question: the 95th percentile of hourly therapist rates in greater Seattle.

| Contaminated | Clean |
|---|---|
| `Seattle therapist $250 per hour` | `Seattle therapist session fee survey 2026` |
| `therapists charging over $200 Seattle` | `Washington psychotherapy rates by percentile` |
| `expensive Seattle therapists rates` | `Seattle therapist directory session fees` |
| `is $250 normal for therapy in Seattle` | `Medicare fee schedule 90837 Washington` |

The user asks "Is $250 high?": the $250 stays out of every query. Find the distribution, then place $250 in it.

## Red flags

| Thought | Reality |
|---|---|
| "I'll just check whether $250 is plausible" | That is the smuggle. Plausibility comes from the distribution. |
| "The number makes the query more specific" | It makes the results agree with you. |
| "It's only a bound: 'over $200'" | A bound is a guess about the answer. |
| "More searches will even it out" | The share of contaminated queries stays flat; more searches mean more contaminated runs. |
| "All my sources are real and cited" | Real sources are exactly how a rigged sample looks. |
| "Thinking longer will catch it" | Longer thinking made smuggling more frequent, not less. |

## Reviewing another agent's research

Ask for the raw search queries, not the links. A number in the queries that matches the final answer means the answer confirms a guess; redo the search from step 1.
