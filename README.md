# Swaybridge
Server at ~/swaybridge on arch-server. Desktop runs the verified relay from memory.
Use systemctl --user status, restart, stop or start with swaybridge.service on the server and swaybridge-relay.service on the desktop.
Inspect journalctl --user -u swaybridge on server and python ~/swaybridge/bridge.py status. Last contact advances every 25 seconds. Check ssh -oBatchMode=yes arch-server true and tailscale status if stale.
Server user lingering is enabled. To disable autostart use systemctl --user disable --now with the respective unit on each machine. Disabling lingering affects all user services.
Keep .env mode 600. Back up source before editing on the server. Run python test.py. After editing relay.py review changes and update the pinned sha256sum in swaybridge-relay.service. Back up and replace the desktop unit in ~/.config/systemd/user, verify with systemd-analyze --user verify, run systemctl --user daemon-reload and restart the affected service.
Desktop buffering is volatile. Initial SSH failure retries every 15 seconds and misses events until connected. Server SQLite retries persist. Identical notifications within 1.5 seconds may merge. Telegram may duplicate a delivery after an ambiguous network failure.
