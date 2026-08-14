# Phase 01 — Discover

Read `00-reference.md` first.

Goal: find every Shelly on the network and write the device table.

Discovery is **mDNS only**. Never sweep the network. See the reference.

Report when this phase is done, then continue straight into phase 02. Do not
wait for a go-ahead. The only thing that stops the run here is finding zero
devices.

---

## Inputs

```text
City:        <CITY>
Address:     <STREET AND NUMBER>
Site type:   apartment | house | office | other
Floor:       <FLOOR>
Unit:        <UNIT>
Folder name: <derived - see below>
Site root:   sites/<city>/<folder>/
```

The address comes from the operator. Never guess it from the network.
`Shelly.DetectLocation` returns a timezone and rough coordinates from the IP.
That can confirm a timezone. It can never give a street, floor, or flat number.

### What each field does when it is missing

**Nothing here is asked for and nothing here stops the run.** Every field has a
defined default. Take it, note it in the assumptions block, and keep going.

| Field | Needed | Default when it was not supplied |
| --- | --- | --- |
| City | to name the folder | `unknown-city`, said on the cover |
| Folder name | to name the folder | Derive it — see below |
| Address | for the cover | `pending`. A real open question |
| Site type | decides whether floor and unit apply | `other` |
| Floor | only for `apartment`, sometimes `office` | See the table below |
| Unit | only for `apartment` | See the table below |
| Operator name | for `_run.json` and the cover | `pending` |
| Expected device count | to detect multicast filtering | `unknown`. Count stays a lower bound |
| Site password | to read config, scripts, components | `none`. Auth'd devices are `locked` |
| Naming convention | phase 03 proposes renames against it | `none`. **Propose no renames at all** |
| Site root | where the pack is written | `sites/` beside the prompts |

Two of those defaults quietly decide how much the run produces, so say them out
loud rather than letting the operator discover them at the end:

- **`none` for the password** means every device with `auth_en` comes back
  `locked`. Identity, model, firmware, MAC and address are still read — those
  endpoints are open on every device — but config, components, scripts,
  schedules and KVS are not. The report says how many, and that a password plus
  a re-run fixes it.
- **`none` for the naming convention** means phase 03 proposes nothing. A
  rename is a permanent claim about somebody else's estate, and inventing a
  convention to make the pack look thorough is worse than leaving names alone.

### Floor and unit are conditional, not universal

This is where packs go wrong. A single-tenant office has **no flat number** —
it is not waiting for one. Writing `pending` there creates an open question
nobody can ever close, and it buries the real ones.

| Site type | Floor | Unit |
| --- | --- | --- |
| `apartment` | `pending` | `pending` |
| `house` | `not applicable` | `not applicable` |
| `office` | `pending` | `not applicable` unless the operator gave one |
| `other` | `pending` | `pending` |

Use `not applicable` when there is nothing to know, and `pending` only when
there is a real answer that nobody has given yet. See the vocabulary table in
`00-reference.md` — the test is whether the value staying like this forever
would be correct.

### Choosing the folder name

Use the operator's folder name **verbatim** if they supplied one, whatever its shape.
It is their filing system, not yours, and it may already exist in their repo.

Only derive one when they did not:

```text
apartment  ->  <street>-<number>-floor-<N>-apartment-<N>
house      ->  <street>-<number>
office     ->  <company-or-building>-<street>-<number>
other      ->  <address>, lowercased
```

Then: lowercase, spaces and punctuation to `-`, strip accents, collapse
repeats, trim. `Example Street 18, floor 4, apt 12` becomes
`example-street-18-floor-4-apartment-12`.

**Never pad a missing part.** `...-floor-0-apartment-0` is a lie about a house.
Leave the part out entirely and record why in the site README.

Say which folder name you used and whether it was supplied or derived. One
that silently differs from the operator's expectation puts the pack somewhere
they will not find it.

**The subnet is not an input.** Nobody has to supply one, and nothing breaks if
they get it wrong, because it is never used to find anything. Derive it from
`ifconfig` for the record and to spot devices answering from another VLAN.
Discovery is mDNS, which needs no subnet at all.

---

