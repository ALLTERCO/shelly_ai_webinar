# Phase 05 — Export

Read `00-reference.md` first. Phases 01 to 04 must be done.

Goal: add device pictures, make the HTML and PDF, check nothing is broken.

This is the last phase. **Do not stop, and do not ask anything.** Finish the
pack, validate it, report, and end the run. A missing image, a failed PDF step
or an unresolved product name is recorded in the validation report — not raised
as a question.

Before writing anything, sweep the whole package for secrets one final time. No
password, hash, `jwt`, `jti`, cloud key, Matter `qr_code` or `manual_code`
reaches the exported HTML or PDF. The export is the artifact that actually gets
shared, so it is the last place a leak can still be caught.

---

## Step 0 — One picture per SKU, and only one place it lives

Read this before step 1, because it is the difference between a pack somebody
can email and one they cannot.

**Each product photograph appears exactly once in the finished HTML**, on that
device's card in the catalog in `shelly_devices.md`. Nowhere else references an
image; source artifacts carry the model code as text.

One earlier pack came to `3.2 MB`. `2.7 MB` of that — **84%** — was a dozen
photographs base64-encoded `211` times, because the same `data:` URI had been
pasted into every section that mentioned a device. The pack was too large to
send, and not one of those repeats told the reader anything the first had not.

If a site genuinely has many identical devices and the file is still large,
define the image once as a CSS class in the `<style>` block and reference the
class. Never repeat a `data:` URI.

---

## Step 1 — Pick a picture for each device

Work out the image name from what the device **is**, not from its base model. A
modular board shows a different picture per plugged module.

**Name the picture after what the device *is*, not what its enclosure is.**

The general rule is: use the `model` code from `Shelly.GetDeviceInfo`.

The exception is modular hardware — a carrier board with plug-in modules, where
every unit reports the same base model but is physically a different thing. For
those, the picture comes from whichever field identifies the fitted module,
which is usually a `type` on the module's own component rather than anything on
the device.

```text
modular / service-based device  ->  the module's own type field
anything else                   ->  the model code
no model at all                 ->  generic placeholder
```

Work out which case applies from what the device reported, not from a list of
product families here — that list would be wrong the moment a new one ships.

Do not use `Shelly.GetDeviceInfo?ident=true` to get a better name. It returns
the cloud key, which is a secret. A plainer picture is worth more than a leaked
key.

---

## Step 2 — Tidy the name

```text
S3MX-0A                    ->  generic
S4PL-10416EU               ->  S4PL-00416EU        (alias list)
letters 2-3 are SW and
letter 5 is not 0          ->  force letter 5 to 0
```

That last rule folds colour and variant codes onto one shared picture.

Keep the alias list in one place, so adding one is a single line.

---

## Step 3 — Find the file

Try in this order:

```bash
# 1. local
ls assets/device-images/$SKU.png

# 2. Shelly's server
curl -s -o assets/device-images/$SKU.png -w '%{http_code}' \
  "https://control.shelly.cloud/images/device_images/$SKU.png"

# 3. fallback copied by Phase 01
assets/device-images/_placeholder.svg
```

Local first. No network trip for a picture you already have.
`assets/examples/device-images/` belongs only to the fictional design template;
never use those fixtures as evidence that a site contains a model.

Fetch **one image per distinct SKU**, not one per device. A site with five
identical plugs needs one download, and the same `data:` string is reused in
all five places.

Remember every URL that gave a `404` in `assets/device-images/_missing.json`.
Check that list before trying again. Otherwise a site with twenty identical
plugs fires twenty identical `404`s, and again on every re-run.

```json
{"checked":"2026-08-10","not_found":[]}
```

**`assets/device-images/` starts with only `_placeholder.svg` and is filled
here.** Every discovered model gets one downloaded PNG or an explicit
placeholder result. A folder containing only the placeholder after models were
found means this step was skipped or every download failed; record which.

Check the transparency claim rather than assuming it. Both of these are
genuinely transparent and the naive test only catches one:

```text
colour type 6 or 4        -> alpha channel
colour type 3 with tRNS   -> transparent palette   <- most Shelly images
```

A `file` that says `8-bit colormap` is **not** proof of opacity. Look for the
`tRNS` chunk before calling an image opaque. If an image really is opaque, say
so in the report and use it anyway. Do not fake it.

---

## Step 4 — Leave the pictures where they are

Reference each image from the markdown as an ordinary relative link:

```markdown
![Shelly Plug S](../assets/device-images/S3PL-00112EU.png)
```

