# Shelly Site Documentation Prompts

Download this repo, open an AI coding assistant in the folder, and send one
message. It surveys the Shelly devices on the local network and writes a
complete handover package.

The prompts are the product. The standard documentation pack has no project
install. Full and standalone mDNS discovery share a checked-in helper under
`standalone/helpers/`; BLU workflows use the helpers there plus `pyserial`.
Every workflow contract remains readable under `prompts/` or `standalone/`.
About ten minutes on an ordinary site.

---

## Send this

Fill in the site fields and paste the whole thing as your first message.

```text
Document this Shelly site.

  City:      <city>
  Address:   <street and number>
  Site type: apartment | house | office | other
  Floor:     <floor, if the site type has one>
  Unit:      <unit, if the site type has one>
  Folder name: <leave blank to have one derived>

  Password:  <site password, if the devices have one>
  Naming:    <naming convention, if the estate has one>
  Expect:    <how many devices you think are there>
  Operator:  <your name>
  Site root: <where to write, if not beside these prompts>

Do not ask me any questions. Default anything I have left blank, tell me
what you assumed, and run all five phases to the end.

Before doing anything, tell me which instruction files you have loaded.
If AGENTS.md is not one of them, read it now and say so.
```

**The five fields in the second block are optional and worth filling in.** Not
because the run needs them — every one has a default and nothing stops — but
because each blank costs you something specific:

| Left blank | Costs |
| --- | --- |
| Password | Every device with auth on is recorded `locked`. You get identity, model, firmware and address, but no config, scripts, schedules or components |
| Naming | No renames are proposed at all |
| Expect | The device count stays a lower bound with no way to tell filtering from absence |
| Operator | `pending` on the cover |
| Site root | The pack is written into a clone of this repo |

**"Do not ask me any questions" is already the pack's behaviour** — it is in
the reference as rule 4. The line is there because assistants are strongly
inclined to open with a checklist, and one sentence in your own words settles
it.

**The last two lines are not politeness.** Everything about how a run behaves
lives in `AGENTS.md`, which your assistant is supposed to load on its own. If
it did not — wrong tool, a web chat, someone copied only the `prompts/` folder
— then without those lines the assistant receives a site address and nothing
else, and will improvise. Standing on a network with a subnet in hand, the
most likely improvisation is a scan: the one thing this pack exists to
prevent.

Asking it to declare what it loaded turns that from a silent failure into the
first thing you see.

### If your assistant does not read repo instruction files

Some do not. Add this and it works the same:

```text
Read prompts/00-reference.md, then the five phase files in order -
01-discover, 02-gather, 03-ask, 04-document, 05-export - reading each one
when you reach it, not all five at the start.

Follow each file exactly. If anything I have written here conflicts with
them, the files win - and tell me what conflicted.
```

Prefer the short form where you can. Naming the files in every message means
that when a phase file is renamed, every master prompt saved in an email
thread quietly points at nothing.

**Leave a field blank rather than guessing at it.** Blank gets a defined
default and is recorded as absent; a wrong value is taken as fact and never
questioned again. Nothing is strictly required — the folder name is derived
from the address when you do not supply one, and from `unknown-city` when you
supply neither.

`Site type` decides whether `Floor` and `Unit` are real questions. A house has
no flat number — it is not waiting for one — so on a house those fields are
recorded `not applicable` rather than left open. That distinction matters: a
value recorded `pending` is an open question someone is expected to close, and
a pack full of unclosable `pending` entries buries the real ones.

**Keep it short on purpose.** Everything about how a run behaves already lives
in the prompts. Every rule you restate here is a rule that can drift out of
sync with them, and a stale instruction in the first message is the one thing
that reliably derails a run — an earlier version of this prompt said *"tell me
what you found before you sweep"* and *"stop after each phase"*, both of which
the reference now forbids.

The last line is the safety net. It means a master prompt that has gone stale
gets caught and reported rather than silently overriding the pack.

### If you want to review each phase before it continues

The default is one uninterrupted run. To gate it instead, add:

```text
Stop after each phase, report, and wait for me before continuing.
Ask me the intake questions instead of defaulting them.
This overrides "run to the end" in the reference.
```

Say `overrides` explicitly. Without it the assistant is being told two
opposite things and has to guess which you meant.

Expect this to take three or four times as long. That is the trade, and it is a
reasonable one the first time you run the pack against a site you care about.

---

## What happens

