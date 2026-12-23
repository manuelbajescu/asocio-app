# User guides

One guide per role, written in Romanian for the people who use Asocio:

| Guide | Source | PDF |
|---|---|---|
| President (*președinte*) | [ro/presedinte.md](ro/presedinte.md) | [ghid-presedinte.pdf](../../app/core/static/core/ghiduri/ghid-presedinte.pdf) |
| Executive committee member (*membru în comitetul executiv*) | [ro/comitet.md](ro/comitet.md) | [ghid-comitet.pdf](../../app/core/static/core/ghiduri/ghid-comitet.pdf) |
| Auditor (*cenzor*) | [ro/cenzor.md](ro/cenzor.md) | [ghid-cenzor.pdf](../../app/core/static/core/ghiduri/ghid-cenzor.pdf) |
| Owner (*proprietar*) | [ro/proprietar.md](ro/proprietar.md) | [ghid-proprietar.pdf](../../app/core/static/core/ghiduri/ghid-proprietar.pdf) |

Sections shared by several guides (account, profile, one-time code, FAQ) live in [ro/comun/](ro/comun/) and are included with `{{> comun/file.md}}`.

The PDFs ship with the app as static files. Signed-in users open them from **Ghid de utilizare** in the sidebar or from their profile (`/ghid/`); the guides for their own roles are listed first. The presentation site links to the same PDFs.

## Updating the guides

When a screen or a flow changes, update the Markdown source, retake the screenshots if needed, and rebuild the PDFs in the same pull request.

```bash
pip install -r docs/guides/tools/requirements.txt
playwright install chromium   # or set CHROMIUM_PATH to an existing Chromium

# 1. Screenshots: a local instance with the fictional demo data
cd app
DEBUG=1 ASOCIO_DEMO=1 python manage.py reset_demo
DEBUG=1 ASOCIO_DEMO=1 ALLOWED_HOSTS=localhost ASOCIO_NAME="Asociația de Proprietari Bloc M7" \
  python manage.py runserver 8000 &
cd ..
python docs/guides/tools/capture.py            # all, or --only name1,name2

# 1b. The assistant's window and settings, which the demo shows differently: the same data, after step 1, without ASOCIO_DEMO
cp app/db.sqlite3 /tmp/ghid.sqlite3
export DEBUG=1 SECRET_KEY=ghid DATABASE_URL=sqlite:////tmp/ghid.sqlite3
export ASSISTANT_GATEWAY_URL=http://127.0.0.1:9 ASSISTANT_GATEWAY_TOKEN=x   # not called: the state below is recent
python app/manage.py shell -c "
import time
from accounts.models import User
from asistent.models import SetariAsistent
SetariAsistent.objects.update_or_create(pk=1, defaults=dict(activ=True, serviciu_acceptat=True,
    pornit_de=User.objects.get(email='presedinte@demo.asocio.ro'),
    serviciu_stare=dict(model='claude-opus-5-6', cont='1', limita='10', folosit='2.35', la=time.time() + 86400)))"
ALLOWED_HOSTS=localhost ASOCIO_NAME="Asociația de Proprietari Bloc M7" python app/manage.py runserver 8001 &
python docs/guides/tools/capture.py --fara-demo --base http://localhost:8001

# 2. PDFs
python docs/guides/tools/build.py              # all, or e.g. build.py proprietar
```

`capture.py` hides the demo banner and types the demo one-time code into the field, so the pictures look like a real association. It casts a vote and starts a document acknowledgement on the demo data, so reset the demo before running it again.

Writing conventions: Romanian with correct diacritics (ș, ț with comma below), button and menu names in **bold** exactly as in the interface, legal terms as in [SPECIFICATION.md](../SPECIFICATION.md) (§7, §14).
