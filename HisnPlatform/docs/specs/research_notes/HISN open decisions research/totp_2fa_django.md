# TOTP 2FA options for a Django 6.1 / Python 3.14 app (as of 2026-12-15)

Context: Django 6.1.x, custom User model, django-axes 9.1, HTMX/Bootstrap templates, `cryptography` already installed. Goal: mandatory TOTP for platform staff, recovery codes, replay protection.

All PyPI/GitHub facts below were fetched on 2026-12-15 unless marked otherwise.

## 1. django-otp (with otp_totp / otp_static): Django 6.1 / Python 3.14 support and maintenance

### Takeaway
django-otp is actively maintained (four releases between Oct and Dec 2026, latest 1.8.1 on 2026-12-10). Its own CI matrix tests Django 6.1 on Python 3.14, and the minimum is now Django 5.2. It has one maintainer and is not a Jazzband project.

### Cited Findings
- Latest version is 1.8.1, released Dec 10, 2026. Earlier releases: 1.8.0 (Dec 6, 2026), 1.7.6 (Dec 4, 2026), 1.7.5 (Oct 16, 2026), 1.7.4 (Oct 8, 2026), 1.7.0 (Jan 7, 2026) — [PyPI django-otp](https://pypi.org/project/django-otp/)
- PyPI classifiers only say "Framework :: Django" and "Python :: 3 :: Only", with `requires-python >=3.8`. There are no per-version Django or Python classifiers — [PyPI django-otp](https://pypi.org/project/django-otp/); [pyproject.toml](https://raw.githubusercontent.com/django-otp/django-otp/master/pyproject.toml)
- The dependency constraint is `django >= 5.2`. The Hatch test matrix runs Python 3.10/Django 5.2, Python 3.12/Django 6.0, and **Python 3.14/Django 6.1** — [pyproject.toml](https://raw.githubusercontent.com/django-otp/django-otp/master/pyproject.toml)
- The license is the Unlicense (public domain) — [pyproject.toml](https://raw.githubusercontent.com/django-otp/django-otp/master/pyproject.toml)
- There is one maintainer/author: psagers (Peter Sagerson). The repo lives under the `django-otp` GitHub org, not Jazzband — [PyPI django-otp](https://pypi.org/project/django-otp/)
- Changelog highlights:
  - 1.8.0 raised the minimum to Django 5.2 and stopped the HOTP/TOTP admin from allowing filtering by the `key` field (security fix).
  - 1.8.1 disallowed admin filtering of EmailDevice by secret token, and authentication forms now ignore unconfirmed devices.
  - 1.7.5 revokes sessions when a device becomes unconfirmed.
  - 1.7.3 made admin pages more CSP-compatible.
  - 1.7.0 made OTPMiddleware async-capable.
  - The changelog does not mention Django 6.0/6.1 or Python 3.14 explicitly.
  — [CHANGES.rst](https://github.com/django-otp/django-otp/blob/master/CHANGES.rst)

### Inferences
- Support for Django 6.1 and Python 3.14 is evidenced by the CI matrix, not by classifiers. That is reasonable evidence of official support.
- The Dec 2026 security fixes (admin key filtering) mean the project should pin `>=1.8.1`.

### Gaps
- I did not review the open GitHub issues on django-otp that mention Django 6.x.

## 2. django-two-factor-auth, django-allauth MFA, pyotp: maintenance and Django 6.1 support

### Takeaway
- **django-allauth** (including `allauth.mfa`) is the most actively released option. It explicitly declares Django 6.1 and Python 3.11–3.15.
- **pyotp** is maintained (2.12.5, 2026-12-10) and declares Python 3.10–3.15. It is framework-agnostic and stateless.
- **django-two-factor-auth** has had no PyPI release since Sep 2025 (1.18.1). Its PyPI classifiers stop at Django 5.2 / Python 3.13, so it is the weakest choice for Django 6.1.

### Cited Findings
- django-allauth:
  - Latest version is 65.23.1, released Dec 4, 2026. Recent releases came roughly every 1–2 weeks: 65.23.0 (Nov 25), 65.22.x (Nov), 65.21.x and 65.20.x (Oct) — [PyPI django-allauth](https://pypi.org/project/django-allauth/)
  - Django classifiers cover 4.2, 5.0, 5.1, 5.2, 6.0 and **6.1**. Python classifiers cover 3.11 through 3.15, with `requires-python >=3.11`. MFA ships as the `mfa` extra — [PyPI django-allauth](https://pypi.org/project/django-allauth/)
  - Built-in MFA exists since allauth 0.56.0. The older third-party `django-allauth-2fa` (which was built on django-otp) does not work with allauth after 0.58.0 — [PyPI django-allauth-2fa](https://pypi.org/project/django-allauth-2fa)
- django-two-factor-auth:
  - Latest version is 1.18.1 (Sep 27, 2025), whose only change was translations. 1.18.0 (Sep 16, 2025) added Django 5.2 and Python 3.13 support and allowed qrcode 8.x — [PyPI](https://pypi.org/project/django-two-factor-auth/); [GitHub releases](https://github.com/jazzband/django-two-factor-auth/releases)
  - PyPI classifiers list Django 4.2/5.0/5.1/5.2 and Python 3.9–3.13. There is no Django 6.x or Python 3.14 classifier — [PyPI](https://pypi.org/project/django-two-factor-auth/)
  - **Conflict:** the GitHub README (master branch) says the package is compatible with Django "5.2 and 6.0 on Python 3.11 to 3.14". No PyPI release declares this, and neither source mentions Django 6.1 — [GitHub README](https://github.com/jazzband/django-two-factor-auth)
  - It is a Jazzband project (Jazzband badge; a `jazzband` account appears among PyPI maintainers). The repo shows about 87 open issues and 18 open PRs — [GitHub](https://github.com/jazzband/django-two-factor-auth); [PyPI](https://pypi.org/project/django-two-factor-auth/)
  - It depends on django-otp, which handles the device and token layer — [PyPI](https://pypi.org/project/django-two-factor-auth/)
  - A downstream fork, maykin-2fa 2.0.0 (2025-12-26), claims support for Django 5.2 and 6.0 on top of django-two-factor-auth >=1.18.1 — [maykin-2fa changelog](https://maykin-2fa.readthedocs.io/en/latest/changelog.html)
- pyotp:
  - Latest version is 2.12.5 (Dec 10, 2026). It is MIT-licensed, requires Python >=3.10, and lists classifiers for 3.10–3.15 on CPython and PyPy — [PyPI pyotp](https://pypi.org/project/pyotp/)
  - `TOTP.verify()` is stateless and "can accept the same OTP repeatedly while it remains valid".
  - The docs recommend calling `verify_and_get_timecode()` and persisting the timecode per credential. Reject any timecode less than or equal to the last accepted one, doing the check and update atomically.
  - The docs warn against using the raw OTP string (or a hash of it) as a replay key, because NFKC normalization lets different spellings of the same code bypass the check.
  — [PyPI pyotp](https://pypi.org/project/pyotp/)
- Django 6.0 was released Dec 3, 2025 and supports Python 3.12–3.14 — [Django 6.0 release notes](https://docs.djangoproject.com/en/6.0/releases/6.0/)

### Inferences
- For Django 6.1, the verified options are django-otp (via its CI matrix) and django-allauth (via classifiers). pyotp has no Django dependency, so it is compatible by construction.
- django-two-factor-auth would run on top of a 6.1-tested django-otp, but its own views, forms and wizard have no released declaration for 6.x. It is a risk.
- Adopting allauth.mfa means adopting allauth's account/login flow. That is a large change for an app with existing custom accounts views.

### Gaps
- I did not fetch the Django 6.1 release notes, so I have no 6.1 release date or 6.1-specific auth changes.
- I did not check django-allauth's GitHub issues for Django 6.1 regressions.
- I could not confirm from the PyPI page whether pyotp uses `hmac.compare_digest`; it needs a source check.

## 3. Coexistence with django-axes

### Takeaway
No source documents a conflict between django-axes and either django-otp or allauth.mfa. Axes guards the password `authenticate()` step only. OTP-step brute-force protection has to come from the 2FA library's own throttling or app code. allauth needs documented glue (a custom form plus decorators) to work with axes.

### Cited Findings
- The django-axes integration docs cover allauth:
  - Allauth posts the username under `login`, so set `AXES_USERNAME_FORM_FIELD = 'login'`.
  - Subclass allauth's `LoginForm` so the credentials carry that key.
  - Decorate the allauth LoginView's `dispatch()` and `form_invalid()` with `axes_dispatch` / `axes_form_invalid`.
  — [django-axes integration docs](https://django-axes.readthedocs.io/en/latest/6_integration.html)
- The django-axes integration docs do not mention any 2FA/OTP package — [django-axes integration docs](https://django-axes.readthedocs.io/en/latest/6_integration.html)
- An older report (axes 4.0.1 / allauth 0.34) describes the same field-name mismatch and the same monkey-patch workaround. It is old and may be outdated — [lightrun summary of axes issue](https://lightrun.com/answers/jazzband-django-axes-django-allauth-compatibility)
- django-otp has its own exponential throttling per device: delay = c × 2^(n−1) seconds, set via `OTP_TOTP_THROTTLE_FACTOR` and `OTP_STATIC_THROTTLE_FACTOR` (default 1; 0 disables). `verify_is_allowed()` checks for throttling before `verify_token()` — [django-otp overview](https://django-otp-official.readthedocs.io/en/stable/overview.html)
- django-otp verification is a separate step after login. `OTPMiddleware` goes after `AuthenticationMiddleware`, adds `user.is_verified()`, and `otp_required()` gates views — [django-otp overview](https://django-otp-official.readthedocs.io/en/stable/overview.html)

### Inferences
- With django-otp or in-house code, the existing axes setup keeps protecting the password step unchanged. A wrong TOTP does not fire `user_login_failed`, so axes will not count it unless the app calls axes or emits the signal deliberately. Decide whether OTP failures should also feed axes lockout.
- With allauth, the login view moves to allauth's, so the axes glue above becomes required.

### Gaps
- I found no current (2025–2026) issue reports on axes with allauth.mfa or with django-otp. I did not search the axes issue tracker directly.

## 4. Secret storage, replay handling, drift and recovery codes

### Takeaway
- **django-otp** stores TOTP keys and static recovery tokens in plaintext DB fields. It has strong DB-backed replay protection (`last_t`), tolerance 1 and drift sync.
- **allauth.mfa** provides an `encrypt`/`decrypt` adapter hook (a no-op by default). Its TOTP replay check is cache-based. Recovery codes are derived from an encrypted seed with a used-bitmask and row locking.
- **pyotp** leaves all storage and replay to the app.

### Cited Findings
- django-otp `TOTPDevice`:
  - `key` is a `CharField` holding a hex-encoded secret of up to 40 bytes (default 20 random bytes). The docs do not mention encryption at rest.
  - `last_t` is a `BigIntegerField` (default −1) recording the last verified time step. Only later steps are accepted, so a token cannot be reused.
  - `tolerance` defaults to 1 (±1 step). `drift` is adjusted when `OTP_TOTP_SYNC` is True (the default).
  - `step` = 30, `t0` = 0, `digits` = 6.
  — [django-otp overview](https://django-otp-official.readthedocs.io/en/stable/overview.html)
- django-otp `StaticToken`: `token` is a `CharField` random string of up to 16 characters, deleted when used. It appears to be stored unhashed — [django-otp overview](https://django-otp-official.readthedocs.io/en/stable/overview.html)
- django-otp admin: `OTP_ADMIN_HIDE_SENSITIVE_DATA` defaults to False, so the admin can show keys, QR codes and static tokens unless set — [django-otp overview](https://django-otp-official.readthedocs.io/en/stable/overview.html)
- allauth.mfa adapter: `encrypt()`/`decrypt()` return the text unchanged by default. The docstring says the hook exists so TOTP keys and similar secrets "are not stored in the clear" — [allauth mfa/adapter.py](https://raw.githubusercontent.com/pennersr/django-allauth/main/allauth/mfa/adapter.py)
- allauth.mfa TOTP:
  - The secret is 20 bytes from `secrets.token_bytes`, Base32-encoded, held in the session during setup, and `encrypt()`ed on activation.
  - Codes use HMAC-SHA1.
  - Replay protection is `cache.add` on a key of user ID plus code, with timeout `PERIOD × (2×TOLERANCE+1)`.
  - A `TOTP_INSECURE_BYPASS_CODE` exists for testing and must be off in production.
  — [allauth mfa/totp/internal/auth.py](https://raw.githubusercontent.com/pennersr/django-allauth/main/allauth/mfa/totp/internal/auth.py)
- allauth.mfa settings and defaults: `MFA_TOTP_PERIOD=30`, `MFA_TOTP_DIGITS=6`, `MFA_TOTP_TOLERANCE=0`, `MFA_RECOVERY_CODE_COUNT=10`, `MFA_RECOVERY_CODE_DIGITS=8`, `MFA_SUPPORTED_TYPES=["recovery_codes","totp"]` (WebAuthn optional) — [allauth MFA configuration](https://docs.allauth.org/en/latest/mfa/configuration.html)
- allauth.mfa recovery codes:
  - The seed is `secrets.token_hex(40)` and is stored `encrypt()`ed. Codes are recomputed via HMAC-SHA1 over a counter, so they are not stored at all.
  - Used codes are tracked in an integer `used_mask`.
  - Validation runs in `transaction.atomic()` with `select_for_update()` and compares through `compare_user_code`.
  - Migrated codes use a plain list lookup.
  — [allauth recovery_codes/internal/auth.py](https://raw.githubusercontent.com/pennersr/django-allauth/main/allauth/mfa/recovery_codes/internal/auth.py)
- pyotp is stateless. The app must persist the timecode and reject values ≤ the last accepted one atomically. If `valid_window` is used, persist the returned matching timecode, because it may differ from the server's current step — [PyPI pyotp](https://pypi.org/project/pyotp/)

### Inferences
- **Replay robustness:** django-otp's DB-backed `last_t` works across processes. allauth's cache-based marker only works across workers if `CACHES` is shared (Redis or Memcached). LocMemCache is per process, so replay protection would be partial under multiple gunicorn workers. This is an inference from the code, not a documented warning.
- **Encryption at rest:** with django-otp, encrypting `TOTPDevice.key` means a custom device model or field (for example Fernet from the installed `cryptography` package). With allauth, implement `encrypt`/`decrypt` in a custom `MFA_ADAPTER`.
- **Recovery codes:** django-otp's plaintext static tokens fall short of ASVS 5.0 6.5.2 (see section 7) unless they are replaced with hashed tokens. allauth's derived-from-encrypted-seed approach is defensible but does not literally store hashes either.

### Gaps
- I did not verify that allauth's `compare_user_code` uses `hmac.compare_digest`.
- I did not verify whether django-otp's `StaticToken` comparison is constant-time.

## 5. In-house RFC 6238 implementation: test vectors and pitfalls

### Takeaway
RFC 6238 is small: HOTP (RFC 4226) over T = floor((now − T0)/X). The Appendix B vectors give a definitive test. The main pitfalls are the seed-length differences for SHA-256/512, the replay check, window size, and SHA1/6-digit/30s defaults for authenticator-app compatibility.

### Cited Findings
- RFC 6238 §5.2 recommends "at most one time step is allowed as the network delay", and "The verifier MUST NOT accept the second attempt of the OTP" — [RFC 6238](https://www.rfc-editor.org/rfc/rfc6238.html)
- Appendix B test vectors use T0 = 0, X = 30 and 8 digits. The SHA1 seed is ASCII "12345678901234567890" (hex `3132…3930`, 20 bytes) — [RFC 6238 Appendix B](https://www.rfc-editor.org/rfc/rfc6238.html):

| Time (s) | T (hex) | SHA1 | SHA256 | SHA512 |
|---|---|---|---|---|
| 59 | 0000000000000001 | 94287082 | 46119246 | 90693936 |
| 1111111109 | 00000000023523EC | 07081804 | 68084774 | 25091201 |
| 1111111111 | 00000000023523ED | 14050471 | 67062674 | 99943326 |
| 1234567890 | 000000000273EF07 | 89005924 | 91819424 | 93441116 |
| 2000000000 | 0000000003F940AA | 69279037 | 90698825 | 38618901 |
| 20000000000 | 0000000027BC86AA | 65353130 | 77737706 | 47863826 |

- In the reference code (Appendix A), the SHA256 seed is 32 bytes (the ASCII string repeated to 32) and the SHA512 seed is 64 bytes. The Appendix B prose names only the 20-byte string. Using the 20-byte seed for SHA256/512 will not reproduce the table — [RFC 6238](https://www.rfc-editor.org/rfc/rfc6238.html)
- allauth's own implementation shows the standard choices: HMAC-SHA1, dynamic truncation with the `& 0x7F` mask, `mod 10**digits`, and a 20-byte CSPRNG secret — [allauth totp auth.py](https://raw.githubusercontent.com/pennersr/django-allauth/main/allauth/mfa/totp/internal/auth.py)

### Inferences (implementation checklist; general practice, not sourced to a single document)
- Use SHA1, 6 digits and a 30 s step. Many authenticator apps ignore the `algorithm` and `digits` URI parameters, so other values break compatibility.
- Generate 20 bytes (160 bits) from `secrets` and Base32-encode them without padding for the `otpauth://` URI.
- Compare with `hmac.compare_digest`. Normalize input: strip spaces and require exactly 6 ASCII digits. Reject Unicode digits, given pyotp's NFKC warning.
- Replay: store `last_used_step` per device. Accept a candidate step s only if s > last_used_step, and update it atomically with a conditional `UPDATE ... WHERE last_used_step < s` or `select_for_update`.
- Use a window of ±1 step at most, per RFC 6238 §5.2. ASVS 5.0 6.5.5 (30 s TOTP lifetime) argues for 0 or a past-only tolerance.
- Rate-limit OTP attempts, since 6 digits is only about 20 bits.
- Require confirmation of a first valid code before enabling the device.

### Gaps
- I did not fetch the RFC 4226 text (HOTP truncation and its Appendix D vectors). I did not check the RFC 6238 errata page for the seed-length clarification.

## 6. QR code generation: segno vs qrcode

### Takeaway
Both are BSD-licensed and can emit SVG (so they suit HTMX inline rendering without Pillow). segno is pure Python with zero dependencies. qrcode needs pypng by default (Pillow is optional) and had a more recent release. Neither declares Python 3.14 in its classifiers.

### Cited Findings
- segno 1.6.6 (Mar 12, 2025): BSD license, "Pure Python QR Code generator with no dependencies", SVG output supported, `requires-python >=3.5`, generic Python 3 classifiers only — [PyPI segno](https://pypi.org/project/segno/)
- qrcode 8.2 (May 1, 2025): BSD license. It requires Python >=3.9,<4.0, with classifiers for 3.9–3.13. A standard install uses pypng; Pillow is optional via `qrcode[pil]`. SVG factories are `svg-path`, `svg` and `svg-fragment` — [PyPI qrcode](https://pypi.org/project/qrcode/)
- django-two-factor-auth 1.18.0 depends on qrcode and allows 8.x — [GitHub releases](https://github.com/jazzband/django-two-factor-auth/releases)

### Inferences
- segno is the lighter choice for an in-house or django-otp build. Render inline SVG server-side and never send the secret to a third-party QR service.
- Both have had no release for about 19–21 months. That is acceptable for a stable, narrow library but worth noting.

### Gaps
- I did not verify GitHub activity or Python 3.14 CI for segno or qrcode.

## 7. OWASP ASVS requirements relevant to TOTP and recovery codes

### Takeaway
ASVS 5.0 (V6 Authentication) requires the following:
- TOTP and lookup secrets usable only once (6.5.1).
- Lookup secrets under 112 bits stored hashed with a salt (6.5.2).
- Seeds generated with a CSPRNG (6.5.3).
- At least 20 bits of entropy for lookup secrets (6.5.4).
- A TOTP lifetime of at most 30 s (6.5.5).
- A trusted server time source (6.5.8).
- Documented rate-limiting and anti-automation controls (6.1.1, 6.3.1).
- Mandatory MFA at Level 2 (6.3 intro / 6.3.3).
ASVS 5.0 has no admin-specific MFA requirement and no explicit TOTP-seed storage rule.

### Cited Findings
- 6.5.1 (L2): lookup secrets, out-of-band codes and TOTPs "are only successfully usable once" — [ASVS 5.0 V6](https://raw.githubusercontent.com/OWASP/ASVS/master/5.0/en/0x15-V6-Authentication.md)
- 6.5.2 (L2): lookup secrets with less than 112 bits of entropy must be hashed with an approved password hashing algorithm and a 32-bit random salt. A standard hash is acceptable at 112 bits or more — [ASVS 5.0 V6](https://raw.githubusercontent.com/OWASP/ASVS/master/5.0/en/0x15-V6-Authentication.md)
- 6.5.3 (L2): TOTP seeds, lookup secrets and OOB codes must be generated with a CSPRNG — [ASVS 5.0 V6](https://raw.githubusercontent.com/OWASP/ASVS/master/5.0/en/0x15-V6-Authentication.md)
- 6.5.4 (L2): lookup secrets and OOB codes need at least 20 bits of entropy — [ASVS 5.0 V6](https://raw.githubusercontent.com/OWASP/ASVS/master/5.0/en/0x15-V6-Authentication.md)
- 6.5.5 (L2): "for TOTP a maximum lifetime of 30 seconds" (out-of-band: 10 minutes) — [ASVS 5.0 V6](https://raw.githubusercontent.com/OWASP/ASVS/master/5.0/en/0x15-V6-Authentication.md)
- 6.5.8 (L3): TOTP must be checked against a trusted server time source, not client-provided time — [ASVS 5.0 V6](https://raw.githubusercontent.com/OWASP/ASVS/master/5.0/en/0x15-V6-Authentication.md)
- 6.1.1 (L1) and 6.3.1 (L1): document and implement rate limiting and anti-automation without enabling malicious lockout — [ASVS 5.0 V6](https://raw.githubusercontent.com/OWASP/ASVS/master/5.0/en/0x15-V6-Authentication.md)
- 6.3 intro and 6.3.3 (L2): L2 applications must force MFA (or an equivalent combination of factors) — [ASVS 5.0 V6](https://raw.githubusercontent.com/OWASP/ASVS/master/5.0/en/0x15-V6-Authentication.md)
- 6.7 intro: shared or secret keys for cryptographic authentication "should be stored using the same mechanisms as other system secrets". This is guidance, not a numbered TOTP-seed requirement — [ASVS 5.0 V6](https://raw.githubusercontent.com/OWASP/ASVS/master/5.0/en/0x15-V6-Authentication.md)

### Inferences
- How the options measure up against ASVS 5.0 L2:
  - **django-otp:** its plaintext `StaticToken` recovery codes fall short of 6.5.2 (8–16 character random tokens are under 112 bits), so hashed recovery codes would be needed. Its ±1 tolerance arguably exceeds the 30 s lifetime in 6.5.5.
  - **allauth.mfa:** the default `TOLERANCE=0` fits 6.5.5.
  - **In-house:** can hash recovery codes with Django's password hasher (`make_password`/`check_password`). Use a 0 or past-only window, and encrypt seeds with Fernet from `cryptography`, keyed separately from `SECRET_KEY`.
- **Overall assessment for HISN:** given a custom accounts app, existing axes integration and the need to hash recovery codes and encrypt seeds anyway, the two realistic paths are:
  - (a) django-otp 1.8.1+ for TOTP, with a custom encrypted-key device or a key-encrypting wrapper and custom hashed recovery codes in place of `otp_static`;
  - (b) a small in-house module (about 150 LOC) using pyotp or stdlib `hmac`, plus segno for QR.
  allauth.mfa is the best-maintained package, but it pulls the whole login flow into allauth and its replay check depends on a shared cache. django-two-factor-auth is not recommended for Django 6.1 because it has no 6.x-declared release.

### Gaps
- I did not fetch the OWASP MFA Cheat Sheet.
- I did not confirm the ASVS 5.0 publication date or status from an OWASP release page. Requirements were read from the `5.0/en` folder on the master branch.
