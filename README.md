<p align="center"><img src="brand/asocio-logo-tagline.svg" alt="Asocio · Asociația ta. Vocea fiecăruia." width="420"></p>

# Asocio

Open-source web app for **homeowners' associations** in Romania, focused on governance: meetings, voting, documents with "I acknowledge" (*Am luat la cunoștință*) and the official registers. Each association gets its own instance (its own container, database and subdomain).

The code is public so that anyone (a president, an owner, a lawyer) can check for themselves how votes are counted, how proof of information is kept and how the registers are protected (hash chains, nothing is ever deleted).

The user interface is available in **Romanian** (default) and **English**. Each user picks their language in their profile; the association sets the default for new users. Official documents (notices, minutes, registers) are always generated in Romanian.

An **optional assistant for the president** is a conversation window over any page: it looks things up, recommends what comes next and turns a sentence or a photo into a draft: a meeting, minutes from handwritten notes, a decision, an announcement, a poll, corrected records, an owners' list or a register entry. It is off by default, runs on the association's own Anthropic API key or on a service of the server that hosts it, and never acts by itself: the president checks, decides and saves ([how it works](ARCHITECTURE.md#68-the-presidents-assistant-asistent-app)).

- Functional specification: [`docs/SPECIFICATION.md`](docs/SPECIFICATION.md)
- User guides (Romanian, one per role): [`docs/guides/`](docs/guides/)
- Architecture and configuration: [`ARCHITECTURE.md`](ARCHITECTURE.md)
- Hosted version: [asocio.ro](https://www.asocio.ro) · demo: [demo.asocio.ro](https://demo.asocio.ro)

## Running locally

```bash
docker compose up --build
```

- http://exemplu.asocio.localhost (an association's instance)
- http://demo.asocio.localhost (demo; `docker compose exec demo python manage.py reset_demo` creates the test accounts)

Invite an owner (the link shows up in `docker compose logs exemplu`):

```bash
docker compose exec exemplu python manage.py invita --email ana@exemplu.ro --apartament 12
```

## Tests

```bash
cd app && pip install -r requirements.txt && DEBUG=1 python manage.py test
```

## Docker image

`ghcr.io/manuelbajescu/asocio-app:latest` (plus `:sha-<commit>` and `:v<version>`). All settings come from environment variables, described in [ARCHITECTURE.md](ARCHITECTURE.md#4-configuration-environment-variables).

## Stack

Python 3.13 · Django 5.2 LTS · PostgreSQL 17 · Docker.

## Contributing and security

- How to contribute: [CONTRIBUTING.md](CONTRIBUTING.md)
- Found a vulnerability? Please don't open a public issue, see [SECURITY.md](SECURITY.md).

## License

The code is licensed under the **GNU Affero General Public License v3.0** ([LICENSE](LICENSE)). In short: you may use, modify and redistribute it, but if you run a modified version as a service that others can access, you must offer them the source code of your changes too.

The **Asocio** name, logo and mark are not covered by the code licence: see [TRADEMARK.md](TRADEMARK.md).
