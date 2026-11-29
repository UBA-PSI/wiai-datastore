"""The landing page (docs/site/landing.*): public, no login; the dashboard lives at /dashboard."""

import re
import unittest
import urllib.parse
from pathlib import Path

from wds_server.prompt import PRIVACY_DE, PRIVACY_EN

from .dash_helpers import DashCase
from .helpers import ServerTestCase

REPO_DOCS = Path(__file__).resolve().parents[2] / "docs" / "site"
BASE = "https://wiai.uni-bamberg.de/datastore"  # the default public_base


class Landing(ServerTestCase):
    def pages(self):
        return (("/datastore/", "de", PRIVACY_DE), ("/datastore/en", "en", PRIVACY_EN))

    def test_both_pages_are_public_html_with_the_official_sentence(self):
        for path, lang, sentence in self.pages():
            r = self.c.get(path)  # no cookie, no login
            self.assertEqual(r.status, 200, path)
            self.assertEqual(r.headers["content-type"], "text/html; charset=utf-8", path)
            self.assertIn(f'<html lang="{lang}">', r.text)
            self.assertIn(sentence, r.text, path)
            self.assertNotIn("{{", r.text)  # every placeholder is filled

    def test_headers_and_csp_allow_only_the_stylesheet(self):
        for path, _, _ in self.pages():
            r = self.c.get(path)
            csp = r.headers["content-security-policy"]
            self.assertIn("default-src 'none'", csp)
            self.assertIn("style-src 'self'", csp)
            self.assertNotIn("script-src", csp)
            self.assertNotIn("unsafe-inline", csp)
            self.assertIn("frame-ancestors 'none'", csp)
            self.assertEqual(r.headers["x-content-type-options"], "nosniff")
            self.assertEqual(r.headers["referrer-policy"], "no-referrer")
            self.assertIn("strict-transport-security", r.headers)
            self.assertEqual(r.headers["cache-control"], "no-cache")
            self.assertNotIn("<script", r.text)
            self.assertNotIn(" style=", r.text)
            self.assertNotIn("<style", r.text)

    def test_architecture_figure_is_inline_svg_without_style_or_script(self):
        words = {
            "de": ("Ihr Rechner", "WIAI Datastore", "nur verschlüsselte", "echte Daten ein", "mit Testdaten", "Internet"),
            "en": ("Your computer", "WIAI Datastore", "encrypted", "enters", "with test data", "Internet"),
        }
        for path, lang, _ in self.pages():
            text = self.c.get(path).text
            m = re.search(r'<figure class="arch">(.*?)</figure>', text, re.S)
            self.assertIsNotNone(m, path)
            fig = m.group(1)
            # a wide and a tall drawing (the tall one for narrow screens), each described in words
            self.assertEqual(fig.count("<svg "), 2, path)
            self.assertEqual(fig.count('role="img"'), 2, path)
            self.assertEqual(fig.count("aria-label="), 2, path)
            self.assertEqual(fig.count("<title>"), 2, path)
            self.assertIn("<figcaption>", fig)
            for w in words[lang]:
                self.assertIn(w, fig, (path, w))
            # the CSP allows only the stylesheet: no style attribute, no style element, no script, no event handler
            self.assertNotIn(" style=", text)
            self.assertNotIn("<style", text)
            self.assertNotIn("<script", text)
            self.assertIsNone(re.search(r"\son\w+=", fig), path)
        css = self.c.get("/datastore/landing.css").text
        self.assertIn(".arch .arch-tall", css)

    def test_head_is_served_like_get(self):
        for path, _, _ in self.pages():
            g, h = self.c.get(path), self.c.request("HEAD", path)
            self.assertEqual(h.status, 200)
            self.assertEqual(h.headers["content-type"], g.headers["content-type"])
            self.assertEqual(h.headers["content-security-policy"], g.headers["content-security-policy"])

    def test_links_to_the_dashboard_and_between_the_languages(self):
        de, en = self.c.get("/datastore/").text, self.c.get("/datastore/en").text
        self.assertIn(f'href="{BASE}/dashboard?lang=de"', de)
        self.assertIn(f'href="{BASE}/dashboard?lang=en"', en)
        self.assertIn("Anmelden / Zum Dashboard", de)
        self.assertIn("Sign in / Go to dashboard", en)
        self.assertIn(f'hreflang="en" lang="en">English</a>', de)
        self.assertIn(f'href="{BASE}/en" hreflang="en"', de)
        self.assertIn(f'href="{BASE}/" hreflang="de"', en)
        for text in (de, en):
            self.assertIn(f'href="{BASE}/landing.css"', text)
            self.assertIn("https://github.com/UBA-PSI/wiai-datastore", text)  # the entry for developers
            # no link to the old home of the dashboard, no GitHub Pages
            self.assertNotIn(f'href="{BASE}/"><', text.replace(f'class="brand" href="{BASE}/"', ""))
            self.assertNotIn("github.io", text)
            for m in re.finditer(r'(?:href|src)="(https?://[^"]+)"', text):
                host = m.group(1).split("/")[2]
                self.assertTrue(host == "github.com" or host.endswith("uni-bamberg.de"), m.group(1))  # nothing else is linked

    def test_every_own_link_resolves(self):
        for path, _, _ in self.pages():
            text = self.c.get(path).text
            for m in re.finditer(r'href="' + re.escape(BASE) + r'(/[^"#?]*)', text):
                target = "/datastore" + m.group(1)
                if target.endswith("/dashboard"):
                    r = self.c.get(target)
                    self.assertEqual(r.status, 200, target)  # the login page
                    continue
                self.assertEqual(self.c.get(target).status, 200, target)

    def test_lang_parameter_leads_to_the_page_in_that_language(self):
        # old links to the dashboard home carried ?lang=; the landing page follows them
        for path, expected in (("/datastore/?lang=en", "/datastore/en"), ("/datastore/en?lang=de", "/datastore/")):
            r = self.c.get(path)
            self.assertEqual((r.status, r.headers["location"]), (302, expected), path)
        for path in ("/datastore/?lang=de", "/datastore/en?lang=en", "/datastore/?lang=xx"):
            self.assertEqual(self.c.get(path).status, 200, path)

    def test_stylesheet_is_served(self):
        r = self.c.get("/datastore/landing.css")
        self.assertEqual(r.status, 200)
        self.assertEqual(r.headers["content-type"], "text/css; charset=utf-8")
        self.assertEqual(r.headers["x-content-type-options"], "nosniff")
        self.assertIn(".button", r.text)
        self.assertEqual(self.c.request("HEAD", "/datastore/landing.css").status, 200)

    def test_no_slash_redirects_and_unknown_neighbours_are_404(self):
        self.assertEqual(self.c.get("/datastore").headers["location"], "/datastore/")
        r = self.c.get("/datastore/en/")
        self.assertEqual((r.status, r.headers["location"]), (308, "/datastore/en"))
        self.assertEqual(self.c.get("/datastore/nope").status, 404)

    def test_the_sources_carry_the_sentence_and_no_hard_coded_service_address(self):
        for name, sentence in (("landing.de.html", PRIVACY_DE), ("landing.en.html", PRIVACY_EN)):
            src = (REPO_DOCS / name).read_text(encoding="utf-8")
            self.assertEqual(src.count(sentence), 1, name)
            self.assertNotIn("wiai.uni-bamberg.de/datastore", src, name)
        self.assertNotIn("http", (REPO_DOCS / "landing.css").read_text(encoding="utf-8"))

    def test_base_comes_from_the_configuration(self):
        self.env.config.public_base = "https://example.test/datastore/"
        text = self.c.get("/datastore/en").text
        self.assertIn('href="https://example.test/datastore/dashboard?lang=en"', text)
        self.assertNotIn("wiai.uni-bamberg.de/datastore", text)

    def test_missing_sources_are_404(self):
        self.env.svc.docs_dir = Path("/nonexistent-wds-docs")
        for path in ("/datastore/", "/datastore/en", "/datastore/landing.css"):
            self.assertEqual(self.c.get(path).status, 404, path)


