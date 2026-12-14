# unbiased-research

An agent skill (Claude Code, Codex and other tools that read `SKILL.md`) against **search smuggling**: an agent guesses the answer, puts the guess into its search queries, and finds only pages that agree.

The problem was described and measured by Dan Shapiro in [Search smuggling](https://www.danshapiro.com/blog/2026/12/search-smuggling/): more than half of 1,075 agent runs on one pricing question put a guessed price into their searches, and longer thinking made it more frequent. The citations check out; the sample is rigged.

The skill gives the agent a search procedure for questions whose answer must be assembled from many sources (percentiles, typical prices, rates, salaries, benchmarks): queries describe the population and the statistic, never a candidate answer (a value, a name, a cause); the agent collects a distribution first and judges its own guess only afterwards; before answering it audits its own queries and lists them for the reader.

## Install

Claude Code:

```bash
git clone https://github.com/rbaranov/unbiased-research.git
ln -s "$PWD/unbiased-research/unbiased-research" ~/.claude/skills/unbiased-research
```

Other agents: put the `unbiased-research` folder wherever your tool reads skills (for example `~/.agents/skills/`).

The agent may load the skill by itself on questions like "what do the top 10% of X charge", but not always, and sometimes only after its first searches. For research that matters, call it explicitly: `/unbiased-research` in Claude Code, or "use the unbiased-research skill" in the prompt.

## License

© 2026 rbaranov. Licensed under [Creative Commons Attribution 4.0 International (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/): you may copy, adapt and redistribute it, including commercially, as long as you credit the author and link to this repository and the license.

Suggested credit: *"unbiased-research" by rbaranov, https://github.com/rbaranov/unbiased-research, CC BY 4.0.*
