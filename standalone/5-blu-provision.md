# BLU commissioning — scan, join Wi-Fi, return IPv4

```text
Run the fast BLU Assistant commissioning demo.
Follow standalone/5-blu-provision.md exactly.
Target Wi-Fi SSID: <supply here or ask once>
Target Wi-Fi security: <protected or open; default protected>
Target Wi-Fi password: <supply here or ask once>
Serial port: <exact port, or auto when exactly one USB serial port exists>
Target status transport: <serial or assistant-http; default serial>
```

## Scope

This file is self-contained. Read no other prompt, reference, README or old
output. Use the checked-in `standalone/helpers/blu_commission.py`; do not generate,
copy, edit or replace a controller. Factory reset and reboot are not part of
this workflow.

The invocation authorizes exactly three BLE scans, one read-only
`Shelly.GetDeviceInfo` attempt per discovered Shelly device, and bounded Wi-Fi
commissioning for every discovered Shelly device. Selecting Assistant-HTTP
also authorizes one direct serial `Wifi.SetConfig` for the Assistant when it is
not already connected to the requested SSID; read-only mode never makes this
write. Continue end to end without a plan or post-scan approval. Never run
mDNS, ping, ARP or another LAN scan. Serial status mode makes no LAN request.
Assistant-HTTP mode may contact only the exact Assistant IPv4 returned over
serial; never contact a returned target IPv4. Both commissioning modes may
fetch one optional product PNG per distinct safe returned model from the exact
official `control.shelly.cloud` path defined below; no other internet host is
authorized.

## Inputs and launch

If the SSID or required protected-network password is absent, ask once for all
missing values:

```text
What Wi-Fi network name (SSID) and password should I use?
```

Ask only for the missing value when the other was supplied. Empty required
values stop. Open Wi-Fi uses no password. Never place a password in source,
arguments, environment, files, artifacts, logs or printable objects.

Resolve one Python interpreter in a single terminal action. Test, in order:

1. an invocation-supplied interpreter
2. `$VIRTUAL_ENV/bin/python`
3. repository `.venv/bin/python` and `venv/bin/python`
4. `$HOME/.venv/bin/python` and `$HOME/venv/bin/python`
5. `python3` and `python`
6. one read-only `$HOME` search, maximum depth 3, for `pyvenv.cfg`, testing
   each environment's `bin/python`

Keep the first executable for which `import serial` succeeds. Preserve that
exact path. Never use `realpath` or `readlink` on a Python executable because
doing so can discard its virtual environment. If none works, ask once for the
absolute interpreter path. Do not install packages automatically or build a
raw serial fallback.

Resolve the repository root and absolute `standalone/out` path. Use a supplied
port; otherwise let the helper require exactly one physical USB serial port.
Launch this exact checked-in helper once from the repository root in an
interactive PTY:

```text
<python> standalone/helpers/blu_commission.py \
  --port <port-if-supplied> \
  --out <absolute-repository>/standalone/out \
  --ssid <target-ssid> \
  --security <protected-or-open> \
  --status-transport <serial-or-assistant-http>
```

Omit `--port` for automatic selection. For protected Wi-Fi, wait for
`Secret input ready — echo disabled`, then send the password plus LF through
the PTY. Request scoped outside-sandbox serial-device access for this launch
when needed. Do not use `sudo`, change device permissions or request generic
Python/shell approval. Never launch the helper again after it opens serial.

For a requested read-only diagnostic, add `--read-only` and omit SSID/password.
With serial status transport it makes no LAN call. With Assistant HTTP it also
reads the Assistant IPv4 over serial, closes serial, verifies `GET /shelly`,
and repeats target identity through nested HTTP `GATTC.Call`. Neither mode
writes Wi-Fi or final artifacts.

## Fixed device workflow

The checked-in helper owns the protocol implementation. Do not reproduce it
in chat or a temporary file. It performs:

1. Three sequential 2-second `GATTC.Scan` calls at `rssi_thr:-70`.
2. BLE AD parsing and Shelly manufacturer filtering by little-endian company
   ID `a9 0b` (`0x0BA9`).
3. Deduplication by normalized BLE MAC and strongest-RSSI ordering.
4. One `GATTC.Call -> Shelly.GetDeviceInfo` attempt for every device, maximum
   four active calls.
5. `GATTC.Call -> Wifi.SetConfig` for every device, maximum four active
   devices.
6. During the existing association wait, fetch at most one official product
   PNG per distinct safe device-reported model from
   `https://control.shelly.cloud/images/device_images/<model>.png`, maximum four
   concurrent and four seconds each. A missing image never blocks or extends
   commissioning; never derive a model or place unsafe device text in a URL.
7. A 10-second association/DHCP wait followed by
   `GATTC.Call -> Wifi.GetStatus` through BLE.

In serial mode, step 6 stays on the open serial connection. In Assistant-HTTP
mode, the helper first checks the Assistant's direct serial Wi-Fi status and
configures it once when necessary. Scanning and target calls then run while it
associates. After step 5 the helper reads direct `Wifi.GetStatus` from the
Assistant, requires the target SSID and a usable IPv4, closes serial, verifies
the same Assistant identity at `http://<assistant-ip>/shelly`, then sends the
nested read-only target status calls to `http://<assistant-ip>/rpc`. It uses
the numeric IPv4 directly, no proxy, redirect, hostname or target IPv4.

Expected target calls are:

```json
{"jsonrpc":"2.0","id":6,"method":"GATTC.Call","params":{"addr":"<TARGET_BLE_ADDRESS>","method":"Shelly.GetDeviceInfo","params":{}}}
{"jsonrpc":"2.0","id":7,"method":"GATTC.Call","params":{"addr":"<TARGET_BLE_ADDRESS>","method":"Wifi.SetConfig","params":{"config":{"sta":{"ssid":"<TARGET_SSID>","pass":"[IN-MEMORY PASSWORD]","enable":true}}}}}
{"jsonrpc":"2.0","id":8,"method":"GATTC.Call","params":{"addr":"<TARGET_BLE_ADDRESS>","method":"Wifi.GetStatus","params":{}}}
```

The helper does not blindly repeat an uncertain Wi-Fi write. After a lost
write response it waits and checks status first. It retries a write only after
an explicit temporary error or a target status response proving it is not
connected. It makes at most three writes and two status reads per device.

Each recorded attempt includes stage, target method, attempt number, RPC ID,
transport, duration, outcome, and whether failure came from an RPC error, local
deadline, protocol, HTTP status or transport. No attempt record contains a
password or raw advertisement.

## Output and completion

The helper writes only:

```text
standalone/out/5-blu-results.json
standalone/out/report.html
```

JSON is the complete machine-readable record. HTML leads with the devices and
commissioning result. Its RPC-attempt table, transport, timing and exact safe
errors stay inside one closed `Technical details` disclosure. Do not add AI,
controller or protocol explanations to the visible report. Returned target
IPv4 addresses are output only and are never contacted.

Repeat the helper's permanent final summary verbatim in the user response,
followed by:

```text
Report standalone/out/report.html
The returned target IPv4 addresses were not contacted.
Commissioning finished. No other prompt was started.
```

## Done when

- [ ] the checked-in helper was launched once; no controller was generated
- [ ] exactly three scans completed or the helper reported a safe failure
- [ ] every unique Shelly device was shown strongest-first and attempted
- [ ] every RPC attempt reports its duration and exact error layer
- [ ] the password and raw advertisements never appeared in output
- [ ] serial closed once and no returned target IPv4 was contacted
- [ ] JSON, HTML and the permanent terminal summary were produced