## Step 0 — Preflight. Check the tools before you promise anything

Run this first. It takes a second and it turns a confusing failure twenty
minutes in into a clear one now.

```bash
for t in curl jq python3; do
  command -v $t >/dev/null || echo "MISSING (required): $t"
done
# Test for the CAPABILITY, not for a binary. avahi-daemon is the mDNS stack;
# avahi-browse is one client of it, packaged separately. See "On Linux,
# avahi-browse missing does not mean mDNS is missing" in 00-reference.md.
command -v dns-sd >/dev/null || command -v avahi-browse >/dev/null \
  || { systemctl is-active --quiet avahi-daemon 2>/dev/null \
       && python3 -c 'import dbus, gi' 2>/dev/null; } \
  || echo "MISSING (required): no way to browse mDNS - tried dns-sd, avahi-browse, avahi-daemon over D-Bus"
command -v dot >/dev/null || echo "missing (optional): dot - no network diagram"
command -v pandoc >/dev/null || echo "missing (optional): pandoc - slow export"

# Any Chromium-family browser can print the PDF, and they are packaged under
# at least six different names. Checking two of them and reporting "no Chrome"
# on a machine that has chromium-browser is the same binary-not-capability
# mistake as the mDNS check above.
BROWSER=""
for c in "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" \
         "/Applications/Chromium.app/Contents/MacOS/Chromium" \
         google-chrome google-chrome-stable chromium chromium-browser \
         brave-browser microsoft-edge; do
  if [ -x "$c" ] || command -v "$c" >/dev/null 2>&1; then BROWSER="$c"; break; fi
done
[ -n "$BROWSER" ] || echo "missing (optional): no Chromium-family browser - HTML only, no PDF"
```

On Windows, check `curl.exe`, `jq`, `dns-sd.exe`, `dot.exe`, `pandoc.exe`, and
Chrome at `C:\Program Files\Google\Chrome\Application\chrome.exe`.

| Missing | Consequence |
| --- | --- |
| An mDNS browser | **The run cannot start.** Discovery is the whole of phase 01 and there is no substitute — see rule 1. Say what is needed and stop. |
| `curl` | The run cannot start. |
| `jq` | The run cannot start. Every phase parses JSON. |
| `dot` | No network diagram. Everything else proceeds; record it as a named gap. |
| `pandoc` | Phase 05 has to build the HTML by hand, which is the slowest single step in the run. Everything else proceeds; record it. |
| Chrome | HTML but no PDF. Everything else proceeds; record it. |

Tell the operator what is missing **and how to get it** — `brew install`,
`apt install`, or on Windows the Bonjour SDK, winget or scoop. Then, for the
three optional ones, carry on.

A run that stops at step 0 saying "no mDNS browser, install Bonjour" is a good
outcome. A run that gets to phase 04 and quietly produces a pack with no
diagram is not.

---

## Step 1 — Start listening, then say what you assumed

The browse takes `2-3` minutes and needs no answers from anybody. Start it
immediately, then write the assumptions block while it listens. By the time the
operator has read the block, discovery is most of the way done.

This does not weaken rule 1. A multicast browse is addressed to no host and
asks nothing of any particular device — it only collects who is there. Nothing
is sent *to* a device until step 7.

Run the checked helper with scoped host/local-network access outside an
assistant sandbox on the first attempt. It needs no `sudo`.

### Start the browse

```bash
BROWSE=$(mktemp -d "${TMPDIR:-/tmp}/shelly-browse.XXXXXX")
nohup python3 standalone/helpers/mdns_discover.py \
  --out "$BROWSE" --duration 150 > "$BROWSE/progress.log" 2>&1 &
printf '%s\n' "$!" > "$BROWSE/_pid"
```

The checked helper owns route selection, concurrent listeners, resolution,
the fixed deadline, process cleanup, DNS escaping, TXT parsing and normalized
JSON. Do not generate, copy, patch or replace a listener. Its default remains
the standalone workflow's `60` seconds; this full workflow explicitly requests
`150` seconds.

Do not `wait` on this. Go straight to the assumptions block while it listens.

### Then state the assumptions, and do not stop

