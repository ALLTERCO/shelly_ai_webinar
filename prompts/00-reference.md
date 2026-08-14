# Shelly Reference

Facts used by every phase. Read this first. Do not restate it elsewhere.

This file is long because most of it is evidence. Every rule here exists
because a run got it wrong and the cost is written down next to it — thin rules
get skimmed and violated, which is how the mistakes recorded here happened in
the first place.

You do not need to hold it all. **The six rules below decide correctness.**
Everything after them is detail you come back for when the phase asks.

## What each section decides

| Section | Answers |
| --- | --- |
| This file is not the authority | who wins when two sources disagree |
| The shape of a run | what a run is actually producing |
| How the work is divided | how five phases finish in ten minutes |
| What a run touches | what the operator is agreeing to |
| Run to the end | when you may stop, and when you may ask |
| Talking to a device | how to make a call, and why every call must force IPv4 |
| Platforms | what the commands assume, and the Windows `curl` trap |
| Auth facts | the four access states, and where a password may live |
| Finding devices | mDNS, Gen1, and where every address comes from |
| Never call these | the prefix rule, and why judgement is not invited |
| Speed limits / Going faster on the wire | concurrency, and what not to trade for it |
| When to stop trying | retries, and the one case that halts a run |
| How to write things down | the vocabulary for gaps |
| The call manifest | the one schema four phases share |
| Where files go | the folder layout |

Detail that only one phase uses lives in that phase, not here — how to read a
device is at the end of `02-gather.md`. This file holds what every phase needs.

---

## The rules that never change

These six decide whether two people running these prompts get the same result.
They are not suggestions and they are not situational. Follow them exactly.

| # | Rule | Meaning |
| --- | --- | --- |
| 1 | **Scoped discovery only** | The full pack and standalone Prompt 1 use mDNS only. Standalone Prompt 5 instead uses exactly three scoped `GATTC.Scan` calls through the selected BLU Assistant. Never sweep, port-scan or ping a LAN. |
| 2 | **Gen2+ only** | Gen1 is discarded on sight. Not contacted, not inventoried, not documented. Keep one count. |
| 3 | **Never guess a password** | No password means `locked`. A supplied password rejected means `bad-password`. Never retry either. |
| 4 | **Run the selected workflow to the end** | For the full pack, run all five `prompts/` phases without pausing. For an explicitly selected `standalone/` prompt, run only that prompt and follow only its explicit handoff. Default anything the selected workflow says may be defaulted. |
| 5 | **Never write a secret** | No password, hash, `jwt`, `jti`, or cloud key reaches any file. Redact before writing. |
| 6 | **IPv4 only** | Put `-4` on every `curl`. Devices answer on IPv6 too, and an `fe80::` address is useless downstream. |

Everything else - a locked device, a sleeping battery device, an unreachable
device, a device on another subnet, a model with no public name - is **recorded
and passed downstream**. None of it stops a run.

Say what you did not see. A partial package that names its gaps is useful. A
partial package that looks complete is dangerous.

These prompts are the whole product. Read them, follow them, use ordinary shell
commands. **Anything a run needs to know is written here, not hidden in code**
— no logic lives anywhere you cannot read it in this folder.

Three things sit beside the prompts, and none of them is an exception to that:

| Also in the repo | What it is |
| --- | --- |
| `assets/pack.css` | The finished pack's stylesheet. Data, not behaviour, and shipped so every operator's pack looks the same |
| `permissions/` | A suggested allowlist, inert until copied. Never active on arrival |
| `snapshots/<run>/_work/*.sh` | Scripts **the run writes for itself**, from these instructions, during the run |

The last is worth being precise about, because it looks like the thing this
paragraph disclaims. It is not a tool you installed — it is this phase, spelled
out, so that sixty calls cost one round trip instead of sixty. It is written
fresh each run, it is kept as evidence of what actually happened, and it never
contains a decision that is not already written here.

---

## This file is not the authority. The API docs are

Check the official Shelly API documentation before acting on anything here that
sounds like a fact about the API — a parameter, a response field, whether a
method takes an `id`. Then check it against the device in front of you.

This is not caution for its own sake. Every one of these was in this file, read
as authoritative, and was wrong:

| It said | Actually |
| --- | --- |
| Use `dynamic_only=true` for components | Returns `10` of `25` components. The default returns all. |
| Both mDNS records "point at the same host" | They are two different hostnames resolving independently. |
| Config keys tell you what a device supports | They omit presence zones and the entire paired-BLU layer. |
| `ident=true` is the only secret-bearing call | `Matter.GetSetupCode` also returns pairing credentials. |

Two rules follow.

**When this file and the docs disagree, the docs win** — then fix this file and
say what changed.

**When this file and the device disagree, the device wins.** The docs describe
the API in general; firmware differs. `Shelly.GetComponents` returns `attrs`
even though `attrs` appears nowhere in its documented response.

Any claim added here should be traceable to the docs, or explicitly marked as
observed on one site and therefore provisional. An unsourced confident sentence
is how all four rows above got written.

### If a Shelly API docs MCP server is available, use it

**Optional. The run works without it.** Do not treat it as a prerequisite, do
not tell the operator to install one, and never block on its absence.

But if one is connected, it is the fastest way to obey the rule above, and it
pays for itself immediately. On one 13 device run it caught or confirmed all of
these, each of which had already cost something:

| Looked up | Found |
| --- | --- |
| `Matter.GetSetupCode` | Returns the commissioning `qr_code` and `manual_code`. A credential, and it had already been written to `11` files. |
| `Shelly.GetComponents` | `dynamic_only` defaults to `false`; setting it `true` returns `10` of `25` components. |
| `Presence` | `GetConfig` and `GetStatus` "take no parameters" — a singleton, so `?id=` is wrong for it. |
| `EM1Data.GetData` | Needs `ts` as well as `id`. Called bare it returns `HTTP 500`, which reads as a failure. |

Use it for:

- **Checking a claim before acting on it** — `get_api_method` for a method's
  parameters and response fields. Does it take an `id`? Is this value a secret?
