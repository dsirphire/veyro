# Pre Dispatch — HTML desktop v0.9

Private source repository. Python shipment engine from v0.8, new local HTML/CSS/JS interface, encrypted storage, signed master publishing, and offline scans. No website hosting required. The app does not send customer contact details to operators.

## Windows installation

1. Close older Pre Dispatch instances. Back up `%LOCALAPPDATA%\Pre Dispatch` to a secure location (contains encrypted profiles and records; do not publish it).
2. Install Python 3.12 x64 on the admin/build PC and ensure `python` works. Install Microsoft Edge WebView2 Evergreen Runtime if absent (free). Run `Install Dependencies.bat` once, then `Run.bat`.
3. The app uses the existing `%LOCALAPPDATA%\Pre Dispatch\account.enc`, `master.enc`, `history`, `outbox`, and `inbox` paths. Existing v0.8 passwords/enrollment keys are reused; do not create a new admin if an existing account exists. Backup before migration. Never run two copies using the same profile simultaneously.
4. On a new admin PC select Create admin, enter a password of at least 12 characters. Import the ORIGINAL Shiprocket CSV (product SKU/name/quantity and Channel Created At required; the old nine-column TXT is insufficient).
5. Users: create enrollment in Users, give the encrypted `.enroll` file and its password separately, through secure channels. On the operator PC choose Import user enrollment. Import the encrypted master manually or sync it from the authorized Drive folder. Operators can use the scanner offline once enrolled and loaded. Data Manager is available for offline import/sync setup; no admin reports are exposed to operators.

## Google Drive setup (current implementation: Drive for desktop)

Use the free Google Drive for desktop client and distinct authorized Google accounts. Do not use a public link. Use a dedicated business Drive account rather than a personal account; sharing may expose the account identity outside this app.

Create a private folder with a fixed filename:

```
Pre Dispatch/
  master.enc
  events/
    admin/
    operator01/
    operator02/
```

Master folder: admin has write permission, users only read access. Each user's own event subfolder should be shared separately with write access; admin must be able to read every event folder. Do not give operators edit access to the master folder. On each Windows PC select the actual locally mounted/synced folder path in Data Manager (paths may differ), and the separately writable events folder. If a shared folder isn't visible in Drive for desktop, add a shortcut to My Drive and select its actual path. Mark the master folder/file available offline if desired; the app independently saves its own encrypted local copy. Cloud upload/download completion depends on Drive for desktop, not the local app's transfer status.

The app checks for updates every two minutes when open. It validates the Ed25519 admin signature and AES-GCM authentication before accepting the master. Older versions are rejected. It keeps a local copy and writes independent signed scan event files, not a shared SQLite file. An unavailable network does not prevent local checks. The admin must eventually open the app and synchronize to see new remote pending records. If Google Drive fails, use Export/Import encrypted master and events via USB. This version does **not** implement direct Drive OAuth API or Google login inside the application.

## Weekly master update via PowerShell

Close Pre Dispatch on the admin PC (publisher and GUI must not edit the same local profile concurrently). Open PowerShell in the project folder. Example:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\Publish-Master.ps1 -Csv "C:\Users\YOURNAME\Downloads\report.csv" -DriveFolder "G:\My Drive\Pre Dispatch"
```

Replace both paths with actual paths. The script calls `publisher.py` and prompts for your existing admin password without displaying it. It reads the original CSV, retains needed columns and product details, merges the existing shipment history and users, compresses, signs and encrypts the master, and writes `master.enc` to the selected Drive folder. No plaintext intermediary is written. It also updates the admin local encrypted master. The first import needs a created admin account; don't use a new password/key every week. Reopen the app after successful publish. Use the same existing admin profile each week. Ensure the previous Drive sync completed before publishing; do not use concurrent admin publishers. `-ExecutionPolicy Bypass` applies only to this PowerShell invocation.

Alternatively use Import original CSV inside the Admin app and then Sync now. For fresh replacement labels, import a recent partial export containing all required columns; weekly data cannot know changes since the last report.

## Daily operations

- Barcode scanner should behave as a keyboard and send Enter. Scan sequentially; the app records every accepted scan automatically, shows expected items and quantity, both ages, expiry, and alert. No packing confirmation clicks required. A label scan cannot prove physical product contents.
- Validity defaults to five elapsed days, using local Windows time. Validity can be changed by admin. Orders without assigned AWB create Generate Label; expired active labels create Change Label. Existing delivery/pickup/transit blocks or holds shipment. Unknown/ambiguous records are held for review.
- Pending labels are derived from signed scan history and current shipment family. Repeat scans do not create duplicate worklist entries. Copy actionable IDs or export filtered CSV. New master import resolves pending work when a related shipment has pickup/transit/delivered evidence. Resolved display is reconstructed from stored scan history/current master rather than a separate immutable resolution ledger. RTO handling remains conservative.
- Analytics counts first available pickup/shipped/delivery event per original order family, with date filters and daily averages. Current in-transit is a snapshot; exact daily historical transit cannot be reconstructed from a weekly export.
- Existing safety policy holds otherwise valid shipments if data is older than seven days, product lines are ambiguous, or offline authorization is older than 30 days. Correct Windows clock is required. No immediate cross-PC duplicate locking or offline account revocation is possible with file sync. Latest courier status requires fresh source data.

## Private GitHub repository

Create an EMPTY private repository named `pre-dispatch` (do not initialize README, gitignore, or license). In PowerShell, from the extracted source folder:

```powershell
git init
git add .
git status --short
git commit -m "Pre Dispatch v0.9 HTML desktop"
git branch -M main
git remote add origin https://github.com/YOUR-USERNAME/pre-dispatch.git
git push -u origin main
```

Check staged files before commit. Never commit customer data, `master.enc`, `.enroll`, keys, credentials, or local account/profile backups. `.gitignore` excludes common data types but cannot identify every sensitive file. Git authentication is performed by Git/GitHub, not by this application.

## Windows build

Run `Build Windows EXE.bat` on Windows. Copy **entire** `dist\Pre Dispatch` folder to user PCs, not only the EXE. Users need WebView2 runtime but not Python. GitHub Actions workflow (`Actions > Windows build > Run workflow`) can build and upload a private artifact within your account's applicable free usage quota. No GitHub connection required for daily scanning.

## Project layout

- `app.py`: desktop shell / JS-to-Python API
- `storage.py`: login, signed encrypted storage, data merge, event persistence, Drive folder sync
- `core.py`: existing CSV parser, shipment rules, product data, reconciliation, analytics and crypto primitives
- `publisher.py`: command-line signed master publisher
- `ui/index.html`, `ui/style.css`, `ui/app.js`: local UI, styles, interactions
- `scripts/Publish-Master.ps1`: Windows master publishing wrapper
- `tests/`: existing core and offline integration tests
- `.github/workflows/windows.yml`: optional Windows packaging workflow

## Verification and limitations

Run `python -m unittest discover -s tests -v`. Python backend tests cover core and two-profile offline/sync workflow using local test folders, not the real Google Drive cloud. The existing encryption is AES-256-GCM plus Ed25519 signatures, with password-encrypted profiles and an in-memory SQLite index. It is not SQLCipher, device-bound DPAPI or independently audited security. Authorized users with the shared data key can decrypt data; offline revocation and deletion cannot be guaranteed. Device-level enrollment enforcement, password reset, direct OAuth API, Tazzo multi-store, immutable resolution ledger and advanced historical transit tracking are not implemented. Windows WebView2, real scanner, EXE and actual Drive sync require local acceptance tests before production. Full 369 MB original CSV is not available here for timing verification. No live data or credentials are included in this repository.
