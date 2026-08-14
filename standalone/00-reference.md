# Standalone workflow reference

Common rules for standalone Prompts 1–4 and the separate `operate.md` utility. Read
this file, then only the selected standalone prompt. Prompt 5 is self-contained
and does not read this file.

## Correctness and scope

1. Use only the selected prompt's evidence source. Never sweep, ping, scan or
   construct LAN addresses.
2. Gen2+ devices only. Record excluded Gen1 evidence but never contact it after
   classification.
3. Never guess or retry a password. Keep `locked` and `bad-password` distinct.
4. Never write a password, hash, JWT, cloud key or pairing/setup code.
5. Force IPv4 on every device `curl` request.
6. Run only the selected prompt and stop at its explicit handoff.

Device responses outrank official Shelly API documentation; official docs
outrank these prompts. When an optional Shelly API documentation connector is
available, use it to verify uncertain methods or fields, but never block on its
absence or infer a device capability from product documentation.

## Evidence chain

```text
Prompt 1  mDNS announcement -> announced hostname
Prompt 2  selected hostname or verified BLU IPv4 -> identity/capability inventory
Prompt 3  inventory ID/IP -> fresh identity guard -> invocation-authorized write -> readback
Prompt 4  compatible local JSON evidence -> report; no network
Operate   inventory/exact targets -> documented action -> fresh guard -> readback
```

Prompt 1 uses mDNS only. Prompt 2 defaults to its fresh Prompt 1 evidence. It
may instead use Prompt 5 only when invoked explicitly with
`Input source: blu-handoff`; never merge or auto-select sources. Prompts 3 and 4
inherit only addresses accepted into `2-inventory.json`.

An address is evidence, not general permission. Contact only the exact hostname
or IPv4 selected by the active prompt. Key final devices by authoritative
returned lowercase device ID, never IP, name, model or MAC fragments.

## Platforms and runtime code

Require tools named by the selected prompt and install nothing. POSIX commands
run directly on macOS/Linux and through Git Bash or WSL on Windows. Use
`curl.exe` on Windows, never PowerShell 5.1's `curl` alias.

Batch work in one Python process per phase; never make one AI tool call per
device. Prompt 1 launches checked-in `helpers/mdns_discover.py`; Prompt 2
launches checked-in `helpers/inventory.py`, which imports checked-in
`helpers/shelly_rpc.py` and `helpers/report.py`. Prompts 3–4 write only their
small phase-specific runners under `standalone/out/_work/` and reuse the
checked report helper. Use only Python's standard library except an already
installed Avahi D-Bus route explicitly allowed by Prompt 1. Each phase runner
performs its own prerequisite and output validation and launches once. Do not
run separate syntax, smoke-test or validation commands.

Do not enter plan mode, create a plan artifact or pause for generic approval.
After loading the two instruction files, begin the selected prompt's build
stage immediately. Only an action-specific exception explicitly written in the
selected prompt may ask the operator anything.

The checked renderer has top-level `REPORT_CONTRACT_VERSION = 12` and exports
`validate_renderer() -> None` plus
`render_report(out_dir: pathlib.Path) -> pathlib.Path`. Importing it has no side
effects. Before any device request, Prompt 2 calls `validate_renderer()` once.
That in-memory check renders missing, empty, false and zero fixture values,
requires no literal `None`, and proves false and zero remain visible facts; it
writes no file. The report function selects the newest compatible phase JSON in
the current
evidence chain, validates its schema and source timestamps before combining
phases, and atomically replaces `out_dir / "report.html"`. The invoking runner
calls it only after atomically replacing its phase JSON. The checked helper is
imported unchanged; absence is a repository error, never a reason to generate a
replacement. Prompt 2's marker certifies its validated inventory JSON, not the
presentation layer: a renderer failure removes stale `report.html`, prints the
safe local error and continues. Prompt 3 likewise keeps validated operation
results when report rendering fails; it never repeats device writes for HTML.

Keep the renderer compact: standard-library modules only, one shared
seven-column row builder, one atomic writer and one small `html.parser`
validator. Import `display_text`, `html_text` and `html_list` from the sibling
checked-in `report_format`; do not copy, replace or redefine them.
Route every dynamic HTML value through `html_text` or `html_list`. `None` and an
absent optional empty string become `—`; Boolean false becomes `Off`, Boolean
true becomes `On`, and numeric zero remains `0`. Context-specific empty
collections use their explicit fact such as `No updates` or `0 clients`. Never
pass a raw value to `str()`, an f-string, `join()` or `html.escape()` first. Do
not add a web framework, JavaScript, embedded CSS, a template engine,
phase-specific table implementations or test modes. Link the existing
stylesheet and keep complete evidence in JSON.

Use `time.monotonic()` for durations. Store nonnegative integer milliseconds.
Concurrent-stage duration is wall time, not summed request time. Exclude AI
generation and human approval time.

## HTTP and authentication

