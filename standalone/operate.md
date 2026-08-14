# Operate — use inventory and official Shelly documentation

```text
Inspect the selected Shelly devices, use the official Shelly API Docs MCP to
resolve my requested action, execute only that action, and verify the result.
Follow standalone/operate.md exactly.

Action: <plain-language request, or read-only inspection>
Targets: <device IDs from inventory, exact IPv4s, or BLE addresses from Prompt 5>
Transport: <direct-http, assistant-serial, or assistant-http>
Device password: <supply only when required; otherwise omit>
Serial port: <required only for assistant-serial; exact or auto>
```

Read `standalone/00-reference.md`, then only this file. This is an
operator-directed utility, not Prompt 3 and not another phase in `1 → 2 → 3 →
4`. Never run discovery, Prompt 5 or another prompt automatically.

## Purpose

Use two sources for two different jobs:

```text
live device inspection                 official Shelly API Docs MCP
what this device exposes               what the exposed methods mean
current components/config/status   +   parameters, responses and examples
                         ↓
             one documented, verified operation
```

The live device is authoritative for identity, firmware, methods, components
and present state. Official documentation explains those observations but
never proves that a particular device currently supports them. Never infer a
live capability from a model catalogue alone.

The MCP server is read-only documentation. It does not discover, contact or
control a device. Its absence must never cause the AI to invent a payload.

## Target and transport scope

Accept only explicitly supplied targets or exact targets already present in
fresh evidence:

- `direct-http`: exact Gen2+ IPv4/device-ID pairs in schema-2
  `standalone/out/2-inventory.json` younger than ten minutes with `2-complete`
  containing `2-inventory`, or exact IPv4s supplied by the operator.
- `assistant-serial`: exact BLE addresses from fresh
  `standalone/out/5-blu-results.json` or supplied by the operator, through one
  supplied/uniquely resolved BLU Assistant USB serial port.
- `assistant-http`: exact BLE addresses plus the Assistant IPv4 and identity
  recorded by a fresh Prompt 5 Assistant-HTTP run.

Never derive an address, sweep a subnet, start mDNS, broaden `all` beyond the
selected evidence, or contact a target IPv4 returned through BLE. For a direct
IPv4 supplied without a device ID, the first request must be
`Shelly.GetDeviceInfo`; freeze its returned ID before continuing.

For Assistant transports, direct methods below become nested calls:

```json
{"method":"GATTC.Call","params":{"addr":"<EXACT_BLE_ADDRESS>","method":"<TARGET_METHOD>","params":{}}}
```

Use `standalone/helpers/blu_rpc.py` for Assistant serial and
`standalone/helpers/blu_http.py` for Assistant HTTP. Do not generate another
serial or HTTP transport. Assistant serial must first read the Assistant's direct
`Shelly.GetDeviceInfo` and match fresh saved identity when one exists.
Assistant HTTP must first verify `GET /shelly` against the saved Assistant
identity. The official MCP does not document the BLU Assistant's `GATTC.*`
wrapper; use MCP only for the nested target method.

## Reuse inventory; inspect only when missing

Prompt 2 already owns the complete live inspection. When a selected target has
a qualifying fresh complete row in `2-inventory.json`, reuse its five saved
responses:

```text
Shelly.GetDeviceInfo
Shelly.ListMethods
Shelly.GetComponents
Shelly.GetConfig
Shelly.GetStatus
```

Use `Shelly.GetDeviceInfo` without `ident:true`. Page
`Shelly.GetComponents` until its response proves completion; request config
and status in its documented `include` field when supported. Keep complete
redacted responses in memory. Do not replace a failed `ListMethods` with a
model-based guess. A method is callable only when the live call lists it for
this channel and authentication state.

Do not repeat those five calls merely because this utility started. When no
fresh complete inventory row exists—for example an explicitly supplied target
or a BLE address known only to Prompt 5—perform the same five-call inspection
once through the selected transport, with at most four devices active. Before
a mutation, refresh only `Shelly.GetDeviceInfo`, `Shelly.ListMethods`, and the
specific config/status/list readback needed by that action. The fresh identity
must match; the requested method must still be live-listed.

Print one compact inspection summary per device: authoritative ID, name,
model/app, generation, firmware, authentication state, component keys, method
count and any unread field. Do not dump complete raw payloads into chat.

## Official MCP tool routing

The official endpoint is:

```text
https://shelly-api-docs.mcp.shelly.link/mcp
```

When connected, use the smallest matching tool:

| Need | MCP tool |
| --- | --- |
| exact parameters and response for the candidate RPC | `get_api_method` |
| methods belonging to a component namespace | `list_methods` |
| official HTTP/curl/Shelly Script example | `get_example` |
| model or component documentation | `search_docs`, then `get_document` |
| device catalogue context | `list_devices` |
| firmware-version behavior | `search_changelog` |

`list_methods` from MCP is a documentation index; `Shelly.ListMethods` from
the device is live capability evidence. Require the live method before an
operation. Use `get_script_api` only when the operator asks for an on-device
Shelly Script; never confuse Script APIs with RPC methods sent over HTTP/BLE.

For a mutating action, `get_api_method` is mandatory. If the MCP is not
connected, use the matching page on the official
`https://shelly-api-docs.shelly.cloud/` site only when web access is available.
If neither source is available, complete read-only inspection but stop before
the write and say that its payload could not be verified.

## Resolve the operator's request

Convert the plain-language request into an operation only after inspection:

1. Select the exact live-listed RPC method.
2. Select only component IDs present in `Shelly.GetComponents`.
3. Obtain the method's parameter and response contract from official docs.
4. Build the smallest payload that expresses the request; never copy optional
   example values the operator did not request.
5. Choose a deterministic readback before sending the write.

Print this compact resolved action before execution:

```text
Target <device-id> via <transport>
Method <exact live-listed method>
Parameters <secret-redacted compact JSON>
Verify <exact readback method and fields>
```

Do not create a plan or ask for generic approval. The invocation authorizes
the exact action and target scope written by the operator. Ask one concise
question only when the desired state, component or target is genuinely
ambiguous. Never expand scope by assumption.

Before `Shelly.FactoryReset`, show the resolved targets and destructive effect
and require a new action-specific confirmation as required by `AGENTS.md`.
`Shelly.Reboot` also requires an exact operator request and target scope, but
no extra confirmation. Never infer either lifecycle action.

## Execute once and verify

Re-read `Shelly.GetDeviceInfo` and `Shelly.ListMethods` immediately before every
mutation and require the frozen ID and requested method. Send a mutating RPC
once; never retry it after any response,
timeout or lost connection. Different devices may run concurrently, but keep
inspection → identity guard → write → readback serial for one device.

Choose readback from the documented operation:

- `*.SetConfig` → matching `*.GetConfig`, compare every requested field.
- component state/action methods such as `Switch.Set`, `Light.Set` or
  `Cover.GoToPosition` → matching `*.GetStatus`, compare the requested state.
- create/update/delete methods → the documented list/get method proving the
  object exists, changed or disappeared.
- read-only `Get*`/`List*` → validate the response contract; no second call.
- `Shelly.Reboot` and confirmed `Shelly.FactoryReset` → record
  `sent-unverified`; do not reconnect or retry automatically.

For another mutating method, execute only when official documentation provides
a deterministic readback. Otherwise stop before writing and explain the
verification gap. An acknowledged write is not a verified result.

Classify each target as `verified`, `already-compliant`, `rejected`, `failed`,
`unsupported`, `locked` or `sent-unverified`. Preserve safe HTTP/RPC error
codes and durations. Never print or store passwords, authentication material,
setup codes, cloud keys or raw certificate/script bodies.

## Execution shape and result

For one to four direct HTTP targets, use compact `curl` RPC calls directly.
For more targets or either Assistant transport, use one compact batch process;
reuse the checked-in BLU transports and do not generate a framework, report
renderer or controller. Never make one AI tool call per device.

Atomically write `standalone/out/operation.json` with:

```text
schema_version, generated_at, operator_request, transport,
documentation_source, targets, inspection, resolved_operations,
attempts, verification, summary
```

Redact secrets recursively. Do not modify `report.html`: this utility is an
auditable operation record, not a documentation phase. Finish with a compact
table containing device ID, method, transport, result and verified readback,
then print:

```text
Operation evidence standalone/out/operation.json
No discovery or unrequested RPC was run.
```

## Done when

- [ ] every target came from explicit or fresh exact evidence
- [ ] fresh complete inventory was reused, or the five live inspection calls
  were attempted once
- [ ] live `Shelly.ListMethods` and components—not the catalogue—gated the action
- [ ] official documentation supplied the method contract
- [ ] the displayed redacted payload matched the transmitted payload
- [ ] each mutation was sent at most once after an identity guard
- [ ] every non-lifecycle mutation has deterministic readback evidence
- [ ] secrets and returned BLE target IPv4s were never contacted or stored
