# Phase 02 — Gather

Read `00-reference.md` first. Phase 01 must be done.

Goal: read everything each device knows, write it all to disk, and write that
device's passport while its answers are still in front of you.

Report when done, then continue straight into phase 03. **Do not stop.** Do not
wait for a go-ahead, and do not stop to ask anything — phase 01 defaulted
everything that was not supplied. Queue anything new for phase 03.

Nothing in this phase is a reason to halt. Not a locked device, not a sleeping
sensor, not a device that fails all four base calls, not half the site being
unreachable. Record it, mark it, carry it downstream, keep going.

---

## How to divide this phase

Devices are independent — nothing about device B changes how you read device A.
So this phase is a fan-out, and it is where most of a run's time used to go.

**Split the device list into groups of `3` to `5` and work the groups at the
same time.** Each group has one worker, and that worker owns its devices from
first call to finished passport.

```text
orchestrator          device list, run state, the report
  worker 1            devices 1-4     steps 1-8, passport included
  worker 2            devices 5-8     steps 1-8, passport included
  worker 3            devices 9-12    steps 1-8, passport included
  ...
orchestrator          steps 9-12, once every worker is back
```

### The worker writes the passport. This is the point of the split

A worker has just read its device. Every answer is in front of it. Writing
`docs/devices/<device-id>.md` there costs almost nothing.

The alternative — hand the raw JSON back and write all the passports later —
means every file gets read a second time, by something that then has to hold
every device at once, and it writes them one after another. That was the single
largest cost in the slow version of this pack, larger than all the HTTP put
together. The passport spec is at the end of this file.

### Each worker writes only inside its own devices

Parallel workers appending rows to one shared table is a lost-write bug that
looks like a device silently going missing from a document. So:

| Writes | Who |
| --- | --- |
| `$SNAP/<device-id>/**` | that device's worker, exclusively |
| `docs/devices/<device-id>.md` | that device's worker, exclusively |
| `backups/<device-id>.json` | that device's worker, exclusively |
| `$SNAP/_manifest-<worker>.jsonl` | that worker, its own shard |
| Everything under `docs/` else | **nobody in this phase.** Phase 04 |

**No worker writes a site-wide document.** Not the auth table, not the
capability matrix. They record their findings as JSON inside each device folder
and phase 04 builds every table from those, in one pass, with every device
present. A table assembled from files cannot lose a row to a race.

### A worker never talks to the operator

It queues questions to its own `$SNAP/_questions-<worker>.jsonl` exactly as
step 12 describes, and phase 03 asks them together. A worker that stops to ask
something turns one interruption into six.

Every rule in `00-reference.md` binds every worker: the forbidden list, `-4` on
every call, never guess a password, redact before writing. A smaller
instruction is not permission to improvise.

### If your assistant cannot run workers in parallel

Do the same steps in one pass over all devices, still batched into one script
rather than one command per call. Say in the report that the gather was
sequential. Do not compensate by reading fewer devices.

**Check you actually qualify before taking this path.** "Cannot" means no such
mechanism exists — not that your host defaults it off — and the definition is
in **If your assistant cannot run work in parallel** in `00-reference.md`. This
phase is where the loophole costs most: writing passports one after another was
half of a run that took `50` minutes instead of `10`.

### Inside one worker, the wire limits still hold

`4` or fewer connections to any one device, the four base calls issued
together, `16` devices in flight across the whole run. Splitting into workers
does not raise those — it is the same fan-out with the write-up attached.

---

## Passwords

Keep them out of the repo. One file per site:

```yaml
# ~/.config/shelly-sites/<account>/<folder>/_default.yaml
username: admin
password: <site password>
```

Per-device only where a device differs:

```yaml
# ~/.config/shelly-sites/<account>/<folder>/<device-id>.yaml
username: admin
password: <this device only>
```

**This picks one password per device, it does not build a list to try.** Look
in the device file first, then the site default; the first one found is the
only one that device ever sees. There is no candidate list and no second
attempt — see rule 3.

**If no password was provided, the device is `locked`. Full stop.**

Record that it was found and that it is locked. Move on. Do not guess, do not
try candidates, do not ask for a password mid-run, do not queue a password
question for phase 03. A locked device is a documented outcome, not a problem
to solve.

Because nothing is ever guessed, the wrong-password rate limiter is never
engaged, and `429` never happens.

A locked device still appears in the inventory. `Shelly.GetDeviceInfo` and
`/shelly` are open on every device, so model, generation, firmware, MAC and
profile are already known. What stays unread is config, status, schedules,
webhooks, scripts, KVS and components.

Its capabilities are **`unknown`, not `no`**. `Shelly.ListMethods` is filtered
by auth and comes back short on a locked device. Never record that short list
as evidence a feature is absent.

Never write a password into any file you create.

---

## Step 1 — Log in and check

For each device where `auth_en` is `true`, and only if a password was supplied
for it:

```bash
curl -s -4 -o /dev/null -w '%{http_code}' \
  --anyauth -u admin:"$PW" "http://$IP/rpc/Shelly.GetConfig"
```

| Code | Means | Do |
| --- | --- | --- |
| `200` | The password works | `unlocked`. Carry on. |
| `401` | It does not work **on this device** | `bad-password`. **Stop for this device.** |
| `429` | Rate limited | Back off. Do not loop. |

**One rejection is a result, not a prompt to try harder.** Do not retry, do not
fall back to the site password after a device password, do not try a variation,
do not try anything from a candidate list. Guessing is what engages the rate
limiter in `00-reference.md`, and a run that never guesses behaves identically
every time.

