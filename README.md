# unbiased-research

An agent skill (Claude Code, Codex and other tools that read `SKILL.md`) against **search smuggling**: an agent guesses the answer, puts the guess into its search queries, and finds only pages that agree.

The problem was described and measured by Dan Shapiro in [Search smuggling](https://www.danshapiro.com/blog/2026/12/search-smuggling/): over half of 1,075 agent runs on one pricing question put a guessed price into their searches, and longer thinking made it more frequent. The citations check out; the sample is rigged.

The skill gives the agent a search procedure for questions whose answer must be assembled from many sources (percentiles, typical prices, rates, salaries, benchmarks): queries describe the population and the statistic, never a candidate value; the agent collects a distribution first and judges its own guess only afterwards; before answering it audits its own queries and lists them for the reader.

## Install

Claude Code:

```bash
git clone https://github.com/rbaranov/unbiased-research.git
ln -s "$PWD/unbiased-research/unbiased-research" ~/.claude/skills/unbiased-research
```

Other agents: put the `unbiased-research` folder wherever your tool reads skills (for example `~/.agents/skills/`).

The skill triggers by itself on questions like "what do the top 10% of X charge" or "is $Y a fair rate for Z". To call it explicitly in Claude Code: `/unbiased-research`.

## License

MIT
