# Device image fixtures

These small transparent images make `assets/pack-template.html` a complete
offline design reference. They are fictional-example fixtures, not a runtime
image cache and not a list of models expected at a real site.

The PNGs use the same public Shelly image endpoint documented by Phase 05:

```text
https://control.shelly.cloud/images/device_images/<model>.png
```

| File | Product shown |
| --- | --- |
| `S3DM-0A1WW.png` | Shelly DALI Dimmer Gen3 |
| `S3PL-00112EU.png` | Shelly Plug S MTR Gen3 |
| `S3SW-002P16EU.png` | Shelly 2PM Gen3 |
| `S4SW-001P8EU.png` | Shelly 1PM Mini Gen4 |
| `SNSW-102P16EU.png` | Shelly Plus 2PM |

The example uses `../../device-images/_placeholder.svg` when no product image
is available. Generated customer reports download pictures for the models they
actually find and inline either that image or the placeholder.
