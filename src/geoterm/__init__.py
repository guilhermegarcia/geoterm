"""GeoTerm: find countries and cities on a gridded world map, in the terminal.

A terminal port of the Geo Guesser game on gdgarcia.ca. The command is `geoterm`.
"""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("geoterm")  # the one source is pyproject.toml
except PackageNotFoundError:  # running from a source tree that was never installed
    __version__ = "0+unknown"
NAME = "GeoTerm"
AUTHOR = "Guilherme D. Garcia"
WEBSITE = "gdgarcia.ca"