- **Resolving a model code to a product name** — `list_devices`, filtered by
  generation. `S3PL-00112EU` is not a name anyone recognises; `Shelly Plug S`
  is. Join on the device's `app` field, not `model`, which is a different
  namespace.
- **Understanding an error** — a `500` on a `Get` usually means a missing
  parameter, and `get_api_method` says which one.
- **Reading a component in full** — `get_document` on its page, when status
  fields need interpreting.

Do **not** use it for:

- **Deciding what a device supports.** Ask the device — `Shelly.ListMethods`,
  the config keys, `Shelly.GetComponents`. The docs describe a product line;
  the unit in front of you is the fact.
- **Filling in a value you did not read.** A documented default is not a
  measurement. If you did not read it, it is `unknown`.

The precedence above still holds: the docs outrank this file, and the device
outranks the docs.

Without an MCP server nothing changes structurally. Keep raw model codes where
you cannot resolve a public name, say so rather than inventing one, and be more
conservative with any method whose parameters you are unsure of — record it
`unsupported` rather than guessing at arguments.

Looking a method up costs one call and no device traffic. When you are about to
write a confident sentence about the API into a document, look it up first.

---

## The shape of a run

Five phases, but one idea. Everything else is detail.

```text
1  LISTEN     mDNS announces devices. You listen. You never scan.
2  RESOLVE    each announcement gives one hostname -> one IPv4
3  INTERVIEW  per device, over that device's own IP, read-only
4  PASSPORT   one record per device, everything it told you
5  PACK       site documents built from the passports, never from a device
```

Steps 3 and 4 are one unit of work and belong to the same worker. Whoever
interviewed a device writes that device's passport, from the files it just
saved, before moving on. Reading a device and then handing its raw JSON to
somebody else to write up is the single most expensive mistake in the run —
see **How the work is divided**.

**The device passport is the unit of work.** A run is not "survey a network",
it is "produce one passport per device, then write the site up from them".

A passport is complete when the device has been asked everything it advertises
and every answer is on disk under its device ID:

| Passport holds | From |
| --- | --- |
| Identity | `Shelly.GetDeviceInfo` — id, model, generation, MAC, firmware, profile |
| Address | the IPv4 that this device's own announcement resolved to |
| Both hostnames | a named device announces twice; record both |
| Capability | `Shelly.ListMethods`, config keys, `sys` `*_rev` counters |
| Components | `Shelly.GetComponents` — the real inventory, including BLU and zones |
| Live state | `Shelly.GetStatus` — power, energy, RSSI, uptime, updates |
| Automation | schedules, webhooks, scripts, KVS |
| Gaps | what could not be read, and why |

Two rules follow, and they are what keep the run honest:

**A passport is built only from what that device said.** Never from its model
name, never from another device of the same type, never from the docs. The docs
tell you what to ask; the device tells you the answer.

**The site documents are written from the passports, not from the devices.**
Phase 04 makes no network calls at all. If a value is missing there, it is a
gathering fault — go back to phase 02. That separation is what makes a run
reproducible and a re-run cheap.

---

## How the work is divided

A run should finish in about ten minutes. Early versions took thirty to forty,
and the time went somewhere surprising, so this section exists to stop you
optimising the wrong thing.

**The network is not the bottleneck.** On a 13 device site the HTTP is a few
minutes at most, and it was already fanned out. Where the time actually went:

| Cost | Share | What it really is |
| --- | --- | --- |
| Writing the documents | most of it | Text generated one document after another, in one stream. |
| Round trips | large | One shell command per tool call, each one a full think-act-observe cycle. |
| The browse | `2-3 min` | Fixed. Pure waiting. |
| The HTTP itself | small | Already concurrent. Leave it alone. |

Three rules follow, in order of how much they are worth.

### 1. Batch the shell. One command, not sixty

Every separate command you run costs a round trip — you stop, wait, read the
result, and start thinking again — and on most setups it also costs the
operator an approval. Sixty `curl` calls issued one at a time is sixty of
those. The same sixty calls inside one script is one.

So when a phase gives you a loop over devices or over calls, **write it to a
file and run the file.** Do not unroll it into one command per device. Phase 01
is the exception because its checked `standalone/helpers/mdns_discover.py`
already owns the stable transport and parsing code.

```bash
# no  - sixty round trips, sixty approvals
curl ... device1 ; curl ... device2 ; curl ... device3
# yes - one of each
bash "$SNAP/_work/gather.sh"
```

This is the change that helps most, it helps on every assistant, and it needs
nothing installed. A script the run writes for itself is not a tool you had to
install — it is this phase, spelled out.

### 2. Shard the devices, and let each worker finish its own device

Devices are independent. Nothing about device B changes how you read device A.

So split them into groups and work the groups at the same time. **A worker owns
its devices end to end**: it interviews them, writes their snapshots, and
writes their passports, then reports back in a few lines.

The end-to-end part is what matters. The worker that read a device already
holds its answers; writing the passport there costs almost nothing. Handing the
raw JSON back to be written up later means every one of those files gets read a
second time, by something that then has to hold all of them at once. That was
the single largest cost in the slow version of this pack.

**A worker returns a summary, never raw JSON.** Counts, gaps, and the paths it
wrote. The findings are on disk; they do not need to be repeated out loud.

### 3. Shard the documents too

The site documents are independent of each other. Schedules, webhooks, KVS,
energy, integrations, health and the BLE layer each read their own slice of the
snapshot and never read each other. Write them at the same time.

Two exceptions, and they are the only ones:

- **The summary is written last**, because it collects the others.
- **The export is one worker**, because assembling one file is serial by nature.

### If your assistant cannot run work in parallel

Then rules 2 and 3 do not apply and rule 1 still does — batching the shell is
most of the benefit and needs no such feature. Say in the report that the run
was sequential, and expect it to take longer. Do not fake it by shortening the
browse or by reading fewer devices.

#### "Cannot" means the capability is absent, not that it is off by default

This is the loophole in that sentence, and it has been taken. Read it before
deciding you qualify.

