# Passive Windows port inventory

Run from the repository root after connecting the devices:

```powershell
$stamp = [DateTime]::UtcNow.ToString("yyyyMMdd'T'HHmmss'Z'")
python tools/host_port_inventory.py --output "evidence/physical/receiver-inference-002/host-port-inventory-$stamp.json"
```

The tool runs only `Get-PnpDevice -Class Ports -PresentOnly`. It records COM
names as transient locators, reduces each PnP instance identifier to VID/PID,
and refuses to overwrite a receipt or write outside the evidence directory.
It never opens a serial endpoint or sends a device command. A CH340 is only a
candidate pending an explicit INFO identity check; COM numbers do not assign
Board A/B/C. ESP32-S3-class devices are marked excluded and must remain
unopened. An empty or failed PnP query is not replaced by the known-incomplete
`Win32_SerialPort` inventory.
