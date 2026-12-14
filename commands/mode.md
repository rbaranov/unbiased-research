---
description: Show or switch the unbiased-research query check (off, warn, block) for this computer, or for this project with --project
argument-hint: "[off|warn|block|status] [--project]"
allowed-tools: Bash(python3:*)
disable-model-invocation: true
---

!`python3 "${CLAUDE_PLUGIN_ROOT}/scripts/unbiased_research.py" mode $ARGUMENTS`

Tell the user the result above in one or two sentences, in the language they write in. Do nothing else.