**Every device gets an `_auth.json`, not just the ones that were probed.** The
`401` probe above is conditional; this file is not. Write it for `open` devices
(`auth_en` false, never probed) and for `locked` ones (auth on, no password, and
per rule 3 never probed) exactly as for `unlocked` and `bad-password`.

Miss that and the devices with no file drop silently out of
`docs/access_and_auth.md`, which phase 04 builds from these files — so a fully
open site produces an empty authentication table — and phase 02 step 11's own
assertion 7 fails on every one of them.

Record the outcome as JSON inside the device's own folder. **Do not write a
site document here** — phase 04 builds the auth table from these files, so that
parallel workers cannot lose each other's rows:

```bash
jq -n --arg s "$STATUS" --arg src "$SOURCE" \
  '{status:$s, credential_source:$src}' > "$D/_auth.json"
```

`credential_source` is one of `device-file`, `site-default`, `intake` or
`none`. **Never the password itself**, and never a partial or masked version.

`status` is one of the four states in `00-reference.md`:

| Status | Means |
| --- | --- |
| `open` | `auth_en` is `false`. No password needed. |
| `unlocked` | A supplied password returned `200`. |
| `locked` | Auth is on and **no password was supplied**. Never attempted. |
| `bad-password` | A password **was** supplied and the device returned `401`. |

**Do not collapse `locked` and `bad-password`.** The first means the operator
never gave us a password; the second means the one they gave is wrong for that
device. Only the second says their records are out of date, and it is the one
they can fix in seconds.

---

## Step 2 — The four base calls

For every reachable device. Run the four together, not one after another.

```bash
D=$SNAP/$ID

# One manifest row per call attempted, appended to THIS worker's own shard.
# Define it once at the top of the worker script; every call below uses it.
rec() {  # method state [http] [reason]
  jq -nc --arg d "$ID" --arg c "$1" --arg s "$2" --arg h "${3:-}" --arg r "${4:-}" \
    '{device_id:$d, call:$c, state:$s}
     + (if $h=="" then {} else {http:$h} end)
     + (if $r=="" then {} else {reason:$r} end)' >> "$SNAP/_manifest-$WORKER.jsonl"
}

# Build the credential flags ONCE, and leave them EMPTY when there is no
# password. `--anyauth -u admin:""` is not a no-op: it takes the digest
# challenge and re-sends with an empty password, which is a wrong-password
# attempt. Forty calls per locked device is forty guesses, it breaks rule 3,
# and it engages the rate limiter this pack claims never fires.
AUTH=""; [ -n "${PW:-}" ] && AUTH="--anyauth -u admin:$PW"

for M in Shelly.GetDeviceInfo Shelly.GetStatus Shelly.GetConfig Shelly.ListMethods; do
  ( F=$D/$(echo $M | tr 'A-Z.' 'a-z-').json
    # Capture the status. Without it a 401 body is written under the filename
    # of a successful response, and `locked`, `bad-password`, `throttled` and
    # `unsupported` all become unreachable states.
    C=$(curl -s -4 -m 20 $AUTH -o "$F" -w '%{http_code}' "http://$IP/rpc/$M")
    case "$C" in
      200) rec "$M" fetched "$C" ;;
      401) [ -n "${PW:-}" ] && rec "$M" bad-password "$C" || rec "$M" locked "$C"
           rm -f "$F" ;;          # never keep an error body as if it were data
      429) rec "$M" throttled "$C"; rm -f "$F" ;;
      000) rec "$M" failed "$C";   rm -f "$F" ;;
      *)   rec "$M" error "$C" ;;
    esac ) &
done
wait
```

**A `401` is not a failure.** The first three calls must return either data or
`401`. On `401` the device is `locked` or `bad-password` and is **still
documentable** — `Shelly.GetDeviceInfo` and `/shelly` are open on every device,
so identity, model, firmware, MAC and profile are all readable. Only a timeout
or a network error makes a device undocumentable.

Reading it the other way round declares every locked device undocumentable,
which contradicts the passport spec at the end of this file and makes the
phase 02 and phase 04 passport assertions fail on a correct run.

`ListMethods` is allowed to fail. Log it. Use config keys instead.

### Put this, and steps 4 to 6, in one script

That snippet is the shape of the work, not the number of commands you should
run. **Write a worker's whole pass — base calls, components, expansion calls,
script source, backup — into one file under `$SNAP/_work/` and run it once.**

```bash
bash "$SNAP/_work/gather-$WORKER.sh"
```

Four devices at roughly `40` calls each is `160` commands. Issued one at a time
that is `160` stop-think-start cycles, and on most setups `160` approvals; in
one script it is one of each, and the shell does the fan-out natively. This is
the largest single saving available in the phase — see **How the work is
divided** in `00-reference.md`.

Keep the script. `_work/` is inside the gitignored snapshot folder, and when a
run behaves oddly the script it actually executed is the evidence.

### Manifest rows go to your own shard

Add a row for every call attempted — written when you try, not when it works.
The fields and states are defined once in **The call manifest** in
`00-reference.md`.

**Append to `$SNAP/_manifest-<worker>.jsonl`, one JSON object per line.** Not
to a shared file. Several workers appending to one JSON array lose each other's
rows, and the loss is invisible: the manifest still parses, phase 04's
wholeness check still passes, and the calls that vanished are exactly the ones
nobody knows to look for. The orchestrator merges the shards in step 8.

This phase makes the large majority of the run's calls, so a manifest that
misses them is a manifest that proves nothing.

---

## Step 3 — Work out what it supports

