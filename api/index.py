"""Vercel serverless entry point.

Vercel's Python runtime looks for a WSGI callable named ``app`` in a file under
``api/``. This module imports the real Flask application and re-exports it, so
the exact same routes serve both the local dev server and the serverless
deployment.

Vercel routes every request to this function via vercel.json; Flask then does
its own routing.
"""

import os
import sys

# Vercel runs the function with the project root as CWD, but be explicit so
# `import aamva_core` works regardless of how the bundle is laid out.
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from app import app  # noqa: E402

# Vercel's Python runtime discovers `app` (WSGI) automatically.
__all__ = ["app"]
