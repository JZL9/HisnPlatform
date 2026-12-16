from django.template import engines
from django.test import SimpleTestCase
from django.utils import translation

from core.templatetags.hisn import star_icons
from tickets.forms import RatingForm


def render(source, language="en", **context):
    with translation.override(language):
        return engines["django"].from_string("{% load hisn %}" + source).render(context)


class StarTests(SimpleTestCase):
    def test_ratings_round_to_half_stars(self):
        self.assertEqual(star_icons(5), ["star"] * 5)
        self.assertEqual(star_icons(4.5), ["star"] * 4 + ["star-half"])
        self.assertEqual(star_icons("4.74"), ["star"] * 4 + ["star-half"])
        self.assertEqual(star_icons(4.8), ["star"] * 5)
        self.assertEqual(star_icons(0), ["star-empty"] * 5)
        self.assertEqual(star_icons(None), ["star-empty"] * 5)
        self.assertEqual(star_icons(9), ["star"] * 5)

    def test_stars_are_named_for_screen_readers(self):
        html = render('{% include "partials/_stars.html" with value=3 %}')
        self.assertIn('role="img" aria-label="3 out of 5 stars"', html)
        self.assertEqual(html.count("#star-empty"), 2)

    def test_rating_form_is_a_radio_group_of_stars(self):
        form = RatingForm()
        html = render('{% include "partials/_form.html" %}', form=form)
        self.assertEqual(html.count("<fieldset"), 4)
        self.assertEqual(html.count('type="radio" name="stars"'), 5)
        self.assertIn('title="1 star"', html)
        self.assertIn('title="5 stars"', html)
        self.assertNotIn("form-control", html.split("<textarea")[0])
        self.assertIn("نجمتان", render('{% include "partials/_form.html" %}', language="ar", form=RatingForm()))


class RiyalTests(SimpleTestCase):
    def test_symbol_sits_left_of_the_number_with_a_space(self):
        html = render('{% riyal "1,800.00" %}')
        self.assertIn('dir="ltr"', html)
        self.assertLess(html.index("#riyal"), html.index("1,800.00"))
        self.assertIn("</svg> <span", html)
        self.assertIn('<span class="visually-hidden"> SAR</span>', html)
        self.assertIn('<span class="visually-hidden"> ريال</span>', render('{% riyal "5.00" %}', language="ar"))

    def test_symbol_sits_left_of_a_minus_sign(self):
        html = render('{% riyal "-50.00" %}')
        self.assertLess(html.index("#riyal"), html.index("-50.00"))

    def test_amount_is_escaped(self):
        self.assertIn("&lt;b&gt;", render("{% riyal amount %}", amount="<b>"))

    def test_sprite_has_the_official_symbol(self):
        from django.contrib.staticfiles import finders

        sprite = open(finders.find("img/icons.svg"), encoding="utf-8").read()
        self.assertIn('<symbol id="riyal" viewBox="0 0 1124.14 1256.39"', sprite)
        for name in ("star", "star-half", "star-empty", "hourglass"):
            self.assertIn(f'<symbol id="{name}"', sprite)
