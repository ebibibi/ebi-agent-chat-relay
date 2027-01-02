# Keep schedules running

**You do not need a server to start.** [Schedules](schedules.md) run on the computer where the Console
runs, while it is awake and the Console is running. Keep a computer on only if work has to start on time.

| | 1. The computer you use | 2. A computer at home that stays on | 3. A Linux server in the cloud |
| --- | --- | --- | --- |
| Starts on time | While it is awake and the Console runs | Yes, until a power cut or restart | Yes |
| You need | Nothing more | A spare PC, mini PC or Mac | An account with a provider, and some Linux |
| Costs | Nothing more | Electricity | A monthly fee, set by the provider |
| After a restart | You start the Console, or set it to [start by itself](#start-by-itself) | Linux: by itself. macOS and Windows: when you sign in | By itself |

On any of them, work that runs while you are away must not wait for a permission:
[settle that first](schedules.md#permissions-when-nobody-is-there).

Begin with 1. Move to 2 or 3 when a missed morning starts to matter.

Whichever you choose, each AI schedule uses the AI plan you already have, like any conversation.
[Private jobs](private-jobs.md) and [standard jobs](schedules.md#standard-jobs), such as **File notes**,
use no AI, unless a command of yours starts one.

## What happens while it is off

| Kind | A time that passed while the computer slept or the Console was off |
| --- | --- |
| AI schedule | Runs once when the Console is back, however many times were missed |
| Private job | The same. With [`max_delay_minutes`](private-jobs.md#when-it-runs) it is skipped when it would be too late |
| Standard job | Continues when the Console is back |

A run that was under way when the Console stopped is marked **Cut off**. Its schedule does not repeat it.
After a normal restart its conversation may
[go on by itself](runtime-reliability.md#turns-cut-off-by-a-crash).

## Start by itself

First finish the [quick start](../README.md#-quick-start--the-console-in-2-minutes): open the Console once,
register your passkey, and send one message so that you know the AI answers. Then stop the Console with
Ctrl+C.

Run the commands below **in the folder of the Console**, in a terminal where `claude` or `codex` works.
On Linux and macOS they store that terminal's `PATH`, because a program started by the system does not
find your tools otherwise. Windows uses the `PATH` saved for your account, where installers add their
program. If you later install an AI tool somewhere else, stop it for good as described
and run them again.

### Linux

Starts with the computer, before anyone signs in, and runs as you. Checked on Ubuntu; other systems with
systemd work alike, but some with SELinux do not let a service start a program from a home folder.

<!-- tested: linux start -->
```bash
sudo tee /etc/systemd/system/ebi-console.service >/dev/null <<END
[Unit]
Description=Ebi AI Console
Wants=network-online.target
After=network-online.target

[Service]
User=$(id -un)
WorkingDirectory=$PWD
Environment="PATH=$PATH"
ExecStart="$PWD/.venv/bin/ccdb" start
Restart=on-failure
RestartSec=10

[Install]
WantedBy=multi-user.target
END
sudo systemctl daemon-reload
sudo systemctl enable --now ebi-console
```

Log: `journalctl -u ebi-console -f`. Restart: `sudo systemctl restart ebi-console`.

To stop it for good:

<!-- tested: linux stop -->
```bash
sudo systemctl disable --now ebi-console
sudo rm /etc/systemd/system/ebi-console.service
sudo systemctl daemon-reload
```

With Discord, or with updates on every start, see the
[service for production](guide/getting-started.md#running-as-a-systemd-service-production) instead.

### macOS

Starts when you sign in to the Mac. Keep the folder of the Console out of Desktop, Documents and
Downloads: macOS guards those, and a program started this way may not be able to read them.

<!-- tested: macos start -->
```bash
mkdir -p ~/Library/LaunchAgents ~/Library/Logs
cat > ~/Library/LaunchAgents/ebi-console.plist <<END
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>ebi-console</string>
  <key>WorkingDirectory</key><string>$PWD</string>
  <key>ProgramArguments</key>
  <array><string>$PWD/.venv/bin/ccdb</string><string>start</string></array>
  <key>EnvironmentVariables</key>
  <dict><key>PATH</key><string>$PATH</string></dict>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><dict><key>SuccessfulExit</key><false/></dict>
  <key>StandardOutPath</key><string>$HOME/Library/Logs/ebi-console.log</string>
  <key>StandardErrorPath</key><string>$HOME/Library/Logs/ebi-console.log</string>
</dict>
</plist>
END
launchctl bootstrap "gui/$(id -u)" ~/Library/LaunchAgents/ebi-console.plist
```

Log: `tail -f ~/Library/Logs/ebi-console.log`. Restart:
`launchctl kickstart -k "gui/$(id -u)/ebi-console"`.

To stop it for good:

<!-- tested: macos stop -->
```bash
launchctl bootout "gui/$(id -u)/ebi-console"
rm ~/Library/LaunchAgents/ebi-console.plist
```

After a power cut somebody has to sign in. A Mac can sign in by itself only
[while FileVault is off](https://support.apple.com/en-us/102316), which leaves the disk less protected,
so we do not recommend it.

### Windows

Starts when you sign in to Windows. In PowerShell:

<!-- tested: windows start -->
```powershell
$folder = (Get-Location).Path
$action = New-ScheduledTaskAction -Execute "$folder\.venv\Scripts\ccdb.exe" -Argument "start" -WorkingDirectory $folder
$trigger = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
$settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName "Ebi Console" -Action $action -Trigger $trigger -Settings $settings
Start-ScheduledTask -TaskName "Ebi Console"
```

`-ExecutionTimeLimit` matters: otherwise Windows ends a task
[after three days](https://learn.microsoft.com/powershell/module/scheduledtasks/new-scheduledtasksettingsset).
The Console has a window of its own, which shows the log. Closing the window stops the Console. It does not
come back by itself after a crash; the Linux and macOS services above do. If
registering is refused, open PowerShell as administrator.

To stop it for good:

<!-- tested: windows stop -->
```powershell
Stop-ScheduledTask -TaskName "Ebi Console"
Unregister-ScheduledTask -TaskName "Ebi Console" -Confirm:$false
```

AI schedules and private jobs are tested on Windows. **File notes** does not work there yet; it needs macOS
or Linux. Running the Console in WSL has not been tested.

## Keep the computer awake

The display may switch off. The computer must not sleep.

| System | Setting |
| --- | --- |
| Mac, desktop | System Settings → Energy → **Prevent automatic sleeping when the display is off** |
| Mac, laptop | System Settings → Battery → Options → **Prevent automatic sleeping on power adapter when the display is off** |
| Windows | `powercfg /change standby-timeout-ac 0`, which means never while plugged in. To go back, give the minutes instead of `0` |
| Linux desktop | The power settings of your desktop |

A laptop usually sleeps when its lid is closed, whatever you set here. For a computer that stays on, a
desktop or mini PC is the easier choice.

## On a server in the cloud

1. Create a Linux server and a normal user for the Console. Agents run commands as that user, so give
   the server nothing they should not reach. See [execution environments](execution-environments.md).
2. Install an AI tool there, and sign in to it **as that user**. Without a browser on the server, open the
   address that `claude` shows on your own computer, and paste the code you get there. For Codex use
   `codex login --device-auth`.
3. Do the [quick start](../README.md#-quick-start--the-console-in-2-minutes). Its address,
   `http://localhost:8100`, is on the server, so open a tunnel from your own computer first:

   ```bash
   ssh -L 8100:localhost:8100 you@your-server
   ```

   While it is open, <http://localhost:8100> on your computer is the server's Console.
4. Let it [start by itself](#linux).

The server holds your AI sign-in and your conversations. Keep it updated. When you stop using it, delete
it: turning it off may not end the fee.

## Look at it from elsewhere

**Never open port 8099 or 8100 to the internet**, in a router or a cloud firewall. The Console listens only
on its own computer. Put one of these in front of it:

- **From one computer**: the SSH tunnel above.
- **From your phone and your own devices**: a private network such as
  [Tailscale](https://tailscale.com/docs/reference/tailscale-cli/serve).
  `tailscale serve --bg --https=8443 http://127.0.0.1:8100` shows the Console to your own network only, and
  `tailscale serve --https=8443 off` ends it. Do not use `tailscale funnel`, which is public.
- **From anywhere**: a tunnel with a sign-in in front, such as Cloudflare Tunnel with Cloudflare Access.

Steps: [Reach it from your phone](console.md#reach-it-from-your-phone). A passkey belongs to one address, so
register another one for the new address.

## Update, back up, move, stop

- **Update**: stop the Console, run `git pull` and `uv sync --extra console` in its folder, and start it
  again.
- **Back up**: stop the Console and copy its `data` folder and `.env`. Schedules, results and conversations
  are in there, and so are secrets. Keep the copy private.
- **Move to another computer**: do the quick start there, stop the Console on both, and copy `data`. From
  then on start only the new one. With both running, every schedule would run twice.
- **Stop**: pause what you no longer want under **🗓 Schedules**, or stop the Console for good as above.
