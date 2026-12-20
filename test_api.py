"""Backend tests. Run from the project root:  python -m unittest discover -s tests -v"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import app  # noqa: E402

VALID = {
    "name": "Gowsalya K.R.",
    "bio": "Computer Science Student",
    "image_url": "https://example.com/profile.jpg",
}


class ProfileAPITests(unittest.TestCase):
    def setUp(self):
        self.c = app.test_client()

    def post(self, **overrides):
        data = dict(VALID)
        data.update(overrides)
        return self.c.post("/profile", json=data)

    def assert_400(self, resp, fragment=None):
        self.assertEqual(resp.status_code, 400, resp.get_data(as_text=True))
        body = resp.get_json()
        self.assertFalse(body["success"])
        self.assertTrue(body["message"])
        if fragment:
            self.assertIn(fragment, body["message"])
        return body

    # 1. valid
    def test_valid_submission_200(self):
        r = self.post()
        self.assertEqual(r.status_code, 200)
        body = r.get_json()
        self.assertTrue(body["success"])
        self.assertTrue(body["message"])
        self.assertEqual(body["profile"], VALID)

    def test_values_are_trimmed(self):
        r = self.post(name="  Ada  ", bio="\n hello \n", image_url="  https://example.com/a.png ")
        self.assertEqual(r.status_code, 200)
        p = r.get_json()["profile"]
        self.assertEqual((p["name"], p["bio"], p["image_url"]), ("Ada", "hello", "https://example.com/a.png"))

    # 2. missing name
    def test_missing_name_400(self):
        data = dict(VALID)
        del data["name"]
        body = self.assert_400(self.c.post("/profile", json=data), "Name")
        self.assertEqual(body["field"], "name")

    def test_blank_or_whitespace_name_400(self):
        for bad in ("", "   ", "\t\n", None, 123, ["x"]):
            self.assert_400(self.post(name=bad), "Name")

    def test_name_too_long_400(self):
        self.assertEqual(self.post(name="a" * 60).status_code, 200)
        self.assert_400(self.post(name="a" * 61), "Name must not exceed")

    # 3. empty bio
    def test_empty_and_whitespace_bio_400(self):
        for bad in ("", "    ", "\n\n", None, 5):
            self.assert_400(self.post(bio=bad), "Bio")

    # 4. bio > 250
    def test_bio_length_limit(self):
        self.assertEqual(self.post(bio="x" * 250).status_code, 200)
        body = self.assert_400(self.post(bio="x" * 251), "Bio must not exceed 250 characters.")
        self.assertEqual(body["field"], "bio")
        # whitespace padding does not count against the limit after trimming
        self.assertEqual(self.post(bio="  " + "x" * 250 + "  ").status_code, 200)

    # 5. non-HTTPS image URL (+ unsafe schemes)
    def test_image_url_must_be_https(self):
        for bad in (
            "http://example.com/a.png",
            "ftp://example.com/a.png",
            "javascript:alert(1)",
            "JAVASCRIPT:alert(1)",
            "data:image/png;base64,AAAA",
            "file:///etc/passwd",
            "//example.com/a.png",
            "example.com/a.png",
            "https:/example.com",
            "",
            "   ",
        ):
            self.assert_400(self.post(image_url=bad), "Image URL")
        self.assert_400(self.post(image_url="http://example.com/a.png"), "must start with https://")

    def test_image_url_syntax(self):
        for bad in (
            "https://",
            "https://nodot",
            "https://exa mple.com/a.png",
            "https://example.com/a b.png",
            "https://-bad.com/a.png",
            "https://example.com:99999/a.png",
            "https://user:pass@example.com/a.png",
            "https://example.com\\@evil.com",
            "https://example.com/\n.png",
            "https://" + "a" * 64 + ".com/x.png",
            "https://example.com/" + "a" * 2100,
        ):
            self.assert_400(self.post(image_url=bad))
        for good in (
            "https://example.com/a.png",
            "https://images.example.co.uk/p/a.jpg?x=1&y=2#f",
            "https://example.com:8443/a.png",
            "https://93.184.216.34/a.png",
            "https://[2001:db8::1]/a.png",
            "https://bücher.example/a.png",
        ):
            self.assertEqual(self.post(image_url=good).status_code, 200, good)

    # 6. malformed JSON
    def test_malformed_json_400(self):
        for raw in ("{bad json", "", "not json", "[1,2]", '"string"', "null", "42"):
            r = self.c.post("/profile", data=raw, content_type="application/json")
            self.assert_400(r, "valid JSON")

    def test_wrong_content_type_still_handled(self):
        r = self.c.post("/profile", data="name=a", content_type="application/x-www-form-urlencoded")
        self.assert_400(r)

    # 7. HTML in bio is stored/returned verbatim (frontend renders via textContent)
    def test_html_returned_verbatim(self):
        r = self.post(bio="<b>hi</b>", name="<img src=x onerror=alert(1)>")
        self.assertEqual(r.status_code, 200)
        p = r.get_json()["profile"]
        self.assertEqual(p["bio"], "<b>hi</b>")
        self.assertEqual(p["name"], "<img src=x onerror=alert(1)>")
        self.assertEqual(r.mimetype, "application/json")

    # other
    def test_oversized_body_413_json(self):
        r = self.c.post("/profile", data="x" * 20000, content_type="application/json")
        self.assertEqual(r.status_code, 413)
        self.assertFalse(r.get_json()["success"])

    def test_error_routes_are_json(self):
        r = self.c.get("/profile")
        self.assertEqual(r.status_code, 405)
        self.assertFalse(r.get_json()["success"])
        r = self.c.get("/nope")
        self.assertEqual(r.status_code, 404)
        self.assertFalse(r.get_json()["success"])

    def test_unexpected_error_returns_clean_500(self):
        import app as app_module

        original = app_module.validate_name
        app_module.validate_name = lambda _: 1 / 0
        try:
            app.config["PROPAGATE_EXCEPTIONS"] = False
            r = self.post()
        finally:
            app_module.validate_name = original
        self.assertEqual(r.status_code, 500)
        body = r.get_json()
        self.assertFalse(body["success"])
        self.assertNotIn("ZeroDivision", body["message"])

    def test_homepage_and_security_headers(self):
        r = self.c.get("/")
        self.assertEqual(r.status_code, 200)
        self.assertIn(b"Digital Identity</span>", r.data)
        self.assertIn(b"Build a beautiful personal profile card in seconds.", r.data)
        self.assertEqual(r.headers["X-Content-Type-Options"], "nosniff")
        self.assertIn("script-src 'self'", r.headers["Content-Security-Policy"])


if __name__ == "__main__":
    unittest.main()
