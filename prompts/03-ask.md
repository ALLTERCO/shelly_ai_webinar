# Phase 03 — Ask

Read `00-reference.md` first. Phases 01 and 02 must be done.

Goal: put the residue to the operator — the questions that **could not have
existed earlier** — without stopping for the answers.

Phase 01 defaulted everything that was knowable in advance: address, floor,
unit, password, naming convention, expected device count. None of it is asked
again. This phase exists only for questions that did not exist until the
devices had been read.

The test is simple. **Could this have been known before the run started?**

| Question | Ask here? |
| --- | --- |
| Which window is `AA:BB:CC:00:00:01` on? | Yes — that MAC was unknown until phase 02 read it. |
| Is `Toilet LED` the right name for this relay? | Yes — the current name was unknown until phase 01. |
| What is the site password? | **No.** Missing means `locked`, which is a finished outcome, not a problem to solve. |
| What is the naming convention? | **No.** Without one, propose nothing. |
| What floor is this? | **No.** It was defaulted in phase 01 and it is on the cover. |

If the residue is empty, **this phase writes one line and moves on.** An empty
phase 03 is the normal outcome on a well-supplied run, not a sign something was
skipped.

## Ask once, then keep going

**Do not wait for the answers.** Post the batch, then start phase 04
immediately with every default applied. Answers that arrive while phase 04 is
running are folded in as described in step 4; answers that never arrive leave
`pending` where `pending` belongs.

This is the difference between a survey that finishes in ten minutes and one
that finishes whenever somebody happens to look at their laptop. The questions
here are refinements — which of two rooms, which of two hosts — and none of
them blocks a single document from being written.

One thing genuinely waits: **a rename is the only write in the whole product**,
so no rename is sent until the operator approves it. If phase 04 finishes and
no approval has arrived, the pack ships with the existing names and the
proposals listed under `## Open Questions For The Operator`. Nothing is renamed
on a guess and nothing is held up waiting to be.

**The run always finishes.**

---

## Step 1 — Read the queue

```bash
cat $SNAP/_questions.jsonl
```

Three kinds, and only these three:

| Kind | Means |
| --- | --- |
| `rename` | The device name is unclear or missing |
| `placement` | A sensor MAC with no known physical location |
| `mapping` | One BLE device heard by two hosts — which is preferred |

Never queue a `credential` question. A locked device is a finished outcome,
documented as found and locked. Passwords are never requested mid-run.

---

## Step 2 — Add the renames

**Use the naming convention the operator supplied.** It is their estate and
they have to live with the names. If they gave one, apply it and propose
nothing outside it.

**If no convention was supplied, propose no renames at all.** That is the phase
01 default and it is deliberate. A name is a permanent claim about somebody
else's estate, written into a document that outlives the visit; inventing a
convention so the pack looks thorough is worse than leaving the names alone.
List the unhelpful names under `## Open Questions For The Operator` instead,
and say that renames are available once a convention is agreed.

Where a convention **was** given but is silent on some detail, the fallback
shape is `location-function-index`:

- `location` — where it is, in the operator's own words
- `function` — what it does
- `index` — only when two do the same job in the same place

**Location abbreviations come from the site, not from a fixed list.** A
residential shorthand like `LR` / `BR1` / `WC` is meaningless in an office,
where the locations are more likely `Reception`, `Meeting-2` or `Kitchen`. A
warehouse has aisles. Match the `Site type` recorded in phase 01 and, above
all, the words the operator already uses.

Never invent a location. If placement is `pending`, the location is unknown, so
**propose no rename at all** for that device — a name is a claim about where
something is, and `WC - LED` on a device you cannot place is a guess written
into a permanent document.

Propose a change when the current name tells the next engineer nothing:
`PlugS Gen3 TEST`, `shellyplus2pm-xxxx`, or `unset`. Leave alone any name that
already follows the convention, and any name that is clearly deliberate even if
it does not — `EM-AC-CHILLER` is doing its job.

Every rename is a **proposal**. Nothing is applied without approval.

---

## Step 3 — Ask, all at once, then go

One message. Numbered. Grouped. A default on every line. **Then start phase 04
without waiting for a reply.**

```text
RENAMES  — reply with numbers to reject, or "all" to approve
  1. PlugS Gen3 TEST        ->  Reception - Signage
  2. shellyplus2pm-xxxx     ->  Meeting 2 - Blinds

WHICH WINDOW / ROOM IS THIS?
  3. AA:BB:CC:00:00:01  seen by Reception - IR Controller
  4. AA:BB:CC:00:00:02  motion sensor, seen by Comms - Main EM

SEEN BY TWO HOSTS — which is the main one?
  5. AA:BB:CC:00:00:03  on Reception - Downlights and Comms - Main EM

No answer is fine — I am carrying on with these defaults now:
  renames    no change
  placement  pending
  mapping    pending
```

Locked devices are not asked about. They are already documented as found and
locked, and the run does not wait on them.

---

## Step 4 — Apply only what was approved, whenever it arrives

**Renames are the only write in this entire product**, and none is sent without
an explicit approval. Everything else in this step is a document edit.

```bash
curl -s -4 --anyauth -u admin:"$PW" \
  "http://$IP/rpc/Sys.SetConfig?config.device.name=\"Reception - Signage\""
```

Nothing else. No other setting. No other method.

Check it took:

```bash
curl -s -4 "http://$IP/rpc/Shelly.GetDeviceInfo" | jq -r .name
```

Update `shelly_devices.md` and that device's passport with the new name. Add a
note with today's date: `Renamed on August 3, 2026`.

### Answers that arrive late

Because phase 04 started without waiting, an answer may land after the document
it affects has been written. That is expected, and the fix is small — each
answer touches one or two known files:

| Answer | Rewrite |
| --- | --- |
| A rename approved | `shelly_devices.md`, that device's passport, the summary's rename section |
| A placement confirmed | `shelly_ble_bthome.md`, the network map cluster for that sensor |
| A preferred host chosen | `shelly_ble_bthome.md`, `site_overview.md` BTHome notes |

Apply them and say in the report which documents were revised after the fact.
An answer that arrives after the PDF is built means rebuilding the PDF; that is
one command, and it is cheaper than having held the whole run open waiting.

---

## Step 5 — Write down the answers

Confirmed placements go into the BTHome tables in `shelly_ble_bthome.md`.

Mark each one `Confirmed physically by user` in the Notes column.

That note is the difference between a fact and a guess. A MAC address cannot
tell you which window it is on. Only a person can.

Anything unanswered stays `pending`. Never fill it in to make the table look
finished.

---

## Step 6 — If nobody is there

Which is the normal case, and the run is built for it. Carry on with every
default.

Put the whole unanswered queue into the summary under
`## Open Questions For The Operator`, so the next person can close them without
re-running anything.

The run always finishes. It just finishes with named gaps.

---

## Step 7 — Report

```text
Asked        <n> questions   (not waiting for answers)
Answered     <n>
Renamed      <n> devices
Confirmed    <n> sensor placements
Still open   <n>

Next: phase 04 writes the documents. Answers are still welcome and will be
folded in.
```

---

## Done when

- [ ] The operator was asked once, not many times
- [ ] Phase 04 was started without waiting for the answers
- [ ] Every question had a default
- [ ] Only approved renames were sent
- [ ] Each rename was checked afterwards
- [ ] Confirmed placements marked `Confirmed physically by user`
- [ ] Unanswered items left `pending`, never guessed
- [ ] Open items carried into the summary
