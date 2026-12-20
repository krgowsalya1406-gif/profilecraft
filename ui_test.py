"""End-to-end browser tests (optional; needs Playwright + Chromium).

    pip install playwright && playwright install chromium
    python tests/ui_test.py

Starts its own Flask server on port 5058. Remote images are mocked at the network
layer (https://images.example.com/*) so results are deterministic and offline-safe.
"""
import io
import json
import os
import subprocess
import sys
import time

from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PORT = "5058"
URL = f"http://127.0.0.1:{PORT}/"
HEAD_COLOR = (240, 190, 150)


def make_photo():
    img = Image.new("RGB", (400, 400))
    d = ImageDraw.Draw(img)
    for y in range(400):
        d.line([(0, y), (400, y)], fill=(40 + y // 6, 120 + y // 8, 190))
    d.ellipse((50, 270, 350, 560), fill=(35, 55, 110))
    d.ellipse((120, 90, 280, 290), fill=HEAD_COLOR)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


PHOTO = make_photo()
results = []


def check(name, cond, extra=""):
    results.append((name, bool(cond)))
    print(("PASS  " if cond else "FAIL  ") + name + (f"  [{extra}]" if extra and not cond else ""))


def close(a, b, tol=28):
    return all(abs(x - y) <= tol for x, y in zip(a[:3], b[:3]))


def mock_images(ctx):
    def handler(route):
        path = route.request.url.split("images.example.com")[1]
        if path.startswith("/ok"):
            route.fulfill(status=200, body=PHOTO, content_type="image/png",
                          headers={"Access-Control-Allow-Origin": "*"})
        elif path.startswith("/nocors"):
            # Playwright's fulfill() auto-adds CORS headers, so simulate a host that sends none:
            # a CORS-mode image load (crossOrigin="anonymous") carries an Origin header and
            # fails exactly as it would in a real browser; a plain <img> load succeeds.
            if "origin" in route.request.headers:
                route.abort()
            else:
                route.fulfill(status=200, body=PHOTO, content_type="image/png")
        else:  # /broken.png and anything else
            route.fulfill(status=404, body="nope")
    ctx.route("https://images.example.com/**", handler)


def poll(pg, expr, timeout=8.0):
    """Wait until a JS expression is truthy. Playwright's built-in JS waiter uses eval(),
    which the app's strict CSP correctly blocks, so we poll via pg.evaluate instead."""
    end = time.time() + timeout
    while time.time() < end:
        if pg.evaluate(expr):
            return True
        time.sleep(0.05)
    raise TimeoutError("condition never became true: " + expr)


def fill(pg, name="", bio="", url=""):
    pg.fill("#name", name)
    pg.fill("#bio", bio)
    pg.fill("#image_url", url)


def submit(pg):
    with pg.expect_response("**/profile") as info:
        pg.click("#submit-btn")
    return info.value


def main():
    env = dict(os.environ, PORT=PORT)
    srv = subprocess.Popen([sys.executable, "app.py"], cwd=ROOT, env=env,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(2)
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            ctx = browser.new_context(viewport={"width": 1280, "height": 900}, accept_downloads=True)
            ctx.grant_permissions(["clipboard-read", "clipboard-write"], origin=URL.rstrip("/"))
            mock_images(ctx)
            pg = ctx.new_page()
            problems, dialogs = [], []
            pg.on("pageerror", lambda e: problems.append("pageerror: " + str(e)))
            pg.on("console", lambda m: problems.append(m.text)
                  if m.type == "error" and "Failed to load resource" not in m.text else None)
            pg.on("dialog", lambda d: (dialogs.append(d.message), d.dismiss()))
            pg.goto(URL)

            # ---- layout / content
            check("nav: logo, Home, About, GitHub link, theme toggle",
                  pg.locator(".logo-text").inner_text() == "ProfileCraft"
                  and pg.locator(".nav-link", has_text="Home").count() == 1
                  and pg.locator(".nav-link", has_text="About").count() == 1
                  and pg.get_attribute(".nav-gh", "href") == "https://github.com/krgowsalya1406-gif"
                  and pg.locator("#theme-toggle").count() == 1)
            check("hero heading + subtitle",
                  "Create Your Digital Identity" in pg.inner_text("h1")
                  and "Build a beautiful personal profile card in seconds." in pg.inner_text(".hero-sub"))
            check("about the developer section",
                  "Gowsalya K.R." in pg.inner_text("#about") and "AI & ML Enthusiast" in pg.inner_text("#about")
                  and pg.get_attribute("#about a", "href") == "https://github.com/krgowsalya1406-gif")
            check("required indicators on 3 fields", pg.locator(".req").count() == 3)

            # ---- live preview, clearly distinct, + image preview
            pg.fill("#name", "Live Name")
            pg.fill("#bio", "Live bio text")
            pg.fill("#image_url", "https://images.example.com/ok.png")
            poll(pg, "document.getElementById('live-avatar').src.includes('images.example.com/ok.png')")
            check("live preview updates as you type",
                  pg.inner_text("#live-name") == "Live Name" and pg.inner_text("#live-bio") == "Live bio text")
            check("live preview labelled as draft / not server",
                  "not sent to server" in pg.inner_text(".tag-live"))
            check("form image thumbnail previews URL", "images.example.com/ok.png" in pg.get_attribute("#thumb-img", "src"))
            check("live preview did not create a server card", pg.locator(".pc-card").count() == 0)
            pg.fill("#bio", "x" * 251)
            check("char counter shows over-limit", pg.inner_text("#bio-count") == "251 / 250"
                  and "over" in pg.get_attribute("#bio-count", "class"))
            pg.click("#reset-btn")
            check("reset clears form + preview",
                  pg.input_value("#name") == "" and pg.input_value("#bio") == ""
                  and pg.input_value("#image_url") == "" and pg.inner_text("#live-name") == "Your name"
                  and pg.inner_text("#bio-count") == "0 / 250")

            # ---- 1. valid submission -> 200, loading indicator, card built
            pg.reload()
            pg.evaluate("""() => { window.__saw = false;
              const b = document.getElementById('submit-btn');
              new MutationObserver(() => { if (b.classList.contains('is-loading') && b.disabled) window.__saw = true; })
                .observe(b, {attributes: true}); }""")
            fill(pg, "Gowsalya K.R.", "Computer Science Student", "https://images.example.com/ok.png")
            r = submit(pg)
            body = r.json()
            check("1. valid submission returns HTTP 200", r.status == 200 and body["success"] is True and body["profile"])
            pg.wait_for_selector(".pc-card")
            check("loading indicator shown during submit", pg.evaluate("window.__saw"))
            check("card shows name/bio + branding",
                  pg.inner_text(".pc-name") == "Gowsalya K.R." and pg.inner_text(".pc-bio") == "Computer Science Student"
                  and "ProfileCraft" in pg.inner_text(".pc-brand"))
            check("card has entrance animation class", "enter" in pg.get_attribute(".pc-card", "class"))
            check("button restored after submit", pg.inner_text("#submit-btn") == "Generate Profile Card"
                  and not pg.is_disabled("#submit-btn"))
            check("page did not reload (no navigation)", pg.evaluate("performance.getEntriesByType('navigation').length") == 1)

            # ---- 8. card built from backend response, not the form
            pg.reload()
            def tamper(route):
                resp = route.fetch()
                data = resp.json()
                data["profile"]["name"] = "SERVER-SAID-THIS"
                data["profile"]["bio"] = "bio from server"
                route.fulfill(response=resp, body=json.dumps(data))
            pg.route("**/profile", tamper)
            fill(pg, "form value name", "form value bio", "https://images.example.com/ok.png")
            submit(pg)
            pg.wait_for_selector(".pc-card")
            check("8. card uses backend response (tampered response is what renders)",
                  pg.inner_text(".pc-name") == "SERVER-SAID-THIS" and pg.inner_text(".pc-bio") == "bio from server")
            pg.unroute("**/profile")
            pg.reload()
            fill(pg, "   Ada Lovelace   ", "  trimmed bio  ", "  https://images.example.com/ok.png  ")
            submit(pg)
            pg.wait_for_selector(".pc-card")
            check("8b. server-trimmed values are what the card shows",
                  pg.inner_text(".pc-name") == "Ada Lovelace" and pg.inner_text(".pc-bio") == "trimmed bio")

            # ---- 2-5 invalid submissions
            def invalid(label, status_expected, name, bio, url, expect_text):
                pg.reload()
                fill(pg, name, bio, url)
                r = submit(pg)
                msg = r.json().get("message", "")
                pg.wait_for_selector("#form-error:not([hidden])")
                shown = pg.inner_text("#form-error")
                check(label, r.status == status_expected and not r.json()["success"]
                      and expect_text in msg and shown == msg and pg.locator(".pc-card").count() == 0,
                      f"{r.status} {msg!r} shown={shown!r}")
            ok_url = "https://images.example.com/ok.png"
            invalid("2. missing name returns 400 + message shown", 400, "", "bio", ok_url, "Name")
            invalid("2b. whitespace-only name returns 400", 400, "     ", "bio", ok_url, "Name")
            invalid("3. empty bio returns 400 + message shown", 400, "Ann", "", ok_url, "Bio")
            invalid("3b. whitespace-only bio returns 400", 400, "Ann", "   \n  ", ok_url, "Bio")
            invalid("4. bio > 250 chars returns 400", 400, "Ann", "y" * 251, ok_url, "Bio must not exceed 250 characters.")
            invalid("5. image URL without https returns 400", 400, "Ann", "bio", "http://images.example.com/ok.png", "must start with https://")
            invalid("5b. javascript: URL rejected", 400, "Ann", "bio", "javascript:alert(1)", "https://")
            invalid("5c. data: URL rejected", 400, "Ann", "bio", "data:image/png;base64,AAAA", "https://")
            invalid("5d. empty image URL rejected", 400, "Ann", "bio", "", "Image URL")
            pg.reload()
            fill(pg, "Ann", "bio", "http://x.com/a.png")
            submit(pg)
            check("error highlights the offending field", "invalid" in pg.get_attribute('.field[data-field="image_url"]', "class"))

            # ---- 6. malformed JSON
            pg.reload()
            res = pg.evaluate("""async () => {
              const out = [];
              for (const raw of ['{bad json', '', '[1,2,3]', 'null']) {
                const r = await fetch('/profile', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: raw});
                out.push([r.status, await r.json()]);
              }
              return out; }""")
            check("6. malformed JSON handled (400 + JSON error, no 500)",
                  all(s == 400 and b["success"] is False and b["message"] for s, b in res), str(res))

            # ---- 7. HTML displayed as text
            pg.reload()
            fill(pg, "<i>Name</i>", "<b>hi</b>", ok_url)
            submit(pg)
            pg.wait_for_selector(".pc-card")
            check("7. bio '<b>hi</b>' appears exactly as typed",
                  pg.inner_text(".pc-bio") == "<b>hi</b>" and pg.locator(".pc-card b").count() == 0)
            check("7b. name HTML shown as text", pg.inner_text(".pc-name") == "<i>Name</i>" and pg.locator(".pc-card i").count() == 0)
            pg.reload()
            fill(pg, "<img src=x onerror=alert(1)>", "<script>alert(2)</script><svg onload=alert(3)>", ok_url)
            submit(pg)
            pg.wait_for_selector(".pc-card")
            time.sleep(0.5)
            check("7c. XSS payloads inert (no dialog, no injected elements)",
                  not dialogs and pg.locator(".pc-card script, .pc-card svg").count() == 0
                  and pg.locator(".pc-name img").count() == 0 and "<script>alert(2)</script>" in pg.inner_text(".pc-bio"))

            # ---- 9. broken image -> fallback
            pg.reload()
            fill(pg, "Broken Img", "bio", "https://images.example.com/broken.png")
            submit(pg)
            pg.wait_for_selector(".pc-card")
            poll(pg, "document.querySelector('.pc-avatar img').dataset.fallback === '1'")
            src = pg.get_attribute(".pc-avatar img", "src")
            check("9. broken image shows default-avatar fallback",
                  src.endswith("/static/images/default-avatar.png")
                  and pg.evaluate("document.querySelector('.pc-avatar img').naturalWidth") > 0)
            check("9b. fallback toast shown", pg.locator(".toast.error", has_text="default avatar").count() >= 1)

            # ---- copy / download
            pg.reload()
            fill(pg, "Copy Me", "copy bio", ok_url)
            submit(pg)
            pg.wait_for_selector(".pc-card")
            pg.click("#copy-btn")
            clip = pg.evaluate("navigator.clipboard.readText()")
            check("copy profile information", clip == f"Name: Copy Me\nBio: copy bio\nImage: {ok_url}", repr(clip))

            with pg.expect_download() as dl:
                pg.click("#download-btn")
            path = "/tmp/pc_dl_ok.png"
            dl.value.save_as(path)
            im = Image.open(path).convert("RGB")
            check("download PNG: filename + dimensions",
                  dl.value.suggested_filename == "profilecraft-copy-me.png" and im.size[0] == 1200 and im.size[1] > 800,
                  f"{dl.value.suggested_filename} {im.size}")
            check("download PNG: contains the remote photo (CORS-enabled host)",
                  close(im.getpixel((600, 340)), HEAD_COLOR), str(im.getpixel((600, 340))))
            check("download PNG: gradient banner drawn", im.getpixel((300, 30))[2] > 180 and im.getpixel((300, 30))[0] < 150)

            pg.reload()
            fill(pg, "No Cors", "host blocks export", "https://images.example.com/nocors.png")
            submit(pg)
            pg.wait_for_selector(".pc-card")
            with pg.expect_download() as dl2:
                pg.click("#download-btn")
            dl2.value.save_as("/tmp/pc_dl_nocors.png")
            im2 = Image.open("/tmp/pc_dl_nocors.png").convert("RGB")
            check("download PNG: falls back gracefully when image host blocks CORS",
                  im2.size[0] == 1200 and not close(im2.getpixel((600, 340)), HEAD_COLOR)
                  and pg.locator(".toast", has_text="default avatar was used").count() >= 1)

            # ---- theme
            pg.click("#theme-toggle")
            check("dark mode toggles", pg.get_attribute("html", "data-theme") == "dark")
            pg.reload()
            check("dark mode persists", pg.get_attribute("html", "data-theme") == "dark")
            pg.click("#theme-toggle")

            check("no JS errors / CSP violations in console", not problems, str(problems))
            check("no alert dialogs fired", not dialogs)

            # ---- 10. responsive
            for label, w, h in (("desktop 1280", 1280, 900), ("tablet 820", 820, 1100), ("mobile 390", 390, 844)):
                c2 = browser.new_context(viewport={"width": w, "height": h}, is_mobile=(w < 500), accept_downloads=True)
                mock_images(c2)
                p2 = c2.new_page()
                p2.goto(URL)
                fill(p2, "Responsive User", "A reasonably long bio " * 8, ok_url)
                submit(p2)
                p2.wait_for_selector(".pc-card")
                time.sleep(0.9)
                sw = p2.evaluate("document.documentElement.scrollWidth")
                card_w = p2.evaluate("document.querySelector('.pc-card').getBoundingClientRect().width")
                check(f"10. {label}px: no horizontal overflow, card fits", sw <= w and card_w <= w, f"sw={sw} card={card_w}")
                c2.close()
            browser.close()
    finally:
        srv.terminate()

    passed = sum(ok for _, ok in results)
    print(f"\nSUMMARY: {passed} / {len(results)} browser checks passed")
    sys.exit(0 if passed == len(results) else 1)


if __name__ == "__main__":
    main()
