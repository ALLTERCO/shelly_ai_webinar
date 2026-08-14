# Permissions

**Nothing in this folder is active.** It sits here until you copy it into your
own agent config. That is deliberate: what an assistant may run on your machine
and your customer's network is your decision, and a grant that arrived
switched-on is a grant nobody consented to.

Read the reference for the workflow you will run before copying anything. The
full pack uses `prompts/00-reference.md`; standalone Prompts 1–4 use
`standalone/00-reference.md`.

---

## Why you would want this

The full pack makes many shell calls, and even the compact workflow becomes
slow when an assistant asks separately for every generated-file edit and
device request. After enough prompts, approval becomes reflex rather than a
useful decision.

So: read the list once, decide once, then let the run go.

---

## Claude Code — standalone Prompts 1–4

```bash
mkdir -p .claude
cp permissions/claude-code.standalone.settings.json .claude/settings.json
```

`.claude/` is gitignored here, so this never travels back to the remote or on
to anyone else.

This is the recommended webinar profile. It grants repository reads, built-in
file creation/editing only below `standalone/out/`, and exact phase runner
commands: checked-in mDNS and inventory helpers plus generated configuration
and documentation runners. Prompt 2 has separate exact commands for its mDNS
and BLU-handoff sources. It does not grant generic Bash, Python or curl. Each runner
owns its bounded subprocesses, so Claude sees one terminal command per phase
instead of asking for every device call.

The profile uses `dontAsk`: anything not explicitly allowed is denied instead
of producing another approval prompt. It excludes only those exact phase
runners from Claude's Bash sandbox so mDNS and the selected local device
addresses use the host network on the first launch. Their child `dns-sd`,
`avahi-browse`, `curl` and optional `dot` processes remain bounded by the prompt
contracts. This is host-network access, not root access; `sudo` remains denied.

Prompt 5 and `operate.md` are intentionally outside this four-runner profile.
Prompt 5 needs scoped USB serial access; `operate.md` varies with the exact
operator-requested action. Approve those launches for their stated target and
transport instead of granting a generic command in advance.

The repository ships empty `standalone/out/` and `_work/` directories, so a
fresh clone does not need a separate `mkdir` command or permission prompt.

For the much larger full handover pack, use the deliberately broader profile:

```bash
cp permissions/claude-code.settings.json .claude/settings.json
```

That profile includes generic `bash`, `curl` and workspace/file operations
needed by the full pack. Review it separately; do not use it merely to run the
four standalone prompts.

---

## Other assistants

The allowlist is a plain list of command names; most tools have somewhere to
put an equivalent. Copy the `allow` and `deny` arrays into whatever your
assistant uses. If yours has no such setting, approve commands by hand — the
run works either way, it is only slower.

---

## What the allowlist grants

The two profiles grant different scopes:

| Profile | Allowed | For |
| --- | --- | --- |
| Standalone | Read; edit/write `/standalone/out/**`; exact phase runners | One batched launch for each standalone Prompt 1–4 |
| Full pack | `curl`, mDNS tools, shell/file utilities, interface reads, Graphviz, Pandoc and `bash` | Full five-phase site handover |

**The full-pack `bash` grant is intentionally broad.** The pack writes its own
scripts under `snapshots/<run>/_work/` and runs them, because sixty separate
`curl` commands is sixty approvals and sixty round trips. Allowing `bash`
therefore allows anything a script could contain, and no allowlist can change
that.

For that profile the prompt contract is the primary control and the deny list
is only a backstop. The standalone profile avoids the broad grant entirely.

## What the deny list refuses

Network scanners, outright: `nmap`, `masscan`, `zmap`, `arp-scan`, `fping`,
`hping`, `netdiscover`, `ping`.

The pack never needs any of them. Discovery is mDNS — devices announce
themselves and the run talks only to what announced. See rule 1.
