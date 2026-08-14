# Standalone webinar prompts

Four sequential prompts for documenting/configuring Shelly devices, plus BLU
commissioning and one generic operator utility. Each numbered workflow does
one visible job and updates the shared HTML report; `operate.md` writes a
separate audit record and leaves that report unchanged.

```text
1  DISCOVER   listen for announced devices
2  INVENTORY  identify methods, components, config and status
3  CONFIGURE  apply a named desired-state profile from the fresh inventory
4  DOCUMENT   assemble the inventory, changes and gaps into one report
5  BLU JOIN   provision over USB serial; verify over serial or Assistant HTTP
   OPERATE    use inventory and official docs to execute one requested action
```

Prompts 1–4 are the sequential network path. Prompt 5 is the separate BLU
commissioning path. `operate.md` is an optional command utility. The five-phase
pack in `prompts/` is the full handover workflow and normally takes about ten
minutes.

## What the AI is expected to do

The prompts provide the exact Shelly service types, RPC methods, desired values,
evidence schemas and safety rules. Prompt 1 launches checked-in
`helpers/mdns_discover.py`; Prompt 2 launches checked-in `helpers/inventory.py`;
Prompts 3–4 write only a short phase-specific runner under
`standalone/out/_work/`; Prompt 5 launches checked-in
`helpers/blu_commission.py`.

The layout is intentional: `*.md` files in this directory are operator-facing
prompts, `helpers/` contains reusable discovery, inventory, reporting and BLU
runtime code, and `out/` contains run artifacts and short phase-specific
scripts. The full five-phase workflow remains under `../prompts/`.

Stable mDNS, HTTP inventory, report and BLU code is checked in. Only the
invocation-specific configuration and documentation batches are generated.
Each phase launches one focused runner, batching
concurrent work so the AI does not make one tool call per device. Prompt 3 is
invocation-authorized and stays deterministic through
its allowlisted methods, identity checks, network guards and readbacks. Before
any device call it writes and validates a fresh `3-input.json` containing the
selected nonsecret profile, optional UDP destination and breaker targets. Its
reusable runner reads that file on every invocation, so an old profile can
never be silently reused.

To avoid spending minutes regenerating plumbing, Prompt 1 uses its checked-in
listener and Prompt 2 uses checked-in inventory, RPC and report helpers.
Prompts 3–4 import the same report helper. Each runner validates its own
inputs/outputs; there are no separate compile, smoke-test or validation
commands.

Prompt 1 starts immediately with its checked-in listener and renders its own
discovery report. It never starts a second listener or shortens discovery.
Prompt 2 calls the shared later-phase renderer. HTTP reads use
the compact fast timeout contract; timeouts are not retried. Prompts 1–4 never
retry a write; Prompt 5 has only its explicit three-attempt Wi-Fi exception.

## Demo prompts and optional operator utility

| Prompt | Does | Network effect |
| --- | --- | --- |
| [`1-discover.md`](1-discover.md) | Listens for Gen2+ Shelly announcements | Multicast mDNS only; no HTTP or unicast probe |
| [`2-inventory.md`](2-inventory.md) | Resolves identity and reads methods, components, complete config and live status | Read-only HTTP to announced hosts, or exact verified Prompt 5 handoff addresses when explicitly selected |
| [`3-configure.md`](3-configure.md) | Applies the profile from the fresh Prompt 2 snapshot | Invocation-authorized changed `SetConfig` rows, AP last, readback, then one conditional reboot per qualifying device |
| [`4-document.md`](4-document.md) | Builds the final webinar site report | No network calls |
| [`5-blu-provision.md`](5-blu-provision.md) | Provisions through USB serial, then verifies status over the selected serial or Assistant-HTTP transport; requires no earlier prompt | Three BLE scans; invocation-authorized `Wifi.SetConfig` over serial; then read-only BLE verification; reported target IPs are not contacted |
| [`operate.md`](operate.md) | Reuses inventory, checks official API documentation, then performs one operator-requested action | Exact supplied/fresh targets only; direct HTTP or BLU Assistant serial/HTTP; every mutation has identity guard and readback |

No prompt silently runs an earlier prompt. Prompts 1–4 reject missing or stale
prerequisites using their stated age limits. This keeps “no device calls” and
“read only” truthful and makes every network action visible in the demo.

