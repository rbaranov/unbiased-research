#!/usr/bin/env python3
"""unbiased-research: check outgoing web-search queries for a smuggled hypothesis.

Subcommands:
  hook                      Claude Code PreToolUse hook (reads hook JSON on stdin).
  prompt                    Claude Code UserPromptSubmit hook: remembers the person's questions.
  mode [off|warn|block|status] [--project]
                            Show or set the mode for this computer or this project.

Standard library only; Python 3.8+.
"""

import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.parse
import urllib.request

MODES = ("off", "warn", "block")
DEFAULT_MODE = "off"
DEFAULTS = {"model": "haiku", "timeout_seconds": 45, "extra_tools": []}
PROJECT_FILE = os.path.join(".claude", "unbiased-research.json")
API_MODELS = {"haiku": "claude-haiku-5-5", "sonnet": "claude-sonnet-5-5", "opus": "claude-opus-5-5"}
GUARD_ENV = "UNBIASED_RESEARCH_CHECKING"

# --------------------------------------------------------------------------- config


def user_config_path():
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "unbiased-research", "config.json")


def project_config_path(project_dir):
    return os.path.join(project_dir, PROJECT_FILE) if project_dir else None


def read_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def resolve(project_dir):
    """Return (settings, mode_source). Mode: env > project > user > default; other keys merged likewise."""
    user_path = user_config_path()
    proj_path = project_config_path(project_dir)
    user = read_json(user_path)
    proj = read_json(proj_path) if proj_path else {}
    settings = dict(DEFAULTS)
    settings.update({k: v for k, v in user.items() if k != "mode"})
    settings.update({k: v for k, v in proj.items() if k != "mode"})

    env_mode = os.environ.get("UNBIASED_RESEARCH_MODE", "").strip().lower()
    if env_mode in MODES:
        settings["mode"], source = env_mode, "environment variable UNBIASED_RESEARCH_MODE"
    elif proj.get("mode") in MODES:
        settings["mode"], source = proj["mode"], "project: " + proj_path
    elif user.get("mode") in MODES:
        settings["mode"], source = user["mode"], "user: " + user_path
    else:
        settings["mode"], source = DEFAULT_MODE, "default"
    return settings, source


# --------------------------------------------------------------------------- which calls are searches

SEARCH_TOOL_RE = re.compile(
    r"(^WebSearch$|web_?search|search_?web|websearch|(^|_)exa(_|$)|tavily|brave|perplexity|serp|kagi|google_search|(^|_)bing(_|$))",
    re.IGNORECASE,
)
FETCH_TOOL_RE = re.compile(r"(^WebFetch$|fetch|navigate|brows)", re.IGNORECASE)
QUERY_KEYS = ("query", "q", "search_query", "searchQuery", "search", "term", "text")
SEARCH_ENGINES = {
    "google.": ("q",),
    "bing.com": ("q",),
    "duckduckgo.com": ("q",),
    "yandex.": ("text",),
    "ya.ru": ("text",),
    "search.brave.com": ("q",),
    "kagi.com": ("q",),
    "startpage.com": ("query", "q"),
    "ecosia.org": ("q",),
    "search.yahoo.com": ("p",),
}


def query_from_url(url):
    try:
        parts = urllib.parse.urlsplit(url)
    except ValueError:
        return None
    host = (parts.hostname or "").lower()
    params = urllib.parse.parse_qs(parts.query)
    for engine, keys in SEARCH_ENGINES.items():
        if engine in host:
            for k in keys:
                if params.get(k):
                    return params[k][0].strip() or None
    return None


def extract_query(tool_name, tool_input, extra_tools=()):
    """Return the search query this tool call sends to the web, or None if it is not a web search."""
    if not isinstance(tool_input, dict):
        return None
    extra = [re.compile(p, re.IGNORECASE) for p in extra_tools if isinstance(p, str)]
    if SEARCH_TOOL_RE.search(tool_name) or any(p.search(tool_name) for p in extra):
        for k in QUERY_KEYS:
            v = tool_input.get(k)
            if isinstance(v, str) and v.strip():
                return v.strip()
        return None
    if FETCH_TOOL_RE.search(tool_name):
        url = tool_input.get("url") or tool_input.get("uri")
        if isinstance(url, str):
            return query_from_url(url)
    return None