Read the three sources described in **What a device supports**, at the end of
this file: the method list, the config keys, and the `sys` revision keys.

Write the answer as JSON in the device's own folder, `$D/_capabilities.json`.
Phase 04 assembles every device's file into the capability matrix, the revision
baseline and the profile table, all at once and with nothing missing.

```json
{
  "source": "advertised",
  "config": "yes", "scripts": "yes", "schedules": "no", "webhooks": "no",
  "kvs": "yes", "ble_bthome": "yes", "virtual": "no", "em": "no",
  "revisions": {"cfg_rev": 41, "kvs_rev": 3, "schedule_rev": null,
                "webhook_rev": null},
  "profile": {"active": "single", "available": ["single"], "components": 25},
  "notes": []
}
```

`source` is `advertised` when `Shelly.ListMethods` answered, `derived` when you
had to fall back to config keys. `derived` is the weaker claim; say which one
you made.

Each capability is `yes`, `no`, or `unknown`.

**`virtual` is the exception, and it is decided from instances, not methods.**
Every Gen3 and Gen4 device advertises the whole virtual-component API whether or
not a single instance exists, so `advertised` would make this column `yes` on
every device in the estate. Write `yes` only if a virtual component instance
actually appears in `Shelly.GetComponents`. The same reasoning applies to
`ble_bthome`: supporting BTHome is not the same as having a BLU device paired,
so say which you mean.

**A locked device is `unknown` everywhere. Never `no`.** `Shelly.ListMethods`
is filtered by auth and comes back short, so a short list is evidence of
nothing. Writing `no` states as fact something you were never allowed to ask.

The revision numbers come from the `sys` key of `Shelly.GetStatus`. They are
what makes the next visit cheap — only devices whose numbers moved need
re-reading.

---

## Step 4 — Components

Only where `Shelly.GetComponents` is in the method list.

**Run this before step 5.** The component list decides which extra calls step 5
is allowed to make. Doing it the other way round loses whole subsystems — see
below.

```bash
O=0; P=0
while [ $P -lt 100 ]; do
  curl -s -4 -m 20 --anyauth -u admin:"$PW" \
    "http://$IP/rpc/Shelly.GetComponents?offset=$O" \
    > $D/components/page-$(printf %03d $P).json
  N=$(jq '.components | length' $D/components/page-$(printf %03d $P).json)
  T=$(jq '.total' $D/components/page-$(printf %03d $P).json)
  [ "$N" -eq 0 ] && break
  O=$((O + N)); P=$((P + 1))
  [ "$T" -le "$O" ] && break
done
[ "$T" -gt "$O" ] && echo "TRUNCATED: got $O of $T on $ID"
```

Keep the raw pages. Then merge them into `$D/components/merged.json`, **in this
shape** — step 11 asserts against these exact three keys, and a bare merged
array makes one assertion silent and the other fire on every device:

```bash
jq -s '{total:    (.[0].total // 0),
        fetched:  ([.[].components[]?] | length),
        components: [.[].components[]?]}' \
   "$D"/components/page-*.json > "$D/components/merged.json"
```

**No `dynamic_only`. No `include`.** Both look like refinements and both lose
data — `dynamic_only=true` returned `10` components where the default returned
`25`, and `include:["config","status"]` drops `attrs` entirely. The plain call
above already returns `key`, `status`, `config` and `attrs`. The full reasoning
is in **Components**, at the end of this file.

Keep `attrs`. Merge it into the component's config. It holds role and model
data — `flags` and a numeric `model_id` — that exists nowhere else.

**But the product NAME is not in `attrs`.** Measured on a paired BLU sensor:

```json
"attrs":  {"flags": 0, "model_id": 2}
"config": {"meta": {"productName": "Shelly BLU Door/Window",
                    "modelId": "SBDW-002C",
                    "ui": {"local_name": "SBDW-002C"}}}
```

So read the name from `config.meta.productName`, fall back to
`config.meta.ui.local_name`, and only then to `attrs.model_id` — which is a
number that resolves against nothing published, so a device reporting only that
has an `unknown` product name and you say so rather than inventing one. Keep
`attrs` anyway: `model_id` is the tie-breaker when two products share a name.

### Then feed the component keys back into step 5

`Shelly.GetConfig` top-level keys are **not** a complete component inventory.
Merge every `<type>:<id>` key from `merged.json` into the instance list before
choosing which extra calls to fire.

Skipping this on one 13 device site silently lost four presence zones and the
entire paired-BLU sensor layer on two plain relays. The pack still looked
complete.

Component ids start at `200`, not `0`. Read the keys; never iterate `0..N`.

---

## Step 5 — The extra calls

There is no signal table. **Derive** the calls — see **More calls** at the end
of this file. Fire a call only when its signal is present.

Save each to `$D/expansion/<Method>.json`, or **`$D/expansion/<Method>-<id>.json`
whenever the call carried an `?id=`.** Without the id in the filename every
instance overwrites the last: a three-pole breaker leaves one `CB.GetLog.json`
holding one pole's trip history, and `CB.GetLog` returns no `id` in its
response, so nothing on disk says which pole survived. Two switches, two covers
and two energy channels all collapse the same way.

The ones that matter most:

```bash
# schedules, if schedule_rev exists
curl -s -4 --anyauth -u admin:"$PW" "http://$IP/rpc/Schedule.List" > $D/schedules.json

# webhooks, if webhook_rev exists
curl -s -4 --anyauth -u admin:"$PW" "http://$IP/rpc/Webhook.List" > $D/webhooks.json
curl -s -4 --anyauth -u admin:"$PW" "http://$IP/rpc/Webhook.ListSupported" > $D/webhook-catalog.json

# script state, if script:N in config
curl -s -4 --anyauth -u admin:"$PW" "http://$IP/rpc/Script.List" > $D/scripts/list.json

# key-value store, if kvs_rev exists
curl -s -4 --anyauth -u admin:"$PW" "http://$IP/rpc/KVS.List" > $D/kvs.json

# other profiles, if profile is set
curl -s -4 --anyauth -u admin:"$PW" "http://$IP/rpc/Shelly.ListProfiles" > $D/profiles.json
```

A `-32601` reply means the device does not have it. That is a result, not an
error. Record `unsupported` and move on.

### Do not call a method just because it is advertised

Every Gen3 and Gen4 device advertises the whole virtual-component API whether or
not a single instance exists. Fire a call only when the base appears in the
config keys **or** the component list. Otherwise record `not-applicable` and
send nothing.

Called bare, those methods return `HTTP 500` — not `-32601` — so they look like
real failures and bury the ones that matter. Ungated, one 13 device site
produced `327` of them, about `40%` of all requests.

### Methods that need parameters

These are advertised, take no `id`, and still fail if called bare. Supply the
parameter or skip them deliberately — do not log them as failures:

| Method | Needs |
| --- | --- |
| `EM1Data.GetData` `EM1Data.GetNetEnergies` | `id` **and** `ts`. Call `EM1Data.GetRecords?id=N&ts=0` first to get the available blocks, then request a real range. |
| `EMData.GetRecords` `EMData.GetNetEnergies` | same shape as above |
| `KVS.Get` | a `key`. Use `KVS.List` and `KVS.GetMany` instead. |
| `BTHome.GetObjectInfos` | object filter args |
| `BTHomeControl.*` | pairing context that a read-only survey does not have |

### Four states, not two

Distinguish these in the manifest. Collapsing them makes the snapshot check in
step 11 useless:

| State | Meaning |
| --- | --- |
| `fetched` | Data returned. |
| `error` | The device answered clearly and the answer was an error. A result. |
| `not-applicable` | No such component here. **Never sent.** |
| `failed` | Timeout or network error. The fact is genuinely unknown. |

---

## Step 6 — Script source

For every script in `list.json`:

```bash
curl -s -4 --anyauth -u admin:"$PW" "http://$IP/rpc/Script.GetCode?id=$SID" \
  | jq -r .data > $D/scripts/$SNAME.js
curl -s -4 --anyauth -u admin:"$PW" "http://$IP/rpc/Script.GetStatus?id=$SID" \
  > $D/scripts/$SNAME.status.json
```

The code is in `.data`. Not `.code`. This catches people out.

Check the file is not empty before you call it saved:

```bash
[ -s $D/scripts/$SNAME.js ] || echo "EMPTY BACKUP: $ID/$SNAME"
```

Many devices have no scripting at all. That is `unsupported`, not a failure.
Never leave an empty `scripts/` folder that looks like a clean backup.

---

## Step 7 — Write the restore backups

`backups/` is created in phase 01, gitignored, validated in phase 05 and
described in the pack as "restore-ready copies". **This is the step that
actually fills it.** Skip it and every client receives an empty folder making a
promise nobody kept — the same fault as shipping an empty `device-images/`.

One file per device, named by device ID:

```bash
jq '{device_id, model, gen, app, ver, profile,
     captured: "<run timestamp>",
     config: .}' $D/shelly-getconfig.json > $SITE/backups/$ID.json
```

Redact before writing, exactly as everywhere else. Wi-Fi passwords, MQTT
credentials and auth settings are stripped, and a `_redacted` key names what
was removed.

**Say what a backup is not.** Because the secrets are gone, this is not a
push-button restore. It is a record of how the device was configured, enough
for a person or a separate deliberate tool to rebuild it. Write that in
`backups/README.md` rather than letting the folder imply more than it delivers:

```text
Restoring from these files re-supplies Wi-Fi credentials, device auth and
cloud settings by hand. They were stripped on purpose - see rule 5.
```

A locked device gets a backup too, holding only what was readable, with its
gaps named. An absent file would read as "this device has no configuration".

---

## Step 8 — Write the passport, now, while you still have the device

**Last step a worker does, and the reason the work was split this way.** Write
`docs/devices/<device-id>.md` for each of your devices before you report back.
The spec is **The passport** at the end of this file.

Write it from the files you just saved, not from memory and not from a fresh
call. The snapshot is the evidence; the passport is that evidence in prose. If
the two disagree the snapshot is right, and the passport has to be fixed.

Do not defer this to phase 04. Deferring means every snapshot is read a second
time by something holding the whole site at once, which writes the passports
one after another. That single decision was most of the difference between a
ten minute run and a forty minute one.

Two things a passport is never built from: the model name, and another unit of
the same type. Only what **this** device answered.

---

## Step 9 — Merge the shards

**Orchestrator, once every worker is back.** The workers wrote one manifest
shard each; make them one file with the shape phase 04 expects.

```bash
cat "$SNAP"/_manifest-*.jsonl \
  | jq -s '{calls: .}' > "$SNAP/_manifest.json"
cat "$SNAP"/_questions-*.jsonl > "$SNAP/_questions.jsonl" 2>/dev/null
```

Check the row count against what you expect — roughly `40` per fully readable
device, far fewer per locked one. **A merge that produces a plausible file from
half the shards is the failure mode here**, so count the shards too:

```bash
ls "$SNAP"/_manifest-*.jsonl | wc -l      # must equal the number of workers
jq '.calls | length' "$SNAP/_manifest.json"
```

A worker that returned no shard did not have a quiet device. It failed, and its
devices need re-reading before the run goes on.

---

## Step 10 — Check scripts that call other devices

**Orchestrator.** This one needs every device at once, which is why it cannot
live in a worker.

Shelly scripts often call other devices over plain HTTP:

```bash
grep -rhoE 'http://[0-9.]+/rpc/[A-Za-z.]+' $SNAP/*/scripts/*.js | sort -u
```

For each target IP, look up that device's `_auth.json`.

If the target has a password set, that call returns `401` and the automation
quietly stops working. Nobody sees an error.

Write every mismatch to `$SNAP/_cross-device-calls.json`. Phase 04 puts it
under `## Cross-Device Script Calls` in `access_and_auth.md`. This is a real
fault on the site, worth reporting even though fixing it is not your job.

---

## Step 11 — Prove the snapshot is whole

Not "check it looks fine". **Prove it**, with assertions that fail loudly.

Every serious gathering bug found so far failed *silently, and only where the
data was*. It worked on the devices that had nothing and broke on the devices
that had something, so the run finished clean and the pack was confidently
wrong:

| Bug | Passed on | Broke on |
| --- | --- | --- |
| `Script.List` called with `?id=` | the `11` devices with no scripts | the `2` that had them |
| `dynamic_only=true` | devices with no static components | the one with `15` |
| Gating on config keys only | devices with no BLU sensors | the two that had them |

So the rule for this step: **an empty result is never evidence of absence.**
Test each gate against a device that *has* the thing.

Run every assertion below. Each one exists because it would have caught a real
bug.

Iterate **device folders only**. Run-level bookkeeping directories are named
with a leading `_`, and a loop over `$SNAP/*/` picks them up and reports them as
devices missing every file. A check that cries wolf gets ignored, which is worse
than no check.

```bash
devices() { find "$SNAP" -mindepth 1 -maxdepth 1 -type d ! -name '_*'; }
f()       { echo "FAIL $*"; FAILED=$((FAILED+1)); }
FAILED=0
```

```bash
# 1. A device with script:N components must have a saved .js for each.
#    Catches Script.List being called with an id.
for D in $(devices); do
  N=$(jq -r '.components[]?.key' $D/components/merged.json 2>/dev/null | grep -c '^script:')
  J=$(ls $D/scripts/*.js 2>/dev/null | wc -l)
  [ "$N" -gt 0 ] && [ "$J" -lt "$N" ] && echo "FAIL $(basename $D): $N scripts, $J files"
done

# 2. Components must not be truncated.
for D in $(devices); do
  jq -e '.total == .fetched' $D/components/merged.json >/dev/null 2>&1 || \
    echo "FAIL $(basename $D): components truncated"
done

# 3. Every component must have an expansion file or a manifest row. A
#    component with neither was silently skipped - this is the assertion
#    that catches a component class the derivation rule did not reach.
for D in $(devices); do
  ID=$(basename "$D")
  for K in $(jq -r '.components[]?.key' "$D/components/merged.json"); do
    BASE="${K%%:*}"
    ls "$D"/expansion/ 2>/dev/null | grep -qi "^$BASE\." && continue
    # ascii_downcase BOTH sides: a component key is lowercase (`switch:0`)
    # while its namespace is capitalised as ListMethods spells it
    # (`Switch.GetStatus`). Comparing them raw matches nothing, and this
    # assertion then reports every component on every device as skipped.
    jq -e --arg d "$ID" --arg b "$BASE" \
      '.calls[] | select(.device_id==$d
                         and ((.call|ascii_downcase)|startswith($b+".")))' \
      "$SNAP/_manifest.json" >/dev/null 2>&1 && continue
    case "$BASE" in sys|wifi|ws|cloud|mqtt|ble|bthome|knx|matter|modbus) continue ;; esac
    f "$ID: component $K has neither an expansion file nor a manifest row"
  done
done

# 4. Nothing outside the Get*/List* allowlist may appear as `fetched`.
#    Test the METHOD segment - the part after the LAST dot - not the whole
#    string. Namespaces are not all one word and not all alphanumeric:
#    `BLE.CloudRelay.List` has three segments, `PLUGS_UI.GetConfig` has an
#    underscore, and anchoring on `^[A-Za-z0-9]+\.` flags both as forbidden.
jq -r '.calls[] | select(.state=="fetched") | .call' "$SNAP/_manifest.json" \
  | grep -vE '\.(Get|List)[A-Za-z]*(\?|$)' \
  | grep -vE '^Wifi\.Scan' \
  && f "a call outside the Get*/List* allowlist was fetched"
jq -r '.calls[] | select(.state=="fetched") | .call' "$SNAP/_manifest.json" \
  | grep -Ei 'Matter\.GetSetupCode|ident=true' \
  && f "a credential-bearing call was fetched"

# 5. Every device folder must hold all four base-call files, NON-EMPTY.
#    Test -s, not -e: `curl > file` creates the file before curl runs, so a
#    timeout leaves a 0-byte file that an existence test happily passes.
for D in $(devices); do
  for F in shelly-getdeviceinfo shelly-getstatus shelly-getconfig shelly-listmethods; do
    [ -s "$D/$F.json" ] || f "$(basename $D): missing or empty $F.json"
  done
done

# 6. Every device must have a passport, and every passport must have a
#    device folder. Catches a worker that died after its last call but
#    before writing up, which otherwise looks like a device that was
#    never found at all.
for D in $(devices); do
  [ -s "docs/devices/$(basename $D).md" ] || echo "FAIL $(basename $D): no passport"
done
for P in docs/devices/*.md; do
  [ -d "$SNAP/$(basename $P .md)" ] || echo "FAIL $(basename $P): no snapshot"
done

# 7. Every device must have the two fact files phase 04 builds its
#    site tables from. A missing one drops that device out of a table
#    with no error anywhere.
for D in $(devices); do
  for F in _auth.json _capabilities.json; do
    [ -s "$D/$F" ] || echo "FAIL $(basename $D): missing $F"
  done
done
```

