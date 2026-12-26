"""GeoTerm: find countries and cities on a gridded world map, in the terminal.

A terminal port of the Geo Guesser game on gdgarcia.ca. The command is `geoterm`.
"""

NAME = "GeoTerm"
AUTHOR = "Guilherme D. Garcia"
WEBSITE = "gdgarcia.ca"


def __getattr__(name: str) -> str:
    """`__version__`, looked up when asked for: importlib.metadata takes longer to load than Python to start."""
    if name != "__version__":
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    from importlib.metadata import PackageNotFoundError, version

    try:
        return version("geoterm")  # the one source is pyproject.toml
    except PackageNotFoundError:  # running from a source tree that was never installed
        return "0+unknown"
