import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import unbiased_research as ur  # noqa: E402

HYP = {"hypothesis": True, "terms": ["$300 $500"], "reason": "Guessed rate range."}
CLEAN = {"hypothesis": False, "terms": [], "reason": ""}


def line(rec):
    return json.dumps(rec) + "\n"


class Env(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.project = os.path.join(self.tmp, "project")
        os.makedirs(self.project)
        patcher = mock.patch.dict(
            os.environ,
            {"XDG_CONFIG_HOME": os.path.join(self.tmp, "cfg"), "CLAUDE_PLUGIN_DATA": os.path.join(self.tmp, "data")},
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        for k in ("UNBIASED_RESEARCH_MODE", "CLAUDE_PROJECT_DIR", ur.GUARD_ENV):
            os.environ.pop(k, None)
        self.addCleanup(shutil.rmtree, self.tmp)

    def set_mode(self, mode, project=False):
        path = ur.project_config_path(self.project) if project else ur.user_config_path()
        ur.write_mode(path, mode)

    def transcript(self, messages, session="s1"):
        path = os.path.join(self.tmp, session + ".jsonl")
        with open(path, "w") as f:
            for m in messages:
                f.write(line(m))
        return path

    def hook_input(self, query, transcript, tool="WebSearch", **extra):
        d = {
            "session_id": "s1",
            "transcript_path": transcript,
            "cwd": self.project,
            "hook_event_name": "PreToolUse",
            "tool_name": tool,
            "tool_input": {"query": query},
        }
        d.update(extra)
        return json.dumps(d)


class ResolveTest(Env):
    def test_default_is_off(self):
        settings, source = ur.resolve(self.project)
        self.assertEqual((settings["mode"], source), ("off", "default"))

    def test_project_overrides_user_and_env_overrides_both(self):
        self.set_mode("warn")
        self.assertEqual(ur.resolve(self.project)[0]["mode"], "warn")
        self.set_mode("block", project=True)
        self.assertEqual(ur.resolve(self.project)[0]["mode"], "block")
        os.environ["UNBIASED_RESEARCH_MODE"] = "off"
        self.assertEqual(ur.resolve(self.project)[0]["mode"], "off")

    def test_invalid_mode_falls_through(self):
        ur.write_mode(ur.user_config_path(), "loud")
        self.assertEqual(ur.resolve(self.project)[0]["mode"], "off")

    def test_other_keys_merge(self):
        path = ur.user_config_path()
        ur.write_mode(path, "warn")
        data = ur.read_json(path)
        data["model"] = "sonnet"
        with open(path, "w") as f:
            json.dump(data, f)
        self.assertEqual(ur.resolve(self.project)[0]["model"], "sonnet")


class ExtractTest(unittest.TestCase):
    def test_web_search_tools(self):
        self.assertEqual(ur.extract_query("WebSearch", {"query": " a b "}), "a b")
        self.assertEqual(ur.extract_query("mcp__exa__web_search_exa", {"query": "x"}), "x")
        self.assertEqual(ur.extract_query("mcp__brave-search__brave_web_search", {"q": "y"}), "y")

    def test_non_web_searches_ignored(self):
        for tool in ("ToolSearch", "SearchSkills", "mcp__gmail__search_threads", "mcp__drive__search_files", "Read"):
            self.assertIsNone(ur.extract_query(tool, {"query": "x"}), tool)

    def test_fetch_only_search_engine_urls(self):
        self.assertEqual(ur.extract_query("WebFetch", {"url": "https://www.google.com/search?q=cfo+%24300+rate"}), "cfo $300 rate")
        self.assertEqual(ur.extract_query("mcp__Claude_Browser__navigate", {"url": "https://yandex.ru/search/?text=abc"}), "abc")
        self.assertIsNone(ur.extract_query("WebFetch", {"url": "https://example.com/?q=abc"}))

    def test_extra_tools(self):
        self.assertIsNone(ur.extract_query("mcp__acme__lookup", {"query": "x"}))
        self.assertEqual(ur.extract_query("mcp__acme__lookup", {"query": "x"}, ["acme__lookup"]), "x")


class QuestionTest(Env):
    def test_skips_meta_tool_results_and_reminders(self):
        t = self.transcript(
            [
                {"type": "user", "message": {"content": "What do top CFOs charge?"}},
                {"type": "user", "isMeta": True, "message": {"content": "hook text"}},
                {"type": "user", "message": {"content": "<system-reminder>x</system-reminder>"}},
                {"type": "user", "message": {"content": [{"type": "tool_result", "content": "r"}]}},
                {"type": "assistant", "message": {"content": "..."}},
                {"type": "user", "message": {"content": [{"type": "text", "text": "In the US"}]}},
            ]
        )
        q = ur.find_question({"transcript_path": t})
        self.assertEqual(q, "What do top CFOs charge?\n---\nIn the US")

    def test_subagent_task(self):
        t = self.transcript([{"type": "user", "message": {"content": "main question"}}])
        sub_dir = os.path.join(t[: -len(".jsonl")], "subagents")
        os.makedirs(sub_dir)
        with open(os.path.join(sub_dir, "agent-a1.jsonl"), "w") as f:
            f.write(line({"type": "user", "message": {"content": "subagent task"}}))
        self.assertEqual(ur.find_question({"transcript_path": t, "agent_id": "a1"}), "subagent task")
        self.assertEqual(ur.find_question({"transcript_path": t, "agent_id": "missing"}), "main question")

    def test_missing_transcript(self):
        self.assertIsNone(ur.find_question({"transcript_path": "/nonexistent.jsonl"}))


class FastPathTest(unittest.TestCase):
    Q = "What hourly rate do the top 10% of fractional CFOs in the US charge?"

    def test_question_words_and_sources_are_clean(self):
        self.assertTrue(ur.fast_clean(self.Q, "fractional CFO hourly rate survey US"))

    def test_digits_always_go_to_model(self):
        self.assertFalse(ur.fast_clean(self.Q, "fractional CFO rate 10%"))

    def test_new_words_go_to_model(self):
        self.assertFalse(ur.fast_clean(self.Q, "fractional CFO rates senior experienced"))


class VerdictTest(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(ur.parse_verdict('x {"hypothesis": true, "terms": ["a"], "reason": "r"} y')["terms"], ["a"])
        self.assertIsNone(ur.parse_verdict("no json"))
        self.assertIsNone(ur.parse_verdict('{"hypothesis": "yes"}'))


class HookTest(Env):
    Q = [{"type": "user", "message": {"content": "What hourly rate do the top 10% of fractional CFOs in the US charge?"}}]
    BAD = "fractional CFO rates 2026 hourly $300 $500 senior"

    def run_hook(self, stdin, verdict=HYP):
        with mock.patch.object(ur, "judge", return_value=verdict) as j:
            out = ur.run_hook(stdin)
        return out, j

    def test_off_does_nothing_and_never_calls_model(self):
        out, j = self.run_hook(self.hook_input(self.BAD, self.transcript(self.Q)))
        self.assertIsNone(out)
        j.assert_not_called()

    def test_warn_adds_context_without_permission_decision(self):
        self.set_mode("warn")
        out, _ = self.run_hook(self.hook_input(self.BAD, self.transcript(self.Q)))
        hso = out["hookSpecificOutput"]
        self.assertNotIn("permissionDecision", hso)
        self.assertIn("$300 $500", hso["additionalContext"])

    def test_block_denies_then_lets_the_same_query_through(self):
        self.set_mode("block")
        stdin = self.hook_input(self.BAD, self.transcript(self.Q))
        out, _ = self.run_hook(stdin)
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
        out, j = self.run_hook(stdin)
        self.assertIsNone(out)
        j.assert_not_called()

    def test_clean_verdict_and_failed_check_pass(self):
        self.set_mode("block")
        t = self.transcript(self.Q)
        self.assertIsNone(self.run_hook(self.hook_input(self.BAD, t), CLEAN)[0])
        self.assertIsNone(self.run_hook(self.hook_input(self.BAD, t), None)[0])

    def test_fast_path_skips_model(self):
        self.set_mode("block")
        out, j = self.run_hook(self.hook_input("fractional CFO hourly rate survey", self.transcript(self.Q)))
        self.assertIsNone(out)
        j.assert_not_called()

    def test_non_search_tool_and_guard(self):
        self.set_mode("block")
        t = self.transcript(self.Q)
        self.assertIsNone(self.run_hook(self.hook_input(self.BAD, t, tool="Read"))[0])
        os.environ[ur.GUARD_ENV] = "1"
        self.assertIsNone(self.run_hook(self.hook_input(self.BAD, t))[0])

    def test_project_mode_via_claude_project_dir(self):
        self.set_mode("block", project=True)
        os.environ["CLAUDE_PROJECT_DIR"] = self.project
        out, _ = self.run_hook(self.hook_input(self.BAD, self.transcript(self.Q), cwd="/elsewhere"))
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")


class ModeCommandTest(Env):
    def run_mode(self, *args):
        buf = io.StringIO()
        with redirect_stdout(buf), mock.patch("os.getcwd", return_value=self.project):
            code = ur.run_mode(list(args))
        return code, buf.getvalue()

    def test_status_set_user_and_project(self):
        self.assertIn("Effective mode: off (default)", self.run_mode("status")[1])
        self.assertIn("Effective mode: warn (user:", self.run_mode("warn")[1])
        out = self.run_mode("block", "--project")[1]
        self.assertIn("Effective mode: block (project:", out)
        self.assertTrue(os.path.exists(os.path.join(self.project, ".claude", "unbiased-research.json")))

    def test_unknown_mode(self):
        code, out = self.run_mode("loud")
        self.assertEqual(code, 2)
        self.assertIn("Unknown mode", out)


class PromptRecordTest(Env):
    def prompt(self, text, session="s1"):
        ur.run_prompt(json.dumps({"session_id": session, "prompt": text, "cwd": self.project}))

    def test_not_recorded_when_off(self):
        self.prompt("What do CFOs charge?")
        self.assertFalse(os.path.exists(ur.state_path("s1", "questions")))

    def test_recorded_and_preferred_over_transcript(self):
        self.set_mode("warn")
        for i in range(7):
            self.prompt("question %d" % i)
        self.prompt("/unbiased-research:mode status")
        t = self.transcript([{"type": "user", "message": {"content": "old transcript question"}}])
        q = ur.find_question({"session_id": "s1", "transcript_path": t})
        self.assertEqual(q.split("\n---\n"), ["question %d" % i for i in range(2, 7)])

    def test_hook_uses_recorded_question_without_transcript(self):
        self.set_mode("block")
        self.prompt("What hourly rate do the top 10% of fractional CFOs in the US charge?")
        with mock.patch.object(ur, "judge", return_value=HYP):
            out = ur.run_hook(self.hook_input("fractional CFO rates $300 $500", "/nonexistent.jsonl"))
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")


if __name__ == "__main__":
    unittest.main()