**Ask nothing.** Take the default for every field the operator did not supply,
print what you took, and keep moving. This is a notice, not a question — see
**Run to the end** in `00-reference.md`.

Print only the lines you actually defaulted. A block listing eleven assumptions
on a run where the operator supplied everything is noise:

```text
Site: Example Street 18, Sofia - apartment, floor 4, unit 12
Writing to sites/sofia/example-street-18-floor-4-apartment-12/

Assumed, because it was not supplied:
  Password     none      devices with auth on will be recorded locked
  Naming       none      no renames will be proposed
  Expected     unknown   device count stays a lower bound
  Operator     pending

Correct any of these in your next message, or say nothing and I run with them.
Listening for devices now.
```

Then continue immediately into step 2. Do not wait for a reply. If a correction
arrives later, apply it from wherever the run has reached — a password that
turns up during phase 02 is worth using on the devices not yet read, and the
ones already marked `locked` get re-read at the end rather than restarting.

The whole point is that a run started at 09:00 with one paste is finished
before the operator has put their coffee down. A survey that opens with eight
questions gets abandoned; that is the failure this design exists to prevent.

Only two things interrupt a run at all: **zero devices found**, and a **rename
waiting for approval** in phase 03. Nothing else. Not a locked device, not a
sleeping sensor, not an unreadable script, not a device on another VLAN. Those
are recorded and carried downstream.

---

## Step 2 — Make the folders

```bash
SITE=sites/<city>/<folder>
mkdir -p $SITE/{docs/devices,scripts,snapshots,backups,assets/device-images}
cp assets/{pack.css,report.js,shelly-logo.svg} $SITE/assets/
cp assets/device-images/_placeholder.svg $SITE/assets/device-images/
```

`docs/devices/` is made now because phase 02 writes passports into it as it
reads each device, not at the end.

**The stylesheet, progressive enhancement script, Shelly logo and neutral
device placeholder are copied, not linked.** Phase 05 inlines them from the
site folder. Copying them is what lets the finished site
folder be moved, archived or handed to a client on its own, with no path
pointing back into a clone of this repo.

Write `$SITE/README.md`: site name, what systems are in scope, how it is
controlled, the naming rule, and what each folder holds.

Make sure `.gitignore` covers these. **Check before writing** — this repo ships
with a `.gitignore` that already has them, and appending duplicates makes it
unreadable over a few runs:

```text
**/backups/*
!**/backups/README.md
**/snapshots/*
!**/snapshots/README.md
*.local.*
secrets/
```

```bash
for e in '**/backups/*' '!**/backups/README.md' '**/snapshots/*' \
         '!**/snapshots/README.md' '*.local.*' 'secrets/'; do
  grep -qxF "$e" .gitignore 2>/dev/null || echo "$e" >> .gitignore
done
```

If every line is already present, change nothing and say so. Creating the file
from scratch is only correct when there is no `.gitignore` at all.

`assets/` is committed. The images need to be there.

---

## Step 3 — Start a run

```bash
RUN=$(date +%Y%m%d-%H%M%S)
SNAP=$SITE/snapshots/$RUN
mkdir -p "$SNAP/_work"
```

Write `$SNAP/_run.json`:

```json
{
  "run_id": "<RUN>",
  "prompt_version": "3.0",
  "subnet": "<SUBNET>",
  "started": "<timestamp>",
  "discovery_methods": [],
  "operator": "<name>"
}
```

---

## Step 4 — Collect the browse

The browse has been listening since step 1. Now wait for it to finish and move
its output into the run folder.

```bash
while [ ! -f "$BROWSE/_complete" ] && [ ! -f "$BROWSE/_failed" ] \
      && kill -0 "$(cat "$BROWSE/_pid")" 2>/dev/null; do
  sleep 5
done

if [ ! -f "$BROWSE/_complete" ]; then
  cat "$BROWSE/progress.log"
  printf '%s\n' "Discovery failed; no device HTTP was sent."
  exit 1
fi

cp "$BROWSE/_work/mdns-shelly.raw" "$SNAP/"
cp "$BROWSE/_work/mdns-http.raw" "$SNAP/"
cp "$BROWSE/announcements.json" "$SNAP/_mdns-announcements.json"
cp "$BROWSE/1-discovered.json" "$SNAP/_mdns-discovery.json"
cp "$BROWSE/progress.log" "$SNAP/mdns-progress.log"
```

