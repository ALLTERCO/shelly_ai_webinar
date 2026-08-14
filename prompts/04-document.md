# Phase 04 — Document

Read `00-reference.md` first. Phases 01 to 03 must be done.

Goal: write every site document from the snapshot.

The passports are already written — phase 02 wrote each one as it read the
device. This phase writes the documents that describe the **site**, and every
one of them is assembled from the device folders on disk.

Make no device calls in this phase. Everything you need is already on disk. If a
value is missing, that is a gathering fault — go back to phase 02. Do not reach
out to the device from here.

Report when done, then continue straight into phase 05. **Do not stop.** Do not
wait for a go-ahead, and do not ask the operator anything here — phase 03 was
the last place a question could be raised.

A missing value is written as `pending`, `locked`, `unsupported` or `unknown`.
It is never a reason to halt, and never quietly filled in to make a table look
finished.

---

## How to divide this phase

The site documents do not depend on each other. Schedules, webhooks, KVS,
energy, integrations, health, auth, capabilities and the BLE layer each read
their own slice of the snapshot and never read one another. **Write them at the
same time, one worker per document.**

```text
step 1                 check the snapshot is whole      orchestrator, first
steps 2-13             one worker per document          all at once
step 14                the front matter                 after the others
steps 15-16            assert and report                orchestrator
```

Only two things are ordered:

- **The front matter is written last.** Step 14 counts what the others found.
- **The output manifest is checked last.** Step 15 asserts every file exists.

**Every document's markup is in `assets/pack-template.html`.** Give each worker
the block it needs from that file. Nobody invents a layout, nobody writes a
colour, and no worker needs design judgement — that is what shipping a template
is for.

Give each worker the spec from its step, the paths it reads, and nothing else.
A worker writing `shelly_kvs.md` needs the `kvs.json` files and this file's
step 8; it does not need the health rules or the network map. That is most of
why this phase is fast — nothing holds the whole site in mind at once.

**Every worker writes exactly one file.** Two workers appending to one document
lose each other's work silently — the same failure the phase 02 split is
arranged to avoid.

If your assistant cannot run workers in parallel, write them in order. Say so
in the report; it is slower, not wrong. **Check you qualify first** — "cannot"
means no such mechanism exists, not that your host defaults it off. The
definition is in **If your assistant cannot run work in parallel** in
`00-reference.md`.

---

## Step 1 — Check the snapshot is whole

```bash
jq -r '.calls[] | select(.state=="failed" or .state==null)
       | "\(.device_id)  \(.call)  \(.http // "no response")"' $SNAP/_manifest.json
```

Empty output means you can carry on — **but only if the file has rows at all.**
Check that first, because an empty result and an empty file look identical:

```bash
jq '.calls | length' $SNAP/_manifest.json    # zero here means phase 02 wrote nothing
```

Anything listed is either fixed in phase 02, or written up as a named gap.

Only `failed` is a gap in what you know. `error`, `unsupported`,
`not-applicable` and `skipped` are all results — the device answered, or you
deliberately did not ask. Treating them as failures buries the real ones.

---

## Step 2 — Access and auth

`docs/access_and_auth.md`, built from every device's `_auth.json`.

Phase 02 recorded each device's state as JSON in its own folder rather than
writing this table directly, because several workers were running at once. This
step assembles them, in one pass, with every device present.

```markdown
## Authentication State
| IP | Device Name | ID | Auth | Credential Source | Status |

## Locked Devices
## Wrong Password
## Cross-Device Script Calls
## Notes
```

`Credential Source` is one of `device-file`, `site-default`, `intake` or
`none`. **Never the password itself**, and never a partial or masked version of
it either.

`Status` is one of the four states in `00-reference.md`: `open`, `unlocked`,
`locked`, `bad-password`.

