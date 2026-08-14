# Inventory — identify capabilities and read each unique device

```text
Inventory the Shelly devices in detail.
Follow standalone/2-inventory.md exactly. Do not ask me questions.
Input source: <mdns or blu-handoff; default mdns>
If the site has a password, it is: <password, or delete this line>
```

Read `standalone/00-reference.md`, then this file. Launch the checked-in
concurrent Python inventory helper once. It writes
`standalone/out/2-inventory.json`, regenerates shared `report.html`, validates and
stops. This phase is read-only.

## Input and targets

Require `python3` and `curl`. Validate the explicitly selected source before a
device call; absent input means `mdns`:

- `mdns`: schema-1 `1-discovered.json`, age under one hour, `_complete`
  containing `1-discover`, and no `_failed`
- `blu-handoff`: schema-1 `5-blu-results.json`, age under ten minutes, non-empty
  `assistant.id` with numeric `assistant.gen >= 2`, and at least one row in
  `devices` with `provisioned:true`, normalized `ble_address`, exact
  `gattc_address`, and valid IPv4 `ipv4`

Never auto-select, merge or fall back between sources. Record the source before
requests. Invalid evidence stops with the failed prerequisite; never run Prompt
1 or 5 silently.

If supplied, expose the password only as `SHELLY_PASSWORD` through the shared
secret rules. Use the shared curl/config-stdin authentication and redaction
contract.

## Request contract

Stage 1 reads `Shelly.GetDeviceInfo` once per distinct selected input:

- `mdns`: every distinct hostname from both discovery arrays
- `blu-handoff`: every unique `devices[].ipv4` whose row is provisioned

Stage 2 reads `Shelly.ListMethods`, paged `Shelly.GetComponents`,
`Shelly.GetConfig` and `Shelly.GetStatus` concurrently once per unique accepted
authoritative ID. Call `Shelly.GetComponents` with
`include:["config","status"]` starting at offset `0`, and request another page
only while returned `offset`, component count and `total` prove one remains. An
auth-enabled device with no supplied password receives none of these calls and
is `locked`. With a supplied password, send each nonpaged call once and each
proven distinct component page once; if any returns `401`, mark the attempted call
`bad-password`, cancel its companion if that call has not started, never retry
the password, and classify the device `bad-password`. These complete redacted
responses are the single capability/configuration/status snapshot consumed by
Prompt 3 and `operate.md`.

For mDNS, finish all identities before ID deduplication. Merge only identical
returned lowercase IDs, then prefer the address reached through the confirmed
MAC-bearing hostname and run methods/components/config/status.

For BLU handoff, require curl's actual remote IPv4 to equal the saved `ipv4`, a
non-empty returned ID and numeric `gen >= 2`. A mismatch is unresolved and gets
no further reads. Once one target passes, atomically claim its ID in a shared
`inventory_started_ids` set and schedule methods/components/config/status
immediately while other identities continue; duplicate IDs still start them
once.

Use one global limit of 16 requests across both stages, not two pools, and at
most four concurrent calls to one device. Never run identity and the four
inventory reads simultaneously for one target. Apply the shared IPv4,
redirected-HTTPS and fast
read timeout/retry contract.

The returned ID is authoritative. Never merge using model, MAC fragment, TXT or
name. Record curl's actual IPv4 and use it thereafter. Never resolve or probe
outside the selected source. Keep `locked` and `bad-password` distinct.

## Checked implementation

Use `standalone/helpers/inventory.py`, `standalone/helpers/shelly_rpc.py` and
`standalone/helpers/report.py` unchanged.
Do not generate, copy or patch runtime code under `standalone/out/_work/`.
Prompt 2 makes no internet request and never asks for product-image permission.
For each safe device-reported model, the report may use an already cached valid
PNG at `standalone/out/_work/device-images/<model>.png`; otherwise omit the
picture. A missing image never blocks inventory. Never derive a model from app,
name, ID or MAC, and never use fictional example images as evidence.

Keep responses in memory until redacted. For fetched status, summarize keys
matching `switch:N`, `light:N`, `cover:N` or `cb:N`; preserve `output` and
numeric `apower`, and sum active power into `total_power_w`.

Launch exactly once from the repository root:

