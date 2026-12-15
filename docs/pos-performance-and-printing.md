# POS speed and printing — v8.0.0

## Applied in the POS

- Timeouts show **Server slow**, and HTTP 429 responses show **Server busy**. The till still queues eligible work safely; these messages do not claim the internet connection has disappeared. API deadlines cover response-body reads too.
- Recovery checks run after 2, 5 and 10 seconds, then 30 seconds and at most once per minute. Server `Retry-After` takes precedence. Recovery is shared across callers, verifies the signed-in user and reloads the outlet before uploading its queue. Focus, wake/visibility and network restoration can trigger recovery sooner. A cached bootstrap now gets the same 12-second deadline as a fresh bootstrap, rather than declaring a slow site unavailable after four seconds.
- Receipt rendering starts alongside drawer opening. The existing permission check, durable intent and native submitted/completed confirmation still gate receipt dispatch. Drawer-first confirmation does not wait for the ERP audit upload; receipt-first compatibility still updates its linked receipt audit before authorizing a pulse. A failed/uncertain pulse still pauses automatic receipt dispatch.
- Automatic native output already in preparation continues for its completed sale when the cashier finishes or starts another sale. Browser dialogs are not opened after leaving the receipt. Duplicate originals and pulses remain protected by keys, Web Locks and server authorization.
- Manager recovery continues on a 30-second maintenance tick after its initial three reconnect attempts, and on focus/visibility/network restoration. Explicit disconnect and revoked/missing approval stop automatic connection attempts. Connection recovery never replays print or drawer commands.
- Pending print status uploads are marked in the local journal and retried in the background or on recovery. Already reported historical jobs are not uploaded on every connection. Keep site data to preserve unresolved job evidence.
- Receipt image embedding reuses up to 16 images for five minutes and gives each download a five-second deadline. Hidden images are omitted. Designer receipts retain their current PDF geometry and language rendering.
- Receipt progress is a small non-blocking status with reduced-motion support. Shadows distinguish cards, controls, cart and dialogs in light/dark themes without new entrance animations, blur filters or artificial waits.

## Enable the existing faster thermal output

In **Printing → Printers → Receipt output**, test **ESC/POS raw** on the exact assigned thermal queue, then save the outlet defaults. It avoids browser image/PDF rendering, but still requires server receipt rendering and authorization. Keep one copy unless additional copies are required.

Raw encoding, logos, barcode commands, cutter support and Sinhala/Tamil must be checked on the actual printer. Retain the designer safe-PDF route where those scripts/layouts need it. This release does not silently change existing outlet output settings or switch printers/formats after uncertain acceptance. Offline native printing remains disabled; offline receipts use the established explicit/browser route.

## Separate Esafe Print Manager improvements

The native manager source and installer are outside this repository. These are implementation recommendations for that project, not changes shipped by this POS release:

1. Keep the authenticated local connection alive, detect stale sockets with heartbeat deadlines, and restart/rebind the listener after resume. Reuse the last successful port first, followed by bounded discovery across the supported ports. Continue respecting local TLS trust, exact-origin approval and protocol compatibility.
2. Persist the idempotency key and accepted job before acknowledging acceptance. Return that acknowledgement promptly; render and spool in background workers. Acknowledgement must not be presented as confirmed paper or drawer output.
3. Use a lightweight raw path for validated five-byte drawer pulses. Schedule eligible pulses ahead of pending render work where ordering permits; never interleave commands into an active printer stream or repeat an uncertain pulse. Preserve the POS drawer-before-receipt sequence and its authorization.
4. Cache printer discovery and capabilities; invalidate on Windows printer/driver changes and explicit refresh. Avoid enumerating every installed queue on every print.
5. Push ordered job-status events with resync support. Retain job IDs and idempotency evidence through restarts so a lost response can be reconciled without producing another copy.
6. Expose timings for accepted, render-start/end, spool-start/end, queue depth and errors, alongside manager/SDK/protocol versions. Log identifiers, sizes and durations instead of receipt contents or keys. Use those timings to distinguish rendering, Windows spooler, driver and physical-device delays.

## Workstation and deployment verification

Deploy the rebuilt assets and app together using the normal release process. Existing native certificate, browser local-network permission, exact-site approval and printer grants are still required. A TLS/permission/driver failure is not fixed by changing an animation.

On one staging till, measure checkout-save to pulse submission, receipt-preparation duration, intent-authorization duration, native acceptance, Windows submission and actual paper/drawer response. Compare the same short and long receipts with raw versus safe PDF, cold versus warm manager and an empty versus busy queue. Repeat after manager restart, sleep/wake, server throttling and a temporary network outage. Check multiple copies, reprints and lost acknowledgements without duplicate originals or pulses. Select the output with correct physical results and lower measured latency.

Automated browser/SDK fixtures validate software behavior; they do not measure a real shop server, Windows spooler or attached printer.
