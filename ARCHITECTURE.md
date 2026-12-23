# Asocio — application architecture

> Functional specification: [`docs/SPECIFICATION.md`](docs/SPECIFICATION.md)

## 1. Overview

- **One association = one instance**: its own container, its own database, its own subdomain (`<slug>.<domain>`).
- Every instance runs **the same Docker image**; the differences come only from environment variables.
- Instances sit behind a shared reverse proxy (e.g. **Traefik**, which also handles TLS automatically) and use a shared **PostgreSQL** server, with **a separate database and user for each association**.
- The instance with slug `demo` (or with `ASOCIO_DEMO=1`) holds fictional showcase data and never sends anything real.
- Locally, everything runs with `docker compose up`.

```
                     proxy (Traefik, TLS)
           ┌──────────────┬───────────────┬──────────────┐
   demo.<domain>    exemplu.<domain>    …next association
   asocio-demo      asocio-exemplu      asocio-<slug>
   (Django)         (Django)            (Django)
        │               │                    │
 ┌──────▼───────────────▼────────────────────▼──────┐
 │ PostgreSQL: asocio_demo │ asocio_exemplu │ …     │  internal network
 └──────────────────────────────────────────────────┘
```

Hosting scripts (provisioning, updates, backups) are not part of this repository: the image can run under any orchestration, configured through the variables in section 4.

## 2. Stack and why

| Component | Choice | Why |
|---|---|---|
| Language + framework | **Python 3.13 + Django 5.2 LTS** | Secure authentication and passwords, sessions, CSRF, migrations, admin, Romanian localisation out of the box. Security support until April 2028. |
| UI | Server-rendered pages (Django templates), custom CSS from `design/tokens.json`; **HTMX** later | No SPA and no JavaScript build step. Light pages, fast on old phones. |
| App server | **gunicorn** (2 processes × 2 threads) + **whitenoise** for static files | Simple, no nginx inside each container. |
| Database | **PostgreSQL 17**, one shared server, one database per association | Real isolation between associations, per-association backup and restore. |
| Image | `ghcr.io/manuelbajescu/asocio-app` | Published by the "Docker image" workflow on every push to `main` (`latest`, `sha-<commit>`) and on every `v*` tag. |

