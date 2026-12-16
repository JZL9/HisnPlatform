from django.test import TestCase, override_settings
from django.urls import reverse

from core.testing import make_domain, make_user, make_workspace, use_workspace
from domains.models import Domain
from domains.views import PAGE_SIZE


@override_settings(LANGUAGE_CODE="en")
class DomainListFilterTests(TestCase):
    def setUp(self):
        self.owner = make_user("owner")
        self.org, _ = make_workspace("Acme", owner=self.owner, plan="business")
        use_workspace(self.client, self.owner, self.org)
        self.url = reverse("domains:index")

    def _names(self, response):
        return [row["domain"].name for row in response.context["rows"]]

    def test_search_matches_name_and_label(self):
        make_domain(self.org, "shop.example")
        blog = make_domain(self.org, "blog.example")
        blog.label = "Marketing site"
        blog.save()
        self.assertEqual(self._names(self.client.get(self.url, {"q": "shop"})), ["shop.example"])
        self.assertEqual(self._names(self.client.get(self.url, {"q": "marketing"})), ["blog.example"])

    def test_status_filter_and_unknown_status_is_ignored(self):
        make_domain(self.org, "done.example", verified=True)
        make_domain(self.org, "wait.example", verified=False)
        self.assertEqual(self._names(self.client.get(self.url, {"status": Domain.Status.PENDING})), ["wait.example"])
        response = self.client.get(self.url, {"status": "bogus"})
        self.assertEqual(len(self._names(response)), 2)
        self.assertEqual(response.context["status"], "")

    def test_only_this_workspace_is_searched(self):
        other, _ = make_workspace("Other", owner=make_user("other"))
        make_domain(other, "secret.example")
        make_domain(self.org, "mine.example")
        self.assertEqual(self._names(self.client.get(self.url, {"q": "example"})), ["mine.example"])

    def test_pagination_keeps_filters(self):
        for i in range(PAGE_SIZE + 2):
            make_domain(self.org, f"site{i:02d}.example")
        response = self.client.get(self.url, {"q": "site"})
        self.assertEqual(len(response.context["rows"]), PAGE_SIZE)
        self.assertContains(response, "q=site&amp;page=2")
        self.assertEqual(len(self.client.get(self.url, {"q": "site", "page": 2}).context["rows"]), 2)

    def test_no_match_state(self):
        make_domain(self.org, "shop.example")
        response = self.client.get(self.url, {"q": "zzz"})
        self.assertContains(response, "No matching domains")
