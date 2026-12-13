"""Hatchling build hook: refuse to build a wheel, because it would hold none of the kit's skills.

The skills live in `plugins/<pack>/skills/`, outside the Python package this project packages, so
a wheel carries 0 of them and its `list` and `scaffold` commands fail. The kit ships as a plugin.
Only the editable build (`uv sync --dev`, the install every gate runs on) is allowed through.
"""

from typing import Any

from hatchling.builders.config import BuilderConfig
from hatchling.builders.hooks.plugin.interface import BuildHookInterface


class WheelRefused(RuntimeError):
    """The build stopped on purpose: a wheel of this project would hold no skill."""


class RefuseWheel(BuildHookInterface[BuilderConfig]):
    PLUGIN_NAME = "custom"

    def initialize(self, version: str, build_data: dict[str, Any]) -> None:
        if version != "editable":
            raise WheelRefused(
                "lemmi-ai-kit builds no wheel: its skills live in the plugin packs under "
                "plugins/<pack>/skills/, outside the Python package, so a wheel would hold none. "
                "Install the kit as a plugin; `uv sync --dev` installs this checkout for "
                "development."
            )
