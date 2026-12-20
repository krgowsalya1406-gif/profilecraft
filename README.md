# ProfileCraft

**Your Identity. Your Story. Your Digital Card.**

A premium full-stack user profile card generator built with Python Flask, JavaScript and REST APIs.

![ProfileCraft hero](docs/hero.png)

## Overview

ProfileCraft lets anyone build a shareable digital profile card in seconds. You enter a name, a short bio and a profile image URL; the browser sends them as JSON to a Flask backend, the backend validates everything and returns the cleaned profile, and the card is then **built from that server response**, never directly from the form values.

There are no frontend frameworks and no database. The only Python dependency is Flask (plus Gunicorn for production use).

## Screenshots

**Valid submission** (HTTP 200, card built from the server response)

![Valid submission](docs/valid-submission.png)

**Invalid submission** (HTTP 400, the server's error message is shown in the UI)

![Invalid submission](docs/invalid-submission.png)

| Dark mode | Mobile |
|---|---|
| ![Dark mode](docs/dark-mode.png) | <img src="docs/mobile.png" width="260" alt="Mobile layout"> |

## Features

**Core**
- `POST /profile` REST endpoint with strict server-side validation
- Profile card generated dynamically from the Flask JSON response
- Fetch API with a loading spinner; no page reloads
- Clear backend error messages shown in the UI (the offending field is highlighted)
- Required-field indicators, live character counter (bio, max 250) and inline hints
- Broken or blocked profile images fall back to a bundled default avatar

**Premium extras (all functional)**
- **Live preview**, visibly labelled *"Draft · not sent to server"* so it can't be confused with the server-generated card
- **Copy profile information** to the clipboard
- **Download the card as a PNG** (drawn on a canvas, 1200 px wide)
- **Reset** button that clears the form, preview and card
- **Image preview** thumbnail next to the URL field
- **Dark mode** (remembered, respects the OS preference on first visit)
- Toast notifications, responsive layout, card entrance animation
- About the Developer section

## Technology Stack

| Layer | Technology |
|---|---|
| Frontend | HTML5, CSS3, vanilla JavaScript (Fetch API, Canvas) |
| Backend | Python 3.9+, Flask |
| Transport | REST over HTTP, JSON |
| Production server | Gunicorn (optional) |

## Folder Structure

```
ProfileCraft/
├── app.py                  # Flask app, validation, routes, security headers
├── requirements.txt
├── README.md
├── .gitignore
├── templates/
│   └── index.html
├── static/
│   ├── css/style.css
│   ├── js/
│   │   ├── script.js       # form, fetch, card rendering, copy, PNG export
│   │   └── theme.js        # applies the saved theme before first paint
│   └── images/default-avatar.png
├── tests/
│   ├── test_api.py         # backend tests (unittest)
│   └── ui_test.py          # optional end-to-end browser tests (Playwright)
└── docs/                   # README screenshots
```

## Installation

Requires Python 3.9 or newer.

```bash
# 1. Clone the repository
git clone https://github.com/<your-username>/profilecraft.git
cd profilecraft

# 2. Create and activate a virtual environment
python3 -m venv venv
source venv/bin/activate            # Windows (PowerShell): venv\Scripts\Activate.ps1

# 3. Install dependencies
pip install -r requirements.txt
```

## Running the App

```bash
python app.py
```

Open <http://127.0.0.1:5000>.

Optional environment variables: `PORT` (default `5000`), `HOST` (default `127.0.0.1`), `FLASK_DEBUG=1` (debug mode with auto-reload).

Production-style start:

```bash
gunicorn app:app --bind 0.0.0.0:8000
```

## API Documentation

### `POST /profile`

Validates a profile and returns the cleaned version.

**Request**

```json
{
  "name": "Gowsalya K.R.",
  "bio": "Computer Science Student",
  "image_url": "https://example.com/profile.jpg"
}
```

**Validation rules** (leading and trailing whitespace is trimmed first)

| Field | Rules |
|---|---|
| `name` | Required, not whitespace-only, max **60** characters, no control characters |
| `bio` | Required, not whitespace-only, max **250** characters |
| `image_url` | Required, must start with `https://`, must be a syntactically valid URL (valid host, port, no spaces, no embedded credentials), max 2048 characters. `javascript:`, `data:`, `http:`, `file:` and all other schemes are rejected |

**Success: HTTP 200**

```json
{
  "success": true,
  "message": "Profile generated successfully.",
  "profile": {
    "name": "Gowsalya K.R.",
    "bio": "Computer Science Student",
    "image_url": "https://example.com/profile.jpg"
  }
}
```

**Validation failure: HTTP 400**

```json
{
  "success": false,
  "message": "Bio must not exceed 250 characters.",
  "field": "bio"
}
```

`field` (`name`, `bio` or `image_url`) is included when the error belongs to a specific input.

**Other responses:** `400` malformed or non-object JSON · `404` unknown route · `405` wrong method · `413` body over 16 KB · `500` unexpected error (generic message, details only go to the server log). All error responses are JSON.

**Try it**

```bash
curl -i -X POST http://127.0.0.1:5000/profile \
  -H "Content-Type: application/json" \
  -d '{"name":"Gowsalya K.R.","bio":"Computer Science Student","image_url":"https://example.com/profile.jpg"}'

# 400 example
curl -i -X POST http://127.0.0.1:5000/profile \
  -H "Content-Type: application/json" \
  -d '{"name":"Ann","bio":"hi","image_url":"http://example.com/a.png"}'
```

### `GET /`

Serves the single-page UI.

## Security Implementation

- **No `innerHTML` anywhere.** Name, bio and every other piece of user text is set with `textContent`, so `<b>hi</b>` is displayed literally as `<b>hi</b>`.
- **The card comes from the server.** The client renders only the validated, trimmed profile object returned by Flask.
- **Server-side validation is authoritative.** Client-side hints are advisory; every submission goes to the server regardless.
- **Image URL allow-list.** Only `https://` is accepted, with host, port, whitespace and credential checks. Unsafe schemes (`javascript:`, `data:` …) never reach the page. The client also refuses to set an `img` source that isn't `https://`.
- **Broken image fallback.** An `onerror` handler swaps in the bundled avatar (once, so it can't loop).
- **Content Security Policy** (`script-src 'self'; style-src 'self'; object-src 'none'; frame-ancestors 'none'` …), `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY` and a strict `Referrer-Policy`. There are no inline scripts or inline styles in the HTML.
- **Request size limit** (16 KB) and clean JSON error handling, with no stack traces exposed.
- Remote images are loaded with `referrerpolicy="no-referrer"`. The server never fetches the image URL itself, so there is no server-side request forgery surface.

**PNG export and CORS:** browsers only let a canvas export a cross-origin image if the image host allows it. When it doesn't, the PNG is generated with the default avatar and you're told so in a toast.

## Testing

Backend tests (no extra dependencies):

```bash
python -m unittest discover -s tests -v
```

Covers: valid submission (200), missing / blank / non-string name, empty and whitespace-only bio, bio at 250 and 251 characters, non-HTTPS and unsafe-scheme image URLs, URL syntax edge cases, malformed JSON, trimming, HTML returned verbatim, oversized bodies, JSON 404/405/500, and security headers.

Optional end-to-end browser tests (real Chromium, with the image host mocked at the network layer):

```bash
pip install playwright
playwright install chromium
python tests/ui_test.py
```

Covers every scenario below plus the form, live preview, copy, PNG download, dark mode and layouts at 1280, 820 and 390 px wide.

| # | Scenario | Where it's tested |
|---|---|---|
| 1 | Valid submission returns HTTP 200 | both suites |
| 2 | Missing name returns HTTP 400 | both |
| 3 | Empty bio returns HTTP 400 | both |
| 4 | Bio over 250 characters returns HTTP 400 | both |
| 5 | Image URL without HTTPS returns HTTP 400 | both |
| 6 | Malformed JSON handled correctly | both |
| 7 | HTML in bio shown as text | browser suite (rendering), backend (verbatim) |
| 8 | Card uses the backend response | browser suite (tampers with the response and checks the card follows it) |
| 9 | Broken image URL shows fallback | browser suite |
| 10 | Works on mobile and desktop | browser suite (no horizontal overflow at 390, 820, 1280 px) |

**Manual check:** run the app, enter `<b>hi</b>` as the bio and generate a card. It must appear exactly as typed, not bold.

## Future Enhancements

- Multiple card themes and layouts
- Social links, job title and location fields
- Save and share cards via a unique link (database-backed)
- Image upload with server-side validation and resizing
- QR code for the card
- Internationalisation

## About the Developer

**Gowsalya K.R.**: Aspiring Software Developer | Full-Stack Web Developer | AI & ML Enthusiast

I'm a Computer Science and Engineering student passionate about developing practical digital solutions and exploring modern technologies.

GitHub: <https://github.com/krgowsalya1406-gif>

## License

MIT. Use it however you like.
