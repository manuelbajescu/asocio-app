# Asocio — functional specification

> Vision, scope, roles, modules, registers, entities, MVP.
> Version 0.4 · 8 December 2026 · status: working draft
>
> Asocio targets Romanian homeowners' associations (*asociații de proprietari*) governed by **Law no. 196/2018**. Romanian legal terms are given in italics where the English word would be ambiguous. The app's interface is in Romanian today; English is planned.

**Your association. Everyone's voice.** (*Asociația ta. Vocea fiecăruia.*)

---

## 1. Vision

The app is a **governance tool for homeowners' associations**: the relationship between the **president, the executive committee, the owners and the auditor**, together with the association's activities, meetings, documents and official registers.

We are not just digitising the president's paperwork. We are building a system through which **owners actually take part in running their association**, even when they cannot attend meetings in person, and every step leaves a verifiable trace in the association's registers.

### Principles

1. **Governance, not accounting.** The app handles decisions, meetings, documents and registers, not fees and payments.
2. **Participation is the core module**, not a side feature.
3. **Absence is not silence.** An absent owner must be able to be informed, give an opinion and take part in the applicable legal procedures.
4. **Everything is traceable.** Notifications, acknowledgements, votes, minutes and register entries all have an audit log.
5. **The law comes before convenience.** Where a legal rule is unclear, the option is configurable and flagged.
6. **Simple for every age.** Mobile-first, plain language, and a paper alternative always available.

---

## 2. Scope and non-scope