**`## Wrong Password` lists every `bad-password` device** with its IP, name and
credential source, so the operator can see exactly which entry in their own
records is wrong. `locked` means nobody gave us a password; `bad-password`
means the one they gave does not work on that device. Only the second says
their records are out of date, and it is the one they can fix in seconds — so
never collapse the two.

If a section is empty, **say it is empty**. An absent section reads as "not
checked", which is a different claim entirely.

`## Cross-Device Script Calls` comes from `$SNAP/_cross-device-calls.json`,
written by phase 02 step 10. Each row is a script on one device calling another
device that has a password set — the call returns `401`, the automation quietly
stops working, and nobody sees an error. It is a real fault on the site, worth
reporting even though fixing it is not your job.

Assert the count before you call this done. Every device folder must have
produced exactly one row:

```bash
DEV=$(find "$SNAP" -mindepth 1 -maxdepth 1 -type d ! -name '_*' | wc -l)
ROWS=$(awk '/^## Authentication State/{f=1;next} /^## /{f=0} f&&/^\|/{n++}
            END{print n-2}' docs/access_and_auth.md)
[ "$DEV" -eq "$ROWS" ] \
  || echo "FAIL: auth table has $ROWS rows for $DEV devices"
```

Count rows **inside that one section**, and subtract the header and the
separator. A bare `grep -c '^| '` over the whole file counts every row of every
table in it plus two lines of furniture per table, so it never matches the
device count and the check fails on a perfectly good document — which trains
people to ignore it.

---

## Step 3 — Capabilities

`docs/device_capabilities.md`, built from every device's `_capabilities.json`.
Four sections, and this document owns all four — no other phase writes here,
except the image coverage line in phase 05.

```markdown
## Capability Matrix
| IP | Device Name | Source | Config | Scripts | Schedules | Webhooks | KVS | BLE/BTHome | Virtual | EM |

## Revision Baseline
| IP | Device Name | cfg_rev | kvs_rev | schedule_rev | webhook_rev |

## Device Profiles
| IP | Device Name | Active Profile | Available Profiles | Components Per Profile |

## Capability Notes
```

`Source` is `advertised` or `derived`. Each cell is `yes`, `no`, or `unknown`.

**A locked device is `unknown` in every column. Never `no`.** `Shelly.ListMethods`
is filtered by auth and comes back short, so a short list is evidence of
nothing. `no` states as fact something the run was never allowed to ask.

The revision baseline is a **change record**, not a re-run shortcut. Those four
numbers let a later run see which devices were reconfigured since the last
visit — which is the useful thing, and worth the table on its own.

Be careful what you claim for it. **No phase in this pack skips a device
because its counters were unchanged**, and none could: the counters arrive
inside `Shelly.GetStatus`, one of the four base calls, so the device has
already been read by the time you know. Add a `Device ID` column — IPs change,
and a baseline keyed on an address you cannot match next visit is a table
nobody can diff.

---

## Step 4 — Site overview

`docs/site_overview.md`. Five sections, in this order:

```markdown
## Site        city, area, address, floor, unit, folder name
## Scope       building type, floor, unit
## Notes       systems, control model, naming rule, subnet, device count
## Active Local Automations
## BTHome Notes
```

`Active Local Automations` is one entry per device IP, with the device name.
Under each, list the scripts it runs and the BLE devices it hosts.

`BTHome Notes` holds the host assignments, the confirmed door and window
mapping, per-host BLE lists with component IDs, and which host is preferred for
each button.

Also write `docs/shelly_requirements.md`. This is the only document that is
about **intent** rather than observation — what the operator wants the site to
do, against which a future engineer can judge whether it still does it.

```markdown
## Goals            what the operator said the site is for, in their words
## Device Rules     the conventions this estate follows
## Constraints      anything that limits what may be changed
## Not In Scope     what this pack deliberately does not cover
```

`Goals` comes from whatever the operator said in their first message. If they
said nothing about intent, write `pending - not supplied` and leave it.
**Never infer goals from the devices** — "there are schedules on the lights, so
the goal is lighting automation" is a guess presented as a requirement, and the
next engineer will treat it as one.