class DashboardMoved(DashCase):
    def test_landing_needs_no_login_and_the_dashboard_does(self):
        b = self.browser()
        self.assertEqual(b.get("/").status, 200)
        r = b.get("/dashboard")
        self.assertEqual(r.status, 200)
        self.assertIn("Anmeldung", r.text)  # the login page
        self.assertNotIn("Meine Apps", r.text)

    def test_dashboard_home_when_logged_in(self):
        a = self.staff()
        r = a.get("/dashboard")
        self.assertEqual(r.status, 200)
        self.assertIn("Meine Apps", r.text)
        self.assertEqual(r.headers["cache-control"], "no-store")
        self.assertIn('href="/datastore/dashboard"', r.text)  # navigation and brand stay in the dashboard
        # the landing page is the same for a logged-in person
        self.assertIn("Anmelden / Zum Dashboard", a.get("/").text)
        self.assertIn('<a href="/datastore/">Startseite</a>', r.text)  # the footer leads back to the landing page
        self.assertIn('<a href="/datastore/en">Start page</a>', a.get("/dashboard?lang=en").text)
        for path, lang in (("/", "de"), ("/en", "en")):  # sign in is also a button on the first screen
            self.assertIn(f'class="button secondary" href="{BASE}/dashboard?lang={lang}"', a.get(path).text)

    def test_trailing_slash_redirects_and_keeps_the_query(self):
        b = self.browser()
        r = b.get("/dashboard/")
        self.assertEqual((r.status, r.headers["location"]), (308, "/datastore/dashboard"))
        r = b.get("/dashboard/?lang=en")
        self.assertEqual((r.status, r.headers["location"]), (308, "/datastore/dashboard?lang=en"))

    def test_login_defaults_to_the_dashboard(self):
        b = self.browser()
        _, sent = self.start_login(b)
        self.assertEqual(sent["next"], "/datastore/dashboard")
        # a person who came from the landing page ends up in the dashboard
        c = self.browser()
        _, sent = self.start_login(c, "/datastore/")
        self.assertEqual(sent["next"], "/datastore/dashboard")
        r = c.get("/_lpmiddleware/login?token=" + urllib.parse.quote(self.login_token(sent["session_key"], next_path=sent["next"])))
        self.assertIn('url=/datastore/dashboard"', r.text)

    def test_protected_pages_send_a_logged_out_person_through_login_and_back(self):
        b = self.browser()
        r = b.get("/scopes/abc-123456")
        self.assertEqual(r.status, 303)
        self.assertEqual(r.headers["location"], "/datastore/login?next=%2Fdatastore%2Fscopes%2Fabc-123456")

    def test_logout_and_scope_deletion_return_to_the_dashboard(self):
        a = self.staff()
        r = a.post("/logout", {})
        self.assertEqual((r.status, r.headers["location"]), (303, "/datastore/dashboard"))
        a = self.staff("carol")
        scope = self.make_scope(a)
        r = a.post(f"/scopes/{scope}/delete", {"confirm": scope})
        self.assertEqual((r.status, r.headers["location"].split("?")[0]), (303, "/datastore/dashboard"))

    def test_language_links_of_the_dashboard_stay_on_the_dashboard(self):
        html = self.browser().get("/dashboard").text
        self.assertIn('hreflang="en" href="/datastore/dashboard?lang=en"', html)


if __name__ == "__main__":
    unittest.main()
