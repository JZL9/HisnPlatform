from dataclasses import dataclass

from django.utils.translation import gettext_lazy as _


@dataclass(frozen=True)
class Control:
    code: str
    category: str
    weight: int
    title: str
    proves: str
    impact: str
    remediation: str


CONTROLS = {
    control.code: control
    for control in [
        Control(
            "email.spf", "email", 10,
            _("SPF policy for sending mail"),
            _("Shows which servers the domain says may send its email. It cannot prove every sender is listed."),
            _("Without a strict SPF record, criminals can more easily send email that looks like it came from your company."),
            _("Publish one TXT record at the domain root that starts with v=spf1, lists your mail providers, and ends with -all or ~all."),
        ),
        Control(
            "email.dmarc", "email", 15,
            _("DMARC policy"),
            _("Shows the published DMARC policy. It cannot show how receiving servers apply it."),
            _("Without DMARC, receivers do not know to reject fake email using your domain, and you get no reports about it."),
            _("Publish a TXT record at _dmarc.<domain> such as v=DMARC1; p=quarantine; rua=mailto:<reports address>, then move to p=reject once reports look clean."),
        ),
        Control(
            "email.dkim", "email", 10,
            _("DKIM public key"),
            _("Shows whether a public key is published for the selector you gave. A published key alone does not prove mail is being signed."),
            _("DKIM lets receivers confirm your messages were not altered and really came from your mail service."),
            _("Turn on DKIM signing in your mail service and publish the TXT record it gives you at <selector>._domainkey.<domain>."),
        ),
        Control(
            "dns.caa", "dns", 3,
            _("Certificate authority restriction (CAA)"),
            _("Shows whether a CAA record limits which certificate authorities may issue certificates for this domain."),
            _("Without CAA, any public certificate authority may issue a certificate for your domain, so a mistake or fraud at one of them is easier to exploit."),
            _("Ask your DNS host to add a CAA record such as 0 issue \"letsencrypt.org\" for each certificate authority you use."),
        ),
        Control(
            "dns.dnssec", "dns", 5,
            _("DNSSEC signing"),
            _("Shows whether a DS record exists at the parent zone and whether the resolver reported validation."),
            _("DNSSEC makes it harder to redirect visitors or email by forging DNS answers."),
            _("Enable DNSSEC at your DNS host, then add the DS record it gives you at your domain registrar."),
        ),
        Control(
            "web.https", "web", 15,
            _("Website reachable over HTTPS"),
            _("Shows whether the root address answered over HTTPS from our checker at the time of the check."),
            _("Visitors and customers cannot reach a secure version of your site."),
            _("Make sure your web host serves the site on port 443 with a valid certificate."),
        ),
        Control(
            "web.redirect", "web", 10,
            _("HTTP redirects to HTTPS"),
            _("Shows where plain HTTP sends visitors. Only the first response is read; redirects are not followed."),
            _("Visitors who type the address without https may stay on an unencrypted connection."),
            _("Configure a permanent (301) redirect from http:// to https:// on the same host."),
        ),
        Control(
            "web.tls_trust", "web", 15,
            _("Certificate trusted and matches the name"),
            _("Shows whether a standard browser trust store accepted the certificate for this exact name."),
            _("Browsers show a security warning and customers may leave or be intercepted."),
            _("Install a certificate from a trusted authority that covers this exact host name, including the full chain."),
        ),
        Control(
            "web.tls_expiry", "web", 10,
            _("Certificate expiry"),
            _("Shows the expiry date of the certificate that was served."),
            _("When the certificate expires, the site shows a blocking security warning."),
            _("Renew the certificate before it expires, ideally with automatic renewal."),
        ),
        Control(
            "web.hsts", "web", 5,
            _("HSTS header"),
            _("Shows whether the HTTPS response told browsers to always use HTTPS."),
            _("Without HSTS, a visitor on a hostile network can be downgraded to plain HTTP."),
            _("Send Strict-Transport-Security: max-age=31536000 on HTTPS responses once HTTPS works everywhere."),
        ),
        Control(
            "web.headers", "web", 5,
            _("Browser security headers"),
            _("Shows which common protective headers were present on the home page response."),
            _("Missing headers make some browser attacks against your site easier."),
            _("Add X-Content-Type-Options: nosniff, a frame protection header, a Referrer-Policy and a Content-Security-Policy."),
        ),
        Control(
            "web.cookies", "web", 3,
            _("Cookie security flags"),
            _("Shows the Secure, HttpOnly and SameSite flags on cookies the home page sets. Cookie values are never stored."),
            _("Cookies without these flags can be sent over plain HTTP or read by injected scripts, which helps attackers take over sessions."),
            _("Set Secure and SameSite=Lax (or Strict) on every cookie, and HttpOnly on session and login cookies, in your web framework or server."),
        ),
        Control(
            "web.tech_banner", "web", 2,
            _("Software version banners"),
            _("Shows the server and software names and versions the site announces in its headers or page. It cannot see software that is not announced."),
            _("Announced versions tell attackers exactly which known weaknesses to try; outdated versions may no longer receive security fixes."),
            _("Update the announced software to a supported version, then hide version numbers in the Server and X-Powered-By headers and the generator tag."),
        ),
        Control(
            "web.mixed_content", "web", 3,
            _("Mixed content on the home page"),
            _("Shows whether the HTTPS home page loads scripts, styles, frames or images over plain HTTP. Only the home page is read."),
            _("Parts loaded over plain HTTP can be changed by anyone on the network, and browsers may block them or show a warning."),
            _("Change every http:// link to scripts, styles, frames and images on your pages to https://, or use relative links."),
        ),
        Control(
            "web.exposure", "web", 10,
            _("Sensitive files exposed"),
            _("Requests a short fixed list of well-known sensitive files (such as /.env and /.git/HEAD) once each and checks their content. It does not crawl or guess other paths."),
            _("Exposed configuration, source code or backup files can reveal passwords and keys, giving attackers direct access."),
            _("Remove these files from the public web folder or block them in your web server, then change any password or key they contained."),
        ),
        Control(
            "web.tls_versions", "web", 5,
            _("Old TLS versions disabled"),
            _("Shows whether the server still completes a connection using TLS 1.0 or 1.1."),
            _("TLS 1.0 and 1.1 have known weaknesses and are no longer accepted by modern browsers or compliance standards."),
            _("Allow only TLS 1.2 and TLS 1.3 in your web server, load balancer or CDN settings."),
        ),
        Control(
            "web.security_txt", "web", 0,
            _("Security contact published (security.txt)"),
            _("Shows whether /.well-known/security.txt is published with a contact and is not expired."),
            _("Without a published contact, people who find a weakness in your site may not know how to tell you."),
            _("Publish /.well-known/security.txt with Contact: and Expires: lines, as described in RFC 9116."),
        ),
        Control(
            "email.mta_sts", "email", 2,
            _("MTA-STS for incoming mail"),
            _("Shows whether an MTA-STS record is published at _mta-sts.<domain>. The policy file itself is not fetched."),
            _("Without MTA-STS, mail sent to you can be downgraded to an unencrypted connection by an attacker on the network."),
            _("Publish a policy file at https://mta-sts.<domain>/.well-known/mta-sts.txt and a TXT record v=STSv1; id=<date> at _mta-sts.<domain>."),
        ),
        Control(
            "domain.expiry", "domain", 0,
            _("Domain registration expiry"),
            _("Shows the expiry date published by the registry when reliable data is available."),
            _("If the domain registration lapses, your website and email stop working and the name could be taken."),
            _("Renew the domain with your registrar and turn on automatic renewal."),
        ),
        Control(
            "cloudflare.ssl_mode", "cloudflare", 0,
            _("Cloudflare encryption mode"),
            _("Shows the SSL/TLS encryption mode configured for the zone."),
            _("Off or Flexible means traffic between Cloudflare and your server is not properly encrypted."),
            _("In Cloudflare, go to SSL/TLS and choose Full (strict) after installing a valid certificate on your server."),
        ),
        Control(
            "cloudflare.always_https", "cloudflare", 0,
            _("Cloudflare Always Use HTTPS"),
            _("Shows whether Cloudflare redirects all plain HTTP requests to HTTPS."),
            _("Visitors may load pages over an unencrypted connection."),
            _("In Cloudflare, go to SSL/TLS, Edge Certificates and turn on Always Use HTTPS."),
        ),
        Control(
            "cloudflare.min_tls", "cloudflare", 0,
            _("Cloudflare minimum TLS version"),
            _("Shows the oldest TLS version Cloudflare accepts for the zone."),
            _("Old TLS versions have known weaknesses."),
            _("In Cloudflare, go to SSL/TLS, Edge Certificates and set Minimum TLS Version to 1.2."),
        ),
        Control(
            "m365.control", "microsoft365", 0,
            _("Microsoft Secure Score control"),
            _("Shows a control score reported by Microsoft Secure Score compared with its maximum."),
            _("Microsoft reports that this setting could better protect your accounts or data."),
            _("Open the control in the Microsoft Defender portal and follow its recommended action."),
        ),
        Control(
            "web.scanner", "web", 3,
            _("Scanner finding"),
            _("Found by an automated scanner (OWASP ZAP) during a pentest you authorized. A HISN specialist confirms it before it counts."),
            _("Automated scanners flag weaknesses attackers look for first, such as input that is reflected back unsafely."),
            _("Follow the fix suggested with the evidence, then run the pentest again to confirm it is gone."),
        ),
        Control(
            "imported", "imported", 0,
            _("Imported assessment finding"),
            _("Imported from an assessment you supplied. HISN did not verify it."),
            _("See the imported description."),
            _("See the imported remediation."),
        ),
    ]
}

