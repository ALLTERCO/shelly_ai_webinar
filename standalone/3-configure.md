# Configure — apply the webinar profile directly

```text
Apply the selected profile to every device in the current
standalone inventory. Follow standalone/3-configure.md exactly. Do not ask for
approval. Use one compact batch Python runner.
Profile: <safe-baseline or webinar-mass-provisioning; default webinar-mass-provisioning>
UDP debug destination: <host:port, or unchanged; default unchanged>
Breaker targets: <JSON object, or Spain webinar baseline; default Spain webinar baseline>
If the site has a password, it is: <password, or delete this line>
```

Read `standalone/00-reference.md`, then this file. Invoking this prompt
authorizes the exact writes below for every accepted device in the current
inventory. Run end to end without another question. Do not create Python,
JavaScript or shell frameworks, a plan, rollback or report renderer. The only
generated program is the compact Python runner defined below. Do not call
another prompt.

## Input and execution

Require schema-2 `standalone/out/2-inventory.json` younger than ten minutes and
`standalone/out/2-complete` containing `2-inventory`. Every writable row must have
authoritative ID, valid IPv4, numeric `gen >= 2`, fetched
`evidence.device_info`, `read_state:"complete"`, `evidence.config` and
`evidence.status`. This fresh
Prompt 2 snapshot supplies the current values; do not bulk-read
`Shelly.GetConfig` or `Shelly.GetStatus` again.

Before creating or launching code, atomically replace the secret-free
`standalone/out/3-input.json` for this invocation:

```json
{
  "schema_version":1,
  "generated_at":"UTC ISO-8601 timestamp",
  "source_inventory_generated_at":"exact 2-inventory generated_at",
  "profile":"webinar-mass-provisioning",
  "debug_udp_addr":null,
  "breaker_targets":{
    "undervoltage_limit":207,
    "voltage_limit":253,
    "reaction_delay":5,
    "autorecovery_enable":true,
    "autorecovery_delay":60
  }
}
```

Resolve defaults from the invocation into this file; never embed them in the
reusable runner. It contains no password. The runner requires the input to be
schema 1, younger than ten minutes and tied to the exact current inventory. It
accepts only the two named profiles. `debug_udp_addr` is null or a nonempty
`host:port` with no whitespace/control characters, bracketed IPv6 when used,
and port 1–65535. Breaker targets have exactly the five keys above: finite
non-Boolean numbers for voltages/delays, Boolean auto-recovery, positive voltage
limits with low below high, and nonnegative delays. Any invalid or stale input
stops before a device call and names the field; never fall back to values baked
into source.

Create `standalone/out/_work/configure.py` once, in one file action, using only
the Python standard library. Keep it readable and limited to these jobs:
load/validate the Prompt 2 snapshot, run real `curl` subprocesses, preserve each
device's call order, process eight devices concurrently with
`ThreadPoolExecutor(max_workers=8)`, write results, call the existing renderer
once and print progress. Do not add classes, plugins, modes, tests, fixtures, a
scheduler abstraction, generic RPC framework, HTML generation, planning or
rollback code. There is no hard line target; structure, not code golf, enforces
smallness. A framework-sized implementation violates this contract.

The runner accepts no command arguments and reads `3-input.json` on every run.
Put `CONFIGURE_CONTRACT_VERSION = 6` at its top. Reuse it unchanged when that exact
version is present; otherwise replace it once before launch. Check only that
top-level marker; do not read or patch a compatible runner. Launch exactly once
from the repository root:

```text
python3 standalone/out/_work/configure.py
```

Do not run `py_compile`, a smoke test, a validation snippet or a second
application command. Normal Python startup is the syntax check. If startup
fails before network access, report it. After any device call could have been
sent, never patch or rerun automatically.

The runner launches direct IPv4 `curl` commands. It runs up to eight independent
devices concurrently but preserves ordered calls for one device. It never runs
one host/AI tool call per device.

Print these flushed progress lines and update `<done>/<total>` after each device
completion; do not print individual successful RPC payloads:

```text
Configuration 1/4  Loading fresh Prompt 2 snapshot
Configuration 2/4  Applying non-AP settings — <done>/<total> devices
Configuration 3/4  Applying AP settings last — <done>/<total> devices
Configuration 4/4  Results and canonical report written
```

For every RPC write, POST one compact object to `http://<ipv4>/rpc`:

```text
curl -sS -4 --connect-timeout 1.5 --max-time 6 --config - \
  -H 'Content-Type: application/json' --data-binary \
  '{"id":1,"method":"<SetConfig method>","params":<params>}' \
  'http://<ipv4>/rpc'
```

An open device receives empty curl config on stdin. For a password, silently
hold it as `SHELLY_PASSWORD` and provide only this curl-config stdin; never put
the value in source, arguments, command display, process listings or output:

```text
user = "admin:<escaped password>"
anyauth
```

Expected success is a JSON-RPC object with numeric `id:1`, a `result` field and
no `error`. Preserve a returned RPC error code/message. A timeout or malformed
response fails that call. Never retry a write.

Before a device's first write, GET
`http://<ipv4>/rpc/Shelly.GetDeviceInfo`; require its exact authoritative ID.
After each successful write, GET the listed readback method once and require the
target field to equal the desired value. A failed identity or dependency skips
the remaining writes for that device. Continue other devices.

## Exact profile calls

Apply only fields that differ in the stored `evidence.config`. When a required
component value is absent there, perform only its listed component GetConfig
once after identity; if still absent, mark unsupported. Never repeat the bulk
config/status reads from Prompt 2.

