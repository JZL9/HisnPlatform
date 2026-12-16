from django.http import Http404, HttpResponse
from django.test import RequestFactory, SimpleTestCase, override_settings

from core.flags import UnknownFlag, flag_enabled, flag_required


@flag_required("marketplace")
def _view(request):
    return HttpResponse("ok")


class FlagTests(SimpleTestCase):
    """F0-FF1."""

    @override_settings(HISN_FLAGS_ON=[])  # independent of a developer's local .env
    def test_default_off_returns_404(self):
        with self.assertRaises(Http404):
            _view(RequestFactory().get("/"))

    @override_settings(HISN_FLAGS_ON=["marketplace"])
    def test_enabled_by_setting(self):
        self.assertEqual(_view(RequestFactory().get("/")).content, b"ok")

    @override_settings(HISN_FLAGS_ON=["staff_console"], HISN_FLAGS_OFF=["staff_console"])
    def test_off_wins_over_on(self):
        self.assertFalse(flag_enabled("staff_console"))

    def test_unknown_flag_raises(self):
        with self.assertRaises(UnknownFlag):
            flag_enabled("marketplcae")
        with self.assertRaises(UnknownFlag):
            flag_required("nope")
