"""The routes that serve files: the shell's features (script and style) and the icon."""

import pathlib
from importlib import resources

from starlette.responses import FileResponse, Response

_STATIC = resources.files("intendora.web") / "static"


class AssetHandlers:
    """The file routes of `Handlers` (it supplies `app_features_dir`)."""

    def _feature_files(self, ext):
        folder = pathlib.Path(self.app_features_dir) if self.app_features_dir is not None else _STATIC / "features"
        return sorted(p for p in folder.iterdir() if p.name.endswith(ext) and not p.name.startswith("_"))

    async def app_features_js(self, _request):
        names = [p.name for p in self._feature_files(".js")]
        lines = [f'import * as f{i} from "/static/features/{n}";\n' for i, n in enumerate(names)]
        calls = "".join(f"  await f{i}.mount(app);\n" for i in range(len(names)))
        body = "".join(lines) + f"\nexport async function mountAll(app) {{\n{calls}}}\n"
        return Response(body, media_type="text/javascript")

    async def app_features_css(self, _request):
        parts = [f"/* {p.name} */\n{p.read_text(encoding='utf-8')}\n" for p in self._feature_files(".css")]
        return Response("".join(parts), media_type="text/css")

    async def favicon(self, _request):
        """The app icon at the address browsers and AI apps look for a site's icon."""
        return FileResponse(_STATIC / "icons" / "icon-192.png", media_type="image/png")