| Phase | Does |
| --- | --- |
| `01` Discover | Starts listening for mDNS immediately, on two service types for 2–3 minutes, and states its assumptions while that runs. Interviews everything that announced. |
| `02` Gather | Reads the devices in parallel groups. Each group writes its own devices' passports as it goes. |
| `03` Ask | Only the questions that could not exist until the devices were read. Often none, and it does not wait for answers. |
| `04` Document | Writes the site documents, several at once, from what is on disk. Contacts nothing. |
| `05` Export | Adds product photos, builds a standalone HTML file and a PDF. |

**It does not stop.** One paste, one uninterrupted run, about ten minutes on an
ordinary site. Phase 03 may post a short list of questions — which room a
sensor is in, whether a rename looks right — but it carries straight on with
sensible defaults and folds in any answers that arrive later.

The one exception is a rename, which is the only write in the entire product
and is never sent without your approval. If you do not answer, nothing is
renamed and the proposals are listed in the pack.

Two things stop a run: finding zero devices, which means multicast is blocked
or you are on the wrong network, and a missing mDNS browser, which is caught in
the first second.

### Why it is fast

Not because it does less. The device count, the browse length and the per-call
timeouts are all unchanged.

The time went to two places that were never the network: writing every document
one after another in a single stream, and issuing hundreds of separate shell
commands, each one a full stop-think-start cycle plus an approval prompt. So
the run now batches its shell into scripts it writes for itself, reads the
devices in parallel groups that each write up their own devices, writes the
site documents concurrently, and converts the pack to HTML with a tool instead
of retyping it.

---

## What you get

```text
sites/<city>/<folder>/
  docs/         14 site documents
    devices/    one passport per device, named by device ID
                network_map.dot / .svg      the site diagram
                work_session_summary.html   the whole pack, one file
                work_session_summary.pdf    the same, to send or print
  scripts/      device JavaScript, pulled from the devices
  snapshots/    raw JSON, one file per call, keyed by device ID
  backups/      restore-ready configuration copies
  assets/       product photos, and the pack stylesheet
```

The HTML is fully self-contained. No network, no linked stylesheet, no linked
images — it opens on a laptop with no internet in eighteen months' time.

### Where that folder should live

**This repo is the tool. The output is yours.** `sites/` is gitignored here so
a run never turns into a commit against this remote.

For a single site, running in place is fine — take the `sites/` folder
afterwards and keep it wherever you keep customer documentation.

If you survey more than one site, say so at the start and give a site root
outside this clone. One customer's data should not sit in the same working
tree as another's, and neither belongs in a repo you cloned from somebody
else.

### Getting updates

```bash
git pull
```

Nothing a run produces is tracked, so an update never conflicts with your
work. If `git pull` reports a conflict, something from a run was committed
here that should not have been.

---

## What it will not do

These are enforced by the prompts, not by trust:

- **It never scans your network.** Discovery is mDNS only. A device is
  contacted only if it announced itself, at the address its own announcement
  resolved to. No ping sweep, no `nmap`, no address-range loop — not even a
  read-only one.
- **It never writes to a device.** Every call is a `Get` or a `List`. The one
  exception in the entire product is renaming a device, and only after you
  approve it.
- **It never guesses a password.** No password means the device is recorded as
  `locked` and the run continues. Guessing is what trips the rate limiter.
- **It never writes a secret to a file.** No password, hash, `jwt`, cloud key,
  or Matter pairing code reaches any document. The export refuses to build if
  one is found.
- **It ships no active permission grants.** `permissions/` holds a suggested
  allowlist, but it does nothing until you copy it in. See below.

---

## Approving what it runs

A run makes a few hundred shell commands. Approving each by hand takes longer
than the survey, and after the twentieth prompt people stop reading them —
which is worse than not being asked, because the approval becomes a reflex.

So read the list once and decide once:

```bash
mkdir -p .claude
cp permissions/claude-code.settings.json .claude/settings.json
```

`permissions/README.md` says exactly what that grants and what it refuses, and
`00-reference.md` section **What a run touches** lists everything a full run
does. Read both before copying. Nothing in this repo is switched on when it
arrives — a grant that travels active is a grant nobody consented to.

For other assistants, the same file is a plain list of command names; copy the
`allow` and `deny` arrays wherever yours keeps them. If yours has no such
setting, approve by hand. The run works either way, it is only slower.

The `deny` list refuses network scanners outright — `nmap`, `masscan`,
`arp-scan`, `ping` and the rest. The pack never needs any of them, because
discovery is mDNS and the run only ever talks to what announced itself.