Then two questions that no script can answer for you:

- **Which gate did I never exercise?** If no device on this site has a `cover`,
  the cover branch is untested. Say so — do not report it as working.
- **What would this run look like if it had silently missed a whole subsystem?**
  It would look exactly like a clean run. That is the point.

Record the answers. A check that was not run is not a check that passed.

---

## Step 12 — Report

```text
Read       <N> devices
  unlocked     <n>
  still locked <n>
  partial      <n>
  asleep       <n>

With scripts   <n>
With schedules <n>
With webhooks  <n>
No scripting   <n>

Workers        <n>, all returned
Questions waiting: <n>

Written:
  docs/devices/       <n> passports
  backups/            <n> files
  snapshots/<RUN>/

Next: phase 03 asks the operator the <n> waiting questions.
```

While you worked, you will have hit things only a person can answer. Do not ask
now. Each worker appends its own to `$SNAP/_questions-<worker>.jsonl`, and step
9 merged them:

```json
{"kind":"placement","device":"<id>","mac":"<mac>","question":"Which window is this on?","default":"pending"}
{"kind":"rename","device":"<id>","from":"PlugS Gen3 TEST","to":"Reception - Signage","default":"no change"}
{"kind":"mapping","device":"<id>","question":"Seen by two hosts. Which is preferred?","default":"pending"}
```

**Only those three kinds.** Never queue a `credential` question — a locked
device is a finished outcome, not a problem to solve, and phase 03 will refuse
to ask it.

---

## Done when

- [ ] Four base calls tried on every device
- [ ] `ListMethods` called after logging in, not before
- [ ] Locked devices marked `unknown`, never `no`
- [ ] Component pages saved raw and merged
- [ ] `attrs` kept
- [ ] Extra calls fired only where the signal was there
- [ ] Script files are not empty
- [ ] One backup written per device, `backups/` is not empty
- [ ] **One passport per device, written by the worker that read it**
- [ ] `_auth.json` and `_capabilities.json` in every device folder
- [ ] Every manifest shard accounted for, and merged into `_manifest.json`
- [ ] Cross-device calls checked against the per-device auth files
- [ ] No site-wide document written in this phase
- [ ] No password, hash, or `jwt` in any file
- [ ] Questions queued, not asked

---

## Reading a device: the facts this phase needs

These moved here from `00-reference.md`. They are used by this phase
and no other, so they live where they are used rather than staying live
in context for the whole run.

## The four base calls

Run these on every device. Run them together.

```bash
curl -s -4 --anyauth -u admin:"$PW" "http://$IP/rpc/Shelly.GetDeviceInfo"
curl -s -4 --anyauth -u admin:"$PW" "http://$IP/rpc/Shelly.GetStatus"
curl -s -4 --anyauth -u admin:"$PW" "http://$IP/rpc/Shelly.GetConfig"
curl -s -4 --anyauth -u admin:"$PW" "http://$IP/rpc/Shelly.ListMethods"
```

The first three must work. If one fails, the device is not documentable.

`ListMethods` may fail. That is fine. Fall back to config keys.

`Shelly.GetStatus` returns every component at once. Its `sys` key has uptime,
RAM, disk, `restart_required`, `available_updates`, and all `*_rev` counters.
Its `wifi` key has `rssi`, `ssid`, `channel`.

So never call `Sys.GetStatus` or `Wifi.GetStatus` on their own.

---

## What a device supports

Ask the device. Never guess from the model name.

**Source 1 — `Shelly.ListMethods`.** The list of methods it exposes.

Trap: this list is filtered by auth. On a locked device it comes back short.
Log in first. If a device stays locked, its capabilities are `unknown`, not `no`.

**Source 2 — config keys.** Split each key on `:` and map the base:

```text
cloud -> Cloud.*      mqtt -> Mqtt.*      ble  -> BLE.*
wifi  -> Wifi.*       eth  -> Eth.*       ws   -> WS.*
modbus-> Modbus.*     serial-> Serial.*   sys  -> Sys.*
script-> Script.*     ledstrip-> LedStrip.*
em    -> EM.*         emdata-> EMData.*    cb   -> CB.*
```

Mark these `derived`. Weaker than `advertised`.

**Source 3 — `sys` revision keys.** Present only when the subsystem exists:

```text
cfg_rev       always
kvs_rev       key-value store
schedule_rev  schedules on
webhook_rev   webhooks on
knx_rev       KNX on
btrelay_rev   BLE cloud relay
bthc_rev      BLU device control
```

Save these numbers. Next visit, only re-read devices whose numbers changed.

---

## Components

Only if `Shelly.GetComponents` is in `ListMethods`.

This is the authoritative component inventory. Fetch it **before** deciding
which extra calls to make — see "Work out the signal" above.

```bash
curl -s -4 --anyauth -u admin:"$PW" \
  "http://$IP/rpc/Shelly.GetComponents?offset=$O"
```

Loop rules:

