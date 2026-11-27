import os
import uuid

from django.conf import settings
from django.core.files.storage import FileSystemStorage


class PrivateFileSystemStorage(FileSystemStorage):
    """Storage backend that serves files only through the download view.

    base_url is intentionally None — files are never publicly reachable
    via a media URL (BR-14, FR-W5).
    """

    @property
    def location(self):
        return os.path.abspath(settings.PRIVATE_MEDIA_ROOT)

    @property
    def base_url(self):
        return None


def report_upload_path(instance, filename):
    """Return a randomised private path for the uploaded PDF.

    Path: reports/<student_id>/week-<n>-<uuid4hex>.pdf
    The original filename is never used on disk (BR-14).
    """
    # os.path.basename is applied to the original name before storing in
    # instance.original_filename, but the on-disk name is always random.
    return os.path.join(
        "reports",
        str(instance.student_id),
        f"week-{instance.week_number}-{uuid.uuid4().hex}.pdf",
    )
