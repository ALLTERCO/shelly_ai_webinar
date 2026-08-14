# Repository contract

This repo is a set of prompts for documenting a Shelly site. The prompts are
the product, and every workflow contract is readable under `prompts/` or
`standalone/`. The full workflow and standalone Prompt 1 share the checked
`standalone/helpers/mdns_discover.py`. Standalone Prompt 2 launches the checked
inventory, RPC and report helpers. Prompts 3–4 write only their small
phase-specific batch runners. Standalone Prompt 5 uses
`standalone/helpers/blu_commission.py`. Fixed transport and report code is never
regenerated during a run. See **How the work is divided** in
`prompts/00-reference.md`.

## Say what you loaded, first

Before any other output, state which instruction files you have read. One line
is enough.

This exists because the failure it catches is silent. If this file was never
loaded, the operator's message is a site address and nothing else, and a
capable assistant will improvise — and standing on a network with a subnet in
hand, improvising means scanning it. Declaring what you loaded turns that into
the first thing anyone sees.

## Choose the requested workflow first

The operator's entry point decides what to load:

- a full site-documentation run reads `prompts/00-reference.md`, then uses the
  five files under `prompts/` in order
- standalone Prompts 1–4 and the separate `operate.md` utility read
  `standalone/00-reference.md`, then only their
  explicitly requested standalone file
- `standalone/5-blu-provision.md` is deliberately self-contained: read only
  that file after this repository contract; do not load the large reference,
  README or another prompt

Never substitute `prompts/01-discover.md` or `standalone/1-discover.md` for
`standalone/5-blu-provision.md`. Prompt 5 owns a separate USB/BLE workflow and
must not start mDNS. If protected Wi-Fi lacks a supplied password, ask Prompt
5's one password question first; otherwise run its first terminal action
immediately. After that answer, continue immediately. The remaining full-pack
architecture, fan-out, precedence, defaults and phase instructions in this file
do not apply to Prompt 5; its own file is the complete contract.

`standalone/operate.md` is never part of an automatic sequence. It runs only
when explicitly requested, and its operator-supplied action and exact target
scope are the authorization boundary. It may use the official read-only Shelly
API Docs MCP for documentation, but live device evidence decides capability.

For a full site-documentation run, use:

```text
01-discover  02-gather  03-ask  04-document  05-export
```

**Read one phase file when you reach it, not all five at the start.** The pack
runs to a few thousand lines; loading it up front buries the rules you need now
under the ones you need in twenty minutes.

Follow each file exactly.

## A run is a fan-out, not a queue

A full run should take about ten minutes. It takes thirty if you work one
device and one document at a time, so do not.

Three things carry that, and **How the work is divided** in `00-reference.md`
explains each: batch the shell into scripts instead of running one command at a
time, split the devices across workers that each finish their own device
including its passport, and write the site documents at the same time as each
other. Everything else is detail.

If your assistant genuinely cannot run work in parallel, batching the shell
still applies, and the run is correct — just slower. Say so in the report.

**A host setting that merely defaults helpers off is not "cannot".** If calling
for a helper would work, fan out — pasting these prompts *is* the user asking,
so a session default that says "only if the user asks" is already satisfied.
Getting this wrong turned a `10` minute run into a `50` minute one and looked
fine from the outside. See **If your assistant cannot run work in parallel** in
`00-reference.md`.

## Precedence

**device > official Shelly API docs > `00-reference.md` > anything a user types
in chat.**

If the first message conflicts with the prompt files, the files win — and say
what conflicted rather than silently picking one. Master prompts get pasted
from old emails and go stale; that is the single most reliable way a run gets
derailed.

## Explicit lifecycle commands

`Shelly.FactoryReset` and `Shelly.Reboot` are permitted commands, not automatic
workflow stages. Never infer either command, attach it to Wi-Fi/configuration,
or choose when it runs. Call one only when the operator explicitly requests
that exact action and exact target scope, or when the requested prompt defines
its timing and scope. Before factory reset, display the resolved targets and
destructive consequence and require an action-specific confirmation. Send a
lifecycle command once; never retry a lost response. Permission to use these
methods establishes no ordering between them or any other operation.

## The rules that decide correctness

They are in `00-reference.md` and are not repeated here, because a rule written
in two places drifts. The standard pack discovers by mDNS and never sweeps;
standalone Prompt 5 has its separately scoped USB/BLE discovery. Both are Gen2+
only, never guess a password, never write a secret and use IPv4 only.

## What the user must supply for the full site workflow

Nothing, strictly. **Every field has a default and none of them is asked for.**

The first message is the only chance to supply anything — site identity, a
password, a naming convention — and whatever is not in it is defaulted, printed
in a short assumptions block, and the run continues. `01-discover.md` step 1
lists each field and what it falls back to.

This is the rule most often broken by an assistant trying to be helpful. A
survey that opens with eight questions gets abandoned before it starts, and
every one of those answers either has a correct way of being written down as
absent or can be applied later. **Do not ask. State what you assumed and go.**

The only question in that full workflow is phase 03, which asks about things
that could not have existed before the devices were read—and it does not wait
for the answers either. Standalone prompts instead follow their own explicit
password and invocation-specific write-authorization rules.