SCORED_CONTROLS = {code: control for code, control in CONTROLS.items() if control.weight > 0}

SEVERITIES = ["critical", "high", "medium", "low", "info"]

SEVERITY_LABELS = {
    "critical": _("Critical"),
    "high": _("High"),
    "medium": _("Medium"),
    "low": _("Low"),
    "info": _("Info"),
}

REASONS = {
    "needs_ownership": _("Checked after you prove you own this domain."),
    "no_selector": _("No DKIM selector was given, so the key could not be looked up."),
    "dns_temporary": _("DNS did not answer in time. This does not mean the record is missing."),
    "registry_unsupported": _("The registry for this domain does not publish reliable expiry data we can read."),
    "dnssec_unvalidated": _("A DS record exists, but our resolver did not confirm validation."),
    "unreachable": _("The site did not answer over HTTPS."),
    "unsafe_target": _("The domain points to a private or reserved address, so it was not contacted."),
    "no_tls": _("No certificate was available because HTTPS did not answer."),
    "permission_or_plan": _("The provider did not return this setting. The token may lack permission or the plan may not include it."),
    "multiple_spf": _("More than one SPF record was found; receivers treat this as an error."),
    "provider_error": _("The provider returned an error."),
    "client_unsupported": _("Our checker cannot offer these old versions, so this could not be tested."),
    "no_cookies": _("The home page set no cookies."),
    "not_html": _("The home page did not return an HTML page."),
    "no_mail": _("The domain has no mail servers, so this does not apply."),
}


def control_for(code):
    return CONTROLS.get(code) or CONTROLS["imported"]