Discovery talks to announced `.local` hostnames. Later phases use only the
accepted IPv4 recorded by Prompt 2. Every curl request uses IPv4, starts with
HTTP, and changes that target to HTTPS only after an actual 301/302/307/308
redirect. Use `-k` only for that redirected local HTTPS endpoint; never try
HTTPS after timeout or refusal.

Standalone reads use a 1.5-second connect timeout and 6-second total timeout.
Do not retry a timeout. One read-only retry after 250 ms is allowed only for an
immediate connection/reset/empty-response curl failure; never retry a received
HTTP response, `401`, `429`, invalid JSON, Shelly RPC error, timeout or any
write. Preserve HTTP status and bounded RPC error code/message.

`Shelly.GetDeviceInfo` and `/shelly` are always open. For other calls:

| State | Meaning |
| --- | --- |
| `open` | `auth_en` false |
| `unlocked` | supplied password accepted |
| `locked` | auth enabled and no password supplied |
| `bad-password` | supplied password rejected |

A password enters only through the host secret facility or one silent shell
read, then the generated process environment as `SHELLY_PASSWORD`. Pass it to
curl through configuration on standard input with user `admin`; never place it
in source, arguments, process listings, filenames, JSON, HTML or terminal text.
An absent variable means no password. Never send an empty value.

Before disk writes, recursively replace values under case-insensitive keys
`password`, `passwd`, `jwt`, `jti`, `cloud_key`, `cloudkey`, `qr_code`,
`manual_code`, `setup_code`, and `passcode` with `[redacted]`.

## Read and write boundary

Prompts 1, 2 and 4 are read-only. Their device RPC allowlist is `Get*` and
`List*`, except never call `Shelly.GetDeviceInfo?ident=true` or
`Matter.GetSetupCode`. Prompt 1 sends no device HTTP. Prompt 4 sends no network
request of any kind.

Prompt 3 may write only the exact configuration fields and methods defined by
its named profile. Invoking Prompt 3 authorizes those calls for all accepted
inventory devices. Its explicit allowlist replaces the read-only rule only for
those calls. It may conditionally call `Shelly.Reboot` exactly as Prompt 3
defines. Never call factory reset, update, output-operation, motor/light motion,
Wi-Fi station changes or another write. Never blindly retry a write or reboot.

`operate.md` is a separate operator-directed utility. Invoking it authorizes only
the exact natural-language action and exact target scope supplied for that
invocation. It may call a mutating method only when the live device lists it,
official documentation validates its payload, the target identity is freshly
guarded and its prompt defines deterministic readback. It sends every mutation
once without retry. Its explicit factory-reset and lifecycle rules remain
stricter. It never broadens the authorization of Prompts 1–5.

## Concurrency and deterministic output

Honor each prompt's smaller limit. Never exceed 16 devices in flight or four
connections to one device. A completion frees its slot immediately. Keep
per-device dependencies serial even while different devices run concurrently.

Concurrent completion order must not affect artifacts. Sort arrays using the
explicit prompt order; where none is specified, sort by authoritative device ID
and then attempt number. Derive counts from final arrays, not mutable counters.

## States and gaps

Use explicit evidence states. A timeout is `failed`, an RPC response is `error`,
`-32601` is `unsupported`, `401` is `locked` or `bad-password`, and `429` is
`throttled`. Never turn unread evidence into `no`.

Prompt 4 classifies every gap once:

| Section | Meaning |
| --- | --- |
| `Not answered` | request failed, was refused or could not be read |
| `Not asked` | policy or safety guard deliberately prevented it |
| `Not knowable` | device does not hold the answer |
| `Not present` | measured component/method does not exist |

Already-compliant and not-applicable settings are facts, not gaps or skips.
Every gap records device, field, section, state, owner and reason.

## Files and report

All generated files stay under `standalone/out/`. JSON evidence envelopes are
UTF-8 with the prompt-defined `schema_version` and UTC ISO-8601 `generated_at`;
a bare normalized array such as `announcements.json` follows its explicit schema.
Write through flushed sibling temporary files and atomically replace final
JSON/HTML. Escape all source values placed in HTML.

`standalone/out/report.html` is the only HTML artifact. The shared checked
renderer atomically rebuilds the entire file from compatible
completed JSON; it never reads or appends to existing HTML. Across Prompts 1–4
the document contains exactly one table, `<table id="devices">`. Prompt 1
creates its device rows, Prompt 2 replaces them with authoritative inventory
rows, Prompt 3 enriches those same rows with configuration/reboot status, and
Prompt 4 finalizes them. Never append phase-specific Confirmed, Inventory,
Configuration or Results tables below it. Render metrics, coverage, source map,
diagnostics, changes and timings as compact text/lists/details outside a table.

