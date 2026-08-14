# Document — assemble the webinar site report

```text
Build the final standalone Shelly webinar report from the files already gathered.
Follow standalone/4-document.md exactly. Do not call any device and do not ask questions.
```

Read `standalone/00-reference.md`, then this file. Generate/reuse and launch one
small local Python document process once and always atomically write:

```text
standalone/out/4-report.json
standalone/out/report.html
standalone/out/4-topology.dot
```

If installed, that process runs Graphviz `dot` once and also writes
`4-topology.svg`, validates its outputs and stops. This phase is completely
local: no curl, mDNS, resolver, scanner, device or API request. Missing
information becomes prerequisite failure or a visible gap—never a fetch.

## Sources

Require schema-2 `2-inventory.json`, age under one hour, and `2-complete` containing
`2-inventory`. Read its coverage and require exactly its recorded source:

- `mdns_only`: compatible recent `1-discovered.json`, `_complete` containing
  `1-discover`, no `_failed`, and matching source timestamp
- `blu_handoff`: compatible recent `5-blu-results.json` whose generated
  timestamp and exact selected provisioned `devices[]` rows match Prompt 2

Reject other/mixed coverage. Never require Prompt 1 for BLU or run an earlier
phase automatically.

Require every inventory device to retain independent `reads.methods`,
`reads.components`, `reads.config` and `reads.status` states plus the matching
redacted evidence objects. Preserve the live method list and full paged
component inventory in `4-report.json`; summarize method/component counts in
the existing device row rather than creating another table.

Configuration evidence is optional. Inspect `3-changes.json` when present. It
is compatible only when it has schema 2, is under one hour old and its
`source_inventory_generated_at` equals the current `2-inventory.generated_at`.
Also require nonempty `source_input_generated_at`, a complete secret-free
`input_policy` using one of the two named profiles, null-or-valid
`debug_udp_addr`, and the five numeric/Boolean breaker targets named in the
result, plus arrays `changes`, `compliant`, `reboots` and `skips`. Validate each
array against Prompt 3's row shapes, including identity, result/state and safe
reason where required; reject unknown result states, secret-bearing keys, or
any method outside `Sys.SetConfig`, `BLE.SetConfig`,
`Input.SetConfig`, `Switch.SetConfig`, `Light.SetConfig`, `CB.SetConfig`,
`Eth.SetConfig`, `Wifi.SetConfig` and `Shelly.Reboot`. Do not consult the current
`3-input.json`: it may belong to a later invocation, while the complete policy
copied into `3-changes.json` is the evidence for this result.
Legacy `3-rollback-result.json` and plan files are not inputs to this compact
demo workflow; ignore them without deleting them.

An absent or incompatible optional result never blocks documentation. Record a
compact non-device diagnostic naming each stale/mismatched file and exclude it
from configuration. With no result files, configuration is `not run`; with
result files but no compatible one, it is `evidence ignored` and current
configuration is not established. Never delete old evidence here. Diagnostic
rows contain `file`, `state:"ignored"` and an exact safe `reason`.

## Gap and source-map contract

Use the four gap sections from the shared reference. Classify:

- unresolved, locked, bad-password, failed, rejected, throttled and reboot
  uncertainty as `Not answered`
- policy/configuration guards and skips as `Not asked`
- facts a device cannot hold as `Not knowable`
- explicit unsupported and absent measured components as `Not present`
- excluded Gen1 as `Not asked`, owned by a separate Gen1 workflow

Optional unset names, already-compliant and not-applicable settings are not
gaps. Every gap appears once with device, field, section, state, owner, reason.

`4-topology.dot` is a source map, never physical topology. Add one site node
labelled `mDNS-discovered site` or `BLU-provisioned set`, one node per unique
inventoried device, and edges labelled `announced` or `verified handoff`.
Device labels use only returned name/ID, model or `model unknown`, and inventory
IPv4. Distinguish unreadable devices. Never invent APs, switches, circuits,
rooms, wiring or physical links.

Always keep valid DOT. Probe `dot` once; render SVG when possible. If absent or
failed, remove stale SVG, keep DOT, record `dot-not-installed` or
`render-failed`, and continue.

## Generated implementation

Resolve the repository root from the runner path, add it to `sys.path`, and
import `render_report` from checked-in `standalone.helpers.report` without
copying or regenerating it. Reuse `_work/document.py` unchanged when
`DOCUMENT_CONTRACT_VERSION = 5` is
present; otherwise replace it once during the build stage. Check only the
document runner's top-level version marker; do not read or patch a compatible
file. The compact
document runner only validates sources, classifies gaps and writes report JSON
and DOT/SVG. Derive counts from arrays and escape source values.

