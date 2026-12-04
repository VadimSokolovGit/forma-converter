"""One canonical static tree; old asset URLs redirect without duplicating modules."""

from urllib.parse import quote

from fastapi.staticfiles import StaticFiles
from starlette.responses import RedirectResponse


class FrontendFiles(StaticFiles):
    async def get_response(self, path, scope):
        path = path.replace("\\", "/")
        canonical = None
        if path.startswith("js/"):
            canonical = path[3:]
            for language in ("ru", "en"):
                if canonical == f"features/preferences/{language}-messages.js":
                    canonical = f"shared/i18n/{language}-messages.js"
        elif path.startswith("styles/"):
            canonical = "shared/" + path
        if canonical is not None:
            # StaticFiles enforces its root and verifies that the destination exists.
            response = await super().get_response(canonical, scope)
            if response.status_code == 200:
                location = quote("/" + canonical, safe="/")
                query = scope.get("query_string", b"").decode("latin-1")
                return RedirectResponse(location + ("?" + query if query else ""), status_code=307)
            return response
        return await super().get_response(path, scope)