`Device Rules` is the naming convention, any per-room conventions, and rules the
operator stated. Only what was actually agreed.

`Constraints` is anything that must not be disturbed — a circuit that cannot be
switched during business hours, a device on a tenant's own network, a script
somebody else maintains.

`Not In Scope` always includes Gen1 devices, anything on another VLAN that did
not announce, and any non-Shelly equipment. Say it explicitly; a reader
otherwise assumes the pack covers everything electrical on site.

---

## Step 5 — Finish the device document

`docs/shelly_devices.md` is the one estate-wide device catalog.

### The passport wall

One card per device, including every locked one. Markup: the `.passports` list
in `assets/pack-template.html`.

Phase 02 wrote the full technical sheet for each device at
`docs/devices/<device-id>.md`. Each catalog item has two levels, but remains the
device's single reader-facing representation:

1. the closed card: photograph, name, product, IPv4, firmware, one
   plain-language status and device ID;
2. a native `<details class="device-record">` labelled **View full device
   record**, containing every meaningful redacted fact from that device sheet.

The expanded record must include every section that exists for that device:
identity and access; network and connectivity; complete component inventory;
configuration; current status and health; schedules; webhooks; scripts; KVS;
energy; integrations; active profile; revision counters; read errors; and gaps.
Use compact facts and lists, not raw JSON dumps. A section with a measured zero
says `None`; a section not read says `Unknown` with the reason. Never turn
unknown into none. Secrets and prohibited fields remain absent.

Every expanded record uses these fixed headings in this order, omitting only a
heading that is truly not applicable to that model: `Identity & access`,
`Network & connectivity`, `Configuration`, `Current status & health`,
`Components`, `Schedules`, `Webhooks`, `Scripts`, `KVS`, `Energy`,
`Integrations`, `Revisions`, `Read errors`, `Gaps`. Put the actual values under
them. Generic prose such as “complete device evidence is available” is a
failure because it hides the evidence instead of presenting it.

Read all `docs/devices/<device-id>.md` files in one batched pass while building
the catalog. Do not contact devices again. Do not link out to the sheets and do
not append the sheets later—the expanded record is their reader-facing form,
so every fact appears once in the combined HTML.

Use one short status such as `Online`, `Weak signal`, `Password rejected`,
`Clock issue` or `Name missing`. A device with gaps remains in the catalog with
that exact status. Do not render a missing-image panel; omit the image surface
when no official product picture exists.

**One photograph per device, and only here.** No other section references an
image. Repeating a `data:` URI across four sections is what made an earlier
pack `3.2 MB`, `84%` of it a dozen pictures encoded `211` times.

The identity strip contains only the authoritative device ID. Do not append a
second device index, unreadable-device table, authentication table or separate
device-sheet section. Browser search searches both the closed card and its
expanded record; another estate-wide copy only creates drift.

---

Then write `docs/shelly_ble_bthome.md`. It is its own document, not an
appendix — on a real site it carries the whole BLU sensor layer, and those
components appear only in `Shelly.GetComponents`, never in `Shelly.GetConfig`.

One `##` section per **kind of BLU device this site actually has**, named from
`config.meta.productName` on the component — door/window, motion, H&T, button,
or something newer that this file has never heard of. It is **not** in `attrs`;
`attrs` carries `flags` and a numeric `model_id` and no name at all. Fall back
to `config.meta.ui.local_name`, then to `unknown` — never to a guess.

Do not work from a fixed list of sensor types, and do not write an empty
section for a type nobody owns.

```markdown
## <product name as the device reports it>
| Host Shelly | Sensor Name | MAC | State Source | Notes |
```

`State Source` lists the component IDs and what each one is, separated by
semicolons:

```text
`bthomedevice:200`; `bthomesensor:200` battery; `bthomesensor:201` humidity
```