Prompt 5 is the second webinar act and does not require prompts 1–4. Inside one
run it combines three scans, keeps Shelly manufacturer advertisements,
deduplicates them by BLE address, orders every unique device by strongest RSSI,
reads each identity and provisions them in a queue of four. The fast default
retrieves final status over serial. The optional demo mode reads the Assistant
IPv4, closes serial, verifies the Assistant over HTTP and sends the same nested
BLE status calls through its HTTP RPC endpoint.
Prompt 5 starts no other prompt automatically, never starts mDNS and never
contacts a reported target IP.

`operate.md` is not a numbered step and is never started automatically. It is
the reusable path for requests such as inspecting a
device, changing a documented setting or controlling a component. The device
proves what is callable; the official Shelly API Docs MCP explains the payload;
the requested operation is then sent once and read back.

Keep `standalone/out/report.html` open during the run. Every phase atomically
rebuilds that same filename for the selected numbered workflow. It always
contains one
canonical device table: discovery creates its rows, inventory replaces them
with identity/methods/components/config/status, configuration enriches those
rows, and document finalizes them. No phase appends another device table
underneath. Prompt
5 instead starts a BLU-only report and ignores existing Prompt 1–4 artifacts;
its explicit BLU-handoff continuation lets Prompt 2 replace it with BLU
evidence plus the new inventory. Refresh one browser tab instead of opening a
new HTML file after every phase. Every completed standalone prompt prints this
location again in its final summary:

```text
Report standalone/out/report.html
```

The table has seven stable information groups: Device, Product, Network, I/O,
Configuration, Live and Result. Each cell groups its labelled facts, so names,
IDs, models, firmware, addresses, component modes, debug/BLE/breaker settings,
power, signal, updates and configuration outcomes remain readable without a
twenty-column spreadsheet. Unread evidence is labelled with its state; raw
redacted RPC objects remain in JSON rather than bloating the browser report.

## Requirements

There is no project build step. Prompt 5 requires the small `pyserial` package.
Run the prompts from the repository root so `standalone/`, `assets/pack.css` and
`standalone/out/` resolve correctly. The AI extension must be allowed to read
and write this workspace and run terminal commands.

Required software:

- VS Code and the AI coding extension of your choice
- `python3` on `PATH`
- `curl` on `PATH` for prompts 2, 3 and direct-HTTP operations
- `pyserial` for prompt 5 and Assistant-transport operations
  (`python3 -m pip install -r requirements-blu.txt`)
- a USB serial data connection to the BLU Assistant for prompt 5
- one working mDNS route for prompt 1
- a browser to view the generated HTML and optionally print it to PDF

| Platform | mDNS route | Webinar note |
| --- | --- | --- |
| macOS | built-in `dns-sd` | Recommended live-demo platform |
| Linux | `avahi-browse`, or a running Avahi daemon exposed over D-Bus | The D-Bus route also needs Python `dbus` and `gi` modules |
| Windows | `dns-sd.exe` from Bonjour, or WSL with Avahi | Preflight this before the webinar; Bonjour is not built in |

Required network conditions:

- the computer running the AI terminal is connected to the controlled device
  network
- UDP multicast DNS on port `5353` reaches that terminal; a VPN, host firewall,
  guest Wi-Fi or client isolation must not block it
- the terminal can reach the devices' announced local HTTP or HTTPS endpoints
- prompts 2 and 3 can resolve the `.local` hostnames returned by mDNS
- the AI extension is not confined to an isolated execution environment with
  no LAN or multicast access

If the AI extension normally runs commands in an isolated sandbox, grant its
terminal access to the host network or run the generated script from the VS
Code host terminal. Do not compensate for blocked multicast by scanning a
subnet. mDNS across VLANs requires an existing multicast reflector or gateway;
these prompts do not create one.

For configuration, use a controlled webinar device set. Invoking Prompt 3
authorizes its exact profile writes for the current fresh inventory; it does
not display a plan or pause for another approval. The operator needs the site
password only when devices have authentication enabled; open devices need no
password. No cloud account,
internet connection or Shelly API key is required.

For BLU provisioning, no discovery or inventory output is required. Prompt 5
identifies the Assistant and immediately calls `GATTC.Scan` over serial. Place
only the intended powered, factory/unconfigured devices near it. The target
Wi-Fi must be reachable by those devices. The password prompt is the first
AI chat action. The operator's next chat message is accepted, then transferred
to the controller through non-echoing input. It is never written to the
workspace or Assistant.