If the folders and `_run.json` took longer than `150` seconds to write, the
browse is already done and this returns instantly. That is the intended
outcome: the listening happened while other work did.

**Do not shorten the browse to save time.** It is the one duration in this pack
that is doing real work, and the time it costs has already been recovered by
overlapping it with everything else. Devices answer in waves — on a `30` second
browse a busy site loses the slow responders, which are battery devices, Wall
Displays and anything on a congested AP. Going from `30 s` to `120 s` reliably
finds devices the short browse missed.

On Windows the tool is the same one — Apple's — so the `dns-sd` branch works
verbatim as `dns-sd.exe`. It ships with the Bonjour SDK for Windows, not with
the operating system. If it is absent, discovery cannot run: say so and stop.
Never substitute a scan.

Browse **both** service types:

- `_shelly._tcp` — Gen2+.
- `_http._tcp` — where Gen1 announces, and where some Gen2+ devices announce
  **instead of** `_shelly._tcp`. Browsing only `_shelly._tcp` loses those
  silently.

The normalized announcement contains instance, SRV target hostname, port and
TXT together. TXT carries `gen`, `app` and `ver`.

An ID-form announcement contains the device ID and its MAC:
`shelly1minig3-aabbcc000007` means MAC `AABBCC000007`.
Configured-name aliases do not, which is why step 7 still interviews every
accepted hostname and then deduplicates on the returned device ID.

**Expect most named devices to announce twice** — once under their device ID
and once under their configured name. On a real office site this was `10` of
`13` devices, so it is the normal case, not an edge case.

The two announcements do **not** share a hostname. Their SRV targets differ:

```text
shelly1pmminig4-aabbcc000008._shelly._tcp  SRV  ... Shelly1PMMiniG4-AABBCC000008.local.
Fridge\032Lamp._shelly._tcp                SRV  ... Fridge-Lamp.local.
```

Same device, same address, two distinct `.local` names that each resolve
independently. Spaces arrive escaped as `\032` in the instance name and become
`-` in the hostname.

So you cannot deduplicate by hostname, instance name, or string similarity —
`Fridge-Lamp.local` and `Shelly1PMMiniG4-AABBCC000008.local` look nothing
alike. Query every announced name, then deduplicate on the `id` that
`Shelly.GetDeviceInfo` returns. Counting announcements instead of IDs reported
`23` devices where there were `13`.

Record both hostnames per device. Someone searching the pack for "Fridge Lamp"
should find it.

Save every raw browse output to `$SNAP/`.

---

## Step 5 — Never sweep

There is no sweep step. Discovery is mDNS only.

Do not scan the subnet. Do not loop `/shelly` over an address range. Do not
ping sweep. Do not run `nmap`. Do not send anything to an address that did not
announce itself, even read-only, even unauthenticated.

**Every address is produced by an announcement, one device at a time:**

```text
mDNS announcement -> <device-id>.local -> curl -4 resolves it -> that device's IPv4
```

That IPv4 is then the address for that one device, for the rest of the run.
Phase 02 sends its ~40 calls per device to it directly, which avoids
re-resolving the same `.local` name on every request.

The test is a question you must be able to answer for any packet the run sends:
**which announcement produced this address?** If there is no answer, the packet
is a sweep, however small and however read-only.

The subnet is derived for the record and for the network map. It is **never** a
source of addresses. Knowing the site is `192.0.2.0/24` tells you where the
devices you found are — it never tells you where to look next.

A site subnet is full of hosts that are not Shelly devices. Unauthenticated
HTTP to all of them reads as host-discovery recon to any network monitoring,
and puts traffic on machines with nothing to do with this job.

Derive it anyway, for the record and to sanity check what you found:

```bash
ifconfig | grep -E "inet (10|192|172)\."   # macOS
ip -4 addr | grep -E "inet (10|192|172)\."  # Linux
ipconfig /all                               # Windows: read "Subnet Mask"
```

