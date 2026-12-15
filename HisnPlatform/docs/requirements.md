# Course requirements map

| Requirement | Where | How to verify | Status |
| --- | --- | --- | --- |
| Django | `config/`, `manage.py` | `python manage.py check` | done |
| Templates and inheritance | `templates/base.html`, `templates/app_base.html`, `templates/auth_base.html` | Pages extend a base layout | done |
| Partials | `templates/partials/` | Navbar, footer, messages, forms included | done |
| Static files | `static/` | CSS, JS and logo load | done |
| Media files | `MEDIA_ROOT`, `MEDIA_URL` in `config/settings.py`; `.eml` upload in `reviews/forms.py` | Upload a message in Review; files are read in memory and never kept, by design | done |
| Dynamic URLs | `core/urls.py`, `accounts/urls.py` | Named, namespaced routes with `{% url %}` | done |
| Apps | `core`, `accounts`, `organizations`, `domains`, `findings`, `integrations`, `reviews`, `reports`, `notifications`, `billing` | `INSTALLED_APPS` | done |
| Models | Every app's `models.py` (users, workspaces, domains, runs, findings, connections, reviews, reports, notifications, subscriptions, jobs) | `python manage.py migrate` | done |
| CSS library | Bootstrap 5.3.9 in `templates/base.html` | RTL and LTR builds | done |
| Responsive | `templates/app_base.html`, Bootstrap grid, offcanvas navigation | Check at 360, 768 and 1440 px | needs manual check |
| Register, login, logout | `accounts/` | `python manage.py test accounts` | done |
| Permission-restricted pages | `core/permissions.py` role decorators | `python manage.py test organizations` | done |
| python-dotenv | `config/settings.py`, `.env.example` | App reads `.env` | done |
| CDN or cloud storage | `PUBLIC_ASSETS_URL` | Large assets served from provider | planned |
| Git and GitHub | Repository, `.github/workflows/ci.yml` | Daily commits pushed; CI runs tests on PostgreSQL | in progress |
| README top items | `README.md` | Name, description, features, stories, UML, wireframes | done |
| Feedback and pagination | `templates/partials/_messages.html`, `templates/partials/_pagination.html` | Messages after every action; findings, runs and reviews paginate | done |
| Forms and validation | `*/forms.py` | Server-side validation on every form | done |
| Translation | `locale/ar/LC_MESSAGES/django.po` | Switch language; Arabic is RTL | done |
| Tests | `*/tests.py` | `python manage.py test` (136 tests) | done |
