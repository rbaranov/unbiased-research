# unbiased-research

An agent skill (Claude Code, Codex and other tools that read `SKILL.md`) against **search smuggling**: an agent guesses the answer, puts the guess into its search queries, and finds only pages that agree.

The problem was described and measured by Dan Shapiro in [Search smuggling](https://www.danshapiro.com/blog/2026/12/search-smuggling/): more than half of 1,075 agent runs on one pricing question put a guessed price into their searches, and longer thinking made it more frequent. The citations check out; the sample is rigged.

The skill gives the agent a search procedure for questions whose answer must be assembled from many sources (percentiles, typical prices, rates, salaries, benchmarks): queries describe the population and the statistic, never a candidate answer (a value, a name, a cause); the agent collects a distribution first and judges its own guess only afterwards; before answering it audits its own queries and lists them for the reader.

## Install

Claude Code, as a plugin (the skill plus the optional query check):

```bash
claude plugin marketplace add rbaranov/unbiased-research
claude plugin install unbiased-research@unbiased-research
```

Other agents (Codex and others that read `SKILL.md`): copy `skills/unbiased-research` wherever your tool reads skills, for example `~/.agents/skills/`. Only the skill works there.

## Two ways to use it

**The skill alone** (default). The agent may load it by itself on questions like "what do the top 10% of X charge", but not always, and sometimes only after its first searches. For research that matters, call it explicitly: `/unbiased-research:unbiased-research`, or "use the unbiased-research skill" in the prompt.

**The skill plus a query check.** A hook reads every outgoing web-search query (WebSearch, search tools from MCP servers, search-engine pages opened with WebFetch or a browser) and asks a small model whether the query carries a hypothesis about the answer that the question does not: a guessed value or range, a candidate name or cause, a word like "expensive" or "best". It works whether or not the skill was loaded, in subagents too.

| Mode | A query with a hypothesis |
|---|---|
| `off` (default) | is not checked |
| `warn` | is sent; the agent gets a note that its results lean towards the guess |
| `block` | is not sent; the agent gets the reason and rewrites the query. Sending exactly the same query again goes through, for terms that belong there (a product name, a source already found) |

Switch with a command, for this computer or for the current project:

```text
/unbiased-research:mode block
/unbiased-research:mode warn --project
/unbiased-research:mode off
/unbiased-research:mode status
```

The project setting wins over the computer one; the environment variable `UNBIASED_RESEARCH_MODE` wins over both (handy for a single `claude -p` run). Settings live in `~/.config/unbiased-research/config.json` and `<project>/.claude/unbiased-research.json`.

Cost and speed: queries that only reuse the question's words and neutral words like "survey" or "percentile" pass without a model call. Others take one call to Haiku: about five seconds through the `claude` command, or a direct API call when `ANTHROPIC_API_KEY` is set (expected to be faster). If the check fails for any reason, the query goes through.

To see what the check decided, set `UNBIASED_RESEARCH_LOG=/path/to/file.jsonl` before starting Claude Code.

While the check is on, the plugin keeps your last five messages per session in the plugin's data folder, to know what each search is for. The question and the query are sent to the model that judges them.

How it works in detail, and how to verify it: [docs/hook-design.md](docs/hook-design.md).

## License

© 2026 rbaranov. Licensed under [Creative Commons Attribution 4.0 International (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/): you may copy, adapt and redistribute it, including commercially, as long as you credit the author and link to this repository and the license.

Suggested credit: *"unbiased-research" by rbaranov, https://github.com/rbaranov/unbiased-research, CC BY 4.0.*
