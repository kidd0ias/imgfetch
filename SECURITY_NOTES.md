# Security notes for imgfetch v1.1 development

The current development branch adds these defensive checks:

- Only HTTP and HTTPS URLs on ports 80/443 are accepted.
- URL credentials, localhost names, literal non-public IP addresses, and DNS answers containing non-public IP addresses are rejected.
- Redirect destinations are revalidated and redirect chains are capped.
- Proxy environment variables are disabled for backend HTTP clients.
- A server that ignores `Range` and responds with HTTP 200 is rejected; imgfetch will not silently download the whole ROM.
- ZIP archive size, central-directory size, and entry count are bounded and malformed directory structures are rejected.
- Extracted partition identifiers and download paths are constrained; temporary storage uses restrictive directory permissions.
- Payload manifest, per-image, per-operation, and operation-count limits are enforced.
- Payload operation hashes and the final partition image hash (when present in the manifest) are verified.

## Deployment caveats still to address before a public v1.1 release

- DNS validation is performed before each request, but the current implementation does not pin the validated DNS answer to the actual TCP connection. A sophisticated DNS-rebinding attack remains a residual SSRF risk. A pinned resolver/transport or strict outbound network policy is required for stronger protection.
- Capacity reservations and job state are process-local. A multi-worker or multi-instance deployment needs shared coordination (for example Redis) and shared/ephemeral storage semantics.
- Background jobs, progress streaming/polling, cancellation, retry, and the richer extraction report are the next implementation stage; the existing extraction endpoint is still synchronous in this first hardening slice.
- Apply per-IP/API rate limits and request timeouts at the deployment edge before opening the service broadly.
