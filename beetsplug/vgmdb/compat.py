"""Imports whose location moved across the supported beets 2.x releases."""

try:  # newer beets 2.x
    from beets.autotag.distance import Distance, string_dist
except ImportError:  # older beets 2.x
    from beets.autotag.hooks import Distance, string_dist

try:  # newer beets 2.x (beets.plugins.MetadataSourcePlugin was removed in 2.8)
    from beets.metadata_plugins import MetadataSourcePlugin
except ImportError:  # older beets 2.x
    from beets.plugins import MetadataSourcePlugin

try:  # newer beets 2.x
    from beets.util import PromptChoice
except ImportError:  # older beets 2.x
    from beets.ui.commands import PromptChoice

# Private but shape-stable across 2.x; the CI matrix guards against drift.
from beets.autotag.match import Proposal
from beets.autotag.match import _add_candidate as add_candidate
from beets.autotag.match import _recommendation as recommendation

__all__ = [
    "Distance",
    "MetadataSourcePlugin",
    "Proposal",
    "PromptChoice",
    "add_candidate",
    "recommendation",
    "string_dist",
]
