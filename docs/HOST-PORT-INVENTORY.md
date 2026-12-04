# Passive Windows port inventory

Run from the repository root after connecting the devices:

```powershell
$stamp = [DateTime]::UtcNow.ToString("yyyyMMdd'T'HHmmss'Z'")
python tools/host_port_inventory.py --output "evidence/physical/receiver-inference-002/host-port-inventory-$stamp.json"
```

The current v3 tool runs only `Get-PnpDevice -Class Ports -PresentOnly`. It
parses the friendly name only to extract the transient COM locator, then
discards that name. Receipts keep the locator, standard PnP status, VID/PID and
broad classification; they do not store customized friendly names or full PnP
instance identifiers. The writer refuses to overwrite a receipt or write
outside the evidence directory. Earlier v2 receipts remain immutable records
of their original schema.

The tool never opens a serial endpoint or sends a device command. A CH340 is
only a candidate pending an explicit INFO identity check; COM numbers do not
assign Board A/B/C. ESP32-S3-class devices are marked excluded and must remain
unopened. The receipt distinguishes endpoint-open and RF-command activity
from radio state, which this inventory does not observe. An empty or failed
PnP query is not replaced by the known-incomplete `Win32_SerialPort`
inventory.
