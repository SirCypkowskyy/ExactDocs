"""Errors about a version's images and a library's logo."""

from exactdocs_kernel import NotFoundError, ValidationError


class AssetNotFoundError(NotFoundError):
    """The version has no active manifest, or its manifest has no image at this path."""

    def __init__(self, library_id: str, ref: str, path: str) -> None:
        """Name the version and the image path.

        Args:
            library_id: The library ID.
            ref: The version's ref.
            path: The image path asked for.
        """
        super().__init__(f"version {ref!r} of {library_id!r} has no image {path!r}")
        self.library_id = library_id
        self.ref = ref


class InvalidImageTypeError(ValidationError):
    """An image's content type is not one the catalog serves."""

    def __init__(self, content_type: str) -> None:
        """Quote the content type.

        Args:
            content_type: The image's content type.
        """
        super().__init__(f"{content_type!r} is not an image type the catalog stores")


class InvalidLogoError(ValidationError):
    """A library logo is empty, too big, or of a type the catalog does not serve."""

    def __init__(self, content_type: str, size: int) -> None:
        """Name the logo's type and size.

        Args:
            content_type: Its media type.
            size: Its size in bytes.
        """
        super().__init__(
            f"a {content_type!r} logo of {size} bytes is not one the catalog keeps: "
            "a PNG, JPEG, WebP or SVG image of at most 512 KiB"
        )


class LogoNotFoundError(NotFoundError):
    """The library has no logo: the importer found none in its default version, or none yet."""

    def __init__(self, library_id: str) -> None:
        """Name the library.

        Args:
            library_id: The library ID.
        """
        super().__init__(f"library {library_id!r} has no logo")
        self.library_id = library_id


class ConflictingImageError(ValidationError):
    """One batch gives different bytes or types for the same image blob SHA."""

    def __init__(self, blob_sha: str) -> None:
        """Name the blob SHA.

        Args:
            blob_sha: The image's blob SHA.
        """
        super().__init__(f"images with blob SHA {blob_sha!r} are not the same")