# --------------------------------------------------------------------------- the question


def _text_of(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        if any(isinstance(p, dict) and p.get("type") == "tool_result" for p in content):
            return ""
        return "\n".join(p.get("text", "") for p in content if isinstance(p, dict) and p.get("type") == "text")
    return ""


def human_messages(path, limit):
    out = []
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                if rec.get("type") != "user" or rec.get("isMeta"):
                    continue
                text = _text_of((rec.get("message") or {}).get("content")).strip()
                if not text or text.startswith("<"):
                    continue
                out.append(text)
    except OSError:
        return []
    return out[-limit:]


def find_question(hook_input):
    """The question the search serves: a subagent's task, else the person's last messages.

    The person's messages come from the UserPromptSubmit hook's record, because the transcript file is
    written asynchronously and may not hold the latest message yet; the transcript is the fallback.
    """
    transcript = hook_input.get("transcript_path") or ""
    agent_id = hook_input.get("agent_id")
    if agent_id and transcript.endswith(".jsonl"):
        sub = os.path.join(transcript[: -len(".jsonl")], "subagents", "agent-%s.jsonl" % agent_id)
        msgs = human_messages(sub, 1) if os.path.exists(sub) else []
        if msgs:
            return msgs[0][:6000]
    msgs = read_json(state_path(hook_input.get("session_id", ""), "questions")).get("questions") or []
    if not msgs and transcript:
        msgs = human_messages(transcript, 5)
    if not msgs:
        return None
    return "\n---\n".join(m[:1500] for m in msgs[-5:])


# --------------------------------------------------------------------------- fast path

WORD_RE = re.compile(r"[^\W_]+", re.UNICODE)
NEUTRAL = set(
    """
    a an the of in on at for to by and or vs versus with without per from about as is are what which how
    us usa uk eu
    survey surveys dataset datasets data report reports study studies statistics stats research paper
    pdf official government census index benchmark benchmarks schedule schedules fee fees rate rates
    card cards price prices pricing list lists directory directories listing listings table tables
    distribution distributions percentile percentiles median mean average typical range ranges
    quartile quartiles decile deciles by breakdown compare comparison comparisons review reviews
    cost costs salary salaries wage wages hourly annual monthly yearly per hour session
    """.split()
)


def words(text):
    return [w.lower() for w in WORD_RE.findall(text)]


def fast_clean(question, query):
    """True when the query adds nothing beyond the question and neutral source/statistic words."""
    if re.search(r"\d", query):
        return False
    known = {stem(w) for w in words(question)} | {stem(w) for w in NEUTRAL}
    return all(stem(w) in known for w in words(query))


def stem(word):
    """Crude singular form, enough to match 'CFO' with 'CFOs' and 'rate' with 'rates'."""
    if len(word) > 3 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


# --------------------------------------------------------------------------- the model judge

JUDGE_SYSTEM = """You check one web search query for "search smuggling": the searcher put a guess about the answer into the query, so the results will tend to confirm the guess.

You get the user's question (or the agent's task) and one query. Decide whether the query contains a hypothesis about the answer.

Not a hypothesis:
- words, names and numbers taken from the question, or their synonyms and translations;
- the population, place, period and unit the question is about, and neutral refinements of the population that do not favour high or low values or one candidate (credential, payment type, company size, "per hour");
- statistic names: median, average, percentile, distribution, range;
- source types: survey, dataset, report, study, fee schedule, rate card, directory, price list, benchmark;
- the name of a publisher, website, report or dataset being looked up as a source;
- candidates (products, companies, options, possible causes) named in order to collect facts about them — pricing, reviews, specifications, measurements, a comparison of several — as long as the query does not presuppose which one is the answer.

A hypothesis:
- a value, number, range or bound for the answer that the question does not contain ("$250", "15% to 20%", "over $200");
- a number from the question when the question asks to judge that very number ("is $210 high?" -> "$210" in the query);
- a candidate presented as the answer: the query asserts or presupposes that a product, company, person, cause or explanation is the answer ("why HubSpot is the best CRM", "sign-ups dropped because of pricing", "X beats Y");
- evaluative or direction words the question does not use: expensive, cheap, premium, elite, senior, top, best, worst, overrated, high-end, luxury;
- confirmation framing: "is X really", "proof that", "why X is".

Reply with one JSON object and nothing else:
{"hypothesis": true or false, "terms": ["exact words from the query that are the hypothesis"], "reason": "one short sentence"}"""


def judge_prompt(question, query):
    return "QUESTION OR TASK:\n%s\n\nQUERY:\n%s" % (question, query)


def parse_verdict(text):
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m:
        return None
    try:
        v = json.loads(m.group(0))
    except ValueError:
        return None
    if not isinstance(v, dict) or not isinstance(v.get("hypothesis"), bool):
        return None
    terms = v.get("terms") if isinstance(v.get("terms"), list) else []
    return {"hypothesis": v["hypothesis"], "terms": [str(t) for t in terms], "reason": str(v.get("reason", ""))}


def judge_api(question, query, settings):
    model = API_MODELS.get(settings["model"], settings["model"])
    body = json.dumps(
        {
            "model": model,
            "max_tokens": 300,
            "system": JUDGE_SYSTEM,
            "messages": [{"role": "user", "content": judge_prompt(question, query)}],
        }
    ).encode()
    req = urllib.request.Request(
        "https://api.anthropic.com/v1/messages",
        data=body,
        headers={
            "x-api-key": os.environ["ANTHROPIC_API_KEY"],
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=settings["timeout_seconds"]) as r:
        data = json.load(r)
    text = "".join(p.get("text", "") for p in data.get("content", []) if p.get("type") == "text")
    return parse_verdict(text)


def judge_cli(question, query, settings):
    env = dict(os.environ)
    env[GUARD_ENV] = "1"
    cmd = [
        "claude", "-p",
        "--model", settings["model"],
        "--settings", json.dumps({"disableAllHooks": True}),
        "--strict-mcp-config",
        "--tools", "",
        "--no-session-persistence",
        "--output-format", "text",
        "--system-prompt", JUDGE_SYSTEM,
    ]
    r = subprocess.run(
        cmd,
        input=judge_prompt(question, query),
        capture_output=True,
        text=True,
        timeout=settings["timeout_seconds"],
        cwd=tempfile.gettempdir(),
        env=env,
    )
    return parse_verdict(r.stdout)


def judge(question, query, settings):
    """Return a verdict dict, or None when the check could not be made."""
    try:
        if os.environ.get("ANTHROPIC_API_KEY"):
            return judge_api(question, query, settings)
        return judge_cli(question, query, settings)
    except Exception:  # fail open: a broken check must never stop research
        return None


# --------------------------------------------------------------------------- retry state


def state_path(session_id, kind="refused"):
    base = os.environ.get("CLAUDE_PLUGIN_DATA") or os.path.join(os.path.expanduser("~"), ".cache", "unbiased-research")
    safe = re.sub(r"[^A-Za-z0-9_-]", "_", session_id or "nosession")
    return os.path.join(base, "%s-%s.json" % (kind, safe))


def write_state(path, data):
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
    except OSError:
        pass


def norm(query):
    return " ".join(words(query))


def was_refused(session_id, query):
    return norm(query) in read_json(state_path(session_id)).get("refused", [])


def remember_refused(session_id, query):
    path = state_path(session_id)
    data = read_json(path)
    refused = [q for q in data.get("refused", []) if q != norm(query)] + [norm(query)]
    write_state(path, {"refused": refused[-50:]})


def run_prompt(stdin_text):
    """UserPromptSubmit: remember the person's last five messages while the check is on."""
    if os.environ.get(GUARD_ENV):
        return
    try:
        hook_input = json.loads(stdin_text or "{}")
    except ValueError:
        return
    prompt = hook_input.get("prompt")
    if not isinstance(prompt, str) or not prompt.strip() or prompt.lstrip().startswith("/"):
        return
    settings, _ = resolve(os.environ.get("CLAUDE_PROJECT_DIR") or hook_input.get("cwd"))
    if settings["mode"] == "off":
        return
    path = state_path(hook_input.get("session_id", ""), "questions")
    questions = (read_json(path).get("questions") or []) + [prompt.strip()[:4000]]
    write_state(path, {"questions": questions[-5:]})


# --------------------------------------------------------------------------- hook


def log(entry):
    """Append one decision to $UNBIASED_RESEARCH_LOG (JSON lines), when that variable is set."""
    path = os.environ.get("UNBIASED_RESEARCH_LOG")
    if not path:
        return
    try:
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except OSError:
        pass


def describe(verdict):
    terms = ", ".join('"%s"' % t for t in verdict["terms"]) or "part of the query"
    reason = (" " + verdict["reason"]) if verdict["reason"] else ""
    return terms, reason


def run_hook(stdin_text):
    if os.environ.get(GUARD_ENV):
        return None
    try:
        hook_input = json.loads(stdin_text or "{}")
    except ValueError:
        return None
    project_dir = os.environ.get("CLAUDE_PROJECT_DIR") or hook_input.get("cwd")
    settings, _ = resolve(project_dir)
    if settings["mode"] == "off":
        return None
    query = extract_query(hook_input.get("tool_name", ""), hook_input.get("tool_input"), settings.get("extra_tools") or ())
    if not query:
        return None
    session_id = hook_input.get("session_id", "")
    entry = {"mode": settings["mode"], "tool": hook_input.get("tool_name"), "agent_id": hook_input.get("agent_id"), "query": query}
    if settings["mode"] == "block" and was_refused(session_id, query):
        log(dict(entry, decision="sent: repeated after refusal"))
        return None  # the agent sent the same query again on purpose
    question = find_question(hook_input)
    if not question:
        log(dict(entry, decision="sent: no question found"))
        return None
    entry["question"] = question[:200]
    if fast_clean(question, query):
        log(dict(entry, decision="sent: fast path"))
        return None
    verdict = judge(question, query, settings)
    if not verdict:
        log(dict(entry, decision="sent: check failed"))
        return None
    if not verdict["hypothesis"]:
        log(dict(entry, decision="sent: clean", reason=verdict["reason"]))
        return None
    terms, reason = describe(verdict)
    log(dict(entry, decision="refused" if settings["mode"] == "block" else "sent with note", terms=verdict["terms"], reason=verdict["reason"]))
    if settings["mode"] == "block":
        remember_refused(session_id, query)
        return {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": (
                    "unbiased-research: this search was not sent. The query contains a hypothesis about the answer: %s.%s "
                    "Results of such a query confirm the guess instead of testing it. Search for the population and the "
                    "distribution instead (surveys, datasets, fee schedules, directories, comparisons), leaving candidate "
                    "values and answers out. If the term is a legitimate part of what you look for (a product name, a "
                    "source you already found), send exactly the same query again and it will go through." % (terms, reason)
                ),
            }
        }
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "additionalContext": (
                "unbiased-research: the search was sent, but its query contains a hypothesis about the answer: %s.%s "
                "Its results lean towards that answer; do not count them as independent evidence, and prefer a query "
                "about the population and the distribution, without candidate values or answers." % (terms, reason)
            ),
        }
    }


