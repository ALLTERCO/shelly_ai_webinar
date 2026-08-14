# Discover — listen for every announced Shelly

```text
Discover the Gen2+ Shelly devices announced on this local network.
Follow standalone/1-discover.md exactly. Do not ask me questions and never scan.
```

Read `standalone/00-reference.md`, then this file. Launch the checked-in
`standalone/helpers/mdns_discover.py` once. Do not generate, copy, edit or
replace a listener. Write `standalone/out/1-discovered.json`, normalized
`announcements.json`, raw listener evidence and shared `report.html`, then stop.

This phase sends multicast mDNS browse/resolve traffic only—no HTTP, unicast
probe, ping, resolver pass or address sweep.

Run the capability check and listener with scoped host/local-network access
outside an assistant sandbox on the first attempt. Request that permission once
through the host mechanism; do not use `sudo` merely to escape a sandbox.

## Discovery contract

- Listen exactly 60 seconds.
- Browse `_shelly._tcp.local.` and `_http._tcp.local.` concurrently.
- Request and retain IPv4 records only.
- Print elapsed time and resolved-announcement count about every five seconds.
- Never shorten the window because a device was already heard.

Require `python3`. Inside the one listener process, select the first route that
passes a real capability check:

1. macOS `dns-sd`
2. Windows `dns-sd.exe`
3. Linux `avahi-browse`
4. an already-working Avahi D-Bus Python route using `dbus`, `gi` and GLib

Stop probing after selection. Install nothing and never replace mDNS with
another method. Binary presence is not a capability check: start the route in
the same execution context as the live listener and reject an immediate exit or
backend/service error. If the existing host mDNS service is stopped, request
action-specific host approval to start it once, then recheck; never restart a
healthy service. If all routes fail, list those checks and stop.

The checked-in helper owns route selection, timing, parsing, normalization,
atomic output, report rendering and final validation. It starts both listeners
before waiting, terminates only processes it started, parses SRV/TXT records,
normalizes DNS escaping and keeps malformed data only as raw evidence. Write
exact raw files:

```text
standalone/out/_work/mdns-shelly.raw
standalone/out/_work/mdns-http.raw
```

The helper creates its resolver pool before opening the live listeners. Once
both browse processes are healthy, it sets one hard 60-second deadline and
terminates both at that deadline before draining resolvers. `listen` measures
only that window—never resolver cleanup, rendering or worker shutdown. Valid
`listen` timing is 60,000–61,000 ms; anything longer is invalid discovery.

Launch only this command from the repository root with scoped host-network
access:

```text
python3 standalone/helpers/mdns_discover.py --out standalone/out
```

Do not run separate capability, compile, smoke-test or validation commands.
The helper renders Prompt 1 directly; Prompt 2 uses the checked shared
later-phase renderer. Never start a second listener or detach an untracked
process.

At start create `out/` and `_work/`, remove stale `_complete` and `_failed`, and
remove obsolete phase HTML names `1-discovered.html`, `2-inventory.html`,
`3-changes.html`, `3-rollback-result.html`, and `4-report.html`. Preserve JSON.

## Classification and deduplication

An `_http._tcp` record is Shelly evidence only when at least one is true:

- it also came through `_shelly._tcp`
- instance/hostname matches `shelly<model>-<6..12 hex characters>`
- TXT has `app`, `ver`, and numeric `gen`

Then accept only numeric TXT `gen >= 2`. Count Shelly-looking missing/invalid or
Gen1 records separately; never pass them downstream.

A hostname/instance ending in a 12-hex MAC is confirmed and keyed by that MAC.
A Shelly record without one is an unresolved alias keyed by exact hostname.
Never merge aliases by model, TXT, name or announcement count. Merge only an
identical service+instance+host repetition. Preserve distinct hostnames,
instances and services. Confirmed count is a lower bound.

## JSON and report

`announcements.json` is a deterministically sorted array:

```json
{"instance":"shelly-example-001122aabbcc","host":"shelly-example-001122aabbcc.local","port":80,"service":"_shelly._tcp","txt":{"gen":"2","app":"Example","ver":"1.0.0"}}
```

`1-discovered.json` is:

```json
{
  "schema_version": 1,
  "generated_at": "UTC ISO-8601 timestamp",
  "coverage": {"method":"mdns_only","browse_seconds":60,"lower_bound":true},
  "timings_ms": {"listen":60000,"normalize_and_write":0,"render":0,"total":60000},
  "counts": {
    "announcements": 0,
    "confirmed_devices": 0,
    "unresolved_aliases": 0,
    "gen1_shelly_excluded": 0,
    "not_a_shelly_ignored": 0
  },
  "confirmed_devices": [],
  "unresolved_aliases": []
}
```

Each device/alias row contains:

```json
{
  "device_hint":"announced hostname without .local",
  "mac":"uppercase MAC or unknown",
  "gen":"numeric TXT value as text",
  "app":"TXT app or empty string",
  "firmware":"TXT ver or empty string",
  "hosts":["announced.local"],
  "instances":["service instance"],
  "services":["_shelly._tcp"],
  "port":80
}
```

Sort both result arrays by `device_hint`; sort nested strings. Derive counts
from final arrays.

Render one complete escaped responsive `report.html`. Create the single
`<table id="devices">` with discovery rows; later prompts replace and enrich
these same rows using the shared seven-column table contract. Fill Device with
the hint/MAC/alias state, Product with TXT app/gen/firmware, Network with
announced hostnames/services, and label I/O, Configuration and Live `Not read
yet`; Result says `Confirmed by mDNS` or `Unresolved mDNS alias`. Give every
confirmed device and unresolved alias one row, but do not count aliases as
confirmed devices. Never create a phase-named Confirmed
table. Put coverage, aliases/exclusions/ignored-service diagnostics and timings
in the single closed `Technical details` disclosure. The one-line summary may
say `mDNS lower bound`; do not explain mDNS or the implementation on the main
page. Use the shared branded report shell and local Shelly
logo from `standalone/00-reference.md`; do not improvise another header.

On success write `_complete` containing `1-discover`. If neither a confirmed
Gen2+ device nor unresolved Gen2+ alias was heard, write `_failed`, explain that
multicast may be blocked or the network may be wrong, and stop without scanning.

Before exit the same runner validates JSON schema/counts/sorts, both raw files,
the one-table escaped HTML, timings and markers.

## Report and stop

The runner prints persistent flushed progress: selected route; listening with
elapsed/resolved counts about every five seconds; normalization; and report
completion. These terminal lines are additive—never erase or replace an earlier
stage line.

Print nonzero anomaly lines only:

```text
Announcements       <n>
Confirmed devices   <n>   <- authoritative device-ID form; lower bound
Coverage            mDNS only; no scan, sweep, HTTP or unicast probe
Report              standalone/out/report.html
Timing              listen <s>s   processing <s>s   render <s>s   total <s>s
```

Do not continue into Prompt 2 automatically.

## Done when

- [ ] one healthy mDNS route ran outside the sandbox for a valid 60-second window
- [ ] the checked-in helper launched once and no listener was generated
- [ ] both exact services ran concurrently; no HTTP, unicast probe or scan ran
- [ ] raw and normalized evidence exists; only numeric Gen2+ Shelly rows passed
- [ ] confirmed devices and unresolved aliases remain separately deduplicated
- [ ] schema, counts, sorts, escaped report, timings and marker all validate
