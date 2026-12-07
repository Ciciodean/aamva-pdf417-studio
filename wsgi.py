"""WSGI entry point for production deployment (Render, Railway, Fly.io, etc.).

Render's default start command is:

    gunicorn wsgi:app

The Flask dev server in ``app.py`` is fine for local use but is single-process
and explicitly not for production. This module simply exposes the same Flask
object under the conventional WSGI name.
"""

from app import app

# Gunicorn looks for a module-level callable named `app` by default.
# `application` is provided as an alias for platforms that expect that name.
application = app

if __name__ == "__main__":
    # Allows `python3 wsgi.py` for a quick local smoke test.
    import os

    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", "5000")),
        debug=False,
        threaded=True,
    )