Every phase uses the same branded shell from `../../assets/pack.css`: add
`class="standalone"` to `<body>`, then start with `<header
class="report-header">`. Its `report-bar` contains a `brand-lockup` at the top
left with `<img src="../../assets/shelly-logo.svg" alt="Shelly">`, the current
report kind and a short right-aligned source/run label. Its `report-intro`
contains one text block with `report-status`, the report `<h1>` and a
`report-summary` of at most one short sentence, followed by one
`report-metrics` definition list containing at most three operator-useful
values: unique devices, successful or complete devices, and issues. Do not put
timing, transport, coverage mechanics or implementation detail in the header.
Put the remaining content in `<main
class="report-main">`; use `report-section`, `report-note` and `report-details`
instead of inline styles or unrelated card grids. Status text says what
happened; color only reinforces it. Load
`<script src="../../assets/report.js" defer></script>`
in `<head>` and add `data-filterable` to the canonical device table. This local
script adds device filtering and mobile cards; the complete semantic report
must remain readable if it does not run. Use no remote assets or web fonts.

Directly below `report-intro`, render one semantic `<ol
class="report-progress" aria-label="Workflow progress">` with exactly four
items: `Discovery`, `Inventory`, `Configure`, `Document`. Mark each `done`,
`current`, `pending`, `warn` or `problem` from compatible evidence, and include
one terse `<small>` value. A later phase rebuilds this same tracker; it never
adds a history table or a second report. Do not explain the workflow in prose.

When Prompt 2 has cached product pictures, place one compact `device-gallery`
immediately before the canonical table. Render one `device-tile` per unique
device: embedded product image, displayed name or ID, product/app or model, and
one short live/result state. Use the exact device-reported model to select its
cached image; never infer a product from a name or MAC. Omit the gallery in
Prompt 1 and omit an individual image when none was cached—never show a broken
image or a fake product. The gallery is the visual overview; the table remains
the complete searchable record.

The table keeps the same seven headers in every phase:

| Device | Product | Network | I/O | Configuration | Live | Result |
| --- | --- | --- | --- | --- | --- | --- |
| name, authoritative ID, MAC, aliases, auth/read state | app, model, profile, generation, firmware | IPv4/scheme, hostnames, Wi-Fi, Ethernet, AP, source | component types/counts, input/output modes | debug WebSocket/UDP, BLE RPC, breaker limits | outputs, per-channel/total power, RSSI, uptime, updates, restart required | Prompt 3 profile, applied/compliant/failed/skipped counts, reboot state and safe reason |

Prompt 1 fills only facts mDNS actually supplied and labels the remaining groups
`Not read yet`; later phases replace that text with evidence. Use one strong
primary line and compact labelled secondary facts in each cell, not nested
tables, cards or raw JSON. Use `—` only for a truly absent optional value; use
an explicit state for unread, locked, failed or unsupported evidence. Sort rows
by case-insensitive displayed name, then authoritative ID or discovery hint.
Include each authoritative device once and each still-unresolved selected target
once with its exact state/reason; unresolved rows are visible evidence but do
not increase the unique-device count.

Wrap the table in `.table-scroll` with `role="region"`, `tabindex="0"` and an
`aria-label` naming the device inventory. Include a descriptive `<caption>`, one
semantic `<thead>`, `scope="col"`, and `<tbody>`. Use the shared
`.device-primary`, `.device-facts`, `.state` and `.reason` styles in
`../../assets/pack.css`; do not invent inline styling. Escape every value and
give status meaning in text, never color alone. Use no CDN or remote asset,
omit only zero-valued summary/anomaly metrics and empty optional text. A returned
Boolean `false`, numeric zero, `0.0 W`, zero clients or empty updates list is a
real device fact and must render as `Off`, `0`, `0.0 W`, `0 clients` or `No
updates`. Never show `None` placeholders. Keep complete redacted RPC evidence in
JSON instead of duplicating large payloads into HTML. Put coverage, source
timestamps, timings, diagnostics, method counts and field-level changes inside
one closed `report-details` section titled `Technical details`; show only a
short issue list outside it. Do not add explanatory paragraphs about how the
AI, scripts, discovery, HTTP or RPC work.

Every renderer call validates with Python's `html.parser`: exactly one table;
that table has `id="devices"`, the seven exact headers and one row per unique
device plus unresolved target; no other `<table>`; no literal `None`; no
unredacted nonempty `SHELLY_PASSWORD` value or secret-bearing field from RPC
evidence; and every displayed device ID/hint is HTML-escaped. The valid auth
state text `bad-password` is not itself secret evidence. A Prompt 1 or Prompt 4
renderer failure fails that reporting phase. After valid phase JSON exists, a
Prompt 2 or Prompt 3 renderer failure is a non-device warning: remove stale
`report.html`, keep the validated JSON, never repeat requests, and continue.

Markers prove reusable device evidence:

- Prompt 1: `_complete` contains `1-discover` after JSON and HTML validate;
  `_failed` marks zero discovery
- Prompt 2: `2-complete` contains `2-inventory` after inventory JSON validates;
  individual device failures and report failure do not withhold it

Never run an earlier or later prompt automatically. Report the selected
prompt's compact terminal summary and stop.
