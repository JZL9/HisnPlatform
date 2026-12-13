# Course requirements map

| Requirement | Where | How to verify | Status |
| --- | --- | --- | --- |
| Django | `config/`, `manage.py` | `python manage.py check` | done |
| Templates and inheritance | `templates/base.html`, `templates/app_base.html`, `templates/auth_base.html` | Pages extend a base layout | done |
| Partials | `templates/partials/` | Navbar, footer, messages, forms included | done |
| Static files | `static/` | CSS, JS and logo load | done |
| Media files | `MEDIA_ROOT` in `config/settings.py` | Uploads land in `media/` | planned |
| Dynamic URLs | `core/urls.py`, `accounts/urls.py` | Named, namespaced routes with `{% url %}` | done |
| Apps | `core`, `accounts`, `organizations`, `domains`, `findings`, `integrations`, `reviews`, `reports`, `notifications`, `billing` | `INSTALLED_APPS` | done |
| Models | `accounts/models.py` | `python manage.py migrate` | in progress |
| CSS library | Bootstrap 5.3.9 in `templates/base.html` | RTL and LTR builds | done |
| Responsive | `templates/app_base.html` | Check at 360, 768 and 1440 px | in progress |
| Register, login, logout | `accounts/` | `python manage.py test accounts` | done |
| Permission-restricted pages | `@login_required` views | Tests assert redirect when signed out | done |
| python-dotenv | `config/settings.py`, `.env.example` | App reads `.env` | done |
| CDN or cloud storage | `PUBLIC_ASSETS_URL` | Large assets served from provider | planned |
| Git and GitHub | Repository | Daily commits pushed | in progress |
| README top items | `README.md` | Name, description, features, stories, UML, wireframes | done |
| Feedback and pagination | `templates/partials/_messages.html` | Success and error messages | in progress |
