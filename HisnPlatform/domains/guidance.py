"""Built-in, plain-language guidance for each check: the problem, what can go wrong, and how to fix it.

This is what the analysis shows when AI is not available, so it has to be as clear as the AI text.
Controls without an entry here (Cloudflare, Microsoft 365, the pentest scanner, imported findings)
fall back to the catalog's impact and remediation text. Where a fix-it guide exists for the customer's
DNS host, pages show the guide's exact clicks and these steps are the general fallback.
"""
from django.utils.translation import gettext_lazy as _

from .controls import control_for

RECHECK = _("Run a new check in HISN.")

GUIDANCE = {
    "email.spf": {
        "problem": _("Your domain has no SPF record, or the record is too loose. SPF is the list that tells mail "
                     "servers which services are allowed to send email in your company's name."),
        "effects": [
            _("Anyone can send email that looks like it came from your company."),
            _("Customers may receive fake invoices or phishing messages under your name."),
            _("Your real email is more likely to land in spam."),
        ],
        "steps": [
            _("Find out which services send email for you, such as your mail provider and any newsletter or "
              "invoicing system."),
            _("Open the DNS settings at the company that manages your domain, and add one TXT record on the root "
              "(name @) that starts with v=spf1."),
            _("Add the include value from your mail provider's setup guide and end the record with ~all. "
              "Example: v=spf1 include:spf.yourprovider.com ~all"),
            _("Keep only one SPF record, because two records cancel each other. Then run a new check in HISN."),
        ],
    },
    "email.dmarc": {
        "problem": _("Your domain has no DMARC policy, or the policy only watches and does not block. DMARC tells "
                     "mail servers such as Gmail and Outlook what to do with an email that claims to be from you "
                     "but is not."),
        "effects": [
            _("Fraudsters can send fake invoices or transfer requests in your company's name, and they arrive as "
              "if they came from you."),
            _("Your reputation suffers if a customer falls for it."),
            _("You get no reports, so you never learn that someone is using your name."),
        ],
        "steps": [
            _("Open the DNS settings at the company that manages your domain."),
            _("Add a TXT record named _dmarc with the value v=DMARC1; p=none; rua=mailto:your-address. Starting "
              "with p=none only watches, so your real email is not blocked by mistake."),
            _("Read the reports that arrive for about two weeks and make sure every service that sends for you "
              "passes SPF or DKIM."),
            _("Change p=none to p=quarantine, later to p=reject, and run a new check in HISN."),
        ],
    },
    "email.dkim": {
        "problem": _("No DKIM key was found for your domain. DKIM adds a digital signature to every email you send, "
                     "so the receiver can confirm it really came from you and was not changed on the way."),
        "effects": [
            _("Your email is trusted less and is more likely to go to spam."),
            _("DMARC cannot fully protect you without DKIM."),
            _("A changed message cannot be told apart from your original."),
        ],
        "steps": [
            _("In your mail service's admin panel, find the DKIM setting and turn it on. It gives you a record "
              "name (the selector) and a value."),
            _("Add that value as a TXT or CNAME record in your domain's DNS settings, exactly as given."),
            _("Go back to the mail service and press verify or start signing."),
            _("Enter the selector in the domain settings in HISN and run a new check."),
        ],
    },
    "dns.dnssec": {
        "problem": _("Your domain is not signed with DNSSEC. DNSSEC adds a signature to your DNS answers, so nobody "
                     "can give visitors a fake address for your site or email."),
        "effects": [
            _("An attacker on the network may send visitors to a fake copy of your site."),
            _("Email sent to your domain could be redirected to someone else's server."),
        ],
        "steps": [
            _("Check that the company hosting your DNS supports DNSSEC (most do) and turn it on in the DNS "
              "settings."),
            _("It gives you a DS record. If your DNS host and the company you bought the domain from are "
              "different, add the DS record at the domain company."),
            _("Wait a few hours for the change to spread, then run a new check in HISN."),
        ],
    },
    "dns.caa": {
        "problem": _("Your domain has no CAA record. This record lists the certificate authorities that are allowed "
                     "to issue a certificate for your site."),
        "effects": [
            _("Any certificate authority can issue a certificate for your name, so one issued by mistake or fraud "
              "is harder to stop."),
            _("It is a small extra layer of protection, not an urgent risk on its own."),
        ],
        "steps": [
            _("Find out who issued your current certificate by clicking the lock icon in the browser, for example "
              "Let's Encrypt."),
            _("In your DNS settings add a CAA record on the root (@) with flag 0, tag issue and the authority's "
              "domain, for example letsencrypt.org."),
            _("If you use more than one authority, add a record for each one, then run a new check."),
        ],
    },
    "web.https": {
        "problem": _("Your website did not answer over HTTPS. HTTPS encrypts what travels between the visitor and "
                     "your site, and it is what shows the lock icon in the browser."),
        "effects": [
            _("Anything visitors type, such as names, phone numbers or passwords, can be read on the way."),
            _("Browsers mark the site as not secure, so customers lose trust."),
            _("Search engines rank sites without HTTPS lower."),
        ],
        "steps": [
            _("Ask your hosting company to turn on a certificate. Most offer a free one, often with one click in "
              "the control panel."),
            _("Make sure the site opens at https:// both with and without www."),
            RECHECK,
        ],
    },
    "web.redirect": {
        "problem": _("When someone opens your site with http:// (without the s), they are not sent automatically to "
                     "the secure https:// version."),
        "effects": [
            _("Visitors who type your address without https stay on an unencrypted connection."),
            _("Old links and search results may open the insecure version."),
        ],
        "steps": [
            _("In your hosting control panel, look for a setting such as Force HTTPS and turn it on."),
            _("If there is no such setting, ask your developer to add a permanent (301) redirect from http:// to "
              "https://. A 301 tells browsers and search engines that the move is permanent."),
            _("Open your domain with http:// to make sure it moves to https, then run a new check."),
        ],
    },
    "web.tls_trust": {
        "problem": _("Browsers do not trust your site's certificate, or it does not cover this exact address. The "
                     "certificate is the ID card that proves the site really is yours."),
        "effects": [
            _("Visitors see a full-page security warning, and most of them leave."),
            _("Customers get used to clicking past warnings, which makes real attacks easier."),
        ],
        "steps": [
            _("Open your site in a browser and read the warning: it says whether the certificate is self-signed, "
              "made for another name, or missing part of its chain."),
            _("Install a certificate from a trusted authority (your hosting company usually provides one) that "
              "covers both your domain and www."),
            _("Make sure the full chain, including the intermediate certificates, is installed, then run a new "
              "check."),
        ],
    },
    "web.tls_expiry": {
        "problem": _("Your site's certificate has expired or will expire soon. A certificate is valid only for a "
                     "fixed period and must be renewed."),
        "effects": [
            _("On the expiry day, browsers block the site with a security warning."),
            _("Orders, bookings and contact forms stop working until it is renewed."),
        ],
        "steps": [
            _("Renew the certificate now from your hosting control panel or from the company that issued it."),
            _("Turn on automatic renewal so this does not happen again. Free certificates last only 90 days, so "
              "renewal has to be automatic."),
            _("Run a new check in HISN to confirm the new date."),
        ],
    },
    "web.hsts": {
        "problem": _("Your site does not send the HSTS header. This header tells the browser to always open your "
                     "site over HTTPS, even if the visitor types http."),
        "effects": [
            _("On public Wi-Fi, such as in a café or an airport, an attacker can push visitors to the unencrypted "
              "version and read what they type."),
        ],
        "steps": [
            _("First make sure HTTPS works on every page of the site and on www."),
            _("Ask your developer or hosting company to add this header to HTTPS responses: "
              "Strict-Transport-Security: max-age=31536000"),
            _("The number is one year in seconds, so the browser remembers the rule for a year. Then run a new "
              "check."),
        ],
    },
    "web.headers": {
        "problem": _("Some protective headers are missing from your site. These are short instructions the site "
                     "sends to the browser to block well-known attacks."),
        "effects": [
            _("Another site can show your pages inside a hidden frame and trick visitors into clicking."),
            _("If a harmful script gets into a page, nothing limits what it can do."),
        ],
        "steps": [
            _("Ask your developer or hosting company to add these headers: X-Content-Type-Options: nosniff, "
              "X-Frame-Options: SAMEORIGIN and Referrer-Policy: strict-origin-when-cross-origin."),
            _("Add a Content-Security-Policy last and test it carefully, because a strict policy can break parts "
              "of the site."),
            RECHECK,
        ],
    },
    "web.cookies": {
        "problem": _("Some of your site's cookies are missing protection flags. Cookies are small files the site "
                     "keeps in the browser, and some of them keep the user signed in."),
        "effects": [
            _("A sign-in cookie without Secure can be sent over an unencrypted connection and stolen."),
            _("Without HttpOnly, a harmful script on the page can read the cookie and take over the account."),
        ],
        "steps": [
            _("Ask your developer to add Secure to every cookie, so it is sent only over HTTPS."),
            _("Add HttpOnly to sign-in (session) cookies, so scripts on the page cannot read them."),
            _("Add SameSite=Lax so other sites cannot send them with their requests, then run a new check."),
        ],
    },
    "web.tech_banner": {
        "problem": _("Your site reveals the exact version of the software it runs on, such as the server or "
                     "framework version, in its responses."),
        "effects": [
            _("Attackers can quickly look up known weaknesses for that exact version."),
            _("It breaks nothing by itself, but it makes an attacker's job easier."),
        ],
        "steps": [
            _("Ask your developer or hosting company to hide version numbers in the Server and X-Powered-By "
              "headers."),
            _("Keep the software itself updated: hiding the number does not fix an old version."),
            RECHECK,
        ],
    },
    "web.mixed_content": {
        "problem": _("Your home page loads some images, scripts or styles over plain http, even though the page "
                     "itself uses HTTPS."),
        "effects": [
            _("An attacker on the same network can swap an unencrypted script for a harmful one."),
            _("Browsers block some of these files or remove the lock icon, so parts of the page may break."),
        ],
        "steps": [
            _("Open the technical results in HISN to see which addresses still start with http://."),
            _("Ask your developer to change them to https://, or to remove files that are no longer used."),
            RECHECK,
        ],
    },
    "web.exposure": {
        "problem": _("Files that should stay private can be downloaded from your site, for example a settings file "
                     "(.env) or a code history folder (.git)."),
        "effects": [
            _("These files often hold passwords, database keys or API keys."),
            _("Anyone who finds them can take over the site or its data."),
        ],
        "steps": [
            _("Ask your developer or hosting company to block or delete these files on the server today."),
            _("Change every password and key that was in them, because you have to assume someone already "
              "copied them."),
            RECHECK,
        ],
    },
    "web.tls_versions": {
        "problem": _("Your server still accepts old encryption versions (TLS 1.0 or 1.1) that are no longer "
                     "considered safe."),
        "effects": [
            _("Known weaknesses in these versions can let an attacker read or change traffic."),
            _("Security standards, such as PCI DSS for card payments, do not allow them."),
        ],
        "steps": [
            _("Ask your hosting company or developer to allow only TLS 1.2 and TLS 1.3."),
            _("If you use Cloudflare, set Minimum TLS Version to TLS 1.2."),
            RECHECK,
        ],
    },
    "web.security_txt": {
        "problem": _("Your site's security.txt file is missing or expired. This file tells security researchers "
                     "how to reach you if they find a weakness."),
        "effects": [
            _("Someone who finds a problem may not know how to warn you, so it stays open longer."),
            _("It is a small step and does not change your score."),
        ],
        "steps": [
            _("Create or update the text file at /.well-known/security.txt on your HTTPS site."),
            _("Set Contact: mailto:your-address. On a separate Expires: line, give a future date and time less "
              "than a year away, using the format YYYY-MM-DDTHH:MM:SSZ for UTC."),
            RECHECK,
        ],
    },
    "email.mta_sts": {
        "problem": _("Your domain has no MTA-STS policy. MTA-STS tells other mail servers to always use encryption "
                     "when they send email to you."),
        "effects": [
            _("An attacker on the network can force incoming email to travel without encryption and read it."),
        ],
        "steps": [
            _("Publish a policy file at https://mta-sts.your-domain/.well-known/mta-sts.txt with mode: testing "
              "and your mail servers."),
            _("Add a TXT record named _mta-sts with the value v=STSv1; id= followed by today's date."),
            _("After a few weeks without problems, change mode to enforce, then run a new check."),
        ],
    },
    "domain.expiry": {
        "problem": _("Your domain registration expires soon. A domain is rented for a fixed period, and it stops "
                     "working if it is not renewed."),
        "effects": [
            _("Your website and your email stop at the same time."),
            _("After the grace period anyone can register the name, including someone who wants to pretend to be "
              "you."),
        ],
        "steps": [
            _("Sign in at the company you bought the domain from and renew it now, preferably for more than one "
              "year."),
            _("Turn on automatic renewal and make sure the payment card on file is valid."),
            _("Check that the contact email on the domain is one you read, because renewal warnings go there."),
        ],
    },
}


def guidance_for(code):
    """Problem, effects and steps for one control, in the active language."""
    known = GUIDANCE.get(code)
    if known:
        return {
            "problem": str(known["problem"]),
            "effects": [str(text) for text in known["effects"]],
            "steps": [str(text) for text in known["steps"]],
        }
    control = control_for(code)
    return {"problem": str(control.impact), "effects": [], "steps": [str(control.remediation)]}