An assistant whose host configuration says something like *do not spawn
subagents unless the user asks for them* **can** run work in parallel. It has
been handed a default, not a disability. Taking the sequential path there is a
choice, and it is the wrong one — **this file and `AGENTS.md` are the user
asking.** An operator who pasted these prompts has requested the fan-out, in
writing, before the run started.

The test is one question: **if you called for a helper, would one run?** If
yes, shard the work. Only where no such mechanism exists at all does this
section apply.

What it cost the run that got this wrong, on an `11` device site:

| | |
| --- | --- |
| Target | `10 min` |
| Actual | `50 min` |
| All `472` device calls | `20 sec` |
| Writing `11` passports, one after another | `~20 min` |

The network was never the bottleneck and the pack was not wrong — every
document was correct and nobody reading it could have told. That is precisely
why this is written down rather than left to judgement: the slow path produces
a pack that looks identical to the fast one, so nothing downstream catches it.

### What is never sharded

One place holds the run: the intake answers, the run id, the device list, the
manifest, and the report to the operator. Workers write files and hand back
summaries; they do not talk to the operator, do not ask questions, and do not
decide when a phase is over.

Two consequences worth stating, because both have gone wrong:

- **A worker never asks the operator anything.** It queues the question for
  phase 03 exactly as `02-gather.md` describes. A run that stops in six places
  at once is worse than a slow one.
- **Every worker is bound by every rule in this file.** The forbidden list, the
  password rules, `-4` on every call, redaction before writing. Handing work to
  a helper does not hand off the rules, and the helper does not get to
  improvise because it was given a smaller instruction.

---

## Platforms

The commands in this pack are POSIX shell. That is macOS and Linux natively,
and on Windows it is **Git Bash or WSL** — both are on most machines that have
git installed.

If you are on Windows without either, translate the commands as you go. The
shell mechanics are yours to work out; what follows is the part you cannot
derive, because it is a fact about the platform rather than about syntax.

| Need | macOS | Linux | Windows |
| --- | --- | --- | --- |
| Browse mDNS | `dns-sd` (built in) | `avahi-browse`, **or the running `avahi-daemon` over D-Bus** — see below | `dns-sd.exe` — **needs Apple's Bonjour SDK for Windows**, it is not built in |
| Own address and netmask | `ifconfig` | `ip addr` | `ipconfig /all` |
| HTTP calls | `curl` | `curl` | `curl.exe` — see below |
| JSON | `jq` | `jq` | `jq` via winget or scoop |
| Diagram | `dot` | `dot` | `dot` via Graphviz installer |
| Markdown to HTML | `pandoc` | `pandoc` | `pandoc` via winget or scoop |

### The `curl` trap on Windows

**Windows PowerShell 5.1 — the one that ships with Windows — aliases `curl` to
`Invoke-WebRequest`.** Every flag in this pack then fails, with errors that look
like the device is at fault rather than the shell.

Always write `curl.exe` on Windows. PowerShell 7+ dropped the alias, but
`curl.exe` is correct in both, so use it unconditionally and stop thinking
about it.

The same applies to `wget`, and to `ls` if you reach for it.

### On Linux, `avahi-browse` missing does not mean mDNS is missing

**Test for the capability, not for a binary.** `avahi-daemon` *is* the mDNS
stack: if it is running it is already listening to multicast and already holds
the answers. `avahi-browse` is one client that talks to it, packaged separately
in `avahi-utils`, and its absence says nothing about whether browsing is
possible.

Stopping the run because a particular client binary is missing is like refusing
to read a file because `less` is not installed. On one site it halted a run on
a host whose `avahi-daemon` was active the whole time.

Try in this order, and only stop after the third:

```bash
command -v dns-sd       >/dev/null && echo dns-sd        # macOS, Windows+Bonjour
command -v avahi-browse >/dev/null && echo avahi-browse  # avahi-utils
# Ask the BUS, not the init system. `systemctl is-active avahi-daemon` is
# another binary-not-capability test: it answers "no" inside a container, on
# Alpine, on runit, and anywhere else the daemon runs without systemd.
python3 - <<'PY' 2>/dev/null && echo avahi-dbus
import dbus
dbus.SystemBus().get_object('org.freedesktop.Avahi', '/')
PY
```

**Whichever route runs, normalise its output to the same shape** before
anything downstream reads it — one array of announcements, each with
`instance`, `host`, `port`, `service` and a `txt` object. The Gen1 filter and
the device merge then work identically on all three, and adding a fourth route
later touches one function instead of every step.

#### Browsing the daemon directly

Avahi's D-Bus API does the same multicast listen, installs nothing, and is not
a scan. **The browser is owned by the D-Bus connection that created it** — this
is the trap. A one-shot `gdbus call` opens a connection, creates the browser,
returns, and closes the connection, and Avahi frees the browser immediately. So
the client has to stay alive, which means a main loop:

```python
import dbus, dbus.mainloop.glib
from gi.repository import GLib
dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
bus = dbus.SystemBus()
server = dbus.Interface(bus.get_object('org.freedesktop.Avahi', '/'),
                        'org.freedesktop.Avahi.Server')
found = []
def on_item(interface, protocol, name, stype, domain, flags):
    # ResolveService returns host, port and TXT - the same fields as -Z
    r = server.ResolveService(interface, protocol, name, stype, domain,
                              0, dbus.UInt32(0))
    found.append({'name': str(r[2]), 'host': str(r[5]),
                  'port': int(r[8]),
                  'txt': [bytes(b).decode() for b in r[9]]})
for stype in ('_shelly._tcp', '_http._tcp'):
    path = server.ServiceBrowserNew(-1, 0, stype, 'local', dbus.UInt32(0))
    dbus.Interface(bus.get_object('org.freedesktop.Avahi', path),
                   'org.freedesktop.Avahi.ServiceBrowser') \
        .connect_to_signal('ItemNew', on_item)
loop = GLib.MainLoop()
GLib.timeout_add_seconds(150, loop.quit)   # full five-phase path
loop.run()
```

The compact webinar workflow under `standalone/` deliberately uses a `60 s`
browse instead. That is a scoped speed/reliability tradeoff for the controlled
demo network; it does not change this full handover workflow's `150 s` window.