Read the netmask, not just the address. `0xfffff000` is a `/20`, not a `/24`.
Record the range in `_run.json`. Use it to notice devices answering from
outside it — mDNS crosses VLANs, so an off-subnet device is a real finding.

---

## Step 6 — Merge what you heard

Merge every browse into one list, **keyed by announced hostname** — not yet by
device ID. A device ID comes from `Shelly.GetDeviceInfo`, which is step 7, and
the whole point of step 4 is that you cannot derive it from an announcement.
Re-key by device ID after step 7, for the step 10 counts.

- In `_shelly._tcp` only: normal.
- In `_http._tcp` only: still in scope if TXT has `gen`. Easy to miss.
- No `gen` key, or `gen=1`: Gen1. Out of scope. Never probed. See step 8.
- Announced, then `Rmv` during the browse: record it and say it withdrew.
- Answering from outside the derived subnet: another VLAN. Note it.

### Build the host list here, and apply the Gen1 filter while you do

Step 7 interviews `$SNAP/_hosts.txt`. **This is the step that writes it**, and
the filter belongs here because step 7 is already too late — by then the packet
has gone.

```bash
# The helper has already required Shelly evidence and numeric gen >= 2.
jq -r '[.confirmed_devices[], .unresolved_aliases[]] | .[].hosts[]' \
  "$SNAP/_mdns-discovery.json" | sort -fu > "$SNAP/_hosts.txt"

# Missing/invalid generation is excluded with Gen1 in this full workflow.
jq -r '.counts.gen1_shelly_excluded + .counts.invalid_shelly_excluded' \
  "$SNAP/_mdns-discovery.json" > "$SNAP/_gen1-excluded.txt"
```

**Do not build the host list from SRV records alone.** `_http._tcp` carries
every HTTP service on the LAN — printers, NAS boxes, televisions, AirPlay
receivers — and an unfiltered list sends unauthenticated HTTP to all of them.
That is the sweep this pack exists to avoid, arrived at by accident rather than
by intent, and it is indistinguishable from one to anybody watching the
network.

Verify before step 7 runs: every line in `_hosts.txt` must occur in a confirmed
device or unresolved alias row in `_mdns-discovery.json`; each row has already
passed the numeric `gen >= 2` filter.

Write these facts into `_run.json` under `discovery_methods`, and always record
`"coverage": "mdns_only"` with the reason it is a lower bound.

Because there is no sweep, there is no mDNS-versus-sweep cross-check. **A device
behind an access point that blocks multicast is invisible and cannot be told
apart from a device that is not there.** Say so in the document. The count is a
lower bound, not a total.

---

## Step 7 — Interview what answered

Only the hosts that announced. No password needed for this call.

Talk to the **hostname**, not an address. `curl` resolves `.local` through mDNS
itself, so a separate `dns-sd -G v4` pass is wasted work — it was the slowest
part of discovery and it buys nothing.

