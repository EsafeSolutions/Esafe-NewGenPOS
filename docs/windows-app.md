# EsafePOS for Windows

The Windows application is a Rust/Tauri desktop client for an **existing EsafePOS installation on ERPNext**. Its local connection screen saves site addresses and opens the actual `/pos` interface in a persistent WebView2 window. The browser POS and desktop POS use the same server APIs and ERPNext records; there is no parallel invoice or stock database to reconcile between two backends.

The locally built Windows x64 installer is `artifacts/windows-app/EsafePOS_0.1.0_x64-setup.exe` (288.31 MiB, includes the offline WebView2 runtime installer). Its SHA-256 is recorded alongside it in `SHA256SUMS.txt`. This build is unsigned; Windows signing and an online desktop update service are not configured. Generated installers are excluded from Git; use the source/CI build for reproduction.

![Windows, browser and ERPNext architecture](screenshots/windows-app/architecture-diagram.png)

```mermaid
flowchart TB
    Launcher[Windows connection screen\nBundled Vue UI + Rust]
    Profiles[(Local SQLite\nConnection names and HTTPS origins)]
    Windows[Windows POS window\nExisting full /pos interface]
    Browser[Browser POS\nExisting /pos interface]
    Cache[(Per-site WebView2 storage\nIndexedDB sale queue + cached shell)]
    API[Same-origin HTTPS\nEsafePOS / Frappe APIs]
    ERP[(ERPNext business database\nInvoices, customers, stock, payments)]
    Launcher --- Profiles
    Launcher -->|Open a saved site| Windows
    Windows <-->|Supported offline workflows| Cache
    Windows <-->|Authenticated requests / queued retries| API
    Browser <-->|Authenticated requests| API
    API <--> ERP
```

## What is implemented

- A Windows installer and desktop connection screen, using the POS blue/teal design language and existing icon component.
- Save/rename multiple HTTPS ERPNext sites in local SQLite; each normalized origin gets a deterministic, separate WebView2 data directory. Site addresses cannot be changed in place, preventing accidental reuse of another site's offline data. Saving the same site again renames the same connection.
- A bounded, read-only connection test validates the site's existing public POS asset manifest. It does **not** claim that the user is authenticated, the ERPNext database is healthy, or the shop can post an invoice. Actual sign-in and permissions are checked by the real POS.
- Open `/pos` directly, preserving its normal ERPNext login redirect, cookies, CSRF handling, user permissions, outlet selection, API calls, existing offline workflows and update consent. Reopening an already-open site focuses that window instead of creating a second cashier instance.
- Same-site document/customer-display popups, using their opener's WebView2 environment. Cross-origin top-level navigation and popups are refused. Remote POS windows cannot call native profile/update commands; native commands also check the caller window and local origin explicitly.
- Separate POS and desktop update instructions. Optional signed desktop updates can be enabled at build time; installation requires all POS/document/display windows to be closed, checks the offered version again, and verifies downloaded artifacts using Tauri's updater. No Git checkout, compiler or repository credentials are needed on a till.

All current POS screens are supplied by the configured server, rather than copied into a reduced desktop implementation. This preserves business behaviour and permits the web and desktop to receive the same server deployments. It does not mean every browser/device feature has already been qualified on WebView2: physical printers, popup printing, customer displays and any integrations need the staging checks below.

## Offline behaviour and databases

| Storage | Contents | Authority |
|---|---|---|
| Local `desktop.sqlite3` | Connection ID, name, canonical HTTPS site URL, update timestamp | Desktop connection preferences only; no passwords, tokens or sale amounts |
| Per-site WebView2 profile | Cookies, localStorage, IndexedDB, service-worker caches and printing identity | Device-local session and existing POS offline state |
| ERPNext database | Business records posted through existing EsafePOS APIs | Server-authoritative stock, accounting and shared balances |

On Windows these files live under the current user's application-local data directory for `lk.esafe.pos.desktop`, with browser profiles in `sites/<site-hash>/`. They are outside the installed program directory. The launcher never clears them and provides no destructive connection deletion button. Database creation is additive (`connections`, schema version 1); no ERPNext DocType or migration is introduced.

Initial sign-in, outlet setup and offline cache preparation require connectivity. Before relying on an outage, open the POS, choose the correct register, prepare its full cache using the existing **Send & sync** flow, and confirm the POS cache indicator. A failed launcher connection test does not block **Open POS**. The service worker can then serve the prepared shell and supported offline operations use the existing IndexedDB queue. Existing offline switches, validation, refund restrictions and queue scope remain in effect.

The existing server submission identifiers prevent successful retries from posting the same operation twice. Rejected operations remain visible for review. Other tills receive changes through their existing refresh/sync mechanisms; disconnected stock and balance snapshots can be stale. This is not instantaneous database replication.

This edition is **not** the standalone product discussed in the design conversation: it does not add offline-first purchasing, local ERPNext accounting, new offline login, a SQLite sales engine, a shared LAN server, Android packaging or ERPNext-independent operation. Those require separate business-engine and synchronization work. Browser and Android-browser users continue to use the existing web POS.

## Install and connect