Step 5 inlines every one of them as a `data:` string in a single pass. **Do not
base64 them by hand and paste the strings into the markdown.** A `data:` URI
for one product photo runs to tens of thousands of characters; putting a dozen
of those through by hand is minutes of work to produce a markdown file nobody
can read or diff afterwards.

What matters is the finished HTML, and that rule is absolute: never
`<img src="https://...">`. A linked picture means the document stops working
with no network, and it tells Shelly's server every time somebody opens your
site document. Both are wrong for a handover file.

Transparency was already checked in step 3. Do not re-test it with `file`
alone — that reports `8-bit colormap` for a palette PNG that is transparent via
its `tRNS` chunk, and you would wrongly record it as opaque.

---

## Step 5 — Make the HTML

The finished reader-facing report includes only sections that add unique value,
in this order:

```text
shelly_devices  work_session_summary  shelly_requirements  network_map
```

The other site documents remain complete source artifacts in `docs/`; do not
concatenate their estate-wide tables into the reader-facing report because the
same facts already appear in the device catalog or their source artifact.

### Build it with one command

Run it from `$SITE`, so every relative path resolves the way it was written:

```bash
cd "$SITE"

ORDER="docs/shelly_devices.md docs/work_session_summary.md
docs/shelly_requirements.md docs/network_map.md"

pandoc $ORDER \
  --standalone --embed-resources \
  --css assets/pack.css \
  --include-before-body=docs/_cover.html \
  --resource-path=.:docs \
  --metadata title="<site name> - Shelly Site Documentation" \
  -o docs/work_session_summary.html
```

Three things make that one command enough, and each replaces something that
used to be done by hand:

| Flag | Does |
| --- | --- |
| `--embed-resources` | Pulls the stylesheet, every photograph and the diagram in as `data:` URIs. This is what makes the pack one file |
| `--css assets/pack.css` | The whole design. Nothing else styles anything |
| `--include-before-body` | Puts the compact cover on the front. Phase 04 wrote it |

On pandoc older than `3.0` the flag is `--self-contained`; it does the same
thing.

**There is no pandoc template and no `$body$`.** `pack.css` styles `body`
directly as the sheet, so pandoc's own default wrapper is the right one. That
is deliberate: a custom template is one more file to keep in step with the
stylesheet, and it was the thing that made an earlier version of this phase
describe two different builds without saying which one won.

`assets/pack.css` is the copy phase 01 put in the site folder. Copying it in
rather than reaching back into the prompts repo is what lets the site folder be
moved, archived or handed over on its own.

### The rich blocks are raw HTML inside the markdown

The device cards and concise findings list are not things
markdown can express. They do not need to be: **markdown passes raw HTML
through untouched**, so phase 04 writes those blocks as HTML directly into the
`.md` files, copied from `assets/pack-template.html`.

Everything else — every ordinary table, every paragraph — stays markdown,
because markdown tables are far quicker to write and read than `<tr><td>`.

### If pandoc is not installed

Then you do have to assemble it by hand, and it will be slow. Say so in the
report so the operator knows a one-line install removes that cost next time.
Everything below still applies — read `assets/pack.css` and reproduce it inside
a `<style>` block rather than inventing a new look.

### The look ships with the repo. Do not design anything

Two files, and between them there is nothing left for you to decide:

| File | Is |
| --- | --- |
| `assets/pack.css` | The stylesheet. Every colour, size and rule in the pack |
| `assets/report.js` | Optional local search and mobile-card enhancement; the report works without it |
| `assets/shelly-logo.svg` | The local official Shelly wordmark used at the top left |
| `assets/pack-template.html` | The compact report, filled with a fictional example |

**Open `pack-template.html` before writing any HTML.** It is the whole
document — compact cover, findings, device catalog, topology and questions —
with example content in each block. Copy it, swap the
content, delete the blocks this site has no data for.

You are not expected to have design skills and you are not being asked to
exercise any. There is one file to fill in and one stylesheet it points at.

Four rules, and they are the whole contract:

1. One unnumbered `<h1>` per section.
2. `class="has-gaps"` on any `<h1>` whose section holds a `pending`, `locked`,
   `unknown` or `unsupported` value.
3. Every value in `<code>`. Every gap in `<code class="gap">`.
4. **Never write a colour, a size, a font or a `style` attribute.** If
   something needs a style that is not in `pack.css`, it belongs in
   `pack.css` — not in this run's output.

Rule 4 is the one that decays first. A single inline `style="..."` is how one
pack stops looking like the others, and the next operator copies it.