```bash
ask() {
  HOST="$1"; SNAP="$2"; MAN="$3"
  OUT=$(mktemp)
  # -4 is mandatory. Without it curl prefers the IPv6 link-local address these
  # devices also advertise, and %{remote_ip} comes back as fe80::... which is
  # useless for the device table and for the off-subnet check.
  # Two fields come back, so SPLIT them. A bare CODE="307 192.0.2.5" matches
  # no pattern in the case below, the https retry never fires, and every
  # enhanced_security device is silently recorded as failed.
  R=$(curl -s -4 -m 10 -o "$OUT" -w '%{http_code} %{remote_ip}' \
    "http://$HOST/rpc/Shelly.GetDeviceInfo")
  CODE="${R%% *}"; IP="${R##* }"

  # enhanced_security devices answer 307 and require https.
  # Escalate ONLY on a real redirect - never after 000, see 00-reference.md.
  case "$CODE" in 301|302|307|308)
    R=$(curl -s -4 -m 20 -k -o "$OUT" -w '%{http_code} %{remote_ip}' \
      "https://$HOST/rpc/Shelly.GetDeviceInfo")
    CODE="${R%% *}"; IP="${R##* }" ;;
  esac

  ID=$(jq -r '.id // empty' "$OUT" 2>/dev/null)
  if [ -z "$ID" ]; then
    printf '{"device_id":"-","host":"%s","call":"Shelly.GetDeviceInfo","state":"failed","http":"%s"}\n' \
      "$HOST" "$CODE" >> "$MAN"
    printf '%s\t-\tfailed\t%s\n' "$HOST" "$CODE"; rm -f "$OUT"; return 0
  fi

  mkdir -p "$SNAP/$ID"
  # Rule 5. Redact BEFORE the response touches disk, and name what was removed
  # so the redaction is visible rather than silent. Keep the IPv4: it is the
  # only place an address is ever obtained, and every later phase reads it.
  jq --arg host "$HOST" --arg ip "$IP" '
    ["jwt","jti","auth_key","cloud_key"] as $s
    | (. as $in | $s | map(. as $k | select($in | has($k)))) as $found
    | del(.jwt, .jti, .auth_key, .cloud_key)
      + {_host:$host, _ip:$ip}
      + (if ($found|length)>0 then {_redacted:$found} else {} end)
  ' "$OUT" > "$SNAP/$ID/device-info.$(echo "$HOST" | tr '.' '_').json"

  printf '{"device_id":"%s","host":"%s","call":"Shelly.GetDeviceInfo","state":"fetched","http":"%s"}\n' \
    "$ID" "$HOST" "$CODE" >> "$MAN"
  printf '%s\t%s\tfetched\t%s\t%s\n' "$HOST" "$ID" "$CODE" "$IP"
  rm -f "$OUT"
}
export -f ask

# 16 devices at once. Never more calls per device.
# $SNAP and $MAN are PASSED IN, not inherited - each xargs child is a separate
# process and a plain shell assignment is not exported into it. Left to
# inheritance, $SNAP is empty inside ask, every device folder is written to /,
# and the run still reports every device as fetched.
MAN="$SNAP/_manifest-01-discovery.jsonl"; : > "$MAN"
xargs -P 16 -I{} bash -c 'ask "$@"' _ {} "$SNAP" "$MAN" \
  < "$SNAP/_hosts.txt" | sort > "$SNAP/_discovery-results.tsv"
```

**The requirement is the concurrency, not `xargs`.** Interview up to `16`
devices at once, with no more than `4` connections to any one of them. Use
whatever your shell provides — `xargs -P`, GNU `parallel`, background jobs and
`wait`, or PowerShell's `ForEach-Object -Parallel`.

What you must not do is serialise it. A site of `13` devices takes seconds
fanned out and minutes one at a time, and on a large site that difference is
what makes people stop running the survey.

One folder per device, named by device ID. Take the address from what the
device reports and record it, but key everything by device ID.

Deduplicate here, on the `id` the device returns. Two hostnames can be the same
device.

Some devices return `jwt` and `jti` in this response. **Redact them before
writing the file.** Leave a `_redacted` key naming what was removed, so the
redaction is visible rather than silent.

Add a row for every call you make, written when you try, not when it works.

**Write it to `$SNAP/_manifest-01-discovery.jsonl`, a shard — never to
`$SNAP/_manifest.json` directly.** Two reasons, and both have cost a run:

- Step 7 runs `16` processes at once. Concurrent writers appending to one JSON
  array lose each other's rows, the file still parses, and the calls that
  vanished are exactly the ones nobody knows to look for.
- Phase 02 step 9 merges the shards with `cat "$SNAP"/_manifest-*.jsonl > …`
  and **`>` truncates**. A `_manifest.json` written here is destroyed by that
  merge, taking with it every `failed` row — which is the only record that an
  announced device was never confirmed. Phase 04 then finds no failures and
  reports the snapshot whole.

The `-01-` prefix keeps discovery first in the merge order. The fields and the
state vocabulary are defined once in **The call manifest** in
`00-reference.md`.

The fields and the state vocabulary are defined once in **The call manifest**
in `00-reference.md`. Use those field names exactly — phase 04 reads this file
to decide whether the snapshot is whole, and a checker looking for fields that
are not there prints nothing and reports success.

---

## Step 8 — Gen1 is out of scope, completely

Gen1 announces on `_http._tcp` too. Discard it on sight.