| Order | Applies when | Write method and params | Readback |
| --- | --- | --- | --- |
| 1 | all | `Sys.SetConfig {"config":{"debug":{"websocket":{"enable":false}}}}` | `Sys.GetConfig` |
| 2 | UDP destination supplied | `Sys.SetConfig {"config":{"debug":{"udp":{"addr":"<host:port>"}}}}` | `Sys.GetConfig` |
| 3 | all | `BLE.SetConfig {"config":{"rpc":{"enable":false}}}` | `BLE.GetConfig` |
| 4 | each relay input | `Input.SetConfig {"id":N,"config":{"type":"button"}}` | `Input.GetConfig?id=N` |
| 5 | relay after its input succeeds | `Switch.SetConfig {"id":N,"config":{"in_mode":"detached"}}` | `Switch.GetConfig?id=N` |
| 6 | each dimmer input | `Input.SetConfig {"id":N,"config":{"type":"button"}}` | `Input.GetConfig?id=N` |
| 7 | dimmer after its input succeeds | `Light.SetConfig {"id":N,"config":{"in_mode":"dim"}}` | `Light.GetConfig?id=N` |
| 8 | each breaker field returned by `CB.GetConfig` | `CB.SetConfig {"id":N,"config":{"<field>":<target>}}` | `CB.GetConfig?id=N` |
| 9 | safe Ethernet case | `Eth.SetConfig {"config":{"enable":false}}` | `Eth.GetConfig` |
| 10, always last | safe AP case | `Wifi.SetConfig {"config":{"ap":{"enable":false}}}` | `Wifi.GetConfig` |

`safe-baseline` uses only orders 1–3 and optional UDP. The default
`webinar-mass-provisioning` uses all applicable rows.

Relay mapping: use matching `input:N`; with one switch and no matching input,
use the lowest input. Never change `input_id`. Dimmer requires matching
`input:N`. Detached stops the physical input directly driving the load.

Breaker fields are exactly `undervoltage_limit`, `voltage_limit`,
`reaction_delay`, `autorecovery_enable`, `autorecovery_delay`. Defaults are
`207`, `253`, `5`, `true`, `60`; they are a Spain 230 V webinar baseline, not
installer sign-off.

Never change Wi-Fi station settings or credentials. Before Ethernet or AP
writes, directly GET `Wifi.GetStatus` and require `status:"got ip"` and
`sta_ip` equal the inventory IPv4. Before Ethernet disable, also GET
`Eth.GetStatus` and require its IP not equal the inventory IPv4. Apply AP only
after every non-AP call has completed; disabling AP removes the fallback
network.

## Conditional reboot

For each device with at least one verified change, GET `Sys.GetStatus`. Only
when Boolean `restart_required` is true and a final identity GET still matches,
send once without retry:

```json
{"id":1,"method":"Shelly.Reboot","params":{"delay_ms":1000}}
```

Do not poll or wait for return in this demo. Record `reboot-sent-unverified`.
Never reboot unchanged, skipped or failed devices.

## Results and stop

Atomically write `standalone/out/3-changes.json` with schema 2, UTC
`generated_at`, `source_inventory_generated_at`, `source_input_generated_at`,
`input_policy` containing the exact validated `profile`, `debug_udp_addr` and
`breaker_targets`, and arrays `changes`,
`compliant`, `reboots`, `skips`. Each change records device ID, IPv4, group,
field, before, after, method, result (`applied|rejected|failed`) and reason. Each
already-compliant field records the same identity/group/field and current value
in `compliant`; do not mislabel it skipped. Each skip records device ID/IP,
group, field and method when known, state (`skipped|unsupported`) and reason.
Each reboot row records device ID/IP, method `Shelly.Reboot`, result
(`sent-unverified|rejected|failed`) and reason. Never store secrets or full curl
configuration. Do not create `3-plan.json` or
`3-rollback.json`. Resolve the repository root from the runner path, add it to
`sys.path`, and import `render_report` from checked-in
`standalone.helpers.report` without copying or regenerating it. Call
`render_report()` once after atomic result replacement. A renderer failure
removes stale `report.html`, prints
`Report unavailable — <safe local reason>`, and does not invalidate
`3-changes.json`, relabel device operations as failed or cause any write to be
repeated. On success it must enrich the existing rows in
the single `<table id="devices">` with applied/failed/reboot state, never append
a configuration or results table. In each matching Result cell show the profile,
counts for applied/already-compliant/failed/skipped fields, reboot state, and
the first safe failure reason; put complete field-level results in a compact
non-table disclosure outside the device table.

Print only:

```text
Configuration complete
Devices <n>   Applied fields <n>   Failed/skipped <n>   Reboots sent <n>
AP disabled last on <n> devices
Results standalone/out/3-changes.json
Report <standalone/out/report.html|unavailable — safe local reason>
```

List every nonzero failure with device ID, method and exact safe reason. Then
stop. Prompt 4 may use this result when invoked separately.

## Done when

- [ ] one focused runner launched once; no framework-sized generated code appeared
- [ ] fresh validated `3-input.json` supplied every non-secret runtime setting
- [ ] no plan, rollback, extra mode, test command or approval pause occurred
- [ ] its curl subprocesses used only inventory IPv4s and exact allowlisted methods
- [ ] one device failure did not stop independent devices; every outcome was recorded
- [ ] report failure did not invalidate results or repeat a device write
- [ ] every device identity matched before writing
- [ ] every write ran once and required one matching readback
- [ ] AP ran last and network guards passed immediately before it
- [ ] only verified changed devices with fresh restart-required received one reboot
- [ ] compact secret-free results were written and the run stopped