---

## What it will tell you honestly

The device count is a **lower bound, not a total**. mDNS is multicast, so a
device behind an access point that blocks multicast forwarding never announces
itself — and that is indistinguishable from a device that is not there.

Every value the survey could not establish is written as `pending`, `locked`,
`unsupported` or `unknown`, and rendered in the final pack as a hatched amber
chip so the gaps are visible at a glance.

A partial package that names its gaps is useful.
A partial package that looks complete is dangerous.

---

## Requirements

- A POSIX shell, on the same network as the devices. macOS and Linux natively;
  on Windows use **Git Bash or WSL**.
- `curl` and `jq`. On Windows write `curl.exe` — Windows PowerShell aliases
  `curl` to `Invoke-WebRequest`, which silently rejects every flag used here.
- An mDNS browser: `dns-sd` (macOS, built in), `avahi-browse` (Linux), or
  `dns-sd.exe` on Windows via **Apple's Bonjour SDK for Windows** — it is not
  included with the operating system, and without it discovery cannot run.
Three more are optional. Each one is checked in the first second of the run,
and a missing one degrades a single feature rather than stopping anything:

| Optional | Without it | Get it |
| --- | --- | --- |
| `pandoc` | The pack is assembled by hand, which is the slowest step in the run | `brew install pandoc`, `apt install pandoc` |
| `graphviz` | No network diagram. The `.dot` is left on disk to render later | `brew install graphviz`, `apt install graphviz` |
| Chrome or Chromium | HTML but no PDF | any existing install |

`pandoc` is the one worth having. It converts the whole pack to a
self-contained HTML file in one command, inlining the stylesheet, every product
photo and the diagram as `data:` URIs. Without it the assistant has to write
that file out by hand — the same tables a second time, in a second syntax.

**Also optional:** the official Shelly API Docs MCP server. Nothing in the
documentation run requires it. When connected, the assistant can use
`get_api_method`, `list_methods`, `get_example`, `search_docs`,
`get_document`, `list_devices` and `search_changelog` instead of guessing API
details. It reads documentation only—it never discovers or controls a device.
The generic [`standalone/operate.md`](standalone/operate.md) utility combines
that documentation with live device inspection and verified operator-requested
RPC. Setup and tool routing are in [`mcp/README.md`](mcp/README.md).

---

## The files

| File | Holds |
| --- | --- |
| `prompts/00-reference.md` | The rules, the RPC facts, the forbidden list, how the work is divided. Read first, every time. |
| `prompts/01-discover.md` | The browse, the defaults, and the device table. |
| `prompts/02-gather.md` | Reading every device, in parallel groups; the passports. |
| `prompts/03-ask.md` | The one batch of questions that needed the devices first. |
| `prompts/04-document.md` | Writing the site documents. No network. |
| `prompts/05-export.md` | Photos, HTML, PDF, and the final secret sweep. |
| `assets/pack.css` | The pack's stylesheet. Copied into each site folder, inlined at export. |
| `assets/report.js` | Optional local filtering and mobile-card enhancement; HTML remains complete without it. |
| `assets/shelly-logo.svg` | The local official Shelly wordmark used by every report header. |
| `assets/examples/device-images/` | Fictional product pictures used only by the offline design template. |
| `assets/device-images/_placeholder.svg` | Neutral fallback copied into real site packages. |
| `requirements-blu.txt` | The one optional Python dependency used by Prompt 5 and BLU operations. |
| `standalone/helpers/` | Checked shared mDNS and BLU transports; avoids regenerating controllers during a run. |
| `scripts/check_repo.py` | Repository syntax, link, asset, JSON and Markdown checks. No device access. |
| `permissions/` | A suggested allowlist and an optional sweep guard. Inert until copied. |
| `mcp/README.md` | Official Shelly API Docs MCP endpoint, client setup and tool routing. |

`00-reference.md` is not the authority — the official Shelly API docs are, and
the device in front of you outranks both. That rule is in the reference, with
the list of things it previously got wrong.

## Repository maintenance

From an activated Python environment, run:

```bash
python3 -m pip install -r requirements-blu.txt
python3 scripts/check_repo.py
```

The checker never opens serial or contacts a device. It compiles and imports
the runtime helpers, verifies local links and required assets, parses shipped
JSON, and runs pinned `markdownlint-cli2` through `npx`. Node is needed only for
this maintainer lint command, not for any Shelly workflow.
