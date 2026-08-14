@AGENTS.md

<!--
This file exists only so Claude Code finds the contract.

Claude Code reads CLAUDE.md; Codex, Cursor and Copilot read AGENTS.md. Both
filenames are needed, but two copies of the same text are not — one would drift
from the other, which is the failure this pack keeps running into.

So the contract lives in AGENTS.md alone, and the line above imports it.

A symlink (`ln -s AGENTS.md CLAUDE.md`) also works and is what Anthropic
suggests, but symlinks do not survive a zip download or a Windows checkout, and
this repo is meant to be downloaded.
-->