**Measured memory:** an idle instance ≈ **100 MB** (recommended limit: 512 MB, because the assistant's background process takes up to about 200 MB while it prepares a draft); Postgres ≈ 50–60 MB; Traefik ≈ 20 MB.

## 3. Tenancy model

| Separate per association | Shared |
|---|---|
| The `asocio-<slug>` container | The Docker image |
| The `asocio_<slug>` database + its Postgres user (no access to other databases) | The Postgres server |
| `SECRET_KEY`, database password | The proxy and certificates |
| The uploaded-files volume (`/data/media`) | SMTP and SMS settings |
| The `<slug>.<domain>` subdomain | |

- A bug or data leak in one instance cannot reach another association's data.
- An association can be moved to another server, exported or deleted on its own.
- A user in two associations has two separate accounts.

**Slugs:** lowercase letters, digits and hyphens only, 1–40 characters. `demo` automatically gets demo mode.

## 4. Configuration (environment variables)

| Variable | Default | Purpose |
|---|---|---|
| `SECRET_KEY` | – (required without `DEBUG`) | the instance's Django key |
| `DATABASE_URL` | local SQLite | e.g. `postgres://asocio_<slug>:<password>@db:5432/asocio_<slug>` |
| `ASOCIO_SLUG`, `ASOCIO_NAME` | `local` | the instance's identity |
| `ASOCIO_DOMAIN` | `asocio.ro` | base domain |
| `ASOCIO_BASE_URL` | `https://<slug>.<domain>` | used in links sent by email/SMS |
| `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS` | – | comma-separated lists |
| `ASOCIO_SUPPORT_EMAIL` | – | where "Report a problem" sends reports about the app; empty: users can only write to the president |
| `ASOCIO_VERSION` | `dev`, set in the image | the build, added to problem reports |
| `ASOCIO_DEMO` | `0` | fictional data, nothing is really sent |
| `ASSISTANT_ENABLED` | `1` | the server's switch for the president's assistant (6.8); `0` hides it completely. When on, it still starts off until the president turns it on |
| `ASSISTANT_ENCRYPTION_KEY` | derived from `SECRET_KEY` | encrypts the president's API key; if it (or `SECRET_KEY`) changes, the key must be entered again |
| `ASSISTANT_GATEWAY_URL`, `ASSISTANT_GATEWAY_TOKEN` | – | the server's own service for the assistant (6.8): the president gives no key and only turns it on. Empty: the president connects the association's own key |
| `HOSTING_AGREEMENT_FILE` | – | the data processing agreement between the association and whoever hosts the app (6.9); empty: nothing is shown or asked |
| `DEBUG`, `SECURE_COOKIES`, `LOG_LEVEL` | `0`, `1` without debug, `INFO` | |
| `MEDIA_ROOT` | `/data/media` in the image | uploaded files |
| `ENROLLMENT_LINK_DAYS` | `14` | enrollment link validity |
| `PASSWORD_RESET_LINK_HOURS`, `PASSWORD_RESET_MAX_PER_DAY` | `24`, `3` | password reset link validity; self-service resets per account per 24 hours |
| `LOGIN_MAX_FAILURES_PER_ACCOUNT`, `LOGIN_MAX_FAILURES_PER_IP`, `LOGIN_FAILURE_WINDOW_MINUTES` | `5`, `20`, `15` | login throttling (see "Security hardening") |
| `CONTACT_CHANGE_QUARANTINE_HOURS` | `72` | after someone else changes an active account's contact |
| `SESSION_COOKIE_AGE` | `259200` (3 days) | session length in seconds |
| `SECURE_HSTS_SECONDS`, `CONTENT_SECURITY_POLICY` | 1 year (0 with `DEBUG`), strict policy | security headers |
| `DJANGO_ADMIN_ENABLED` | `0` | `/admin/` exists only when this is on |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_STARTTLS`, `SMTP_SSL` | without `SMTP_HOST`, emails go to the log | |
| `EMAIL_FROM`, `EMAIL_REPLY_TO` | `Asocio <noreply@<domain>>` | |
| `SMS_PROVIDER` and the other `SMS_*` | `console` | see section 8 |

On start, `entrypoint.sh` runs the migrations (skip with `SKIP_MIGRATIONS=1`); the demo instance is repopulated with `python manage.py reset_demo`.

## 5. Repository layout

Domain names in the code are Romanian, mirroring the legal terms of Law 196/2018 (glossary in the [specification](docs/SPECIFICATION.md#14-glossary)).

```
app/                  the Django app (one image for all instances)
  asocio/settings.py  every setting comes from environment variables
  accounts/           users, enrollment links, login by email or phone, sending email/SMS
  asociatie/          association, staircases, apartments, people, ownerships, mandates, consents, audit log
  sedinte/            general assembly and committee meetings: agenda, notice, replies, attendance, quorum, minutes
  registre/           single register of minutes + decisions index, technical book, residents' book, records
  documente/          versioned documents, publishing, notifications, proof of information, paper sheet
  verificare/         identity verification with a one-time code for acknowledgements and votes
  vot/                voting on agenda items: code-verified votes, votes recorded in the room, counting by apartments and shares
  consultari/         consultations: non-binding polls of the owners' opinion, named or anonymous
  probleme/           problem reports: about the app (to the support team) or the building (to the president)
  asistent/           the president's assistant: a conversation with an LLM that looks things up and prepares drafts
  gazduire/           the data processing agreement with the host, accepted by the president
  core/               home page, /healthz, demo reset, styles
  Dockerfile
deploy/local/         database init for local docker compose
docs/SPECIFICATION.md functional specification
brand/, design/       logo, design tokens
docker-compose.yml    complete local environment
```

## 6. Authentication and enrollment

The flow: **the president defines each apartment's contact details, the owner receives an enrollment link and sets a password.**

1. For an apartment, the president enters the name, email and/or phone number (or imports them from CSV).
2. The app creates an **invitation**: a random 256-bit token; only its SHA-256 hash is stored.
3. The link `https://<slug>.<domain>/inrolare/<token>/` goes out by email or SMS. It is valid for **14 days** (`ENROLLMENT_LINK_DAYS`) and **once**.
4. The owner opens the link, sees the association and apartment, and chooses a password (at least 10 characters, checked against common passwords). The account is activated and logged in.
5. From then on they log in with **email or phone number** + password.
6. The first president receives the invitation when the instance is created (`python manage.py invita`).

Link with consent to electronic communication (specification, 6.2): opening the link proves the address or number belongs to the owner, but **is not consent** to receive notices on that channel. After enrollment the owner lands on the profile screen, where consent is given separately, per channel.

### Password reset

For accounts that are already active (enrolled). Same link mechanism as enrollment: a random 256-bit token, only its SHA-256 hash stored (`accounts.ResetareParola`), valid for **24 hours** (`PASSWORD_RESET_LINK_HOURS`) and **once**, at `https://<slug>.<domain>/parola-noua/<token>/`.

- **Self-service**: "Forgot your password?" on the login page (`/parola-uitata/`). The owner enters the email or phone number they log in with; the link goes to that same contact (email, or SMS for a phone number). The answer is the same whether or not an account exists. Each link is a billed message, so self-service requests are capped at **3 per account per 24 hours** (`PASSWORD_RESET_MAX_PER_DAY`). Accounts not yet enrolled get nothing: they need an enrollment link.
- **Sent by the president** from the person's page (email or SMS, to the contact the account logs in with), for owners who can't manage on their own. The president never sees the link (except on the demo instance).
- The current password keeps working until the link is used. A new link cancels the earlier ones. Using it sets the password, logs the owner in and ends their other sessions.
- The message goes out in the account holder's language, through `accounts.notify.trimite`, so it shows up in the sent-messages log (purpose `resetare_parola`). Every step is in the audit log.

### Security hardening

- **Login throttling** (`accounts.limitare`): after 5 failed logins on one account, or 20 from one IP, in 15 minutes, logins pause (HTTP 429) for that account / IP, even with the right password. A successful login clears the account's failures.
- **Contact changes by someone else** (`asociatie.servicii.actualizeaza_contact`): the contact is the account's login and where one-time codes and reset links go, so whoever edits the records could otherwise take over an account and produce "verified" votes or acknowledgements. When the president changes the email or phone of an active account, the person is told on every old contact, and for `CONTACT_CHANGE_QUARANTINE_HOURS` (72) the new contact gets no one-time codes (`verificare.servicii.trimite_cod`) and no password reset links (`Persoana.contact_schimbat_la`).
- **Client IP** (`asociatie.audit.ip_client`, stored in the audit log and the evidence chain): the last `X-Forwarded-For` entry, the one Traefik adds. Earlier entries come from the client.
- **Headers** (`core.middleware.AntetSecuritate`): HSTS, a Content-Security-Policy without inline scripts (templates use `data-confirm`, `data-print`, `data-autosubmit`, `data-back`, handled by `core/js/actiuni.js`), Permissions-Policy.
- **CSV exports** go through `core.csv_sigur`: cells starting with `=`, `+`, `-`, `@` get a leading apostrophe, so spreadsheets don't run them as formulas.

Next steps: optional SMS one-time code at login.

### 6.1 "Association and apartments" module (`asociatie` app)

- **Models**: `Asociatie` (a single row), `Scara` (staircase), `Apartament` (number, floor, rooms, area, undivided share in %), `Persoana` (person: name, contacts set by the president, account after enrollment), `Proprietate` (ownership: person ↔ apartment, with a period: sales stay in the history), `Mandat` (president, committee, auditor, with a period and decision), `AcordComunicare` (consent), `CodConfirmare`, `Eveniment` (audit log), plus `accounts.Mesaj` (log of emails and SMS sent).
- **Roles**: board roles come from active mandates, "owner" from active ownerships. The permission matrix from the specification (4.3) lives in `asociatie/permisiuni.py` (`MATRICE`), a dictionary that can become configurable per association. A new president automatically ends the previous mandate. The president and committee are chosen only from owners; the auditor can come from outside (added straight from the mandate form, with contact details and an enrollment invitation). The committee and auditor see the records without the owners' contact details.
- **Invitations**: from the person's page (email or SMS) or in bulk ("Invite everyone not enrolled"). Resending cancels the old link. An invitation tied to a person never takes over someone else's account (if the email or phone already belongs to another account, enrollment is refused).
- **CSV import**: columns `scara;apartament;etaj;camere;suprafata;cota_parte;prenume;nume;email;telefon;calitate`; all or nothing; re-importing does not duplicate.
- **Consent (specification, 6.2)**: in the app with a 6-digit code sent to that channel (valid 15 minutes, 5 attempts, only the hash stored), or on paper, with the scanned form (PDF/JPG/PNG, max 5 MB) uploaded by the president. The text is versioned (`asociatie/texte.py`); each consent keeps a copy of the exact text. Consents are never deleted, only withdrawn; changing a contact automatically withdraws consent on that channel. Scanned forms are not public: they are served only through the app, with a permission check, and every access is logged.
- **Demo**: the enrollment link and confirmation code are shown on screen, since nothing is really sent.

### 6.2 Identity verification for acknowledgements and votes (`verificare` app)

For "I acknowledge" and for votes, a password login followed by a click is not enough; the app must check that the person confirming is really that person.

- **How**: at the moment of the action, the person receives a **6-digit code** by SMS or email on the contact in the association's records and enters it on the page. The code is valid for 10 minutes, 5 attempts, at most 6 codes per hour; only the hash is stored. The message says exactly what is being confirmed ("I acknowledge «Condominium regulations», version 2"), so the person cannot be tricked into confirming something else.
- **Bound to content**: each verification stores the object (`document:5:v2`) and the SHA-256 fingerprint of the content. If the document changes between the request and the confirmation, the code is refused.
- **Single use**: the module using the verification marks it used in the same transaction as the action (`servicii.foloseste`).
- **Evidence**: date and time, channel, contact, IP, device (user agent), account (or "from the link received"), content fingerprint. Every successful verification gets a sequence number and a hash that includes the previous one: any later change in the database breaks the chain. Check it with `python manage.py verifica_dovezi`.
- **Reuse for voting**: `verificare.flux.pas(request, persoana, scop="vot", obiect="vot:<id>", descriere=..., hash_continut=<hash of the chosen option>)` plus the `verificare/_pas.html` template.
- **Handwritten signature** (optional, per document: `Document.cere_semnatura`): `flux.pas(..., semnatura=True)` adds a drawing pad (`verificare/_semnatura.html` + `static/verificare/semnatura.js`, Pointer Events, no library). The PNG is checked server-side (`verificare/semnatura.py`: size, dimensions, real ink), kept in the session until the code is confirmed, and the code is bound to `SHA-256(content hash:semnatura:SHA-256 of the PNG)`. It is stored as `verificare.Semnatura` (one-to-one with the verification); `verifica_dovezi` also checks each image against its fingerprint. Only the image is kept, no stroke timing or pressure. It is a simple electronic signature under eIDAS, not a qualified one.
- **Meetings** reuse it: `Participant.semnatura_prezenta` (attendance list, `sedinte.servicii.args_prezenta`, content = `Participant.continut_prezenta()`) and `SemnaturaPV` (published minutes, content = `ProcesVerbal.amprenta()`); `servicii.semnatura_valida` re-checks image and content on display.
- The security code is not an association communication, so it does not require the consent in specification 6.2; it uses the contacts set by the president and confirmed at enrollment.
- **Demo**: the code is shown on screen, nothing is really sent.
- **Later (optional)**: passkeys (fingerprint / Face ID) as a second method, on the same model.

### 6.3 "Documents" module (`documente` app)

- `Document` (category, issuer, for owners or board only, acknowledgement required or not, deadline, link to the meeting / agenda item) → `Versiune` (text and/or PDF/image file, SHA-256 fingerprint) → on publishing, `Informare` rows are fixed (one person × one version) → `Notificare` by email / SMS only with written consent, with a personal link `/d/<token>/`.
- Proof levels: sent → delivered → opened → acknowledged (code-verified) or signed paper sheet (recorded by the president / committee, with the scan).
- A published version is never modified; a new version requires a new acknowledgement, and old ones stay in the history.
- Reminders go only to those who have not acknowledged, at most once every 12 hours per person.

### 6.4 "Registers" module (`registre` app)

- **Registers with a legal basis**: the single register of minutes (general assembly + committee, art. 49(5); without the auditor's minutes), with the index of decisions (status: in force / amended / repealed / challenged, with the act that changed it); the technical book of the building (building data, inventory under chapters A–D, event log with continuous numbering); the residents' book (one page per apartment, the standard format from specification 7.1).
- **Internal records** (not legal registers): owners and shares (with history), mandates, proxies (from meetings), correspondence (numbered per year: 12/2026).
- **Nothing is deleted**: every entry, correction, departure, note or status change is an `Operatie` row with the old and new value, the reason, who and when. Operations form a SHA-256 hash chain. `python manage.py verifica_registre` checks the chain and that each entry's current state is exactly what the operations produce (a direct database edit shows up).
- **Published minutes** are never modified; a mistake is fixed with a **correction note** in the register, which also appears on the printed minutes.
- **Correction vs. update**: changing an event's status (open → resolved) or attaching a file is an "update"; any other change is a "correction" and requires a reason.
- **Residents' book**: only the president (all pages, entries, departures, corrections) and the apartment's owner (their page, read only). The committee and auditor have no access. ID series and numbers are masked on screen; every view, ID reveal and export goes into the audit log.
- **Export**: each register has an A4 print page ("Print or save as PDF") with the chain fingerprint at export time; the residents' book prints on landscape A4 pages, one per apartment.
- **Rights**: owners see public extracts (general assembly minutes and decisions, technical book, mandates); the board sees everything; the president and committee write entries (technical book log, correspondence); only the president corrects, adds notes and changes decision status.

### 6.5 "Consultations" module (`consultari` app)

- A **consultation** asks the owners' opinion before a decision ("Do we change the cleaning company?", "Which evening suits you for the general meeting?"). It is **not a vote**: no legal effect, no verification code, not in the registers or the minutes, and every screen and message says so ("Consultativ · fără valoare juridică").
- `Consultare` (topic, background, for all owners or the board only, named or anonymous, when owners see the results, optional deadline) → `Intrebare` (single choice, multiple choice or free text, required or optional) → `Optiune`. Created as a draft by the president or the committee; the auditor sees everything read-only.
- On opening, `Participant` rows are fixed (one per person, like the people convened to a meeting; owners added later join when they open it) and `Notificare` goes out by email / SMS only with written consent, with a personal link `/p/<token>/` that opens the form without logging in. Messages are logged with the purposes `consultare` / `reamintire_consultare`, so they count in "Sent messages". Reminders go only to those who have not answered, at most once every 12 hours per person.
- **One answer per person.** Named: the answer (`Raspuns`) is tied to the participant, the board sees who chose what, and the person can change it until closing. Anonymous: the answer is stored with no link to the person (random UUID keys, no timestamp, free-text answers listed alphabetically); the participant only records *that* they answered, the answer is final, and results are shown to everyone, the board included, only after closing, because watching live totals would reveal who answered what. The audit log records that a person answered, never what.
- Results: per option, count and share of those who answered the question (multiple choice can add up to over 100%); free-text answers are shown to the board only. CSV export for the board (named consultations also get one row per person).
- It closes manually or automatically at the deadline (end of the chosen day), checked whenever a consultation page or the dashboard is opened.

### 6.6 Problem reports (`probleme` app)

- "Report a problem" is in the menu (and in the header on phones) for every signed-in user. The reporter first chooses what it is about:
  - **the app** → the support team: one email to `ASOCIO_SUPPORT_EMAIL`, with the screenshot attached and Reply-To set to the reporter. It is not written to the sent-messages log, which is the association's bill;
  - **the building** → the president: an email (purpose `sesizare`) plus the "Reports received" page, where they mark it solved. The content never leaves the instance.
- The president only reports about the app. Without `ASOCIO_SUPPORT_EMAIL`, only building reports are offered.
- **Context added automatically**: name and contact, role, app version, browser and the page the user came from: path only, without the query string and with personal link tokens masked (`servicii.pagina_sigura`). The form lists what is sent.
- **Screenshot**: optional, PNG / JPG / WebP up to 5 MB, checked by content. Only the reporter (and the president, for building reports) can open it. At most 10 reports per user in 24 hours.
- **Hosting console**: reports about the app can also be collected on the server, without a URL: `manage.py statistici` has the count (`probleme_noi`), `manage.py probleme urmatoarea` prints the oldest one as JSON and `manage.py probleme preluata <cod>` marks it as taken. The status set in the console comes back the same way (`manage.py probleme stare <cod> <status>`) and shows under "My reports". A failed email therefore doesn't lose a report. The demo instance hands over nothing, because its password is public.

### 6.7 Interface language (Romanian and English)

- Django i18n with Romanian as the source language and default (`LANGUAGE_CODE = "ro"`); English lives in `app/locale/en/` (`.po` and the compiled `.mo`, both committed).
- **Which language a page uses**: a signed-in user's choice from their profile (`User.limba`, `POST /profil/limba/`); if they never chose, the association's default (`Asociatie.limba_implicita`, set by the president on the association page); before signing in, the language cookie set by the RO/EN switcher (`/i18n/setlang/`), otherwise the browser's `Accept-Language`, otherwise Romanian. `core.middleware.LimbaUtilizator` applies this after authentication and keeps the cookie in sync.
- **Messages to people** (notices, reminders, document notifications, one-time codes) are written in the recipient's language (`core.limba.pentru_persoana`); invitations use the association's default, because the person has no account yet. SMS stay without diacritics. Pages opened from a personal link (`/c/<token>/`, `/d/<token>/`, `/p/<token>/`) start in the recipient's language unless the visitor already picked one.
- **What always stays Romanian**: official documents and their printouts (notice, signed notice list, minutes, acknowledgement sheet, registers, residents' register pages — `core.limba.romana`), generated minutes text, frozen vote results, register entries and the audit log, which are stored data. The consent text a person agrees to is stored in Romanian; English users also see an informative translation next to it.

### 6.8 The president's assistant (`asistent` app)

A conversation in a window over any page. The president writes, or shows in a photo, what they need; the assistant looks things up in the app, recommends what could come next and prepares **drafts**; the president checks, decides and saves. Off until the president turns it on; nobody else sees it (`configureaza_asistent`, `foloseste_asistent`).

- **Conversation** (`discutie.py`, `Discutie`, `Mesaj`): a message starts `manage.py asistent_raspunde`, which talks to the model for at most 10 steps and exits; the window asks for news until the answer is there. The history is append-only, because the provider ties the model's reasoning to the exact conversation; when the model, the account, the instructions or the tools change, the reasoning is left out and the texts stay. What the president does in the app (saved or gave up a draft) is added as a fact. A new conversation starts on request or after 12 hours.
- **Tools** (`unelte.py`): four read-only lookups (`situatie.py`: the association at a glance, one meeting, people, a search in past decisions and documents) and one draft tool per task, with that task's own fields, cleaning and review page. There is no tool that saves, convenes, publishes, sends, votes, signs or deletes.
- **Recommendations** carry a reason and the page they come from. The first ones shown when the window opens are computed by the app (`situatie.semnale`), so opening it costs nothing.

- **Tasks** (`asistent/sarcini/`, one class each): new meeting, minutes, decision, document, poll, records update, owner import, correspondence, technical-book event. A task says what the model is asked, cleans the answer, finds what the president must check and saves through the app's own forms and services. A new task = a class in the `SARCINI` registry; if it is a form, it needs no page of its own.
- **Free request** (`sarcini/dirijare.py`), outside a conversation: a first, short request picks the task (or the closed meeting it is about); the second prepares the draft. The buttons next to the app's forms ("Cu asistentul") go straight to a task.
- **It cannot act.** The tools only read or make a `Ciorna`, kept apart from the records; answers follow a fixed schema and links come from a fixed list. So text in a photo that tries to give instructions can at most produce a wrong draft or a wrong answer. A draft changed from the conversation while its page is open can't be saved from the old page (`versiune`). Meetings, documents and polls are saved as the app's own drafts; convening, publishing and opening stay on their pages.
- **Minutes and decisions**: only for a closed meeting with unpublished minutes. The notice, attendance, quorum, agenda and counted votes come from the app and can't be changed by the draft. A proposal rejected by the app's vote can't become a decision; without a vote in the app, the president must write the recorded vote. Minutes edited by hand are replaced only after an explicit tick.
- **Records**: units and people are matched in the app, never by the model. Each change shows the old and the new value and is saved only if ticked. The contact of someone with an account is refused here, because it is their login (it goes through the person's page and its waiting period).
- **What the president must check** (on the server at every step): values the model marked as unclear, several possible matches, contacts that belong to someone else, apartments that already have another owner, invalid values. Saving is refused while any is open. The owner import goes through the CSV import's own code (`asociatie.servicii.importa_randuri`): it sends no invitations and never changes existing people or filled-in apartment details.
- **What leaves the app**: the president's messages and photos and what the lookups return: meetings, agendas, the secretary's notes, decisions, document titles, consultations, counts and deadlines. Owners' names, apartments, roles, phones and e-mails only when the request is about particular people. Never the attendance list, individual votes, codes, passwords or the residents' book.
- **The server's own service** (`ASSISTANT_GATEWAY_URL`, `ASSISTANT_GATEWAY_TOKEN`): a server that hosts several associations can keep one provider account. The app then talks to that address with the instance's token instead of a key; the service adds the key, picks the model, counts and limits. It has to speak the provider's `POST /v1/messages` (streaming) and answer `GET /v1/asocio/stare` with `{"model", "limita", "folosit", "cont"}`: the model's name, the monthly limit and use in dollars, and an opaque id that changes with the provider account. The president accepts the data note and the cost when turning it on; a change of president turns it off.
- **API key** (without the service): asked for together with the president's password and tested before it is saved (a model lookup: no data, no cost). Stored encrypted (`asistent/criptare.py`; the secret is in the environment, not in the database), never shown again except for its last 4 characters. When the mandate of the president who gave it ends, the key is deleted and the assistant turns off (`asistent/signals.py`).
- **Background work without a permanent worker**: a new draft asked for outside a conversation starts `manage.py asistent_lucreaza`, which prepares the waiting drafts one at a time and exits. The page reloads until the draft is ready. A draft whose process died becomes "failed", with a retry button. The key test also runs in a short process, so the provider's SDK (about 70 MB) is never loaded in the web processes.
- **Photos**: JPG, PNG, WebP or HEIC, at most 6 of 15 MB. Before anything is sent or shown they are turned upright, resized and re-encoded without metadata (location, phone model). Deleted after saving, when the draft is given up, or after 7 days; conversations and unfinished drafts after 30 (`servicii.curata`, called from the home page; also `manage.py asistent_curata`).
- **Monthly limit** (without the service, which keeps its own): the most a request can cost is reserved before it is sent, and what is left of the limit caps the answer's length; afterwards the reservation is replaced by the estimate from the reported tokens (`Consum`, prices in `asistent/furnizori.py`).
- **Provider**: Anthropic (`furnizori.Anthropic`): "Accurate" = Claude Opus 5.6, "Economical" = Claude Sonnet 5.6. Server-side fallback is on: if a safety filter declines by mistake, Anthropic retries on another of its models. Another provider = a class with the same methods. Without the service, the container needs outbound access to `api.anthropic.com`.
- **Audit log**: settings, key changes, each request and each save; never the key, the messages or the photos' content. The application log gets only error types and request ids.
- **Demo**: a prepared conversation and a fictional example with a ready answer for each task. No key can be entered, nothing can be uploaded and nothing is sent.

### 6.9 The agreement with the host (`gazduire` app)

When someone else hosts the app for the association, the GDPR (art. 28) asks for a data processing agreement between them. The text belongs to the server, not to this repository: `HOSTING_AGREEMENT_FILE` points to an HTML file that starts with a small header. Without it (an association hosting its own app) nothing is shown.

```
---
versiune: "1"
data: 2026-12-23
---
<h2>1. …</h2>
```

- **First acceptance**: the president is taken to `/acord-date/` until they accept (`gazduire.middleware`); the association's data, their own account, the guides and problem reports stay open, and a form already being sent is never interrupted. Nobody else is stopped; every signed-in user can read the agreement from the association page.
- **A new version** (another `versiune` in the header) is announced to the president on every page and blocks nothing: the accepted version stays in force until the new one is accepted. Acceptance is per version number, so a changed text needs a new number. The file is read again when it changes, without a restart.
- **What is kept** (`Acceptare`, never changed or deleted): version, date, the exact text and its SHA-256, the president's name, the association's identification data at that moment, time and IP address; plus an audit-log entry. The agreement is the association's, so a new president isn't asked again. The form carries the text's hash: if the text changed since the page was opened, it must be read again.
- A text that still contains `[de completat` ("to fill in") is treated as missing. The demo shows the agreement but doesn't ask for it.
- `manage.py statistici` has the accepted version and the time, never who accepted.
- Only plain formatting from the file is shown (headings, paragraphs, lists, tables, bold); anything else is dropped (`templatetags/acord.py`). The text stays in Romanian.

## 7. Email (SMTP)

Configured with the `SMTP_*` variables and `EMAIL_FROM` / `EMAIL_REPLY_TO`, usually shared by all instances. Port 587 with STARTTLS or 465 with `SMTP_SSL=1`. Without `SMTP_HOST`, emails are only written to the container log (handy locally). For deliverability, the sender domain needs **SPF, DKIM and DMARC**.

## 8. SMS (third-party provider)

The code has a simple interface (`accounts/sms.py`: `send(phone, text) → message_id`); the provider is chosen with `SMS_PROVIDER`, so **switching providers is only a configuration change** (and a container restart):

| `SMS_PROVIDER` | Variables | Notes |
|---|---|---|
| `console` | – | writes to the log; default, and always on demo |
| `bird` | `SMS_API_KEY` (`bk_eu1_…`; the region comes from the key), `SMS_SENDER`, optional `SMS_BIRD_PROFILE` | API v1 `POST https://eu1.platform.bird.com/v1/sms/messages`, `Authorization: Bearer` |
| `smslink` | `SMS_API_USER` (Connection ID), `SMS_API_KEY` (connection password), `SMS_SENDER_SMSLINK=1` only with an activated sender | HTTP SMS Gateway `https://secure.smslink.ro/sms/gateway/communicate/` |

Every message sent (and any provider error) is kept in `accounts.Mesaj`, visible on the person's page.

**Sent-messages log** (`/mesaje/`, president only): monthly totals for email, SMS and SMS segments, broken down by type (notice, reminder, document notification, invitation, verification codes), monthly history, the message list with filters and CSV export. Every send goes through `accounts.notify.trimite`, which measures the text: SMS go out without diacritics (GSM 7-bit, 160 characters / 153 per segment; with diacritics it would be UCS-2, 70 / 67) and the segment count, the unit providers bill, is stored. Failed messages are listed separately and excluded from totals; simulated ones (demo, `console` provider) are included and flagged. One-time codes never reach the log (the subject is hidden).

Whatever the provider: Romanian operators filter SMS containing links from unregistered senders. Enrollment and notice links contain the instance's domain, so **the sender name and domain must be registered** with the chosen provider before launch.

Variables: `SMS_PROVIDER`, `SMS_SENDER`, `SMS_API_USER`, `SMS_API_KEY`, `SMS_BIRD_PROFILE`, `SMS_SENDER_SMSLINK`. Another provider = a new class in `accounts/sms.py` with the same interface.

## 9. Local testing

```bash
docker compose up --build
```

| Address | What |
|---|---|
| http://exemplu.asocio.localhost | an empty instance |
| http://demo.asocio.localhost | the demo instance |

Useful commands:
```bash
docker compose exec demo python manage.py reset_demo
docker compose exec exemplu python manage.py invita --email ana@exemplu.ro --apartament 12
docker compose logs -f exemplu      # emails and SMS show up here when SMTP / SMS are not configured
```

`*.localhost` addresses work directly in Chrome, Firefox and Edge. If your browser can't resolve them, add to `/etc/hosts`: `127.0.0.1 exemplu.asocio.localhost demo.asocio.localhost`. If port 80 is taken: `HTTP_PORT=8080 docker compose up`.

Without Docker, just the app: `cd app && pip install -r requirements.txt && DEBUG=1 python manage.py migrate && DEBUG=1 python manage.py runserver`.

Checking the evidence chains: `python manage.py verifica_dovezi` and `python manage.py verifica_registre`.