A device is Gen1 if its TXT record has **no `gen` key at all**, or `gen=1`. Both
cases are Gen1. A missing `gen` is not "unknown, check it" — Gen2+ always
publishes `gen`, so its absence is the answer.

Decide from the TXT record alone, **before** any request is sent:

| Do not | Because |
| --- | --- |
| Contact it | Not even `/shelly`, not even to confirm it is Gen1. TXT already told you. |
| Resolve it | No `-G`, no `.local` curl. |
| Inventory it | It gets no row in the device table. |
| Document it | It gets no section, no image, no line in the overview. |
| Count it as a device | It is not part of the estate this pack describes. |

Keep **one number**: how many Gen1 devices announced and were excluded. That
single count exists so the exclusion is visible instead of silent. Nothing else
about them is kept — not the model, not the name, not the address.

Gen1 is not a failure, not a gap, and not a finding. It is simply not this
job. A pack that lists Gen1 devices as "found but not documented" is wrong; a
pack that says `Gen1 excluded: 4` is right.

---

## Step 9 — Write the device table

Create `$SITE/docs/shelly_devices.md`.

Heading: `# Shelly Devices on Network`

Then this table. Keep the column order exactly. It has to line up with other
sites.

```markdown
| IP | MAC | Interface | Generation | Model | Device Name | Timezone | ID |
```

Then these extra columns, after the first eight:

```markdown
| App | FW Version | Auth | Profile |
```

Fill from `Shelly.GetDeviceInfo`:

| Column | Field |
| --- | --- |
| IP | from discovery |
| MAC | `mac` |
| Interface | `local` |
| Generation | `gen` |
| Model | `model`, resolved to a product name if one exists |
| Device Name | `name` |
| Timezone | from `Sys` config, filled in phase 02 |
| ID | `id` |
| App | `app` |
| FW Version | `ver` |
| Auth | `enabled` or `disabled`, from `auth_en` |
| Profile | `profile`, or `single` if the field is missing |

Keep the raw model code when there is no public name. Say the unit looks
pre-market. Do not invent a name.

Resolve the code against the official device list, not from memory and not by
pattern-matching the string. `app` is the field that joins to it — `model` is a
different namespace, so `S3PL-00112EU` will not match anything while its `app`
value `PlugSG3` resolves cleanly to `Shelly Plug S`. If a docs MCP server is
connected, that lookup is one call; if not, keep the raw code and say it is
unresolved.

---

## Step 10 — Count, report, keep going

Tell the operator:

```text
Found      <N> devices        (Gen2+, confirmed)
  _shelly._tcp only  <n>
  _http._tcp only    <n>
  both               <n>
Announced, unconfirmed  <n>   (battery devices are asleep, not absent)
Gen1 skipped            <n>
Auth on                 <n>
Auth off                <n>
Off-subnet              <n>

Coverage: mDNS only. Count is a lower bound, not a total.

Written:
  docs/shelly_devices.md
  snapshots/<RUN>/

Continuing into phase 02: reading <n> devices, roughly <n * 15> RPC calls.
```

Then **go straight into phase 02**. Do not wait for a go-ahead.

If the count is far off what the operator expected, say so in the report and
keep going. Multicast filtering on an access point is the usual cause.

If zero devices were found, that is the one case that stops the run.

---

## Done when

- [ ] `_shelly._tcp` and `_http._tcp` both browsed, concurrently, for 2 to 3 min
- [ ] No subnet sweep was run, and none is recorded as skipped-for-now
- [ ] Devices found on only one service type are named
- [ ] Devices that withdrew, or answered off-subnet, are named
- [ ] Every device has a folder in the snapshot, keyed by device ID
- [ ] `jwt` and `jti` redacted from every stored response
- [ ] `_manifest-01-discovery.jsonl` has a row per call, one JSON object per
      line — **not** `_manifest.json`, which phase 02 step 9 overwrites
- [ ] Gen1 devices counted, not probed
- [ ] The table has all twelve columns
- [ ] Coverage recorded as `mdns_only`, with the lower-bound caveat written down
- [ ] Device count reported, and phase 02 started without waiting
