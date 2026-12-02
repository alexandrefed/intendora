"""`GET /manifest.webmanifest`: what a phone needs to put Intendora on its home screen. Sessionless, read-only, the same for every store."""

from importlib import resources

from starlette.responses import Response
from starlette.routing import Route

PHONE_ROUTES = ("/manifest.webmanifest", "/static/icons")
PHONE_OPERATIONS = frozenset()

_BODY = (resources.files("intendora.web") / "static" / "manifest.webmanifest").read_bytes()


async def manifest(request):  # noqa: ARG001
    return Response(_BODY, media_type="application/manifest+json")


ROUTES = [Route("/manifest.webmanifest", manifest, methods=["GET"])]