### Why it looks the way it does

The file cannot tell you this part, and it decides whether your edits fit.

This pack is read by an electrician standing at a panel eighteen months from
now. It should look like an instrument report, not a marketing page or a
generic Markdown export.

**Palette — Shelly blue.** Dark blue carries hierarchy, light blue separates
surfaces, and amber appears only where the survey has a real gap.

**Monospace is the data voice.** Every value in these documents is already in
backticks, so `<code>` is the most common element in the pack. It is designed
rather than left to default.

### The signature: draw the gaps unfinished

This is the one thing that makes the pack recognisable, and it is the pack's
own thesis made visible. *A partial package that names its gaps is useful. A
partial package that looks complete is dangerous.*

So every value that marks the edge of what the survey established —
`pending`, `unknown`, `locked`, `unsupported`, `not-applicable`, `unset` —
renders as a quiet **amber chip**. Facts render solid.

**That does not happen by itself, and this is the step people miss.** Markdown
backticks produce a bare `<code>`; `pack.css` styles the chip from
`<code class="gap">`. So after the build, promote the gap vocabulary — one pass,
and it is the difference between the pack's signature appearing and the pack
looking like any other Markdown export:

```bash
python3 - <<'PY'
import re, pathlib
p = pathlib.Path("docs/work_session_summary.html"); t = p.read_text()
words = ["pending","unknown","locked","unsupported","not-applicable",
         "not applicable","unset","not set","bad-password"]
n = 0
for w in words:
    t, k = re.subn(r'<code>(%s)</code>' % re.escape(w),
                   r'<code class="gap">\1</code>', t)
    n += k
p.write_text(t); print("gap chips marked:", n)
PY
```

Run it on the HTML **after** pandoc and **before** the PDF, so both formats
carry the chips. Expect a few hundred on a normal site — one run marked `259`
across `11` devices. **Zero is a red flag**, not a clean site: it means either
the vocabulary was never written in backticks, or this step did not run.

Someone scanning the report sees where knowledge stops without mistaking a gap
for an alarm. Everything else stays quiet.

### Cover

Site identity, location, date/timezone, confirmed device count, actionable issue
count and open-question count. No contents block, coverage bar, mDNS banner,
workflow explanation, AI narration or RPC description. Product pictures lead
the device catalog; the full redacted device record is available inside each
card's progressive disclosure, while raw provenance stays in source artifacts.

This is the one piece of HTML worth writing per run, because it is the one
piece that is different every time. Prepend it to the file after the build.

Hide `#title-block-header` because pandoc's `--standalone` emits its own title
block. The compact cover is the only document title. Do not add section numbers
or a table of contents.

### Read what pandoc said

```bash
pandoc $ORDER ... -o docs/work_session_summary.html 2>&1 | tee /tmp/pandoc.log
grep -c WARNING /tmp/pandoc.log
```

**Expect zero.** The one that matters reads
`Div at docs/<file>.md line N unclosed`.

Pandoc closes it implicitly and still exits `0`, so the build looks fine and
the layout is wrong from that point to the end of the pack — every following
card nested inside the one before it. Fix the source document; never the HTML.

**The cause is almost never an unclosed tag.** That is the obvious reading and
it sends you hunting through balanced markup for twenty minutes. Check the
indentation first:

> **Any line of raw HTML indented `4` spaces or more is read as an indented
> code block**, which ends the HTML block early and leaves the still-open
> `<div>` looking unclosed. The column in the warning message is the giveaway —
> `column 5` means four leading spaces.

The passport card is where this bites, because a card is four levels deep and
conventional 2-space HTML indentation reaches `8`. Keep every line of raw HTML
inside a markdown file **under `4` spaces of indent** — one space per level, or
none at all. HTML does not care, and the parser stops mis-reading it.

```bash
# find the offenders before pandoc does
grep -nE '^ {4,}<' docs/*.md
```

One run hit this on all `11` passport cards: perfectly balanced markup, `11`
warnings, and a silently broken wall.

### Prove the complete device records survived export

The HTML is invalid if it contains only the visual card summaries. Check the
progressive records before PDF generation:

```bash
python3 - <<'PY'
from pathlib import Path
import re
t = Path("docs/work_session_summary.html").read_text()
cards = len(re.findall(r'class="[^"]*passport(?:\s|\")', t))
records = len(re.findall(r'class="device-record"', t))
assert cards == records and cards > 0, (cards, records)
for heading in ("Identity", "Network", "Configuration", "Status", "Components", "Gaps"):
    assert heading.lower() in t.lower(), heading
assert "complete device evidence" not in t.lower()
print(f"device records preserved: {records}/{cards}")
PY
```