- add `components.length` to the offset each page
- stop when a page returns 0 components
- stop when `total <= offset`
- stop after 100 pages, and say so in the log

### Do not pass `dynamic_only=true`

`dynamic_only` defaults to `false`, which returns **everything**. Setting it to
`true` returns only dynamic components and silently drops the rest. Measured on
one Shelly 2PM Gen3:

```text
Shelly.GetComponents?dynamic_only=true   ->  total 10
Shelly.GetComponents                     ->  total 25
```

Fifteen components lost, including `switch:0`, `switch:1`, `input:0`, `input:1`
and every service section. Chasing them afterwards with `?keys=[...]`, one key
at a time, is more requests for less data than simply omitting the flag.

### Do not pass `include` either

The plain `GET` above already returns `key`, `status`, `config` **and** `attrs`
for every component.

The documented `include: ["config","status"]` parameter looks like the thorough
choice and is the opposite: `attrs` is not one of the values `include` accepts,
so asking for config and status explicitly **drops `attrs` from the response.**

Keep `attrs`. It carries role and model data found nowhere else — on a paired
BLU sensor it is what tells you the device is a `Shelly BLU Door/Window` rather
than an anonymous `bthomedevice:200`.

Old firmware may reject `keys` or `include`. You do not need either.

---

## More calls, only when the signal is there

**Derive the calls. Do not look them up in a list here.**

There is no table of "component X means call Y" in this file, on purpose. Shelly
ships new components continually — a hardcoded list is wrong the day a device
launches, and it quietly under-reads hardware it has never heard of. The device
already tells you everything you need:

```text
1  every component key from config keys + Shelly.GetComponents
       ->  <base>:<id>   or   bare <base>
2  the namespace is that base, capitalised as ListMethods spells it
       ->  cb:0 -> CB      presence -> Presence      switch:1 -> Switch
3  from ListMethods, take every method in that namespace beginning
   Get or List
4  call each one:  ?id=N for an instance,  bare for a singleton
```

That rule reads a Pro CB, a Presence, an EM, and whatever ships next year,
without this file being edited. It is also self-limiting: a method that is not
advertised is never called, and a component that does not exist is never asked
about.

`Get` and `List` are the only prefixes you may call. Everything that mutates is
a `Set`, `Create`, `Update`, `Delete`, `Add`, `Toggle`, `Start`, `Stop`,
`Reset`, `Reboot`, `Calibrate` or similar — see the forbidden list. Classifying
by prefix means you never have to know what a new component does in order to
know it is unsafe to call.

### The exceptions, which are the only part worth listing

Everything else derives. These do not:

| Exception | Why | Do |
| --- | --- | --- |
| Needs a parameter beyond `id` | `*Data.GetRecords` / `GetData` / `GetNetEnergies` need a time range; `KVS.Get` needs a key; some `GetLog` calls take `after` | Supply it, or skip deliberately and record why. A bare call returns `HTTP 500`, which reads as a failure. |
| Returns credentials | `Matter.GetSetupCode`, `Shelly.GetDeviceInfo?ident=true` | Never call, whatever the prefix says. |
| Already inside `Shelly.GetStatus` | `Sys.GetStatus`, `Wifi.GetStatus` | Skip. Calling them again wastes a round trip. |
| A reader that is not a `Get`/`List` | `Wifi.Scan` | Allowed explicitly, because the prefix rule would miss it. |
| Huge static catalogue | `Shelly.ListTimezones` | Skip. It is the same on every device. |

When a method's parameters are not obvious, look it up in the API docs rather
than guessing at arguments. If you cannot establish them, record `unsupported`
and move on — never invent an argument to make a call succeed.

### Work out the signal from config keys AND components

Two sources, and you need both. Neither is complete on its own.

**`Shelly.GetConfig` top-level keys.** A component appears as **either** `base:N`
**or** a bare `base`. Both are signals — treat them the same.

```text
switch:0      instance-scoped  ->  Switch.GetStatus?id=0
presence      bare             ->  Presence.GetStatus      (no id)
em1:0 em1:1   two instances    ->  EM1.GetStatus?id=0, ?id=1
```

The docs are the authority on which form a component takes. `Presence.GetConfig`
and `Presence.GetStatus` "take no parameters", so a Presence Gen4 publishes
`presence`, never `presence:0`. A rule of the form "component types are always
called with `?id=`" drops the single most important call on that device and
reports it as having no presence data.

**`Shelly.GetComponents`.** This is the part that gets missed.

**Config keys are not a complete component inventory.** Whole classes of
component appear only in `Shelly.GetComponents`. Two seen on one ordinary
office site:

```text
Presence Gen4
  Shelly.GetConfig  ->  ble bthome cloud illuminance:0 matter mqtt
                        presence sys wifi ws
  GetComponents     ->  presencezone:200 :201 :202 :203

Shelly 2PM Gen3  (a plain relay)
  Shelly.GetConfig  ->  ble bthome cloud input:0 input:1 mqtt switch:0
                        switch:1 sys wifi ws
  GetComponents     ->  bthomedevice:200 :201
                        bthomesensor:200 :201 :202 :203 :204 :205 :206 :207
```

The first costs you four detection zones — which areas of the room actually
trigger the sensor. `Presence.GetConfig` returns `main_zone`, but that names
only the default zone, not the other three.

The second is worse, and it is on a device nobody would think of as exotic. Those
are the **paired BLU sensors** — the buttons and contacts that drive the site's
automations. Config says `bthome` and stops. Gate on config keys and the
handover pack ships with the entire BLE sensor layer missing, while looking
complete.

