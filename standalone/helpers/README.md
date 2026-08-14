# Standalone runtime helpers

These checked-in modules are runtime code, not prompts:

- `mdns_discover.py` runs mDNS discovery for full Phase 1 and standalone
  Prompt 1 without device HTTP. Standalone uses its 60-second default; the
  full workflow requests 150 seconds.
- `report_format.py` gives standalone reports one tested path for
  missing values, Booleans, numeric zero and HTML escaping.
- `report.py` rebuilds and validates the shared standalone HTML report.
- `shelly_rpc.py` owns the bounded read-only curl/RPC transport for inventory.
- `inventory.py` runs standalone Prompt 2 end to end without generated code.
- `blu_commission.py` runs standalone Prompt 5 end to end.
- `blu_rpc.py` implements the Assistant serial JSON-RPC transport.
- `blu_http.py` implements the Assistant HTTP JSON-RPC transport used by
  `operate.md`.

The BLU modules import each other as siblings. The full site-documentation
workflow under `prompts/` does not use these helpers.