The screen keeps records collapsed until requested. Print CSS expands them all,
so the PDF remains a complete handover rather than a catalog-only summary.

### Check nothing escapes

```bash
grep -oE '(src|href)="https?://[^"]+' docs/work_session_summary.html
```

Empty output. Anything listed means it is not finished.

---

## Step 6 — Make the PDF

Use whichever Chromium-family browser the machine has. They are packaged under
at least six names, and picking two of them reports "no Chrome" on a machine
that has `chromium-browser` — the same binary-not-capability mistake as the
mDNS check in phase 01.

```bash
BROWSER=""
for c in "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" \
         "/Applications/Chromium.app/Contents/MacOS/Chromium" \
         google-chrome google-chrome-stable chromium chromium-browser \
         brave-browser microsoft-edge \
         "/c/Program Files/Google/Chrome/Application/chrome.exe"; do
  if [ -x "$c" ] || command -v "$c" >/dev/null 2>&1; then BROWSER="$c"; break; fi
done

if [ -n "$BROWSER" ]; then
  "$BROWSER" --headless --disable-gpu \
    --print-to-pdf=docs/work_session_summary.pdf \
    --no-pdf-header-footer \
    docs/work_session_summary.html
else
  echo "no Chromium-family browser - HTML only, no PDF. Record it as a gap."
fi
```

Same content. Two formats.

HTML to read and search. PDF to send, print, and file.

Both come from the markdown. Never edit either by hand.

---

## Step 7 — Check it all works

A broken table looks like a paragraph. A broken diagram is just missing. Neither
shows an error. So check.

```bash
# the diagram builds
dot -Tsvg docs/network_map.dot -o docs/network_map.svg && echo OK

# the diagram is not empty
[ -s docs/network_map.svg ] && echo OK

# every table row has the same number of columns as its header
awk -F'|' '/^\|/{print NF, FILENAME, FNR}' docs/*.md | sort -u -k1,1

# every JSON file parses
find snapshots backups -name '*.json' -exec jq empty {} \;

# every linked file exists
grep -ohE '\]\(([^)]+)\)' docs/*.md | tr -d '](' | while read f; do
  [ -e "docs/$f" ] || echo "MISSING: $f"
done

# the PDF has pages
[ -s docs/work_session_summary.pdf ] && echo OK

# scripts: note any modern syntax. INFORMATIONAL - see below
grep -nE '=>|\blet\b|\bconst\b|`' scripts/*.shelly.js && echo "modern syntax present"
```

A failed check is a real fault, not a small one. Fix it before you say done.

**With one exception: the script check is informational, not a defect.** Those
files are the operator's own code, read off their devices and stored verbatim.
If they use `let`, `const` or arrow functions and the device is running them,
then that firmware accepts them — the device is the authority, not this file.

So **never edit a backed-up script to satisfy this check.** You would be
rewriting somebody's working automation inside a document that claims to record
it. Note the finding, say the scripts are stored as read, and move on. The check
earns its place only for code you were about to *put onto* a device, and this
survey never does that.

---

## Step 8 — Last sweep for secrets

```bash
# no cloud key anywhere
grep -rlE '"(jwt|ha1)"[[:space:]]*:' snapshots/ backups/ docs/

# no sample values left from the prompt
grep -rn "192.0.2\.\|AA:BB:CC\|EXAMPLEROOM" docs/ scripts/

# no full paths
grep -rn "C:/\|/Users/" docs/
```

All three empty.

For passwords, do not grep the word. `Device Identity` contains "ident", and the
auth document talks about passwords on purpose. Take each real password from
your store and search for that exact string instead.

---

## Step 9 — Report

```text
Pictures    <n> matched, <n> fell back to the logo
Written     work_session_summary.html
            work_session_summary.pdf
Checks      <n> passed, <n> failed

Package ready at sites/<city>/<folder>/
```

If lots of devices fell back to the logo, the name-tidying rule needs another
alias. It does not mean the devices are unusual.

---

## Done when

- [ ] Every picture is inside the file as a `data:` string
- [ ] Nothing in the HTML points outside it
- [ ] The PDF opens and has pages
- [ ] The diagram builds and is not empty
- [ ] Every table lines up
- [ ] Every JSON file parses
- [ ] Every link points at something real
- [ ] No cloud key, no password, no sample value, no full path
- [ ] Image coverage noted in `device_capabilities.md`