1. Build or obtain the trusted Windows x64 setup executable. The NSIS installer is per-user and includes the WebView2 offline installer, so installation does not need to download the runtime. Building the installer does need network access for that runtime and NSIS tooling.
2. Install and open **EsafePOS**. Enter a connection name and the HTTPS root address of the ERPNext site with EsafePOS installed. A pasted `/pos` or `/login` link is normalized to the site root.
3. Optionally **Test connection**, then **Save connection** and **Open POS**.
4. Sign in on your own ERPNext login screen and choose your existing POS Profile/register. No API secret is entered or stored in the desktop connection manager.
5. Pair Esafe Printer Manager for this new WebView2 device identity through the existing Printing workspace. A browser's previous printer pairing does not automatically transfer.

Use a valid trusted TLS certificate. Plain HTTP, embedded credentials, subdirectory-hosted sites and cross-origin SSO redirects are not supported by this first desktop release. Same-origin ERPNext login works normally. Do not erase WebView2 profiles or uninstall/remove application data while there are pending offline transactions. Before moving to a different site address, upload pending work from the old origin.

The development installer is unsigned unless the release pipeline is configured with a Windows signing certificate. Tauri update signatures and Windows Authenticode signing are separate. Do not describe an unsigned development build as production-qualified.

## Build and verification

Prerequisites: Windows x64, Node.js/npm, stable Rust MSVC, Visual Studio C++ Build Tools and Windows SDK. WebView2 is needed to run the development app. Use the locked npm and Cargo dependencies.

```powershell
cd desktop
npm ci
npm run build
cargo test --locked --manifest-path src-tauri/Cargo.toml
npm run desktop:dev
# Production executable and per-user setup installer:
npm run desktop:build -- -- --locked
```

The setup executable is generated under `desktop/src-tauri/target/release/bundle/nsis/`. The UI can be previewed with `npm run dev`, but native buttons deliberately remain disabled outside the installed app. No fake connection or sale data is shipped.

`npm run test:browser` uses the repository's existing Playwright installation and Chrome, or `PLAYWRIGHT_MODULE` / `CHROME_PATH` overrides. It tests the real Vue interface against controlled native-command fixtures: save/rename, immutable site, connection failures, opening cached POS despite a failed probe, update consent/errors and mobile overflow. Screenshots are in `docs/screenshots/windows-app/`. Rust tests exercise URL policy, canonical site identity, navigation restrictions and SQLite persistence/isolation. Tests do not submit live invoices.

`npm run test:native` exercises the compiled **debug** application over WebView2's debugging endpoint, using a fresh `.tmp/desktop-native-*` profile. Build it first with `npm run desktop:build -- --debug --no-bundle -- --locked`. Optionally set `DESKTOP_TEST_SITE` to an authorized test site's HTTPS address to check the public asset manifest, open its actual ERPNext login and verify remote native-command denial. This test does not sign in or submit transactions. The test data-directory override is disabled in optimized release builds.

Verified on 2026-12-08: four native Rust tests passed; the desktop/mobile Vue workflow checks passed at 1440px and 390px; the actual Windows executable passed real IPC, SQLite save/restart, immutable-site validation and a read-only live-site manifest/login check. The remote login page was denied access to native connection commands; same-origin display/document popups opened and cross-origin popups were refused. The optimized release executable also passed a read-only startup/IPC check, and NSIS packaging completed with the offline runtime. Desktop, mobile, architecture and actual WebView2 launcher screenshots were visually inspected for readable text, matching POS colours/icons, panel alignment and overflow. Native testing caught and fixed startup with an unconfigured updater; UI testing caught and fixed a boolean disabled-state issue. Live authenticated sales, offline reboot/sync, installation on a separate clean Windows machine and physical hardware remain unverified.

For a live site, verify: login and permissions, open/register/sale/return, customer and price changes across browser/desktop, offline reload/reboot and queue upload without duplication, refused transaction recovery, printer approval/receipts/labels/PDFs, popup customer display, profile isolation, cached restart after closing the app, and upgrading with pending offline records preserved. An actual site URL/account and printer hardware are needed for this qualification.

## Updates and cloud deployment

The existing Frappe/ERPNext deployment hosts `/pos`, its assets, authentication, APIs and business database. No additional cloud database or POS backend is required for this connected edition. Deploy server features and regenerated POS assets together as usual. Shop devices make outbound HTTPS requests; do not expose the ERPNext database to tills.

POS updates use the existing **Updates & versions** consent flow; the Windows app does not force a page reload during a sale. The desktop launcher is a separate versioned binary. Installing a newer setup executable preserves application data; test this across schema-changing releases before distribution.

To enable the in-app desktop updater, build with both `ESAFEPOS_UPDATER_URL` (an HTTPS static Tauri update manifest) and `ESAFEPOS_UPDATER_PUBLIC_KEY` (the actual public key text). Sign release artifacts with `TAURI_SIGNING_PRIVATE_KEY` and set `bundle.createUpdaterArtifacts=true` through a release configuration. Publish the manifest, installer and `.sig` at the configured endpoint. Keep the private key in CI secrets, never in the repo or on tills. A build without endpoint/key clearly offers manual installer updates instead.

The provided GitHub workflow builds/tests and uploads a Windows installer artifact; it does not deploy ERPNext or publish a public release. Configure the trusted update host, signing and release publication before enabling fleet updates. See [Tauri's updater documentation](https://v2.tauri.app/plugin/updater/) and [Windows installer documentation](https://v2.tauri.app/distribute/windows-installer/).