Prompt 5 uses the webinar firmware's direct USB serial RPC interface at 115200
baud, 8N1, no flow control, with compact JSON-RPC plus CRC32 and newline framing.
It uses the checked-in Python helpers under `helpers/` and `pyserial`; it does
not require `mos`, `shos` or another private command-line tool.
Provide the exact port, or connect only the Assistant so exactly one USB serial
candidate exists. Prompt 5 forces IPv4 for every HTTP request and accepts only
a valid IPv4 `sta_ip`; IPv6 is never selected or stored as the handoff address.
In optional Assistant-HTTP mode, it connects the Assistant itself to the
requested Wi-Fi when necessary, reads its IPv4 over serial, closes serial and
verifies the exact Assistant identity over HTTP. It never accepts a guessed or
supplied replacement IP, and never requires `1-discovered.json` or
`2-inventory.json`.

No SSID or password is committed in this repository. Supply both in the
initial Prompt 5 invocation or answer its short credential questions. For the
BLU continuation, invoke Prompt 2
explicitly with `Input source: blu-handoff`. Prompt 2 continues to default to
`mdns`, so a standard `1 → 2 → 3 → 4` run is unchanged even when old BLU
artifacts exist.

`jq`, Pandoc, Node and an API documentation plugin are not required. Graphviz
is optional: prompt 4 always writes DOT source and uses `dot` to render an SVG
only when it is already installed. Its absence never stops the workflow.
Product codes stay raw when no official product-name resolver is available;
the prompts never invent a marketing name.

A VS Code Graphviz extension can preview `4-topology.dot`, which is useful for
the webinar, but an extension does not necessarily install the `dot` terminal
command. Automatic SVG generation requires `dot` on `PATH`; extension-only
setups keep the previewable DOT file and the complete HTML report.

The HTML report is the finished document. Use the browser's **Print → Save as
PDF** when a PDF is wanted; Pandoc is unnecessary.

### Webinar preflight

Before presenting, verify without configuring a device:

- VS Code opens the repository root and the AI can create a test file under
  `standalone/out/`
- `python3` and `curl` run in the same terminal the AI will use
- the platform mDNS route is present and can hear the controlled network
- `.local` names resolve and one announced device's read-only
  `Shelly.GetDeviceInfo` endpoint is reachable
- the intended authentication method is available without exposing the secret
- `assets/pack.css`, `assets/report.js` and `assets/shelly-logo.svg` load in a
  generated local HTML page
- Graphviz preview or `dot` works if an SVG is wanted

The read-only identity check is a preflight, not permission to run discovery or
configuration on unrelated networks. Keep the webinar device LAN and write
scope explicit.

## Timing

The fixed discovery listen is `60 seconds`. Use it to explain mDNS, the
lower-bound caveat and why the workflow never scans a subnet. The terminal
prints elapsed time and announcement counts while it listens.

On a modest site, the rest should normally take under a minute:

```text
Discover       60 s fixed
Inventory     about 5-15 s; no helper generation
Configure     about 10-30 s to apply from Prompt 2's fresh snapshot
Document      about 1-3 s, shared renderer and local files only
BLU join      three 2 s scans, queues of four, 10 s initial status wait; bounded retries may extend it
```

Every phase records `timings_ms` using Python's monotonic clock. Concurrent
network stages record elapsed wall time, not the sum of every device request.
AI code-generation time is intentionally excluded.
The terminal and `report.html` show compact nonzero timings; JSON retains the
complete timing object.

Compare the phase JSON's `total` with the AI extension's overall “Worked for”
time. The difference is a useful estimate of code generation, tool
orchestration, permission and presentation overhead. This makes the next test
actionable instead of guessing where the time went.

## Files written

Everything goes under `standalone/out/`, which is gitignored:

```text
announcements.json
1-discovered.json
2-inventory.json
3-input.json         fresh, validated nonsecret configuration request
3-changes.json
4-report.json       4-topology.dot
4-topology.svg      optional; present only when Graphviz rendered it
5-blu-results.json
operation.json       generic operator action evidence; does not alter report.html
report.html         one shared human-facing report, updated by every phase
_work/               Prompt 3–4 phase scripts and optional cached images
_complete  _failed  2-complete   phase-success guards
```

JSON is complete evidence and input to the next phase. `report.html` is the
single human-facing artifact. It is a complete responsive HTML5 document using
local `assets/pack.css`, progressive enhancement script and Shelly logo; no
CDN, web font or external renderer is involved. If JavaScript is unavailable,
the complete semantic table remains readable and horizontally scrollable.

The report and terminal favor signal over bookkeeping:

- zero-value error, failure, exclusion and gap summary metrics are not shown
- empty tables and headings are omitted
- already-compliant settings are successes, not skips or gaps
- profile settings that do not apply to a device are diagnostics, not gaps
- nonzero secondary diagnostics use progressive disclosure
- the one canonical device table is replaced in place; configuration results
  enrich each matching row instead of creating a second table

