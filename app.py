"""ProfileCraft - Flask backend for the User Profile Card Generator."""
import ipaddress
import os
import re
import unicodedata
from urllib.parse import urlsplit

from flask import Flask, jsonify, render_template, request
from werkzeug.exceptions import HTTPException

NAME_MAX = 60
BIO_MAX = 250
URL_MAX = 2048

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024  # profile payloads are tiny

_HOST_LABEL = re.compile(r"^(?!-)[a-z0-9-]{1,63}(?<!-)$")


class ValidationError(Exception):
    """Raised for invalid user input; carries the offending field name."""

    def __init__(self, message, field=None):
        super().__init__(message)
        self.message = message
        self.field = field


def _has_control_chars(value, allow=""):
    return any(unicodedata.category(ch) in ("Cc", "Cf") and ch not in allow for ch in value)


def validate_name(raw):
    if not isinstance(raw, str):
        raise ValidationError("Name is required.", "name")
    name = raw.strip()
    if not name:
        raise ValidationError("Name is required and cannot be only whitespace.", "name")
    if len(name) > NAME_MAX:
        raise ValidationError(f"Name must not exceed {NAME_MAX} characters.", "name")
    if _has_control_chars(name):
        raise ValidationError("Name contains invalid characters.", "name")
    return name


def validate_bio(raw):
    if not isinstance(raw, str):
        raise ValidationError("Bio is required.", "bio")
    bio = raw.strip()
    if not bio:
        raise ValidationError("Bio is required and cannot be only whitespace.", "bio")
    if len(bio) > BIO_MAX:
        raise ValidationError(f"Bio must not exceed {BIO_MAX} characters.", "bio")
    if _has_control_chars(bio, allow="\n\r\t"):
        raise ValidationError("Bio contains invalid characters.", "bio")
    return bio


def validate_image_url(raw):
    if not isinstance(raw, str):
        raise ValidationError("Image URL is required.", "image_url")
    url = raw.strip()
    if not url:
        raise ValidationError("Image URL is required.", "image_url")
    if len(url) > URL_MAX:
        raise ValidationError(f"Image URL must not exceed {URL_MAX} characters.", "image_url")
    # Scheme allow-list: only https://. This rejects javascript:, data:, http:, file:, etc.
    if not url.lower().startswith("https://"):
        raise ValidationError("Image URL must start with https://.", "image_url")
    invalid = ValidationError("Image URL is not a valid URL.", "image_url")
    if any(ch.isspace() or unicodedata.category(ch) in ("Cc", "Cf") for ch in url) or "\\" in url:
        raise invalid
    try:
        parts = urlsplit(url)
        parts.port  # noqa: B018 - raises ValueError on a bad port
    except ValueError:
        raise invalid
    if parts.scheme != "https" or not parts.hostname:
        raise invalid
    if parts.username is not None or parts.password is not None or "@" in parts.netloc:
        raise ValidationError("Image URL must not contain credentials.", "image_url")
    host = parts.hostname
    try:
        ipaddress.ip_address(host)
    except ValueError:
        try:
            ascii_host = host.encode("idna").decode("ascii")
        except UnicodeError:
            raise invalid
        labels = ascii_host.split(".")
        if len(ascii_host) > 253 or len(labels) < 2 or not all(_HOST_LABEL.match(l) for l in labels):
            raise invalid
    return url


def ok(message, profile):
    return jsonify({"success": True, "message": message, "profile": profile}), 200


def fail(message, status=400, field=None):
    body = {"success": False, "message": message}
    if field:
        body["field"] = field
    return jsonify(body), status


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/profile", methods=["POST"])
def create_profile():
    payload = request.get_json(force=True, silent=True)
    if not isinstance(payload, dict):
        return fail("Request body must be a valid JSON object.")
    try:
        profile = {
            "name": validate_name(payload.get("name")),
            "bio": validate_bio(payload.get("bio")),
            "image_url": validate_image_url(payload.get("image_url")),
        }
    except ValidationError as err:
        return fail(err.message, 400, err.field)
    return ok("Profile generated successfully.", profile)


_HTTP_MESSAGES = {
    404: "Resource not found.",
    405: "Method not allowed.",
    413: "Request body too large.",
}


@app.errorhandler(HTTPException)
def handle_http_error(err):
    return fail(_HTTP_MESSAGES.get(err.code, err.name), err.code)


@app.errorhandler(Exception)
def handle_unexpected(err):
    app.logger.exception("Unexpected error: %s", err)
    return fail("An unexpected server error occurred. Please try again.", 500)


@app.after_request
def security_headers(resp):
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    resp.headers.setdefault("X-Frame-Options", "DENY")
    resp.headers.setdefault(
        "Content-Security-Policy",
        "default-src 'self'; script-src 'self'; style-src 'self'; "
        "img-src 'self' https: data: blob:; connect-src 'self'; object-src 'none'; "
        "base-uri 'self'; form-action 'self'; frame-ancestors 'none'",
    )
    return resp


if __name__ == "__main__":
    app.run(
        host=os.environ.get("HOST", "127.0.0.1"),
        port=int(os.environ.get("PORT", "5000")),
        debug=os.environ.get("FLASK_DEBUG") == "1",
    )