### In scope
- Roles and relationships: president – executive committee – owners – auditor.
- Association activities (tasks, initiatives, reports to the board).
- General assembly and executive committee meetings.
- Association documents and proof that owners were informed.
- Official registers and records (single register of minutes, technical book of the building, residents' book, etc.).
- Voting and owner consultations.

### Explicitly out of scope
- **Maintenance fees, payment lists, invoicing, collections, online payments.**
- Accounting, repair/working funds as financial records, payroll.
- Meter readings and cost allocation.

Other apps (and property management companies) cover these. At most, the app can **store financial documents** (e.g. the auditor's report, the budget put to the vote) as documents, not as accounting data.

---

## 3. The problem

| Problem | Effect today |
|---|---|
| Low meeting attendance | No quorum, meetings are rescheduled, decisions are delayed |
| Votes are hard to collect | The president goes door to door with signature sheets |
| It is hard to prove owners were informed | Notices on the board with no proof; decisions challenged for lack of information |
| Registers are on paper, incomplete or lost | History is lost when the board changes; inspections and disputes become hard to handle |
| The board is opaque to owners | Owners don't know what the committee does; the auditor has no easy access to documents |

---

## 4. Roles, relationships and permissions

### 4.1 Roles

| Role | Responsibility in the association |
|---|---|
| **President** | Represents the association, convenes and chairs meetings, carries out decisions, keeps the registers |
| **Executive committee** | Governing body between assemblies; decides within its mandate, prepares documents for the assembly |
| **Auditor / audit committee** (*cenzor*) | Checks the board's activity; read access to documents and registers; reports to the assembly |
| **Owner** | Member of the association: takes part, votes, stays informed, raises issues |
| **Authorised representative** | Attends / votes on behalf of an owner under a written proxy |
| **Administrator** (optional) | Limited access to the documents that concern them; no vote |
| **Resident / tenant** (optional) | Receives general announcements; no vote |
| **Platform admin** | Technical support and onboarding |

A user can hold several roles (e.g. owner + committee member) and belong to several associations. Mandates have **start and end dates**, so the board's history stays correct.

**Who can hold a role:** the **president** and **executive committee members** are elected **from among the owners**. The **auditor** can be an owner or a **person from outside the association** (e.g. a chartered accountant); they then get an account with auditor access but none of an owner's rights (no vote in the general assembly).

### 4.2 Relationships

```
                 General assembly (all owners)
                 │ elects, mandates, approves
     ┌───────────┼─────────────────────┐
     ▼           ▼                     ▼
 President ◄─► Executive committee   Auditor
     │ leads, executes                │ checks the board
     │                                │ reports to the assembly
     ▼                                ▼
 Owners ◄──── information, votes, reports ────┘
```

### 4.3 Permission matrix (MVP)

| Action | President | Committee | Auditor | Owner |
|---|:-:|:-:|:-:|:-:|
| Create / convene a general assembly | ✓ | proposes | – | – |
| Create a committee meeting | ✓ | ✓ | – | – |
| Edit the agenda | ✓ | ✓ (draft) | – | proposes an item |
| Publish documents to owners | ✓ | ✓ | – | – |
| See all association documents | ✓ | ✓ | ✓ | published ones only |
| Vote in the general assembly | as owner | as owner | as owner | ✓ |
| Vote in the committee | ✓ | ✓ | – | – |
| Draft / sign minutes | ✓ | ✓ | signs / remarks | – |
| Write to registers | ✓ | ✓ (where applicable) | – | – |
| See registers | ✓ | ✓ | ✓ | public extracts |
| Attach the auditor's report | – | – | ✓ | – |
| Manage owners and roles | ✓ | – | – | – |
| Give / withdraw consent to electronic communication | – | – | – | ✓ (for themselves) |
| Record consent given on paper | ✓ | – | – | – |
| See consent status | ✓ | ✓ | ✓ | own consent only |
| Send a report / proposal | ✓ | ✓ | ✓ | ✓ |
| See the residents' book (full page, including ID documents) | ✓ | – | – | own apartment's page only |
| See the audit log | ✓ | ✓ | ✓ | own actions only |
| Report a problem (app or building) | app only | ✓ | ✓ | ✓ |
| See and solve reports about the building | ✓ | – | – | own reports only |
| Configure and use the assistant (drafts only) | ✓ | – | – | – |
| Create / open / close a consultation | ✓ | ✓ | – | – |
| Answer a consultation | as owner | as owner | if asked (board-only consultations) | ✓ |
| See who answered what (named consultations) | ✓ | ✓ | ✓ | own answer only |

Exact permissions (e.g. what the committee may decide without the assembly) depend on the law and the association's statute; they are **configurable per association**.

---

## 5. Core module: digital participation and decision-making

Three separate flows, linked by the same meeting / decision / document, all ending up in the registers.

```
            ┌─────────────────────────┐
            │  Meeting / Consultation │
            └───────────┬─────────────┘
       ┌────────────────┼──────────────────┐
       ▼                ▼                  ▼
  A. Attendance     B. Voting         C. Information
       └────────────────┼──────────────────┘
                        ▼
     Minutes + Decisions → Registers + Audit log
```

### 5.A Attendance
1. The owner receives the notice (flow C) on the channels in section 6.1.
2. Confirms attendance: **in person / online / sending a representative / not attending**.
3. For a representative: uploads or signs the proxy.
4. Check-in in person (QR or ticked by the secretary) or online.
5. **Quorum computed in real time** (by headcount and/or ownership shares, as configured).
6. The attendance list is attached to the minutes automatically.

### 5.B Voting
- Voting in the meeting (in person or online), per agenda item.
- Voting through a representative.
- Written vote of absentees, where the law allows (see section 10).
- **Advisory** consultation / poll, visibly marked "no legal effect": one or more questions (single choice, multiple choice, free text), named or anonymous at the creator's choice, answered from the app or the personal email / SMS link without a verification code; not entered in the registers.
- Each item has its configured majority type; the result is computed automatically; the vote is frozen at closing.

### 5.C Information and acknowledgement
Proof levels: **sent → delivered → opened → "I acknowledge" (*Am luat la cunoștință*) → signed**.
For people without the app: a **paper acknowledgement sheet** with signatures, scanned back into the system.

**Handwritten signature on screen.** Per document, the board can also ask for a signature (*cere semnătura olografă*):
the owner draws it with a finger, stylus or mouse in a box on the page, then confirms with the one-time code.
The PNG's SHA-256 is folded into the hash the code is bound to (`SHA-256(version fingerprint:semnatura:image hash)`),
so the signature is covered by the verification hash chain and any later replacement shows up in `verifica_dovezi`
and on the proof page. Signatures given in the app are printed in the signature column of the paper sheet.
Only the image is kept (no stroke timing or pressure, so no biometric data). Legally it is a **simple electronic
signature** under eIDAS (Reg. (EU) 910/2014, art. 3(10) and 25(1)): admissible as evidence, but not equivalent to a
handwritten signature the way a qualified one is (see L8). Acts that need a qualified or wet signature keep the paper sheet.
The same signature (pad + one-time code) is used for the **attendance list** (present in person or online, signed on
the board's device at check-in or on the owner's own phone; representatives sign on paper; attendance is locked once
signed) and for the **minutes**: after publication, each board member (president, executive committee, auditor) can
sign the minutes; the code is bound to the fingerprint of the published text, decisions and auditor's notes plus the image.
Applies to notices, pre-meeting documents, minutes, decisions, regulations and important announcements.

---

## 6. Meetings module

Types: **general assembly** (ordinary / extraordinary) and **executive committee meeting**.

1. The president (or the committee, where applicable) creates the meeting: type, date, time, place, online link if the procedure allows.
2. Adds the **agenda**: items with description, attached documents, majority type. Owners can propose items.
3. Publishes the **notice**: notice on the building's board (*afiș la avizier*) and the signed notice list (*tabel nominal convocator*), plus email and/or SMS (see 6.1); the legal notice period is checked automatically.
4. Owners confirm attendance and read the documents, with questions / comments per item.
5. Absentees give their opinion and, where allowed, their vote.
6. The meeting: check-in, quorum, voting per item, secretary's notes.
7. No quorum: a new notice is proposed according to the configured rule.
8. After the meeting: draft **minutes** generated from the data → review → signing → publication of **minutes and decisions**.
9. The minutes are **recorded automatically in the single register of minutes** (art. 49(5)); general assembly decisions (*hotărâri*) and committee decisions (*decizii*) also appear in a separate index generated from that register.
10. Post-meeting information with acknowledgement and computation of the challenge period.

---

### 6.1 Notice channels

Notices go out **by email and/or SMS**, on top of the legal basis, which remains the **notice on the board** and the **signed notice list** (art. 47(4), art. 57(k)).

| Channel | Proof kept |
|---|---|
| Email | sent, delivered, opened, "I acknowledge" |
| SMS | sent, delivered (operator delivery report), link opened |
| Notice on the board | date posted and a photo of the notice |
| Signed notice list | scanned signatures, or confirmation in the app |

Each owner chooses their channels and confirms their contact details.

**Legal status (8 Dec 2026):** the current text of Law 196/2018 only requires the notice on the board and the signed notice list (or registered letter). Bill **PL-x 346/2024** (Senate L230/2024) would allow notices "by any other legally accepted means of communication, including electronic", at least 10 days ahead, and electronic communication of decisions. The bill was still before the Chamber of Deputies and not published in the Official Gazette; it would apply at the earliest to assemblies in spring 2027. It does not mention SMS, does not create legally binding electronic voting and does not explicitly require the owner's written consent. **Until it is published, email and SMS are additional channels; the board notice and the signed list remain mandatory.** The app keeps the evidence anyway: delivery log, photographed notice, signed list.

### 6.2 Written consent to electronic communication

Internal procedure, applied whatever the final form of the law: an owner receives notices and decisions by email or SMS **only if they gave written consent for that channel**.

1. **Collection.** Consent is given separately per channel (email, SMS), either in the app (tick + confirmation with a code sent to that email or number) or on a signed paper form scanned by the president.
2. **Content.** Contact details, chosen channels, the consent text (version), date and time, mode (app / paper), who recorded it.
3. **Retention.** Consent is kept as an association document, with all versions; every change goes into the audit log.
4. **Withdrawal.** The owner can withdraw consent at any time, per channel, from their profile or in writing. Withdrawal applies from the next communication.
5. **No consent.** The owner is notified only by the board notice and the signed notice list (or registered letter). The app flags them separately in the notice list.
6. **Contact change.** A new email or number must be confirmed again before use.

## 7. Registers module

The association's registers, kept digitally, with continuous numbering, impossible to delete (only corrections with history), exportable to PDF for printing and archiving.

| Name in the app | Basis in Law 196/2018 | Contents | Fed from |
|---|---|---|---|
| **Single register of minutes** (*registrul unic de procese-verbale*) | art. 49(5), art. 55(4) | Minutes of the general assembly and the executive committee, in one continuous numbering. The auditor's minutes are not included for now | Meetings module |
| **General assembly and committee decisions** (index) | art. 49, art. 55(4) | Index generated from the single register: number, status (in force / amended / repealed / challenged) | Single register |
| **Technical book of the building** (*cartea tehnică a construcției*) | art. 8, art. 57(j); event log: art. 37(5) | Building data, interventions, works on common parts, authorised changes to apartments | Activities + documents |
| **Residents' book** (*cartea de imobil*) | art. 57(i) ("according to the legislation in force") | People living in the building, one page per apartment, following the standard form (see 7.1) | Entries made by the president |
| **Owners and undivided shares** | undivided share: art. 2(l); not a register named by law | Units, owners, shares, ownership change history | Owners records |
| **Correspondence** | "correspondence": art. 55(2); not a register named by law | Number, date, sender / recipient | Documents module |
| **Mandates** | not a register named by law | President, committee, auditor: who, from when, until when, by which decision | Roles |
| **Proxies** | written and signed proxy: art. 49(3); not a register named by law | Proxies for meetings | Attendance flow |

### 7.1 Residents' book

The format follows the standard printed form in use today: **one page per apartment** ("APARTMENT no. …"), one entry per row.

| Column on the form | Field in the app |
|---|---|
| Surname and first name (in capitals) | `nume`, `prenume`, shown in capitals |
| ID document: series, number | `act_tip` (ID card, passport etc.), `act_serie`, `act_numar` |
| Date of moving in and type of address (domicile or residence) | `data_mutare`, `fel_adresa` (domicile / residence) |
| Person's domicile (as on the ID document) | `domiciliu_act` |
| Date of moving out | `data_plecare` (the person stays recorded, never deleted) |

The printed form refers to Law 677/2001, which has been repealed. In the app the notice reads: personal data processed under Regulation (EU) 2016/679 (GDPR) and Law no. 190/2018.

Access rules: the residents' book is visible **only to the president** (all pages) and to **the apartment's owner** (only their apartment's page). The executive committee, the auditor and other owners have no access. ID series and numbers are hidden on screen by default; every view and every export is recorded in the audit log. Printing keeps the standard format.

Legal terms used in the interface: *tabel nominal convocator* (signed notice list) and *afiș la avizier* (board notice) (art. 47, art. 57(k)), not a separate "convocator" document; *regulamentul condominiului* (condominium regulations, art. 2(u), art. 22), not "internal rules"; *hotărâre* for the general assembly and *decizie* for the executive committee. "I acknowledge" (*Am luat la cunoștință*) is the product's term, not the law's. The single register of income and expenses (art. 70) is financial and stays out of scope.

**Implementation.** All registers above are in the app, including the proxies record (generated from meetings). Every entry and every correction goes into a verifiable hash chain; published minutes are never modified, correction notes are added instead. The technical book holds the building data, the inventory of documents under chapters A–D (design, execution, acceptance, monitoring in use and interventions over time, following the structure of the construction acceptance regulation) and the event log. Technical details: [ARCHITECTURE.md](../ARCHITECTURE.md), 6.4.

The exact list of mandatory registers and their form is subject to legal review (L11). Mandatory financial registers (if any) stay **out of scope**; the app can only keep a reference to them.

---

## 8. Other modules

| Module | Contents |
|---|---|
| **Association and building** | Legal data, staircases, units, shares, legal configuration |
| **Owners records** | Owners, co-owners, contacts, ownership documents, undivided shares |
| **Activities** | Board tasks, initiatives, planned works, status, owner, link to the decision that approved them |
| **Reports and proposals** | Owners send reports / proposals; the board answers; they can become agenda items |
| **Documents** | Statute, association agreement, regulations, contracts, auditor reports; versions, visibility |
| **Digital notice board** | Announcements, optionally with acknowledgement |
| **Notifications** | Push, email, SMS, per-user preferences |
| **President's assistant** | Optional, off by default. A conversation window: the president writes, or shows in a photo, what they need, and an LLM looks things up in the app, recommends what comes next and prepares the matching draft, using the association's own API key or the hosting server's service: a new meeting with its agenda, minutes and decisions from notes, an announcement or document, a poll, corrected contacts and unit data (old and new value side by side), an owner import from a paper list, a correspondence or technical-book entry. It also answers questions about using the app. It never decides: the president checks and saves, and a decision needs a closed meeting and a recorded vote. It does not convene, send, publish, vote, sign or delete, does not change roles or the contact of someone with an account, and does not see the residents' book |
| **Reports** | Participation, decision history, annual activity report for the assembly |

---

## 9. Main entities

- **Association** – legal data, legal configuration (quorum, majorities, deadlines).
- **Building / Staircase / Unit** – structure, shares.
- **User**, **Ownership** (User ↔ Unit), **Mandate** (User × Role × period × decision).
- **Proxy** – principal, representative, meeting / period, document.
- **CommunicationConsent** – owner, channel (email / SMS), confirmed contact, text version, mode (app / paper), date given, date withdrawn.
- **Meeting**, **AgendaItem**, **Attendance**, **Vote**, **Consultation**.
- **Document**, **Acknowledgement** (proof level, timestamps).
- **Minutes**, **Decision**.
- **Register** and **RegisterEntry** – sequence number, date, referenced object, corrections with history.
- **Activity**, **Report**.
- **AuditLog** – who, what, when, from where.

In the code, model names are in Romanian (e.g. `Sedinta`, `AcordComunicare`, `Inregistrare`).

---

## 10. Legal framework — points to verify

Reference: **Law no. 196/2018** on homeowners' associations and the management of condominiums (as amended).
**Every point is checked with a lawyer before implementation.** The rules live in configuration, not in code.

| # | Topic | What needs checking |
|---|---|---|
| L1 | Notice | Minimum notice period, who convenes, form of the notice; status of bill PL-x 346/2024 (electronic notice) and its final text; whether SMS counts as a "legally accepted means of communication"; whether the owner's written consent is required |
| L2 | Quorum | Headcount vs. shares; no quorum; reconvening |
| L3 | Majorities | Majority type per category of decision |
| L4 | Online meetings | Whether and how the assembly can be held online / hybrid; identifying participants |
| L5 | Absentees | Written agreement / vote after the meeting, deadline, counting |
| L6 | Representation | Form of the proxy, limits, who cannot be a representative |
| L7 | Communicating decisions | Method and deadline; challenge period |
| L8 | Electronic signature | Level required (eIDAS) for votes, proxies, minutes, registers; whether the simple signature drawn on screen (5.C) is enough for owners' agreements (e.g. for works) |
| L9 | Statute | Whether the statute must change for electronic communication and voting |
| L10 | GDPR | Legal basis, retention, who sees which data |
| L11 | Registers | Which registers are mandatory, their form, whether they can be kept only electronically, who keeps and signs them |
| L12 | Competences | What the executive committee can decide without the assembly; the auditor's duties and access to documents |

If a flow has no clear legal footing, it runs **in advisory mode only** and is marked as such.

---

## 11. MVP vs. later

### MVP
- Association onboarding: building, units, shares, owner import (CSV).
- Roles and mandates: president, committee, auditor, owner, with the permissions in 4.3.
- General assembly and committee meetings: creation, agenda, documents, notice.
- Attendance: RSVP, check-in, quorum.
- Information: sent / opened / "I acknowledge", paper acknowledgement sheet.
- Voting in the meeting; advisory consultations; absentees' opinions.
- Generated minutes + publication of decisions.
- **Registers**: single register of minutes, index of decisions, owners records, mandates.
- Documents and digital notice board.
- Audit log. Email, SMS and push notifications (notices go out by email and/or SMS).

### Version 2
- Digital proxies and the proxies record.
- Legally binding written vote of absentees (after L5).
- Integrated online / hybrid meetings (after L4).
- Electronic signature.
- Technical book of the building, residents' book, correspondence record.
- Activities, reports and proposals.
- Reports.

### Later
- Automatically generated annual activity report.
- Portal for property management companies (governance part only).
- Several associations per account.
- English interface.

---

## 12. Visual identity

**Tagline:** *Asociația ta. Vocea fiecăruia.* (Your association. Everyone's voice.)

**Logo:** the mark is a navy speech bubble with a cyan roof and a cut-out door (the owners' voice, in the building), followed by the word **Asocio** in Inter Bold, with the dot on the "i" in cyan. The logo and mark are in `brand/`, the favicons in `app/core/static/core/favicon/`. The Asocio name and logo are not covered by the code licence (see [TRADEMARK.md](../TRADEMARK.md)).

| Element | Value |
|---|---|
| Deep Navy | `#101E35` — primary colour, sidebar, headings |
| Cyan | `#32C5D2` — accent, primary actions, links |
| Light | `#F4F7FA` — background |
| Success Green | `#20A779` — confirmations, "I acknowledge", vote recorded |
| Fonts | **Inter** (text, UI) and **Manrope** (headings) |

Style:
- **Mobile-first**: owners use their phone almost exclusively.
- On desktop: a **navy sidebar** with the main navigation, content on a light background.
- A **modern, airy SaaS** look: generous white space, cards, rounded corners, simple icons.
- Statuses (confirmed / voted / acknowledged) have consistent colours and icons.

---

## 13. Open questions

1. Platform: responsive web now; native app later?
2. Owner identity verification beyond the one-time code (proof of ownership, eID)?
3. Electronic signature solution for version 2.

---

## 14. Glossary

Romanian names used in the code and URLs:

| Romanian | English |
|---|---|
| `asociatie` | association |
| `apartament`, `scara` | apartment, staircase (building entrance) |
| `persoana`, `proprietar`, `proprietate` | person, owner, ownership |
| `presedinte`, `comitet`, `cenzor` | president, executive committee, auditor |
| `mandat`, `imputernicire` | mandate, proxy |
| `sedinta` / `sedinte` | meeting(s) |
| `ordine de zi`, `punct` | agenda, agenda item |
| `convocare` | notice (of a meeting) |
| `prezenta`, `cvorum` | attendance, quorum |
| `vot`, `optiune` | vote, option |
| `proces-verbal` (PV) | minutes |
| `hotarare`, `decizie` | general assembly decision, committee decision |
| `registru` / `registre`, `inregistrare`, `operatie` | register(s), register entry, operation (chain link) |
| `carte tehnica`, `carte de imobil` | technical book of the building, residents' book |
| `document`, `versiune`, `informare` | document, version, information record |
| `luare la cunostinta` | acknowledgement ("I acknowledge") |
| `acord (comunicare)` | consent (to electronic communication) |
| `verificare`, `cod` | verification, one-time code |
| `invitatie`, `inrolare` | invitation, enrollment |
| `problema`, `sesizare` | problem report; report about the building, sent to the president |
| `mesaj` / `mesaje` | message(s) sent (email/SMS) |
| `eveniment` | audit log event |
| `servicii`, `reguli`, `permisiuni` | services (business logic), rules, permissions |
