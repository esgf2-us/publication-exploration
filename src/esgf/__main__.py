import os
import sys
from dataclasses import dataclass
from importlib.metadata import entry_points
from pathlib import Path
from typing import Annotated

import cyclopts
from cyclopts import App, Parameter
from cyclopts.types import ExistingYamlPath

SYSTEM_CONFIG = Path("/etc/esgf/publisher.yaml")
USER_CONFIG = Path(os.getenv("XDG_CONFIG_HOME", "~/.config"), "esgf/publisher.yaml")
DEFAULT_CONFIG_SOURCES = [
    cyclopts.config.Env(prefix="ESGF_"),
    cyclopts.config.Yaml(USER_CONFIG),
    cyclopts.config.Yaml(SYSTEM_CONFIG),
]

app = App(
    help="ESGF commandline tools.",
    default_parameter=Parameter(short_alias=True, show_env_var=True, negative="", accepts_keys=False),
)


for provider in entry_points(group="esgf.command_providers"):
    app.command(f"{provider.module}:{provider.attr}", name=provider.name)


@app.meta.default
def meta(
    *tokens: Annotated[str, Parameter(show=False, allow_leading_hyphen=True)], config: ExistingYamlPath | None = None
) -> None:
    """Meta-app to allow overriding config sources.

    Parameters
    ----------
    config: Path
        Ignore all other config sources and use only the given config file.
    """
    if config is not None:
        app.config = cyclopts.config.Yaml(config)
    else:
        app.config = config or DEFAULT_CONFIG_SOURCES

    app(tokens)


@Parameter(name="*")
@dataclass
class GlobalArgs:
    """Arguments that are generally applicable to all commands."""

    silent: bool = False
    "Enable silent mode."

    verbose: bool = False
    "Enable verbose (debug) mode."


# if __name__ == "__main__":
#     app()