So: **fetch components first, merge their keys into the instance list, then
decide what to call.** Not the other way round.

Note the ids: virtual and BTHome components are numbered from `200`, not `0`.
Never assume `id=0` exists, and never iterate `0..N` — read the keys.

### Check `*.List` before you check instances

`Script.List`, `Schedule.List`, `Webhook.List`, `KVS.List` are **device-level**.
They never take an `?id=`.

Decide that **first**, before testing whether the base has instances. Get the
order wrong and this happens:

```text
device with no scripts   ->  no script:N keys  ->  Script.List        correct, returns empty
device with 3 scripts    ->  script:1,2,3      ->  Script.List?id=1   WRONG
```

`script:N` keys exist **only** on devices that actually have scripts. So testing
instances first breaks `Script.List` on exactly the devices that have something
to list, and leaves it working everywhere it does not matter. The run then
reports "no scripts on this site" with total confidence, and the script backup
folder is empty in a way that looks like a clean result.

That happened on a real run. Five scripts, two of them enabled and running, on
two ordinary relays — reported as zero.

Never test "did this device return scripts" by counting `.js` files. An empty
`scripts/` folder means the fetch never ran, not that there is nothing there.

#### Gate device-level `*.List` on `ListMethods` alone. Never on config keys

The section above gets the **order** right and still leaves the trap open, so
be explicit: the gate for a device-level `List` is whether the method is
advertised, **and nothing else.**

Gating it on config keys — the perfectly reasonable "only call `Schedule.List`
if this device has schedules" — fails silently and completely, because there is
no such key to gate on:

```text
schedule   never appears in Shelly.GetConfig. Not on any device, ever.
webhook    never appears either.
kvs        never appears either.
script:N   appears ONLY once a device already has a script.
```

The first three are a fact about the API, not about any particular site:
schedules, webhooks and KVS entries are device-level collections, so they have
no component key at all. Gate on them and the call is skipped on **every device
you will ever survey**, and the run reports zero everywhere with complete
confidence.

`script:N` is the same trap wearing a disguise. The key exists only where the
answer was going to be interesting, so the gate fails precisely there and
passes everywhere it does not matter.

Measured on one `11` device site: a config-key gate reported `0` schedules and
`0` webhooks estate-wide. Regated on `ListMethods`, the same snapshot yielded
schedules on `3` devices and webhooks on `2`, including automation nobody had
recorded. Neither version of the pack looked wrong from the outside.

The rule, then:

| Call | Gate on |
| --- | --- |
| `Schedule.List` `Webhook.List` `Script.List` `KVS.List` and any other bare `<NS>.List*` | the method appearing in `Shelly.ListMethods`. Full stop |
| `<NS>.Get*` for a component instance | the component key existing in config **or** `Shelly.GetComponents` |

An empty `jobs` array from a device that was asked is a **measured zero** and
you may write it down as one. A device that was never asked is `unknown`, and
the two are indistinguishable in a finished document — which is the whole
reason this rule is worth a page.

**When a base appears in neither source, do not call it "just in case."** Every
Gen3 and Gen4 device advertises the whole virtual-component API — `Text`,
`Number`, `Boolean`, `Enum`, `Button`, `Group`, `BTHomeDevice`, `BTHomeSensor` —
whether or not one instance exists. Calling those bare returns `HTTP 500`, not
`-32601`, so they read as failures and bury the real ones. On a 13 device site
that is `258` pointless requests and `327` fake failures.

Record them as `not-applicable`. Never send them.

Profiles matter. A Plus2PM in `cover` mode shows `cover:0` and no `switch:*`.
Same box, different components. Always record the active profile.

---

## The passport

Step 8 writes one of these per device, into `docs/devices/<device-id>.md`.

**Named by device ID**, never by IP and never by friendly name — both change,
and a file that renames itself between visits cannot be diffed against the last
one.

This is the page someone opens when one device misbehaves, so it must stand
alone. Repeat anything it needs rather than pointing at another document.

```markdown
# <friendly name, or `unset`>

`<device-id>`

## Identity
| Field | Value |
| --- | --- |
| Product | Shelly Plug S (`S3PL-00112EU`) |
| Generation | `3` |
| IP | `192.0.2.13` |
| MAC | `AABBCC000013` |
| Hostnames | `Reception-Signage.local`, `ShellyPlugSG3-AABBCC000013.local` |
| Firmware | `2.0.0` |
| Profile | `single` |
| Auth | `disabled` |
| Timezone | `Europe/Sofia` |

## Components
Every `<type>:<id>` this device reports, with what each one is.
BLU and virtual components are numbered from `200`.

## Automation
Schedules, webhooks, scripts and KVS **on this device**. Plain English, not
just cron. If it has none, say so — an empty section reads as unfinished.

## Health
Uptime, RAM, filesystem, RSSI, SSID, pending firmware, `restart_required`.

## Revisions
`cfg_rev` `kvs_rev` `schedule_rev` `webhook_rev` — the baseline a later run
diffs against to decide whether to re-read this device at all.

## Gaps
What could not be read, and why. `pending` stays `pending`.
```

Both hostnames go in. A named device announces twice, and someone searching the
pack for "Reception Signage" should find the device whose ID is
`shelly1pmminig4-aabbcc000008`.

A locked device gets a full passport too. Identity, address, firmware and
profile are all readable on any device; everything else is `locked` in the
Gaps section, and its capabilities are `unknown` rather than `no`.

Write it from that device's own answers. Never from the model name, never from
another unit of the same type, never from the API docs — the docs tell you what
to ask, the device tells you the answer.
