# Services on Windows

- **Restart:** `Restart-Service <name>`. Sonarr, Radarr and Prowlarr come as `<App>.exe`, with no window, and `<App>.Console.exe`, with one. Start the first where nobody watches, and look for both when you search for a process.
- **Servy** runs a plain program as a service; `servy-cli show` lists the ones it manages, while `servy-cli status` answers for any Windows service. It also has desktop apps and a PowerShell module around the same command. Install only its command line, elevated: `winget install aelassas.Servy --override "/VERYSILENT /NORESTART /SUPPRESSMSGBOXES /SP- /TYPE=custom /COMPONENTS=install_cli"`. Its health check sees that the process lives, not that the app answers, and `--maxRestartAttempts=0` means without limit.
- **Check one:** `uv run scripts/verify_service.py <service> <port>`, with the address as a third argument when the app is bound to one.

## A port that Windows reserved

An app that cannot take its port at some boots, though nothing listens there, may have a port in a range that Windows hands out to others. `netsh int ipv4 show excludedportrange protocol=tcp` lists those ranges. The way out is an exclusion of its own for the port, in `ipv4` and `ipv6`. Bazarr's 6767 has needed one. Stop the app first: while it holds the port, adding the exclusion fails with "being used by another process".

This and an install need an elevated window, which the `ps-wizard` skill prepares.