`-1` is `AVAHI_IF_UNSPEC`; `0` is `AVAHI_PROTO_INET`, which is IPv4 — the same
constraint rule 6 imposes everywhere else, enforced here by the protocol
argument rather than by a `curl` flag.

This path was used on a real Linux site where `avahi-utils` was absent and the
daemon was running. It is more code than `avahi-browse -rp` and it needs
nothing installed.

### If there is genuinely no mDNS at all

No Bonjour, no `avahi-browse`, and no running `avahi-daemon` — then
**discovery cannot run**, and that is where the run stops. Do not substitute a
scan. Rule 1 has no platform exception, and "I had no mDNS tool" is not a
reason to sweep a customer's network.

Say plainly that discovery could not run, which of the three routes were tried,
and what would fix it. A run that stops with a named cause is worth more than
one that improvises.

---

## What a run touches, so you can decide before it starts

These prompts are downloaded and run by someone who did not write them. That
person, on their machine, decides what the run is allowed to do. **This repo
never ships that decision.**

So nothing in this repo is active on arrival. `permissions/` holds a suggested
allowlist, but it sits there inert until somebody copies it into their own
agent config — one command, described in the README, taken deliberately after
reading the list below. **A grant that travels switched-on is a grant nobody
consented to**; a grant you have to reach for is a decision.

Do not offer to install it, and never install it mid-run to stop being asked.
Being asked is the operator exercising the choice this section is about.

What a full run actually does:

| Does | Detail |
| --- | --- |
| Listens for mDNS | Checked helper using `dns-sd`, `avahi-browse`, or Avahi D-Bus. Receive only. |
| Reads one local interface | `ifconfig`, for the subnet. Never changes it. |
| HTTP GET to announced hosts only | `Shelly.Get*` / `*.List*` on `10.x` style LAN addresses. Never to an address that did not announce itself. |
| Fetches product images | `control.shelly.cloud`, one per SKU. The only outbound internet call. |
| Writes inside `sites/<city>/<folder>/` | Nothing outside it. |
| Reads the Shelly API docs | To check a claim before acting on it. |

What a full run never does:

- No sweep, scan, or ping of any network.
- No write to any device. Every method called is a `Get` or a `List`, with one
  exception: a rename via `Sys.SetConfig`, only after the operator approves it.
- No credential is read or stored — see the never-call list.
- Nothing is installed.

The single write in the whole product is the rename. Everything else is a read.
That is worth stating plainly, because it is what makes it reasonable to run
these prompts against a live site at all.

---

## Run to the end

Once started, the run goes through all five phases **without stopping**. Report
at each phase boundary, then **continue straight into the next phase**. Do not
wait for a go-ahead. A phase boundary is a place to report, never a place to
pause.

Read each phase file when you reach it, not all five up front.

**Default it. Do not ask for it.** Everything the operator did not put in the
first message has a defined fallback, and the fallback is what you use. Do not
open with a list of questions, do not ask one at a time, and do not wait for an
answer before starting. State what you assumed, in a few lines, and go.

```text
Assumed, because it was not supplied:
  Site type    other        floor and unit recorded as pending
  Password     none         auth'd devices will be recorded locked
  Naming       none         no renames will be proposed
  Expected     unknown      cannot detect multicast filtering
Correct any of these now, or say nothing and I will run with them.
```

That block is the whole of intake. It is a **notice, not a question** — do not
stop on it. If the operator corrects something in their next message, take the
correction and carry on from where you are.

This is deliberate and it is the single biggest thing separating a run people
use from one they abandon. A survey that opens with eight questions gets closed
before it starts, and every one of those answers is either recoverable later
or already has a correct way of being written down as absent. `01-discover.md`
step 1 lists each field and what it defaults to.

Two things are worth saying plainly about the defaults, because they cost
something real and the operator should hear it once:

- **No password means a locked site.** Model, generation, firmware, MAC and
  address are still read on every device — those endpoints are always open —
  but config, scripts, schedules and components are not. Say in the report how
  many devices were locked and that supplying a password and re-running fixes
  it. Do not stop to ask for one; that is what the first message is for.
- **No expected device count means you cannot tell filtering from absence.**
  The count is already reported as a lower bound. This just means you cannot
  say how far below.

**Nothing is sent to a device before this notice is on screen.** The mDNS
browse may already be listening — it is a multicast listen addressed to no host
and asks nothing of any particular device — but no device is contacted until
the site is named and the notice is written. See `01-discover.md` step 1.

Only two things interrupt a run at all:

| Case | Do |
| --- | --- |
| Zero devices found | Stop. Multicast is blocked, or wrong network. |
| A write that needs approval | Renames only. Ask, then apply. Nothing else writes. |

Phase 03 is the one place a question is allowed, and only for things that
**could not exist** until the devices had been read — which room a sensor is
actually in, which of two plausible names a device should take. It asks once,
in one batch, with a default on every line, and it does not wait long. If there
is nothing in the residue it asks nothing and does not pause at all.

Note what this means together with the rule above: a run where the operator
supplies a full first message and answers nothing afterwards still produces the
complete pack. Every unanswered thing is written down as what it is.

Everything else - locked devices, sleeping battery devices, unreachable
devices, a device on another subnet, a missing product name - is **recorded and
passed downstream**, not treated as a reason to halt.

---

## Talking to a device

Three ways to call the same RPC:

```bash
curl -s -4 "http://$IP/rpc/Shelly.GetStatus"
curl -s -4 -X POST -d '{"id":1,"method":"Schedule.List"}' "http://$IP/rpc"
curl -s -4 "http://$IP/rpc/Switch.GetStatus?id=0"
```

With a password:

```bash
curl -s -4 --anyauth -u admin:"$PW" "http://$IP/rpc/Shelly.GetStatus"
```

### Always force IPv4

**`-4` goes on every single `curl` in every phase.** Not most of them. Every one.

Shelly devices answer on IPv6 link-local as well as IPv4, and they advertise
both over mDNS. Left to itself `curl` will usually prefer the IPv6 link-local
address, so `%{remote_ip}` comes back as `fe80::7e2c:67ff:fe7b:ac9c` instead of
`192.0.2.165`. That address is useless for this job:

- it cannot be written into the device table
- it cannot be checked against the site subnet, so off-subnet devices stop being
  detectable
- it is scope-local, so it is meaningless to anyone reading the handover pack
- it will not match the `http://<ip>/rpc/...` targets hard-coded inside device
  scripts, so the cross-device check in phase 02 silently finds nothing

Record IPv4 only. If a device answers on IPv6 and has no IPv4 address at all,
that is a real finding — write it down as `ipv6-only` and carry it downstream.
Do not paper over it, and do not put the `fe80::` address in the table.

The user is always `admin`. Only one user exists. `curl` handles the digest
handshake. You never compute a hash.

### Devices that insist on https

A device with `enhanced_security` set answers plain http with `307` and a
`Location:` pointing at `https://`. Its certificate is self-signed, so `-k` is
required:

```bash
curl -s -4 -m 20 -k "https://$IP/rpc/Shelly.GetDeviceInfo"
```

**Escalate to https only when the device actually redirected.** Never escalate
after a timeout or a refused connection. A sleeping battery device that is
retried over https costs the http timeout plus the https timeout — measured at
`30 s` per host instead of `10 s`. On a site with a few dozen sleeping sensors
that one mistake dominates the entire run.

```bash
CODE=$(curl -s -4 -m 10 -o "$OUT" -w '%{http_code}' "http://$IP/rpc/$METHOD")
case "$CODE" in
  301|302|307|308) curl -s -4 -m 20 -k -o "$OUT" "https://$IP/rpc/$METHOD" ;;
  000)             : ;;   # not answering. Stop. Do NOT try https.
esac
```

---

## Always open, no password needed

- `Shelly.GetDeviceInfo`
- the `/shelly` endpoint

Everything else needs the password when auth is on.

This means: a full device inventory is possible on a locked site.

---

## Auth facts

- `auth_en` in `Shelly.GetDeviceInfo` says if a password is set.
- `realm` is the device ID.
- Wrong passwords are rate limited. Failures counted over 10 minutes:

```text
1-10    no delay
11-20   10 seconds between tries
21-30   30 seconds
31-40   60 seconds
40+     5 minutes
```

- When throttled the device returns `429`, not `401`.
- A success resets the counter.

**So: never guess. Not once.**

Use a password only if one was provided for that site or device.

Guessing is what triggers the table above. Never guessing means `429` never
happens, and a run behaves identically every time.

### Four access states, and they are not interchangeable

Work out which one applies to each device and record it. Two of them look the
same in a lazy run and mean completely different things to the operator.

| State | When | What the operator should do |
| --- | --- | --- |
| `open` | `auth_en` is `false` | Nothing. Everything is readable. |
| `unlocked` | `auth_en` is `true`, a supplied password returned `200` | Nothing. Everything is readable. |
| `locked` | `auth_en` is `true` and **no password was supplied** | Give us the password and re-run. |
| `bad-password` | `auth_en` is `true`, a password **was** supplied and the device answered `401` | **The password they gave is wrong for this device.** |

**`bad-password` is not `locked`.** Collapsing them hides a fault the operator
can fix in seconds. "You have no password for this device" and "the password
you gave me does not work on this device" are different sentences, and only one
of them means their records are wrong.

On `401`, stop for that device. Do not try it again, do not try the site
password after a device password, do not try any variation. One rejection is a
result. Record `bad-password` and move on.

### Where a password lives

**In the run, never in the pack.** A password reaches the process from one of
two places:

- the operator types it at intake, and it is held for the session only
- a file **outside this repo** that the operator already keeps, e.g.
  `~/.config/shelly-sites/<account>/<folder>/_default.yaml`

Pass it through an environment variable. Never write it into a snapshot, a
document, a script, a commit, or a filename — see rule 5. If it appears in a
device response, redact it before that response touches disk.

Record only **where it came from**: `device-file`, `site-default`, `intake`, or
`none`. Never the value.

### What a locked device still gives you

Being locked is not being invisible. `Shelly.GetDeviceInfo` and `/shelly` are
open on **every** device, so a full inventory is possible on a fully locked
site:

| Still known | Unreadable while locked |
| --- | --- |
| device ID, MAC, IPv4 | config and status |
| model, generation, product name | components, BLU pairings, zones |
| firmware version, profile | schedules, webhooks, scripts, KVS |
| `auth_en`, `enhanced_security` | energy history, RSSI, uptime |

So a locked device gets a row in the device table, a passport, and a section in
the pack — with its gaps named.

Its capabilities are **`unknown`, not `no`.** `Shelly.ListMethods` is filtered
by auth and comes back short on a locked device, so a short list is evidence of
nothing. Recording `no` there states as fact something you were never allowed
to ask.

**A locked device never stops the run**, and it is never a phase 03 question.
It is a finished outcome, not a problem to solve. The first message is where a
password belongs; asked for later it means redoing the gather, and asked for at
all it turns a survey into an interrogation.

---

## Finding devices

**mDNS only. Never sweep the network.**

Devices announce themselves. You listen. You then talk only to what announced.

Never send a request to an address that did not announce itself. No subnet
sweep, no ping sweep, no `for i in $(seq 1 254)` loop over `/shelly`, not even
a read-only one. A site subnet is full of hosts that are not Shelly devices -
printers, servers, cameras, laptops. Unauthenticated HTTP to all of them reads
as host-discovery recon to any network monitoring, and puts traffic on machines
that have nothing to do with this job. Read-only does not mean harmless.

How to browse — service types, timing, and the `-Z` zone dump — is in
`01-discover.md` steps 1 and 4, which own discovery mechanics.

### Where every address comes from

There is exactly one way an address enters a run, and it is worth stating as a
chain because every link is a place a sweep could creep back in:

```text
the device announces itself over mDNS
        -> SRV target gives <device-id>.local
        -> curl -4 resolves that name, once, inside the request
        -> %{remote_ip} is that device's IPv4
        -> every later call for that device goes to that IP
```