For temperature sensors, add the live reading to Notes:
`observed live with battery 100, humidity 55, temperature 26.1C`.

Use the numbers you actually read. Never a made-up one.

When one MAC is seen by two hosts, give it a row for each, and say which host is
preferred. Do not delete the duplicate. It is a fact about the site.

---

## Step 6 — Schedules

`docs/shelly_schedules.md`, from each `schedules.json`.

```markdown
## Devices With Active Or Defined Schedules
## Devices With No Schedules Configured
## Devices Not Readable
## Notes
```

Under the first, one `###` per device with its IP, then:

```markdown
| ID | Enabled | Time Spec | Action |
```

Write the action exactly as the device gives it:
`switch.set id=0 on=true`. Do not tidy it up.

`Devices Not Readable` is the important one. Without it, a locked device looks
the same as a device with no schedules.

---

## Step 7 — Webhooks

`docs/shelly_webhooks.md`.

```markdown
## Configured Webhooks
| Host | ID | Enabled | Event | Condition | URLs | Notes |

## Supported But Unused Events
| Host | Available Event Types |

## Devices Not Readable
```

A webhook is an outbound call the device makes when something happens. It is
hidden logic, same as a schedule, and it is the one people forget.

If a URL has a password or token in it, write `<redacted>` and say one was
there.

---

## Step 8 — Key-value store

`docs/shelly_kvs.md`.

```markdown
## Stored Keys
| Host | Key | Value | etag | Notes |

## Devices Not Readable
```

Scripts keep their state here. A script put back without its KVS may not behave
the same.

Redact anything that looks like a secret. Say that you did.

**`## Devices Not Readable` is not optional here either.** The argument step 6
makes for schedules applies word for word: without it, a locked device looks
exactly like a device with an empty store. The same section belongs in
`shelly_energy.md`, `shelly_health.md` and `shelly_integrations.md` — every
document with a per-device table needs somewhere to put a device it could not
read, or that device silently vanishes from it.

For `shelly_integrations.md` in particular, the columns take **three** values,
not two: on, off, **or `unknown`** where the config could not be read. Writing
`off` for a locked device states as fact that nothing phones home, which is the
single thing a handover reader most wants to trust.

---

## Step 9 — Energy

`docs/shelly_energy.md`. **Always write this one**, like the integrations
document — step 15 asserts it exists, so making it conditional means a site of
covers and dimmers fails its own output manifest and the fix is to re-run a
worker that correctly produces nothing.

Where no metering component exists anywhere on the site, write the headings and
say so in one line. "No device on this site reports a metering component" is a
result; a missing file is a question.

```markdown
## Metering Points
| Host | Component | Phase / CT | Live Power | Voltage | Total Energy |

## Stored History
| Host | Range Available | Records | Net Import | Net Export |

## Notes
```

---

## Step 10 — Integrations

`docs/shelly_integrations.md`. Always write this one.

```markdown
## Integration Surface
| Host | Cloud | MQTT | Outbound WS | Modbus | KNX | Notes |
```

For each, say on or off, and where it points.

An MQTT broker nobody wrote down, or cloud on for half the devices, is exactly
what a handover has to show.

---

## Step 11 — Health

`docs/shelly_health.md`. The first three tables come from the `sys` and `wifi`
keys of `Shelly.GetStatus`; **the per-component sections below do not.**

