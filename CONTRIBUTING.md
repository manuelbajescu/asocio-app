# Contributing

Thanks for wanting to help! A few short rules:

1. **Discuss first**: for anything bigger than a small fix, open an issue describing the problem or idea.
2. **Branch and PR**: work on your own branch and open a pull request against `main`. CI runs the tests, the migrations check and the image build.
3. **Tests**: new behaviour comes with tests (`cd app && DEBUG=1 python manage.py test`). If you change models, include the migration (`makemigrations`).
4. **Language**:
   - Everything in git is in **English**: commit messages, PR titles and descriptions, issues, code comments, docstrings and documentation.
   - The user interface is in **Romanian** today (with diacritics); English is planned through Django's translation framework.
   - Domain identifiers in the code stay in Romanian (`sedinte` = meetings, `registre` = registers, `vot` = vote, `asociatie` = association, `proprietar` = owner), because they mirror the legal terms of Law 196/2018. The specification's glossary explains them.
5. **Data**: never put real data (names, phone numbers, addresses) in tests, fixtures or screenshots. Use the `exemplu.ro` domain and fictional numbers.
6. **Legal rules**: the rules from Law 196/2018 (notice periods, quorum, majorities) are marked as "indicative" in the code; any change must cite the article of law.

By submitting a contribution you agree that it is distributed under the project's licence (AGPL-3.0).