```text
python3 standalone/helpers/inventory.py --source <mdns|blu-handoff> --out standalone/out
```

The helper removes stale `2-complete` and validates prerequisites
before requests, then calls `report.validate_renderer()` before the first
identity request. A renderer self-check failure disables HTML for this run but
does not stop inventory. After requests, validate schema, order and counts and
atomically write JSON. Then attempt the one-table HTML; on renderer failure,
remove stale `report.html` and print the safe local warning. Finally write
`2-complete` containing `2-inventory`. Do not run separate syntax, smoke-test or
validation commands and do not inspect or regenerate checked helpers.
Individual target failures are valid inventory outcomes:
record them and finish every other target.

## JSON contract

```json
{
  "schema_version": 2,
  "generated_at": "UTC ISO-8601 timestamp",
  "source": {"file":"1-discovered.json","generated_at":"copied source timestamp"},
  "coverage": {"method":"mdns_only","browse_seconds":60,"lower_bound":true},
  "timings_ms": {"identity":0,"inventory_reads":0,"summarize_and_write":0,"render":0,"total":0},
  "counts": {
    "announced_hosts":0,
    "unique_devices":0,
    "aliases_merged":0,
    "complete_reads":0,
    "partial_reads":0,
    "locked":0,
    "bad_password":0,
    "unreachable":0
  },
  "devices": [],
  "unresolved_hosts": []
}
```

For BLU handoff use `source.file:"5-blu-results.json"`,
`coverage.method:"blu_handoff"`, `browse_seconds:null`, retain `lower_bound`,
and replace `counts.announced_hosts` with `counts.handoff_addresses` derived
from selected provisioned rows. Never combine source-specific fields.

Each device row contains:

```json
{
  "id":"authoritative returned ID",
  "name":null,
  "hostnames":["announced.local"],
  "ipv4":"192.0.2.1",
  "scheme":"http",
  "mac":"device-reported MAC",
  "model":"device-reported model code",
  "app":"device-reported application code",
  "gen":2,
  "firmware":"device-reported version",
  "profile":null,
  "image":{"model":"device-reported model code","state":"cached|missing|failed|not-available"},
  "auth_state":"open|unlocked|locked|bad-password",
  "read_state":"complete|partial|locked|bad-password|failed|error|throttled",
  "reason":"",
  "rssi_dbm":null,
  "uptime_s":null,
  "restart_required":false,
  "available_updates":{},
  "outputs":[],
  "total_power_w":0.0,
  "config_summary":{},
  "reads":{
    "methods":{"state":"fetched|locked|bad-password|failed|error|throttled|unsupported|not-asked","http_status":null,"rpc_error":null,"reason":""},
    "components":{"state":"fetched|locked|bad-password|failed|error|throttled|unsupported|not-asked","http_status":null,"rpc_error":null,"reason":""},
    "config":{"state":"fetched|locked|bad-password|failed|error|throttled|unsupported|not-asked","http_status":null,"rpc_error":null,"reason":""},
    "status":{"state":"fetched|locked|bad-password|failed|error|throttled|unsupported|not-asked","http_status":null,"rpc_error":null,"reason":""}
  },
  "evidence":{"device_info":{},"methods":null,"components":null,"config":null,"status":null}
}
```

Normalize `evidence.methods.methods` into a sorted unique string list while
keeping the complete redacted response. Combine all component pages and sort
them by returned component key, preserving returned config, status and
attributes. Never derive a missing method or component from its model.

Set aggregate `read_state` from authentication first: `locked` when no password
was supplied to an auth-enabled device, and `bad-password` when an attempted
call rejected the supplied password. Otherwise use `complete` only when all
four reads are fetched and `partial` when at least one is fetched. A locked
device sets all four call states to `not-asked`. A bad-password device keeps
`bad-password` with HTTP `401` on every attempted call and `not-asked` only on a
companion cancelled before it started. Retain each call's independent state,
HTTP status, bounded RPC error and safe reason. When none was fetched, choose
aggregate `throttled` if any call was throttled, otherwise `error` if any
returned an RPC/protocol error, otherwise `failed`. Derive `complete_reads` and
`partial_reads` from these final aggregate states. Never collapse a partial
non-authentication read into complete, failed or no.

