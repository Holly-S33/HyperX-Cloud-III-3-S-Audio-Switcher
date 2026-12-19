# HyperX Cloud III S Wireless — Windows audio switcher

The USB receiver can remain visible to Windows while the headset is off.
This monitor checks the wireless connection every three seconds and sets
the default playback device on startup and on confirmed state changes.
It leaves the microphone and communications default alone.

The login task runs one windowless pythonw.exe process. It invokes PowerShell
with CREATE_NO_WINDOW only to apply or verify a route at startup, on a change,
after recovery or when retrying a failed switch.
The worker keeps the HID interface open between queries. If the receiver
is missing or stops responding (for example after resume), it releases the
handle and retries discovery every 15 seconds. Unknown states leave audio
unchanged. The first valid reading after recovery rechecks the output.
The task retries a failed monitor up to five times at one-minute intervals.
Only one monitor runs per Windows user. Starting another copy exits without
opening the receiver. Read-only checks remain available.

If changing or verifying playback fails, the monitor discards the cached result.
It keeps polling and retries on the first sample after 3, then 10, then 30 seconds
(30 seconds thereafter). A changed headset state or receiver recovery bypasses
the delay. Repeated identical failures are logged once until recovery.

## Setup

Use Windows PowerShell 5.1 and Python 3.8+ in a trusted, user-owned checkout.
Keep the checkout in place while auto-start is enabled. Run from the repository root
as your normal Windows user with the USB receiver attached.

```powershell
.\install.ps1
.\src\AudioSwitch.ps1 -Check
```

Setup downloads pywinusb 0.4.2 and AudioDeviceCmdlets 3.1.0.2 into
`.runtime` and checks the audio module archive against a pinned SHA-256.
It saves the Python executable and two playback IDs in local JSON after
a successful check. Neither command changes audio or registers a task.

The defaults match HyperX Cloud III S Wireless and 扬声器 (Realtek(R) Audio).
For other devices supply unique literal substrings. A failed match lists playback names.

```powershell
.\install.ps1 -FallbackName 'Speakers' -Python 'C:\Python310\python.exe'
```

## Optional timing settings

The background monitor reads these optional fields from `.runtime/config.json`
on startup. Existing configurations use the defaults below. To customize them,
add the fields to the existing object alongside `Python`, `Headset` and `Fallback`.
Setup preserves them when changing devices.

| Field | Default | Meaning |
| --- | --- | --- |
| `PollInterval` | `3` | Seconds between headset queries |
| `ReconnectInterval` | `15` | Seconds before trying to find the receiver again |
| `RetryDelays` | `[3, 10, 30]` | Minimum wait after each playback failure. The last delay repeats. |

Use positive whole seconds and a non-empty retry array. Restart the monitor
to apply changes. Read-only diagnostic samples retain their three-second interval.

## Run

Check with the headset on (expect State=1) and off (expect State=0).
To observe several readings in one session without switching audio, run
`.\src\AudioSwitch.ps1 -Check -Samples 5`.
Run the monitor interactively with `.\src\AudioSwitch.ps1` and stop with Ctrl+C.
To register a limited, current-user task for the next login, use
`.\install.ps1 -AutoStart` with the same device and Python options as setup.
Auto-start needs pythonw.exe beside python.exe. Setup can update this checkout's
existing task. Restart a running monitor after reconfiguration.

Run `.\uninstall.ps1` to stop and unregister this checkout's task.
It retains local files. After stopping all monitors, you can remove the
checkout's .runtime directory to discard its configuration, logs and dependencies.
Older installations in other folders must be reviewed separately in Task Scheduler.

## Detection and diagnostics

The detector targets USB 03F0:02CC and 03F0:06BE, HID usage page 0x1C0,
64-byte output report 12. It sends the original status query
`0C 02 03 01 00 02` and expects the same prefix followed by 2 (on) or 0 (off).
The connected response was verified on 02CC. Verify other firmware before enabling auto-start.
Unplugging the receiver, a timeout or an unexpected reply leaves playback unchanged.
See `.runtime/AudioSwitch.log` for missing receivers, HID access errors, timeouts,
unexpected replies and playback failures. The separate Cloud III script
for 05B7 lives in `experimental/hyperx_status-cloud3.py` and runs independently.

## Tests

After setup, run `python -B -m unittest discover -s tests -v` and
`powershell.exe -NoProfile -File tests/routing.ps1`. Both use simulated device data.

## License

MIT