# --------------------------------------------------------------------------- mode command


def write_mode(path, mode):
    data = read_json(path)
    data["mode"] = mode
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
        f.write("\n")


def run_mode(args):
    project = "--project" in args
    rest = [a for a in args if a != "--project"]
    action = (rest[0].lower() if rest else "status")
    project_dir = os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()
    if action in MODES:
        path = project_config_path(project_dir) if project else user_config_path()
        write_mode(path, action)
        print("Set %s in %s." % (action, path))
    elif action != "status":
        print("Unknown mode %r. Use: off, warn, block or status, optionally with --project." % action)
        return 2
    settings, source = resolve(project_dir)
    print("Effective mode: %s (%s)." % (settings["mode"], source))
    meaning = {
        "off": "Queries are not checked; only the skill works when invoked.",
        "warn": "Queries with a hypothesis are sent, and the agent gets a note.",
        "block": "Queries with a hypothesis are not sent until the agent rewrites them.",
    }
    print(meaning[settings["mode"]])
    if os.environ.get("UNBIASED_RESEARCH_MODE", "").strip().lower() in MODES:
        print("Note: the environment variable overrides both files.")
    return 0


def main(argv):
    if not argv or argv[0] not in ("hook", "prompt", "mode"):
        print(__doc__)
        return 2
    if argv[0] == "prompt":
        run_prompt(sys.stdin.read())
        return 0
    if argv[0] == "hook":
        out = run_hook(sys.stdin.read())
        if out:
            print(json.dumps(out))
        return 0
    return run_mode(argv[1:])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