Nothing is discarded: zero counts, diagnostics and full evidence remain in
JSON for auditing and the next phase. Returned device facts remain visible even
when their value is `false`, `0`, zero clients or `0.0 W`.

## Configuration profiles

Prompt 3 never decides what is “right” for a building. It applies one named
policy selected in the operator's first message:

| Profile | Generic settings | Type-specific settings |
| --- | --- | --- |
| `safe-baseline` | Disable debug WebSocket and BLE RPC | None; no network changes |
| `webinar-mass-provisioning` | Same baseline, optional UDP debug destination, disable Ethernet when proven on Wi-Fi, then disable AP last | Relay: first/matching input → button, relay → detached; dimmer: button + dim; Spain `230 V` breaker baseline; default |

`webinar-mass-provisioning` changes how physical controls behave and removes
network fallbacks. It belongs on the controlled webinar devices only. Ethernet
is disabled only while the current connection is proven to be Wi-Fi. AP is
always a separate final configuration stage inside the same invocation. After
every selected change is written and read back, Prompt 3 sends one final
`Shelly.Reboot` only to changed devices whose fresh `Sys.GetStatus` reports
`restart_required`. It does not poll or wait for return, and a reboot is never
retried.
The default breaker targets are `207 V` low, `253 V` high and `5 s` reaction;
automatic recovery is requested after `60 s` only where the device exposes
those fields. They are webinar defaults and still require installer review.
UDP debugging means log streaming through `Sys.debug.udp.addr`; it is changed
only when the operator supplies a destination.

## Passwords

If a password is supplied in the prompt, keep it only in process memory as
`SHELLY_PASSWORD`. Never put it in a generated script, command line, JSON,
HTML, filename or terminal output. Where the host cannot inject a secret
environment value, use one silent `read -s` in the same shell session.

No password means authenticated devices remain in the report as `locked`.
A rejected supplied password is recorded as `bad-password` and is never tried
again on that device.

## Safety boundary

`prompts/00-reference.md` binds the full standard pack.
`standalone/00-reference.md` is the compact shared contract for standalone
Prompts 1–4 and `operate.md`. Prompt 5 is self-contained so it can start
immediately; it carries its own no-LAN-scan, password, write-scope and IPv4
rules.

The configure prompt adds only these configuration writes:

```text
Sys.SetConfig  BLE.SetConfig  Input.SetConfig  Switch.SetConfig
Light.SetConfig  CB.SetConfig  Eth.SetConfig  Wifi.SetConfig
```

Its only lifecycle write is one final conditional `Shelly.Reboot` with a
one-second delay, covered by the Prompt 3 invocation and sent only when a
verified change was applied and fresh device status says restart is required.
It never retries a reboot, switches an output, moves a cover, operates a
breaker, updates firmware, changes Wi-Fi station credentials, or calls another
write method.

Prompt 5 is a separate, narrower commissioning exception. It opens only the
selected BLU Assistant USB serial port, performs exactly three BLE scans,
requires at least two usable scan results overall, filters Shelly manufacturer
advertisements and deduplicates them by BLE address using the strongest
observation. It reads every frozen candidate's identity, then runs
`Wifi.SetConfig` in a queue of four with at most three explicitly bounded
attempts per address. Verification stays on serial by default. In optional
Assistant-HTTP mode it may configure the Assistant's own station connection
once, reads the Assistant IPv4 over serial, closes serial, verifies `/shelly`,
and makes bounded nested `Wifi.GetStatus` calls for saved candidates. It never
accepts an operator-supplied replacement Assistant IP, scans over HTTP or
contacts a reported target IP. Prompt 5 ignores IPv6 completely.

`operate.md` has no fixed write allowlist because its purpose is operator-requested
generic control. Its stricter dynamic gate is: exact target, fresh identity,
method advertised live, payload verified in official documentation, one send
and deterministic readback. It cannot use documentation alone as evidence of a
device capability and it never runs from a vague or inferred action.

Prompt 2 retains `mdns` as its default. Only explicit `Input source:
blu-handoff` permits it to contact exact `provisioned` IPv4s from fresh Prompt
5 evidence, and it must require the exact remote IPv4 and read Gen2+ identity before
status. Prompt 3 can then use that same `2-inventory.json` under its unchanged
invocation-authorized write rules. Prompt 4 remains local-only and labels the result
as BLU handoff coverage rather than mDNS coverage.