Give the worker all four inputs or it cannot fill them: `Shelly.GetStatus` in
full (component status lives at the root, not under `sys`), `Shelly.GetConfig`
(a breaker's `autorecovery_enable` is config, not status), `components/merged.json`
(to group by class), and `expansion/*.json` (per-instance logs and records).
Naming only `sys` and `wifi` is why an unanticipated component class comes out
as a heading with an empty table.

```markdown
## Connectivity
| IP | Device Name | SSID | Channel | RSSI | Status |

## System State
| IP | Uptime | RAM Free | FS Free | Restart Required | Time Synced |

## Firmware
| IP | Device Name | Installed | Stable Available | Beta Available |

## Battery Devices
| IP | Device Name | Wakeup Reason | Wakeup Period | Battery |

```

`wakeup_reason` and `wakeup_period` are in the `sys` key. **`Battery` is not** —
it is `devicepower:<id>.battery.percent`, a component at the root of
`Shelly.GetStatus`, not under `sys` or `wifi`. A worker told to read only those
two keys leaves the column blank while the number sits on disk.

A device belongs in this table if it has a `devicepower:*` component or a
`sys.wakeup_period`. **Give a row to every battery device that announced,
including ones that never answered** — a sleeping sensor with `unknown` in the
data columns is the honest record, and an absent row says the site has no
battery devices. If the site genuinely has none, say that in one line rather
than printing an empty table.

### Then one section per component class you actually found

**Do not work from a fixed list of component types.** Group the components in
the passports by their base — `switch`, `cover`, `em1`, `cb`, `presence`,
whatever this site has — and give each group its own `##` section. A site with
no breakers has no breaker section; a site with a component nobody here
anticipated still gets one.

For each group, put every field the device returned into a table, one row per
instance. You already have the values; the work is deciding what to say about
them.

Three questions decide what gets called out rather than just tabulated:

- **Does this field describe a physical state?** Whether an output is on, a
  lever engaged, a cover part-open, a valve shut. Report it as of the survey
  time and say that is a snapshot, not a setting.
- **Is this a counter that should not be climbing?** Trip counts, restart
  counts, error counts, reconnect counts. A counter in double figures on a
  quiet site is a real fault someone should look at, and it is invisible unless
  you say so.
- **Would this surprise someone trying to operate the device remotely?** A
  physical safety switch that disables remote control, a lock, a calibration
  that never completed, autorecovery being off so a trip stays tripped. Write
  the consequence, not just the flag.

Any `errors` array gets reported in full, per instance, with whatever it points
at. Never summarise it to "some errors".

If a component exposes a log or history method, include the records with real
local timestamps and whatever the device says caused each one. A source field
that shows repeated remote commands means something on the network is operating
this device, and the operator should know what.

If a history is empty, say it is empty. An absent table reads as "not checked".

Use the field names the device used. Do not rename them to something you find
clearer — the operator will search the web interface for the device's word, not
yours.

Flag these:

- RSSI weaker than `-75 dBm` is marginal. `-85 dBm` will drop. This is usually
  why an operator calls a device flaky.
- `restart_required: true`.
- Low free RAM or disk. Scripts will fail to install.
- `last_sync_ts` is `null`. The clock is not set, so schedules will fire at the
  wrong time or not at all.

Report firmware updates. Do not install them.

---

## Step 12 — Network map

Three files: `docs/network_map.dot`, the `docs/network_map.svg` rendered from
it, and `docs/network_map.md` which carries the picture plus the same
information as a table.

`docs/network_map.dot`:

```dot
graph site_network {
  label="<site name>";
  labelloc="t";
  rankdir=LR;
  node [shape=box, style=rounded, fontname="Helvetica"];

  internet [shape=cloud, label="Internet"];
  gateway  [label="Gateway\n10.10.10.1"];
  lan      [label="Local Site Network\n192.0.2.0/24"];

  internet -- gateway;
  gateway -- lan;

  subgraph cluster_hallway {
    label="Hallway";
    style="rounded,filled";
    color="#93c5fd";
    fillcolor="#eff6ff";
    d108 [label="Hallway WD\n192.0.2.108\nShelly 2 PM Gen3"];
    b200 [label="tools\naa:bb:cc:00:00:04\nBLU Door/Window"];
  }

  lan -- d108;
  d108 -- b200 [label="BLE", style=dashed];
}
```

One cluster per room, each its own pale colour. If placement is still
`pending`, cluster by RSSI band instead and say in the document that is what
you did — never invent a room.

Shelly node label is `Name\nIP\nProduct`. A BLU sensor is a **child of the
device that hears it**, on a dashed `BLE` edge — not a child of the access
point. It has no IP.

Give locked devices a different outline, so the picture shows the gaps.

Render it:

```bash
dot -Tsvg docs/network_map.dot -o docs/network_map.svg
```

If that command fails, the `.dot` is broken. Fix it now — a diagram that did
not render is not a diagram, and nothing downstream will tell you.

Graphviz is a prerequisite. If `dot` is not installed, say so plainly in the
report and leave the `.dot` on disk to be rendered later. Do not silently drop
the map.

`docs/network_map.md` embeds the SVG and adds only short subnet and SSID notes.
Do not repeat the device catalog as a topology table.

Also record, in prose: the subnet, which SSIDs were seen, and whether any
device answered from outside the subnet. mDNS crosses a VLAN boundary only
where a reflector or snooping bridge carries it, so if you claim off-subnet
devices would have been detected, say that no switch or router config was read
to confirm it.

---

## Step 13 — Scripts folder

Copy each backed-up script to `scripts/<purpose>.shelly.js`.

The `.shelly.js` ending marks it as device JavaScript, not browser or Node code.

Update `scripts/README.md`. One line per script: which device it runs on, its
limits, its timings, and whether it is running right now.

A script that is backed up but stopped is a finding. Say so.

---

## Step 14 — The front matter

`docs/work_session_summary.md`. Cover, findings, open questions.
**Nothing else.** It is the first document in the pack and the one people read.

It must not repeat any estate-wide table. The export uses the compact catalog;
per-device sheets and the remaining site documents stay available as source
artifacts without being concatenated into the reader-facing report.

Four parts:

```text
docs/_cover.html            compact cover, as HTML
# What needs attention      the defects schedule
# Open questions            what a person still has to answer
```

### The cover

Write these as **`docs/_cover.html`**, not as markdown. Phase 05 puts the file
on the front of the pack with `--include-before-body`.

Copy the `<script src="assets/report.js" defer></script>` and `<header
class="cover">` block from
`assets/pack-template.html` and fill in this run's numbers. It is the only
run-specific layout in the pack, which is why it is generated rather than
templated — every other block is fixed.

The visible header identifies the site, survey date and timezone. Never show a
prompt version, controller version, script name, AI model or internal run ID on
the cover.

The cover contains the site, location, survey date/timezone, confirmed device
count, actionable issue count and open-question count. Do not add a contents
block, coverage bar, mDNS caveat, locked-device count or explanatory text. Those
facts either repeat the findings/catalog or belong in evidence, not the cover.

### What needs attention

**The one page somebody acts on**, and the only genuinely new writing in this
phase. Everything else in the pack records what is there; this says what is
wrong with it.

Derive it — do not wait to notice something. Every row below comes from a
value already on disk:

| Class | Raise when | Read from |
| --- | --- | --- |
| `Act` | A script calls a device whose auth is on | `_cross-device-calls.json` |
| `Act` | `bad-password` on any device | `_auth.json` |
| `Act` | `last_sync_ts` is null | `sys` in `Shelly.GetStatus` |
| `Act` | RSSI weaker than `-85 dBm` | `wifi` in `Shelly.GetStatus` |
| `Act` | Components truncated, or a base call failed | the phase 02 assertions |
| `Act` | Any non-empty `errors` array | any component status |
| `Watch` | RSSI between `-75` and `-85 dBm` | `wifi` |
| `Watch` | `restart_required` is `true` | `sys` |
| `Watch` | A script is saved but not running | `Script.List` |
| `Watch` | A counter in double figures on a quiet site | trip, restart, error counts |
| `Watch` | Low free RAM or filesystem | `sys` |
| `Note` | Firmware update available | `sys.available_updates` |
| `Note` | Off-subnet device, or one that withdrew | `_run.json` |

Write exactly one short plain-language line per finding. Include the consequence
in that same line only when it changes the action. Do not add a second
explanatory line.

Order `Act`, then `Watch`, then `Note`. **Never alphabetically, and never by
device** — the reader is triaging, not browsing.

If nothing qualifies, say so in one line. An empty findings section on a clean
site is a result worth stating.

Markup: the `.findings` list in `assets/pack-template.html`. Do not invent a
different shape for it.

### Open questions

Every phase 03 item that was not answered, with the default that was taken and
who can close it. Nothing that is `not applicable` dressed up as an open item.

### What the front matter must not contain

No device table. No capability matrix. No schedule list. No health table. No
device sheets. Each already has its own source artifact; repeating one here
does not make the report more complete, it makes it longer and lets two copies
of the same fact disagree.

## Step 15 — The output manifest

**These filenames are fixed.** Phase 05 assembles the pack from exactly this
list, so a document written under a different name is invisible to the export
and vanishes from the handover without any error.

```text
docs/work_session_summary.md     docs/site_overview.md
docs/shelly_requirements.md      docs/shelly_devices.md
docs/shelly_ble_bthome.md        docs/device_capabilities.md
docs/access_and_auth.md          docs/shelly_schedules.md
docs/shelly_webhooks.md          docs/shelly_kvs.md
docs/shelly_energy.md            docs/shelly_integrations.md
docs/shelly_health.md            docs/network_map.md
docs/devices/<device-id>.md      one passport per device
```

`14` site documents plus one passport per device. Do not invent variants:
`energy.md`, `integrations.md` and `site_health.md` are **not** the names.

Assert the list before reporting done. **This is the step that catches a worker
that never returned** — with the documents written in parallel, a missing file
is the normal shape of that failure, and nothing else in the phase would notice:

```bash
for f in work_session_summary site_overview shelly_requirements shelly_devices \
         shelly_ble_bthome device_capabilities access_and_auth shelly_schedules \
         shelly_webhooks shelly_kvs shelly_energy shelly_integrations \
         shelly_health network_map; do
  [ -s "docs/$f.md" ] || echo "MISSING: docs/$f.md"
done
[ "$(ls docs/*.md | wc -l)" -ge 14 ] || echo "MISSING: fewer than 14 documents"

# every device found must have a passport, written back in phase 02.
# Iterate DIRECTORIES only - the run also writes browse logs and other files
# into the snapshot root, and `ls | grep -v '^_'` reports each of them as a
# device with no passport. A check that cries wolf gets ignored.
for d in $(find "$SNAP" -mindepth 1 -maxdepth 1 -type d ! -name '_*' -exec basename {} \;); do
  [ -s "docs/devices/$d.md" ] || echo "MISSING PASSPORT: $d"
done
```

A missing document is re-run, not written off. Re-running one worker costs
seconds; shipping a pack with a silently absent section costs the handover.

---

## Step 16 — Report

```text
Written:
  14 site documents
  <n> device passports        (written in phase 02)

Gaps recorded: <n>
Open questions: <n>

Next: phase 05 adds pictures and makes the PDF.
```

---

## Done when

- [ ] No device was called in this phase
- [ ] Every document in the manifest exists, under exactly that name
- [ ] Every passport from phase 02 is present and has a snapshot folder
- [ ] The network map `.dot` renders to an SVG that is not empty
- [ ] Locked devices show as gaps in every table they touch
- [ ] Every BLE MAC has one preferred host
- [ ] `pending` is still `pending`, not filled in
- [ ] The front matter is compact cover, findings and open questions
- [ ] Findings derived from the tables in step 14, ordered Act, Watch, Note
- [ ] Every device has exactly one catalog card, locked ones included
- [ ] No device index, unreadable-device table or authentication table
  duplicates the catalog
- [ ] One photograph per device, referenced from the passport wall and nowhere else
- [ ] No colour, size, font or `style` attribute written anywhere
- [ ] Prompt version recorded
