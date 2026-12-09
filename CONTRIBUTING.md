# Contributing

Thanks for wanting to help! A few short rules:

1. **Discuss first**: for anything bigger than a small fix, open an issue describing the problem or idea.
2. **Branch and PR**: work on your own branch and open a pull request against `main`. CI runs the tests, the migrations check and the image build.
3. **Tests**: new behaviour comes with tests (`cd app && DEBUG=1 python manage.py test`). If you change models, include the migration (`makemigrations`).
4. **Language**:
   - Everything in git is in **English**: commit messages, PR titles and descriptions, issues, code comments, docstrings and documentation.
   - The user interface is in **Romanian** (with diacritics) and **English**, through Django's translation framework. Romanian is the source language: the strings in the code and templates are Romanian, and `app/locale/en/LC_MESSAGES/django.po` holds the English translations.
   - When you add or change user-facing text, wrap it (`{% translate %}` / `{% blocktranslate %}` in templates, `gettext` / `gettext_lazy` in Python, with `{name}` placeholders and `.format()` rather than f-strings), then update the catalog from `app/`:

     ```sh
     python manage.py makemessages -l en --no-obsolete --ignore "*/tests*.py" --ignore "*/demo.py" --ignore "*/management/*" --ignore "staticfiles/*"
     # translate the new or fuzzy entries in locale/en/LC_MESSAGES/django.po
     python manage.py compilemessages -l en
     ```

     Commit both `django.po` and `django.mo` (the Docker image does not ship gettext). A test fails if an entry is left untranslated or fuzzy.
   - Keep legal terms consistent with the glossary in the specification (e.g. *adunarea generală* = general meeting, *cenzor* = auditor, *registrul unic de procese-verbale* = single register of minutes).
   - Domain identifiers in the code stay in Romanian (`sedinte` = meetings, `registre` = registers, `vot` = vote, `asociatie` = association, `proprietar` = owner), because they mirror the legal terms of Law 196/2018. The specification's glossary explains them.
5. **Data**: never put real data (names, phone numbers, addresses) in tests, fixtures or screenshots. Use the `exemplu.ro` domain and fictional numbers.
6. **Legal rules**: the rules from Law 196/2018 (notice periods, quorum, majorities) are marked as "indicative" in the code; any change must cite the article of law.

By submitting a contribution you agree that it is distributed under the project's licence (AGPL-3.0).
