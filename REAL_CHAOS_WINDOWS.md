# Local real-chaos controller on Windows

## Shared configuration and host launcher

Keep the shared settings in the project-root `.env`. Compose reads that file
when run from the project root; the host monitor/controller loads the same
shared settings into its process environment before importing the event store,
healer, or other configuration consumers. Existing process environment values
take precedence. The host's existing `database/.env` loading remains responsible
for `DATABASE_URL`; the root loader does not import that variable.

## Runtime startup (not validation)

> **WARNING — RUNTIME STARTUP, NOT STATIC VALIDATION**
> - This command starts the host monitor.
> - It may start the local controller, depending on configuration.
> - Automatic chaos must remain disabled.
> - Keep `REAL_CHAOS_ENABLED=0`, `AUTO_CHAOS_ENABLED=0`, and `BREAK_ENABLED=0`.
> - Do not execute this command during static validation.

Only when deliberately starting the host monitor from PowerShell, use:

```powershell
Set-Location 'D:\NAACI Marketplace\naaci-markets'
python .\monitor\monitor.py
```

## Static configuration validation

The following command validates Compose configuration only; it does not start
services. Run it from the project root to explicitly use the root `.env`:

```powershell
docker compose --env-file .env -f backend\docker-compose.yml config
```

Do not print or commit the `.env` contents. The root file is the shared source
for `SECRET_KEY`, `INTERNAL_EVENT_TOKEN`, `CHAOS_OPERATOR_EMAILS`,
`CHAOS_CONTROLLER_ENABLED`, `CHAOS_CONTROLLER_BIND_ADDRESS`,
`CHAOS_CONTROLLER_ALLOWED_CIDR`, `CHAOS_CONTROLLER_PORT`,
`REAL_CHAOS_ENABLED`, and `AUTO_CHAOS_ENABLED`. Compose passes the Gateway
settings from that source into its environment. Keep
`REAL_CHAOS_ENABLED=0` until the manual-test prerequisites below are verified,
keep `AUTO_CHAOS_ENABLED=0`, and leave `BREAK_ENABLED` pinned to `0` in Compose.

The host controller is disabled unless all of these are explicitly configured:

- `CHAOS_CONTROLLER_ENABLED=1`
- `CHAOS_CONTROLLER_BIND_ADDRESS=192.168.29.125`
- `CHAOS_CONTROLLER_ALLOWED_CIDR=192.168.29.125/32`
- `INTERNAL_EVENT_TOKEN` set to the same secret used by the API Gateway; it must contain at least 32 bytes

## Verified controller networking

- Controller bind address: `192.168.29.125`
- Controller port: `8765`
- Gateway destination: `http://192.168.29.125:8765`
- Allowed peer CIDR: `192.168.29.125/32`
- Docker Compose project identity: `backend`

Gateway-to-Windows connectivity was verified using a temporary Windows listener
on port `8765`; Windows observed the peer as `192.168.29.125`. The tested
`host.docker.internal` route failed with “Network is unreachable”; the Gateway
must use the direct Windows address above. The observed peer address is also
the Windows Wi-Fi address, so it is not a unique Gateway identity. Keep
`INTERNAL_EVENT_TOKEN` authentication mandatory; the peer allowlist does not
replace it.

The controller listens only on `CHAOS_CONTROLLER_BIND_ADDRESS` and
`CHAOS_CONTROLLER_PORT` (default `8765`). Do not use `0.0.0.0`, a loopback
address, a public address, or a wider peer CIDR. The process must be able to
bind the configured address on the Windows host.

## Windows Defender Firewall

The temporary-listener test verified connectivity; it did not establish that a
new firewall rule is needed. Do not add or broaden a rule without evidence that
the existing firewall blocks the controller. If a rule is required, scope it
to TCP port `8765`, local address `192.168.29.125`, peer `192.168.29.125/32`,
and a verified interface/profile. Keep the Windows inbound default policy set
to block unsolicited inbound traffic. Remove or narrow any rule that allows
this port from broader networks or public profiles. Do not expose the port
through router port-forwarding, VPN rules, or public firewall profiles.

The controller does not mount or expose the Docker socket. It accepts only the
authenticated, allowlisted service request and executes the fixed Compose
operation in the `backend` project.

The Gateway returns `202 crash_accepted` before the delayed controller worker attempts termination. Acceptance is not proof that the crash occurred; check later `crash_started`, `crash_succeeded`, or `crash_failed` events. The default Gateway-target delay is three seconds (minimum two), which allows the Gateway to relay the acceptance response but cannot guarantee the browser received it before the Gateway is terminated. Crash lifecycle events include the operation ID in their detail; the dashboard displays that ID for correlation, but there is no separate operation-status endpoint.

Keep `REAL_CHAOS_ENABLED=0` until the controller bind, peer allowlist,
mandatory token authentication, Gateway destination, firewall scope, and
authorized operator prerequisites are verified. Only a separately approved
manual test may set `REAL_CHAOS_ENABLED=1`; `BREAK_ENABLED` must remain `0`,
`CHAOS_OPERATOR_EMAILS` must contain an authorized account, and the Gateway
requires a valid operator JWT. Keep `AUTO_CHAOS_ENABLED=0`. The host controller
continues to require the matching `INTERNAL_EVENT_TOKEN`.
