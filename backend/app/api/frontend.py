"""Serve the built frontend from the API process (decision D21).

One service, one origin: the browser loads the single-page app and calls the
API on the same host, so the session cookie needs no CORS setup (spec 5.6).
"""

from pathlib import Path

from fastapi import FastAPI, HTTPException, status
from fastapi.responses import FileResponse

# Vite puts content-hashed files under assets/: a new build means new names.
_HASHED_ASSETS = "assets/"
_CACHE_FOREVER = "public, max-age=31536000, immutable"
_REVALIDATE = "no-cache"


def mount_frontend(app: FastAPI, dist_dir: Path) -> None:
    """Add the catch-all route. Call after every API router is included."""
    dist = dist_dir.resolve()
    index = dist / "index.html"
    if not index.is_file():
        raise RuntimeError(f"FRONTEND_DIST_DIR has no index.html: {dist}")

    @app.get("/{path:path}", include_in_schema=False)
    def frontend(path: str) -> FileResponse:
        if path == "api" or path.startswith("api/"):
            # An unknown API path is a client error, not a page of the app.
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)

        candidate = (dist / path).resolve()
        if path and candidate.is_relative_to(dist) and candidate.is_file():
            cache = _CACHE_FOREVER if path.startswith(_HASHED_ASSETS) else _REVALIDATE
            return FileResponse(candidate, headers={"Cache-Control": cache})

        if "." in path.rsplit("/", 1)[-1]:
            # Looks like a file and is not there: do not answer with the app.
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)

        # Anything else is a page address; the app's own router takes over.
        return FileResponse(index, headers={"Cache-Control": _REVALIDATE})
