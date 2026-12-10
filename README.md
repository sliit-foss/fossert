<br/>

<p align="center">
  <img src="frontend/public/branding/fossert-logo.png" width="420" alt="FOSSert logo"/>
</p>

<br/>

<p align="center">
  <a aria-label="SLIIT FOSS logo" href="https://sliitfoss.org">
    <img src="https://img.shields.io/badge/Made_by_the_SLIIT_FOSS_Community-blue">
  </a>
  <a aria-label="License" href="https://github.com/sliit-foss/fossert/blob/main/LICENSE">
    <img alt="" src="https://img.shields.io/badge/License-MIT-yellow.svg">
  </a>
  <a aria-label="CI" href="https://github.com/sliit-foss/fossert/actions/workflows/ci.yml">
    <img alt="" src="https://github.com/sliit-foss/fossert/actions/workflows/ci.yml/badge.svg">
  </a>
</p>

<br/>

# FOSSert

The SLIIT FOSS Community certificate issuer. It generates personalised PDF certificates, sends them through Gmail SMTP and lets anyone verify a certificate by its ID.

Originally written by [Nipun Pramodya Jayasinghe](https://github.com/IT22202468). See [Credits](#credits).

---

## Overview

FOSSert provides a five-step workflow for importing participants, designing certificates, generating personalized PDFs, composing messages, and monitoring delivery. Named sessions keep participant lists, certificate settings, email templates, generated files, and delivery history separate.

Certificate work does not send email. Delivery begins only after an operator explicitly confirms a bulk send.

## Features

- **Public Certificate Verification Portal**: Search and verify official SLIIT FOSS certificates by unique Certificate ID (`/verify` or `?code=FOSS-...`). Displays recipient name, event name, issue date, certified authenticity badge, interactive high-resolution preview, and PDF download.
- **Unique Certificate IDs**: Every participant is issued a permanent, cryptographically random Certificate ID (e.g. `FOSS-2026-7B05-DF09`), rendered along the bottom edge of each generated PDF with smart light/dark contrast luminance matching.
- **Admin Authentication**: Session management, CSV imports, certificate generation and sending require an admin login. The password is hashed with PBKDF2-HMAC-SHA256, the session is kept in an HttpOnly cookie and login attempts are rate-limited. The public verification portal needs no login. There is no default account: the admin is created from `SUPERUSER_USERNAME` and `SUPERUSER_PASSWORD`.
- **SLIIT FOSS Community Identity**: Official Black (`#09090b`), White (`#ffffff`), and Red (`#dc2626`/`#ef4444`) branding with SLIIT FOSS Community logos.
- Create uniquely named sessions with backend-generated IDs and isolated data.
- Import CSV participant lists, map columns, validate names and email syntax, detect duplicates, and edit or exclude rows.
- Upload JPG or PNG certificate templates and position a draggable, resizable participant-name area.
- Use the included Bitstream Vera Sans default or upload a licensed TTF/OTF font, including Citadel Script, per session.
- Adjust font size, minimum size, vertical offset, and long-name auto-fit with an immediate full-resolution preview.
- Generate personalized PDF certificates in a batch with live progress updates.
- Search participants to preview and download individual certificates or download current certificates as a ZIP archive.
- Regenerate certificates for valid participants—including previously `SENT` participants—without resending email or changing delivery status.
- Preserve versioned certificate files and historical delivery-attempt attachment references.
- Edit the email sender, subject, and plain-text body with `{name}` and `{certificate_id}` personalization placeholders.
- Send PDF attachments through Gmail SMTP with App Password authentication and verified sender aliases.
- Monitor `PENDING`, `SENDING`, `SENT`, `FAILED`, and `UNCERTAIN` states in real time.
- Pause and resume delivery, retry definite failures, and reconcile uncertain outcomes without automatic duplicate sends.
- Export a CSV delivery report containing Certificate IDs, recipient status, and attempt information.

Certificate regeneration only creates a newer certificate artifact. It never automatically sends email, resets delivery states, or makes a previously sent participant eligible for the normal bulk-send queue.

## Screenshots

Application screenshots are not currently included in the repository.

<!-- Add sanitized screenshots here after placing them in docs/screenshots/. -->

## Tech Stack

| Area | Technology |
|---|---|
| Frontend | React 19, TypeScript 5.8, Vite 6, Material UI 7 |
| Backend | FastAPI, Pydantic, Uvicorn |
| Persistence | MongoDB (PyMongo); uploaded designs, fonts and generated PDFs on disk under `DATA_DIR` |
| Certificates | Pillow, ReportLab |
| Live updates | Server-sent events (SSE) |
| Email | Gmail SMTP with STARTTLS and App Password authentication |
| Testing | pytest, Vitest, Testing Library |

## Getting Started

### Prerequisites

- Python 3.12 or later
- Node.js 20, 22 or later and npm
- MongoDB 7, either local or a MongoDB Atlas cluster
- A JPG or PNG certificate template
- A Gmail account with 2-Step Verification and an App Password only when email delivery is needed

A custom font is optional. FOSSert uses Bitstream Vera Sans from ReportLab by default. Only upload fonts and certificate artwork you are permitted to use.

### Install

Run these commands from the repository root:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[test]'

cp .env.example .env

cd frontend
npm ci
cd ..
```

### Start the application

Set `MONGODB_URI` and `SUPERUSER_PASSWORD` in `.env`, then start the backend and the frontend in separate terminals:

```bash
.venv/bin/python -m uvicorn app.main:app \
  --app-dir backend --reload --host 127.0.0.1 --port 8000
```

```bash
cd frontend
npm run dev -- --host 127.0.0.1
```

Open the verification portal at <http://127.0.0.1:5173> and the admin view at <http://127.0.0.1:5173/?admin>. FastAPI documentation is available at <http://127.0.0.1:8000/docs>.

MongoDB indexes and the admin account are created automatically when the backend starts. Uploaded designs, fonts and generated PDFs are stored under `./data` by default.

To run the backend and a private MongoDB with Docker instead:

```bash
SUPERUSER_PASSWORD='a-long-random-password' docker compose up --build
```

## Environment Configuration

Copy [`.env.example`](.env.example) to `.env`. The example file contains every supported setting and safe local defaults. `.env` is ignored by Git and must not be committed.

Certificate import, preview, generation, and download work without SMTP credentials. Sending email requires:

| Variable | Purpose |
|---|---|
| `SMTP_USERNAME` | Gmail account that owns the App Password |
| `SMTP_APP_PASSWORD` | Google-generated App Password |
| `SMTP_SENDER_EMAIL` | Primary address used in the `From` header |

Other supported settings are:

| Variable | Default | Purpose |
|---|---:|---|
| `APP_HOST` | `127.0.0.1` | Application host setting |
| `APP_PORT` | `8000` | Backend port setting |
| `FRONTEND_ORIGIN` | `http://localhost:5173` | Origin of the admin UI. Use the `https://` address in production |
| `MONGODB_URI` | `mongodb://localhost:27017` | MongoDB connection string |
| `MONGODB_DB_NAME` | `certloop` | Database name |
| `SUPERUSER_USERNAME` | `admin` | Admin username |
| `SUPERUSER_PASSWORD` | Empty | Admin password, at least 12 characters. No admin exists until it is set |
| `AUTH_SESSION_HOURS` | `72` | Admin session lifetime |
| `DATA_DIR` | `./data` | Upload and generated-file directory |
| `MAX_UPLOAD_MB` | `25` | Maximum accepted upload size |
| `DELIVERY_CONCURRENCY` | `1` | Sequential delivery worker count |
| `MAX_EMAILS_PER_DAY` | Disabled | Optional rolling 24-hour application cap |
| `EMAIL_SEND_DELAY_SECONDS` | `5` | Initial delay between submissions |
| `MIN_EMAIL_SEND_DELAY_SECONDS` | `5` | Minimum adaptive delay |
| `MAX_EMAIL_SEND_DELAY_SECONDS` | `120` | Maximum adaptive delay |
| `HEALTHY_SENDS_BEFORE_SPEEDUP` | `5` | Successful sends before reducing delay |
| `SMTP_HOST` | `smtp.gmail.com` | SMTP server |
| `SMTP_PORT` | `587` | STARTTLS SMTP port |
| `SMTP_ALLOWED_ALIASES` | Empty | Comma-separated verified Gmail aliases |
| `SMTP_TIMEOUT_SECONDS` | `30` | Connection and command timeout |
| `SMTP_DATA_TIMEOUT_SECONDS` | `300` | Attachment submission timeout |
| `SMTP_CONNECTION_REUSE` | `true` | Reuse an SMTP connection when possible |
| `SMTP_MAX_MESSAGES_PER_CONNECTION` | `25` | Reconnect after this many messages |
| `SMTP_WORKERS` | `1` | Enforced sequential SMTP worker count |

### Gmail App Password

1. Enable 2-Step Verification for the Gmail account.
2. Create an App Password in the Google Account security settings.
3. Add the Gmail address and generated App Password to `.env`.
4. Set `SMTP_SENDER_EMAIL` to that account or to a verified Gmail “Send mail as” alias listed in `SMTP_ALLOWED_ALIASES`.
5. Restart the backend after changing `.env`.

Do not use a normal Gmail password. SMTP acceptance confirms that the provider accepted the submission; it does not guarantee inbox placement or that the recipient read the message.

## How to Use

1. **Import Participants** — Create or select a session, upload a CSV, map the name and email columns when needed, then review and correct invalid or duplicate rows.
2. **Template & Font** — Upload a certificate background, keep the default font or select a custom font, then position and style the participant name.
3. **Generate & Preview** — Generate certificates, monitor progress, search participants, preview or download individual PDFs, and regenerate outdated certificates when needed.
4. **Configure Email** — Select the SMTP sender and edit the subject and plain-text body. Use `{name}` to insert each participant's saved name.
5. **Send Certificates** — Review readiness, enter the required confirmation, start delivery, and monitor or export the results.

A sanitized CSV example is available at [`frontend/public/samples/participants.csv`](frontend/public/samples/participants.csv).

## Deployment notes

- **Files are not in the database.** MongoDB holds the records; the uploaded designs, fonts and generated PDFs live under `DATA_DIR`. Put `DATA_DIR` on a persistent volume or a mounted storage bucket, and keep the original design and font files, because certificates can only be regenerated from them.
- **Background work needs CPU after the request returns.** Generation and sending run in background threads, so run a single instance that stays up while a batch is in progress.
- **Same origin.** Serve the frontend and `/api` from the same origin; the admin session cookie is `SameSite=Strict`.
- See the [deployment checklist](SECURITY.md#deployment-checklist) before exposing an instance to the internet.

### Google Cloud Run

The image serves the frontend and the API from one origin, so a single Cloud Run service runs the whole app. It needs a Cloud Storage bucket for `DATA_DIR`, the secrets in Secret Manager and a service account that can read both.

```bash
gcloud run deploy fossert --source . --region REGION \
  --service-account RUNTIME_SERVICE_ACCOUNT --allow-unauthenticated \
  --execution-environment gen2 \
  --add-volume 'name=data,type=cloud-storage,bucket=BUCKET,mount-options=uid=10001;gid=10001' \
  --add-volume-mount volume=data,mount-path=/app/data \
  --set-secrets MONGODB_URI=MONGODB_SECRET:latest,SUPERUSER_PASSWORD=ADMIN_SECRET:latest,SMTP_APP_PASSWORD=SMTP_SECRET:latest \
  --set-env-vars '^|^MONGODB_DB_NAME=DATABASE|SMTP_USERNAME=SENDER|SMTP_SENDER_EMAIL=SENDER|FRONTEND_ORIGIN=https://SITE_ADDRESS|FORWARDED_ALLOW_IPS=169.254.0.0/16' \
  --no-cpu-throttling --max-instances 1 --memory 1Gi --timeout 3600
```

- `--no-cpu-throttling` keeps CPU available for generation and sending after a request returns.
- `--max-instances 1` is required: the delivery queue and the login limit live in one process.
- The instance can scale to zero when idle. Keep the admin page open while a batch is sending; its live connection keeps the instance running.
- The MongoDB Atlas network access list must allow Cloud Run's outgoing addresses.
- `FORWARDED_ALLOW_IPS=169.254.0.0/16` trusts Cloud Run's internal proxy so the login limit sees each visitor's real address.
- Give the runtime service account `roles/storage.objectUser` on the bucket and wait a minute before the first deploy; the mount fails until the permission has taken effect.
- For a custom domain, deploy to a region that supports Cloud Run domain mappings, such as `asia-southeast1`.

## Contributing

Contributions are welcome:

1. Create a focused branch.
2. Make the change without committing `.env`, participant data, uploaded assets, generated certificates, or credentials.
3. Run the checks:

   ```bash
   source .venv/bin/activate
   python -m pytest

   cd frontend
   npm test
   npm run build
   ```

4. Open a pull request describing the change and how you verified it.

Tests must use fake SMTP clients and must never send real email. Keep copyrighted fonts, certificate templates, participant lists, and production delivery records out of pull requests.

## Commit messages

- We follow conventional commits as in other SLIIT FOSS repositories. More information can be found in the official [documentation](https://www.conventionalcommits.org/en/v1.0.0-beta.4/#examples)
- Supported prefixes are `Feat`, `Fix`, `Patch`, `Chore`, `Build`, `Debug`, `Refactor`, `Revert`, `CI`, `Perf`, `Style`, `Test`, `Docs` and `WIP`, for example `Fix: reject expired admin sessions`

## Security

Please report vulnerabilities privately as described in [SECURITY.md](SECURITY.md).

## Credits

FOSSert was designed and written by **Nipun Pramodya Jayasinghe** ([@IT22202468](https://github.com/IT22202468)). This repository continues his work from [IT22202468/FOSSert](https://github.com/IT22202468/FOSSert) with its full history; see [his commits](https://github.com/IT22202468/FOSSert/commits?author=IT22202468).

It is maintained by the [SLIIT FOSS Community](https://sliitfoss.org).

## License

Released under the [MIT License](LICENSE), copyright Nipun Pramodya Jayasinghe. The included Bitstream Vera font is supplied through ReportLab under its own font license; uploaded fonts and templates remain subject to their respective licenses.
