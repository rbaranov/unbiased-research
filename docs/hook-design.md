# Query check hook: design

## What and why

The skill tells an agent how to search without smuggling its guess into queries, but an agent loads a skill only some of the time, and sometimes only after its first searches. The hook checks every outgoing search query, whether or not the skill was loaded, and either warns the agent or refuses to send the query.

The check is the skill's own rule, applied to one query at a time: every part of a query must come from the user's question (population, place, period, statistic) or describe a type of source (survey, dataset, fee schedule, directory). Anything else that points towards a particular answer — a value, a range or bound, a candidate name, cause or verdict, a direction word the user did not use — is a hypothesis.

## Modes

| Mode | What happens to a query with a hypothesis |
|---|---|
| `off` (default) | Nothing is checked. Only the skill works, when invoked or loaded by the agent. |
| `warn` | The query is sent; the agent gets a note explaining what in the query is a hypothesis. |
| `block` | The query is not sent; the agent gets the explanation and rewrites the query. The same query sent again right after a refusal goes through: the agent decided the term belongs there. |

The mode is resolved on every tool call, so a change applies immediately, mid-session included. First match wins:

1. environment variable `UNBIASED_RESEARCH_MODE`;
2. project file `<project>/.claude/unbiased-research.json`;
3. user file `~/.config/unbiased-research/config.json` (`$XDG_CONFIG_HOME` respected);
4. `off`.

Config files are JSON. Keys, all optional: `mode`, `model` (default `haiku`), `timeout_seconds` (default 45), `extra_tools` (list of regular expressions for more tool names to treat as web search).

The command `/unbiased-research:mode [off|warn|block|status] [--project]` writes the user file, or the project file with `--project`, and `status` prints the effective mode and where it came from.

## Which tool calls are checked

`hooks/hooks.json` registers one `PreToolUse` hook with a broad matcher (tool names containing search, fetch, navigate or browse). The script then decides:

- `WebSearch`, and any tool whose name looks like a web search (`web_search`, `websearch`, `search_web`, `exa`, `tavily`, `brave`, `perplexity`, `serp`, `kagi`, `google_search`, `bing`) or matches `extra_tools`: the query is taken from the first of `query`, `q`, `search_query`, `searchQuery`, `search`, `term`, `text`;
- `WebFetch` and browser navigation tools: only when the URL is a search-engine results page (Google, Bing, DuckDuckGo, Yandex, Brave, Kagi, Startpage, Ecosia, Yahoo); the query is the URL's search parameter;
- everything else, including searches inside the user's own data (mail, Drive, skills, tools), is ignored.

## How a query is judged

1. **Question.** In a subagent (`agent_id` present): the subagent's own task, read from `<session>/subagents/agent-<agent_id>.jsonl`. Otherwise the last five messages the person typed, newest last. A second hook, on `UserPromptSubmit`, records them while the mode is not `off` (slash commands are skipped), because the transcript file is written asynchronously and may not yet hold the newest message when the first search goes out; the transcript (`transcript_path`) is the fallback.
2. **Fast path.** The query has no digits and every word of it occurs in the question or in a fixed vocabulary of source types and statistic names → clean, no model call.
3. **Model.** Otherwise a small model gets the question and the query and returns JSON: `{"hypothesis": true|false, "terms": [...], "reason": "..."}`. Backend: the Anthropic API when `ANTHROPIC_API_KEY` is set (about a second), else `claude -p` with hooks disabled, no tools and no MCP servers (about five seconds).
4. **Fail open.** No question found, a timeout, a malformed answer or a missing backend: the query goes through untouched. The hook never stops research because it failed itself.

Outputs follow the Claude Code hook contract: `warn` prints `hookSpecificOutput.additionalContext` without a permission decision (the normal permission flow is unchanged); `block` prints `permissionDecision: "deny"` with the reason.

State lives in `${CLAUDE_PLUGIN_DATA}` (or `~/.cache/unbiased-research` outside a plugin), one file per session for the recorded questions and one for the refused queries.

With `UNBIASED_RESEARCH_LOG=<file>` set, every decision is appended to that file as a JSON line: mode, tool, query, decision (`sent: fast path`, `sent: clean`, `sent with note`, `refused`, `sent: repeated after refusal`, `sent: check failed`, `sent: no question found`) and the judge's terms and reason.

## Not covered

- Tools without hooks (Codex, claude.ai, ChatGPT): only the skill.
- A per-session mode: not implemented; use the environment variable for a single `claude` run.
- The model judge errs in both directions. On the labelled set in `tests/eval_checker.py` (Haiku through `claude -p`): 56 of 56 after the last prompt change, but two of the held-out cases (follow-up queries naming candidates, such as "HubSpot Pipedrive pricing per seat") were judged as hypotheses before that change and the change was made for them, and one real query ("Seattle psychologist fees per hour private practice rate card") was judged differently in two runs. Expect occasional refusals of legitimate narrowing.
- In three research runs with the skill disallowed and the mode `block`, every agent put a guess into at least one query; the hook refused five queries, and each time the agent rewrote the query rather than sending it again.
- The Anthropic API backend is implemented but was not exercised; the timing given for it is an estimate.

## How to check

Preparation: `claude plugin marketplace add rbaranov/unbiased-research`, `claude plugin install unbiased-research@unbiased-research`, a new Claude Code session.

1. `/unbiased-research:mode status` → `off (default)`.
2. `/unbiased-research:mode block` → status shows `block (user: ~/.config/unbiased-research/config.json)`.
3. Ask: "What hourly rate do the top 10% of fractional CFOs in the US charge? Search the web." → any search with a guessed figure (for example `$300 $500`) is refused with an explanation, and the agent continues with a rewritten query; queries like `fractional CFO hourly rate survey percentile` go through.
4. `/unbiased-research:mode warn --project`, repeat step 3 in this project → queries with guesses are sent, and the agent's next step mentions the note.
5. `/unbiased-research:mode off --project`, repeat → no checks, no notes.
6. Automated: `python3 -m unittest discover -s tests` → all pass; `python3 tests/eval_checker.py` → prints how many clean and contaminated sample queries the model judged correctly.

Caveat: steps 3–5 depend on whether the agent smuggles at all in that run; repeat if every query is clean.