**An address is only ever obtained from a device that announced itself.** It is
never constructed, never incremented, never derived from the subnet, and never
guessed. The subnet is recorded for the network map and to spot a device
answering from another VLAN — it is **never** a source of addresses.

So: no `for i in $(seq 1 254)`, no `/24` iteration, no ping sweep, no
`nmap`, not even a single read-only probe of an address that did not announce
itself. If you cannot name the mDNS announcement that produced an address, do
not send anything to it.

**Discovery talks to the hostname. Everything after that talks to the IP.**

```bash
# phase 01 - the hostname, because that is what announced
curl -s -4 -m 10 "http://<device-id>.local/rpc/Shelly.GetDeviceInfo"

# phase 02 onward - that device's own IPv4, learned above
curl -s -4 -m 20 "http://$IP/rpc/Shelly.GetStatus"
```

Both are the same host. Using the IP after discovery avoids re-resolving a
`.local` name on every one of the ~40 calls per device, which is the slowest
part of a gather. The `.local` name resolves through mDNS inside `curl`, so a
separate `dns-sd -G v4` pass is not needed and should not be run.

`-4` is not optional. Without it `curl` prefers the IPv6 link-local address
these devices also advertise, and `%{remote_ip}` returns `fe80::...` — which
cannot go in the device table, cannot be checked against the subnet, and will
not match the IPv4 targets hard-coded inside device scripts.

Key everything by device ID. IPs change; device IDs do not.

### What this costs you, and say so

mDNS is multicast. A device on an access point that blocks multicast forwarding
never announces, and you cannot tell that apart from a device that is not there.

So the device count is a **lower bound, not a total**. Write that in the
document.

`standalone/5-blu-provision.md` has a separate scoped BLE-discovery chain over
the explicitly selected BLU Assistant USB serial port. The Assistant returns
BLE addresses from `GATTC.Scan`, and only those addresses may be used in nested
`GATTC.Call`. In its optional Assistant-HTTP mode, the same prompt reads the
Assistant's IPv4 over serial, closes serial, verifies that exact Assistant over
HTTP and makes nested read-only calls to the exact saved addresses. A BLE
address is never converted
into, guessed from or used as a LAN address, and an IPv4 returned after
provisioning is evidence only—not permission for an IP request. Prompt 5
ignores IPv6.

There is one explicit downstream handoff. When and only when
`standalone/2-inventory.md` is invoked with `Input source: blu-handoff`, it may
contact the exact IPv4 addresses classified `provisioned` in a fresh
`5-blu-results.json`. It must require the exact remote IPv4, read authoritative
identity there, and reject address or Gen1 mismatches before status. A resulting
`2-inventory.json` records `coverage.method: blu_handoff`. Prompt 3 may then use
only those revalidated inventory IPv4s under its invocation-authorized write
rules; Prompt 4 is local-only. No other prompt or mode inherits this
exception, and Prompt 2 continues to default to mDNS.

---

## Never call these outside an exact write contract

They change or destroy the site. The full five-phase documentation workflow
never calls them. The only repository exceptions are the exact, explicitly
invoked write contracts in `standalone/3-configure.md` and
`standalone/5-blu-provision.md`; neither permits any other method listed here.

```text
Shelly.SetAuth        Shelly.FactoryReset    Shelly.Reboot
Shelly.Update         Shelly.ResetWiFiConfig Shelly.SetProfile
Script.Start          Script.Stop            Script.Delete
Script.PutCode        Script.Create          Script.Eval
Schedule.Create       Schedule.Update        Schedule.Delete
Schedule.DeleteAll    Webhook.Create         Webhook.Update
Webhook.Delete        Webhook.DeleteAll      KVS.Set
KVS.Delete            EMData.DeleteAllData   EMData.ResetCounters
BLE.StartPairing      BLE.DeletePairedDevice Wifi.SavedNetworks.Delete
CB.Set                CB.SetConfig
every *.SetConfig     every *.Set            every *.Toggle
```

### The list above is examples. The rule is the prefix

Do not treat that block as exhaustive — it names what exists today, and Shelly
ships new components continually. **Classify by verb, not by memory:**

```text
callable    Get*   List*   (plus Wifi.Scan)   <- an ALLOWLIST. Nothing else.
never       everything that is not on the line above
```

When and only when running `standalone/3-configure.md`, its exact
configuration-write allowlist and conditional `Shelly.Reboot` rule replace
this read-only verb allowlist for that phase. All other prompts remain
read-only unless the next scoped exception applies.

When and only when running `standalone/5-blu-provision.md`, the laptop may call
`GATTC.Scan` and `GATTC.Call` over the one selected, identity-verified BLU
Assistant USB serial port. Its nested target write is `Wifi.SetConfig` for
frozen unique Shelly devices from its manufacturer-filtered scans, authorized
by invoking the prompt and using its bounded retry policy. Optional
Assistant-HTTP mode may also send one direct serial `Wifi.SetConfig` to connect
the Assistant itself to the requested network when needed. Factory reset and
reboot are not Prompt 5 stages. After reading the Assistant IPv4 and closing
serial, that mode may call `GATTC.Call` over HTTP on the identity-verified
Assistant. The HTTP stage permits up to two bounded nested read-only
`Wifi.GetStatus` attempts for each exact frozen BLE address not permanently
write-rejected. It never scans or writes over HTTP, accepts a replacement
Assistant IP, uses IPv6 or contacts a reported target IPv4.

Separate operator-directed `Shelly.FactoryReset` and `Shelly.Reboot` requests
are allowed under the repository contract's explicit lifecycle rule. That is
permission to execute a separately scoped request, not permission to insert,
order or infer either command in Prompt 5, the documentation workflow or any
other operation. Existing prompt-defined lifecycle stages, such as Prompt 3's
conditional reboot, keep their own stricter contracts.

**Read that as an allowlist, never as a blocklist.** The distinction is not
pedantry — it is the difference between a safe run and a moving blind.

A blocklist of mutating verbs *cannot* be complete, and the obvious ones are
already missing from any list you would write from memory:

```text
Cover.Open   Cover.Close   Cover.GoToPosition     <- moves a motor
Light.DimUp  Light.DimDown Light.DimStop          <- changes a light
```

None of those begins with `Set`, `Create`, `Update`, `Delete`, `Add`, `Toggle`,
`Start`, `Stop`, `Reset`, `Reboot`, `Calibrate`, `Eval` or `PutCode`. An
assistant checking "is this one of the forbidden verbs?" answers *no* and opens
somebody's blinds.

So the test is never "is this a mutation?" — it is **"is this `Get*`, `List*`
or `Wifi.Scan`?"** If not, do not send it, whatever it is called and however
harmless it sounds. You do not need to know what a new component does in order
to know that operating it is not this job.

That is what makes the pack safe on hardware it has never seen. You do not need
to know what a new component does in order to know that operating it is not
this job.

**Blast radius varies, and you cannot tell from the name.** Some writes change
a setting you could undo in a minute. Others act on the physical world:
`Switch.Set` energises a socket, `Cover.Open` moves a motor, and on a breaker,
setting `output` to `false` disengages the lever and cuts power to everything
downstream — which on a real site may be a freezer, a server rack, or heating in
winter.

None of them ask for confirmation, and none offer a dry run. The response tells
you what you just did, not whether you meant it.

This is exactly why the rule is a prefix and not a judgement call: **you are
never in a position to weigh the consequences of a write, so you never make
one.** Read the component, document what you found, and leave the decision to
the operator.

One exception: renaming a device with `Sys.SetConfig`, after the operator
approves it in phase 03.

### Read-only, but still never call these

These do not change anything. They hand back credentials, and a credential in a
handover pack is a credential leaked.

```text
Shelly.GetDeviceInfo?ident=true    returns the cloud key
Matter.GetSetupCode                returns the Matter QR string and manual
                                   pairing code
```

`Matter.GetSetupCode` is the easy one to get wrong. It is advertised on every
Matter-capable device, it is a `Get`, it takes no parameters, and it answers
`200`. So any filter that allows `Get*` and `List*` by shape will call it. **Deny
it by name.**

The docs describe `qr_code` and `manual_code` as the codes used "for
commissioning (joining, pairing) the device into a Matter network". They are
pairing credentials.

Be accurate about how bad it is, in both directions. The same codes are printed
on a sticker on many devices and are readable from the Shelly app and the
device's own web UI, so this is not a password-grade secret, and a leak is not a
site compromise. Pairing also only succeeds while the Matter component is
enabled and `commissionable` is `true`.

It still does not belong in a handover pack. The pack gets shared, forwarded and
archived; a sticker in a locked plant room does not. Writing a pairing code into
a document moves it from "needs physical access" to "in an email thread", and
there is no reason to document it — nothing downstream in these five phases
consumes it.

If a stored response already contains `qr_code`, `manual_code`, `setup_code` or
`passcode`, **overwrite the file**. Stopping the call does not unwrite it.

---

## Speed limits

- Max 6 open connections per device. Use 4 or fewer.
- Run 8 to 16 devices at once. Not more calls per device.
- In the full five-phase handover workflow, give every call a 20 second timeout.
- Back off on `429`. Never retry straight away.
- Battery devices sleep. A timeout is not proof they are gone.

The controlled standalone Prompts 1–4 have an explicit narrower bound: `2 s`
connect timeout, `8 s` total read timeout and one network-only retry after
`2 s`. Prompt 5 uses only the serial and HTTP bounds in its self-contained
file. Never apply either shorter bound silently to the full handover workflow.
Never retry a write except the identical bounded `Wifi.SetConfig` attempts
explicitly approved and defined by `standalone/5-blu-provision.md`; never retry
a factory reset, reboot or any other write.

## Going faster on the wire

**Read How the work is divided first.** That is where the ten minutes are won
or lost. What follows is the network layer only, which is already fast and is
not what makes a run slow — do not spend effort here expecting a large return.

- **Browse concurrently.** `_shelly._tcp` and `_http._tcp` are independent
  listeners. Run them at the same time. Three browses run one after another is
  three times the wall clock for the same result.
- **Browse while you write the assumptions block.** The browse is `2-3`
  minutes of pure waiting and it needs no answers from anyone, so start it
  first and do everything else underneath it — see `01-discover.md` step 1.
  This is the one free win on the wire, and it is worth more than everything
  else in this list put together.
- **Do not run `dns-sd -G v4` per host.** Curl the `.local` hostname and let the
  resolver do it inside the request you were making anyway. That removes a whole
  pass over every host.
- **Batch the four base calls per device.** They are independent. Four
  connections to one device is within the limit, so one device costs one round
  trip, not four.
- **Fan out across devices, not within one.** 16 devices at once with 4 calls
  each is 64 requests in flight and stays inside every per-device limit.
- **Write each response as it lands.** Never accumulate and write at the end.
  A run that dies halfway then still has half a package.
- **Save the `*_rev` counters as a change record.** They tell a later run which
  devices were reconfigured since the last visit, which is worth having on its
  own. **They do not make a re-run cheap, and no phase skips a device on them
  — do not write that they do.** The counters live in `sys` inside
  `Shelly.GetStatus`, which is one of the four base calls, so a device must be
  read before you can learn it was unchanged. At most the expansion tail is
  skippable, and the whole HTTP layer is `20` seconds of a ten-minute run.
  The time is in the writing, not the wire — see **How the work is divided**.
- **Never re-resolve what you already know.** The hostname to device ID mapping
  does not change between phases within a run.

Do not buy speed by raising per-device concurrency, shortening the browse, or
skipping retries on battery devices. Those trade correctness for time, and they
are aimed at the part of the run that was never slow.

---

## When to stop trying

| Case | Do |
| --- | --- |
| Timeout or network error | Retry twice. Wait 2s, then 8s. |
| `429` | Wait out the backoff. Do not loop. |
| `-32601` method not found | Do not retry. This is `unsupported`. |
| `401` with a password supplied | Do not retry. This is `bad-password`, not `locked`. |
| `auth_en` true, no password | Do not attempt. This is `locked`. |
| 3 failed calls on one device | Write `{"state":"partial"}` to `$SNAP/<id>/_state.json`. Move on. |
| Over half the site unreachable | Note it loudly in the report. Keep going. |
| Zero devices found | Stop. Multicast is blocked, or you are on the wrong network. |

