class ContentError(RuntimeError):
    """A content backend is unavailable or returned unusable data."""


class MediaError(RuntimeError):
    """A media object could not be retrieved safely."""


class MediaNotFound(MediaError):
    """The requested media key is invalid, absent, or not publicly servable."""


class MediaUnavailable(MediaError):
    """The private object storage is unavailable or misconfigured."""