Keep the complete redacted `Shelly.GetConfig` result in `evidence.config`.
Derive `config_summary` only for display and Prompt 3 selection: component
counts/types, input modes, switch/light modes, breaker limits, debug
WebSocket/UDP, BLE RPC, Ethernet, Wi-Fi station/AP state and profile when
present. Missing fields stay unknown; never infer them.

Normalize only returned fields: DeviceInfo supplies name/ID/MAC/model/app/gen/
firmware/profile; `status.sys` supplies uptime, restart-required and available
updates; `status.wifi` supplies connection state, SSID, station IPv4 and RSSI;
config supplies Wi-Fi station/AP and Ethernet enable state plus the exact debug,
BLE, input, switch/light and breaker settings above. Preserve an unknown state
when a key or whole response is absent.

Each output has `component`, `output`, `power_w`; each unresolved row has
`host`, `state`, `reason`, and HTTP status when known. BLU rows use empty
`hostnames` and add `target_source:"blu-handoff"` plus source
`ble_address`/`gattc_address` for traceability. Standard mDNS rows add no BLU
fields.

Sort rows by case-insensitive displayed name, then authoritative ID. Sort
hostnames and unresolved rows deterministically. Derive counts from final
arrays. Compute the weakest RSSI metric independently from row order. In
pipelined BLU mode identity/inventory-read timings may overlap; never add them to
compute total.

## Report and stop

Print persistent flushed progress from the runner; update counts on new lines,
not by erasing terminal output:

```text
Inventory 1/4  Validating selected source
Inventory 2/4  Reading identities — <done>/<total> targets
Inventory 3/4  Reading methods/components/config/status — <done>/<total> devices
Inventory 4/4  Evidence written — report <written|unavailable>
```

Regenerate shared HTML from exactly the selected source plus inventory. Replace
the Prompt 1 rows in the single `<table id="devices">`; never retain a separate
Confirmed or Inventory table. Give every normalized inventory device and every
remaining `unresolved_hosts` target one row. Fill the shared seven columns from
each normalized inventory row: Device gets identity/auth/read state; Product
gets app/model/profile/gen/firmware; Network gets IPv4/scheme/hostnames plus
Wi-Fi/Ethernet/AP; I/O gets component counts/types and input/output modes;
Configuration gets debug WebSocket/UDP, BLE RPC and breaker limits; Live gets
outputs, per-channel and total power, RSSI, uptime, updates and
restart-required; Result says `Inventory read only`, includes the live method
count, or gives the exact read
failure. Unresolved rows show the
selected host/address and exact state/reason without pretending to be unique
devices. Preserve discovery or BLU coverage in the closed `Technical details`
disclosure. Add the shared visual device gallery using cached model pictures
before the table. BLU coverage means only Prompt 5 provisioned/verified
devices, not a LAN total. Use one terse read-only status line; do not add
process explanations. Show nonzero diagnostics only in technical details.

For mDNS print:

```text
Announced hosts  <n>   Unique device IDs  <n>   Complete reads <n>   Partial <n>
Weakest RSSI     <n> dBm on <device>
Report           <standalone/out/report.html|unavailable — safe local reason>
Timing           identity <s>s   inventory reads <s>s   processing <s>s   render <s>s   total <s>s
```

For BLU replace `Announced hosts` with `Handoff targets`. Omit the weakest-RSSI
line when no numeric RSSI exists. Print nonzero aliases, locked, bad-password,
unreachable, updates and restart-required counts only. Do not continue into
Prompt 3 automatically.

## Done when

- [ ] exactly one fresh source was used and only its saved targets were
  contacted
- [ ] exact Gen2+ identity guarded every BLU target; aliases merged only by
  returned ID
- [ ] identity then methods/components/config/status followed IPv4,
  authentication and redaction rules
- [ ] independent inventory-read states and errors survived partial reads
- [ ] locked, bad-password, throttled, unreachable and error states remain distinct
- [ ] schema, deterministic order, counts and timings validate; report either
  validates or is explicitly unavailable
- [ ] `2-complete` containing `2-inventory` was written after inventory JSON
  validation even when individual devices or report rendering failed