Zero devices is the only case that stops a run. Everything else gets recorded
and the run continues to the end.

Otherwise finish the run.

A partial package that names its gaps is useful.
A partial package that looks complete is dangerous.

---

## How to write things down

- Put every value in backticks: `192.0.2.10`, `12`, `4W`, `-56 dBm`.
- One fact per line.
- Real dates. `January 15, 2026`. Never "last week".
- Use the right word for the right kind of gap. They are not synonyms, and
  collapsing them into `pending` is how a handover grows a permanent to-do
  list that nobody can ever close.

| Word | Means | Someone can close it? |
| --- | --- | --- |
| `pending` | Nobody has told us yet. A real question, still open. | Yes — the operator answers it. |
| `not applicable` | There is nothing to know. A single-tenant office has no flat number. | No. It is already final. |
| `unknown` | We asked the device and could not find out. | Only by reading the device again. |
| `locked` | Auth is on and no password was supplied. | Yes — supply the password. |
| `unsupported` | The device answered `-32601`. It does not have this. | No. It is a fact about the hardware. |

The test: **if this value stayed like this forever, would that be correct?**
If yes it is `not applicable` or `unsupported`. If no it is `pending`,
`locked` or `unknown`.

Never write `pending` for something that does not exist. A pack full of
`pending` that can never be resolved reads as unfinished work, and the real
open questions get lost among the fake ones.

- Never write a password, hash, or `jwt` into any file.
- Never write an absolute path like `C:/Users/...`.

---

## The call manifest

Four phases touch `$SNAP/_manifest.json`, so its shape is defined here once.
One row per call **attempted**, written when you try, not when it works.

### Write shards, merge once

Phase 02 runs several workers at the same time. **Each writes its own
`$SNAP/_manifest-<worker>.jsonl`, one JSON object per line**, and the
orchestrator merges them into `_manifest.json` when they are all back:

```bash
cat "$SNAP"/_manifest-*.jsonl | jq -s '{calls: .}' > "$SNAP/_manifest.json"
```

Never have two workers append to one JSON array. Concurrent writers lose each
other's rows, the result still parses, the wholeness check still passes, and
the calls that vanished are precisely the ones nobody knows to look for. Line
oriented shards cannot lose a row, and the merge is one command.

```json
{"device_id":"shelly1pmminig4-aabbcc000008","call":"Switch.GetStatus?id=0",
 "state":"fetched","http":"200"}
```

| Field | Always | Holds |
| --- | --- | --- |
| `device_id` | yes | the id the device returned. Never an IP, never a hostname. |
| `call` | yes | the method, with its query string if it had one. |
| `state` | yes | one of the states below. |
| `http` | when a request was sent | the status code as a string. |
| `error` | when the device returned one | the error object, truncated. |
| `reason` | when nothing was sent | why not. |

**The states, and nothing outside this list:**

| State | A request was sent | Means |
| --- | --- | --- |
| `fetched` | yes | Data came back. |
| `error` | yes | The device answered clearly, and the answer was an error. |
| `failed` | yes | Timeout or network error. The fact is genuinely unknown. |
| `locked` | yes | `401`, and no password had been supplied. |
| `bad-password` | yes | `401`, and one had. |
| `throttled` | yes | `429`. Back off; do not loop. |
| `unsupported` | yes | `-32601`. The device does not have this method. |
| `not-applicable` | **no** | No such component here. Never sent. |
| `skipped` | **no** | Deliberately not sent. `reason` says why. |

Two of those nine mean **no packet left the machine**. Keeping them distinct
from `failed` is what makes the manifest usable as evidence rather than a log:
`failed` is a gap in what you know, `not-applicable` is a fact about the
hardware.

### `partial` and `asleep` are device states, not call states

Do not look for them in the list above — a manifest row is one **call**, and
these describe a whole device. They live in `$SNAP/<device-id>/_state.json`,
one small file per device, written by the worker that read it:

```json
{"state": "read"}
```

| `state` | Means |
| --- | --- |
| `read` | Everything advertised was readable |
| `partial` | Three or more calls failed. Some of it is on disk, some is not |
| `unreachable` | Announced, but never answered anything |
| `asleep` | Never answered, and it is a battery product — probably sleeping, not gone |

`asleep` is a **judgement recorded as one**, not a measurement: a sleeping
sensor and a dead one are indistinguishable from a timeout, and a battery
device's wake period is minutes to hours, so the two-retry backoff cannot catch
one. Say which reading you took and why — the TXT `app` naming a battery
product is the usual evidence.

Phase 02's report counts `partial` and `asleep` from these files, and phase 04
gives every non-`read` device a row in each document's **Devices Not Readable**
section. Without them both numbers are invented at report time.

Every phase that reads this file queries these field names. A checker looking
for `.artifact` or `.device` finds nothing, prints nothing, and reports the
snapshot as whole — which is worse than no check at all.

---

## Where files go

Key everything by device ID. Not by IP. IPs change.

The site root defaults to `sites/` beside the prompts, which is fine for a
single site. **Do not ask about it** — take the default, and say in the
assumptions block that the pack is being written into a clone of this repo. An
operator documenting several customers supplies a site root in the first
message; one documenting a single site does not care. Whatever it is, the
layout below is relative to it.

```text
sites/<city>/<folder>/
  docs/           the site documents
    devices/      one passport per device, named by device ID
  scripts/        device JavaScript
  snapshots/      raw JSON, one file per call
    <run>/_work/  the scripts this run wrote for itself
  backups/        restore-ready copies
  assets/         device images
```

Write each JSON response the moment it arrives. Never hold it in your head.

`_work/` is where the batched scripts from **How the work is divided** go. It
lives inside the run folder because those scripts are a record of what this run
did, and because the snapshot folder is already gitignored. Keep them; when a
run behaves oddly, the script it actually executed is the evidence.
