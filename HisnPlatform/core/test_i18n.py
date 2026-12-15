import polib
from django.test import SimpleTestCase

from core.i18n_audit import missing_translations, po_path, python_msgids, template_msgids


class ArabicCatalogTests(SimpleTestCase):
    """F05-3: every user-facing string has an Arabic translation."""

    def test_no_string_is_missing_in_arabic(self):
        self.assertEqual(missing_translations(), [])

    def test_no_fuzzy_or_empty_entries(self):
        catalog = polib.pofile(str(po_path()))
        self.assertEqual([e.msgid for e in catalog.fuzzy_entries()], [])
        self.assertEqual([e.msgid for e in catalog.untranslated_entries()], [])

    def test_compiled_catalog_is_newer_than_source(self):
        mo = po_path().with_suffix(".mo")
        self.assertGreaterEqual(mo.stat().st_mtime, po_path().stat().st_mtime - 1)

    def test_extractor_reads_templates_and_python(self):
        found = template_msgids('{% load i18n %}{% translate "Hi" %}'
                                '{% blocktranslate with n=x %}<b>{{ n }}</b> left 5%{% endblocktranslate %}')
        self.assertEqual(found, {"Hi", "<b>%(n)s</b> left 5%%"})
        self.assertEqual(python_msgids('_("A")\ngettext_lazy("B")\nprint("C")'), {"A", "B"})


class FormatPlaceholderTests(SimpleTestCase):
    """Mirror `msgfmt --check-format` (run by `compilemessages` in the Docker build) for python-format."""

    # Arabic plural forms 0, 1 and 2 cover exactly one number, so they may leave out %(n)s.
    SINGLE_VALUE_FORMS = {0, 1, 2}

    def test_translations_keep_the_same_placeholders(self):
        import re

        directive = re.compile(r"%\((\w+)\)[sd]")
        valid = re.compile(r"%\(\w+\)[sd]|%%")
        problems = []
        for entry in polib.pofile(str(po_path())):
            if "python-format" not in entry.flags:
                continue
            expected = set(directive.findall(entry.msgid))
            if entry.msgid_plural:
                expected |= set(directive.findall(entry.msgid_plural))
                pairs = [(int(k), v) for k, v in entry.msgstr_plural.items()]
            else:
                pairs = [(None, entry.msgstr)]
            for form, text in pairs:
                names = set(directive.findall(text))
                if names - expected:
                    problems.append((entry.msgid, form, "extra", names - expected))
                missing = expected - names
                if missing and not (form in self.SINGLE_VALUE_FORMS and missing <= {"n", "count"}):
                    problems.append((entry.msgid, form, "missing", missing))
                if "%" in valid.sub("", text):
                    problems.append((entry.msgid, form, "stray %", text))
        self.assertEqual(problems, [])