Launch only `python3 standalone/out/_work/document.py`. After classification it
starts the single optional `dot` process immediately; prepares remaining data
while it runs, waits before setting topology state, atomically replaces JSON,
then calls the renderer exactly once. The same process validates
JSON/HTML/DOT/optional-SVG before exit. Do not run separate compile, smoke-test
or validation commands.

## JSON contract

```json
{
  "schema_version":2,
  "generated_at":"UTC ISO-8601 timestamp",
  "report_type":"webinar-site-report",
  "not_a_full_handover_pack":true,
  "sources":{"discovery":"source timestamp","inventory":"source timestamp","configuration":null,"configuration_file":null},
  "coverage":{"method":"mdns_only","browse_seconds":60,"lower_bound":true},
  "timings_ms":{"load_and_classify":0,"topology":0,"render":0,"total":0},
  "summary":{
    "confirmed_at_discovery":0,
    "unique_devices":0,
    "complete_reads":0,
    "partial_reads":0,
    "configuration":"not run|evidence ignored|applied",
    "gaps":{}
  },
  "topology":{"dot":"4-topology.dot","svg":null,"state":"rendered|dot-not-installed|render-failed"},
  "devices":[],
  "configuration":null,
  "diagnostics":[],
  "gaps":[]
}
```

For BLU, set `sources.discovery:null`, add `sources.blu_commissioning`, copy
Prompt 2 coverage, replace `confirmed_at_discovery` with
`verified_at_handoff`, and never populate both source timestamps. For compatible
configuration, set `sources.configuration` and `configuration_file`, then copy
the selected complete redacted result object, timestamp and result-state
counts. Copy full inventory rows; never simplify JSON evidence.

## HTML contract

Regenerate the one shared responsive HTML in this order:

1. slim Shelly header, one-line result and at most three core metrics
2. visual device gallery using the Prompt 2 cached model pictures
3. the one canonical device table, enriched with configuration results
4. concise issues requiring attention
5. source map
6. one closed `Technical details` disclosure containing coverage, gaps and
   owners, configuration detail, diagnostics, source timestamps and timings

HTML contains exactly one table, `<table id="devices">`. Each authoritative
device and each still-unresolved selected target appears once using the shared
seven-column contract; unresolved rows are not counted as unique devices. Fill every
normalized fact available from Prompt 2 and the compatible Prompt 3 result,
including separate configuration-read and status-read states;
never drop an earlier fact just because a later phase did not modify it. Prompt
4 replaces the earlier rows; it never appends Inventory, Configuration or
Results tables. Keep field-level before/after/result/reason and complete reboot
evidence in JSON; summarize it in the matching Result cell and one compact
non-table disclosure. Gaps include all six fields. Show nonempty diagnostics
compactly. Hide zero-valued summary/anomaly metrics and empty optional
sections, but render returned device facts such as `false`, zero clients and
`0.0 W`; preserve full evidence in JSON.

Embed/reference SVG accessibly as a source map when rendered. If unavailable,
put its state in `Technical details`; do not add a paragraph to the main page.
The one-line summary labels coverage `mDNS lower bound` or `BLU verified set`.
Do not explain discovery, AI behavior, script structure, RPC mechanics or the
distinction from the full handover pack on the main page. Use browser Print →
Save as PDF; do not require Pandoc.

## Report and stop

Print these persistent flushed stage lines before the compact summary:

```text
Document 1/3  Validating local evidence
Document 2/3  Classifying gaps and building source map
Document 3/3  Canonical report written
```

Print nonzero gaps and selected configuration counts only. Use `Applied fields`
for `3-changes.json` and omit that metric when configuration was not run. For
mDNS:

```text
Devices <n>   Complete reads <n>   Partial reads <n>   Applied fields <n>
Report standalone/out/report.html
Discovery map standalone/out/4-topology.dot
Coverage mDNS only; lower bound, not a total
Timing load/classify <s>s   topology <s>s   render <s>s   total <s>s
```

For BLU change `Discovery map` to `Source map` and coverage to
`BLU verified handoff; not a LAN total`. Mention SVG only when rendered or
rendering failed; missing Graphviz is not a headline failure.

## Done when

- [ ] no network, resolver or device command ran
- [ ] every required source is compatible, successful and fresh
- [ ] compatible apply evidence was used; stale optional evidence only warned
- [ ] exactly one device table exists; each device/configuration state/gap
  appears once
- [ ] DOT always exists and is never described as physical topology
- [ ] Graphviz absence does not block or weaken the complete escaped HTML
  report
- [ ] schema-2 sources, per-call read states, coverage caveat, classifications,
  timings and final artifacts validate
