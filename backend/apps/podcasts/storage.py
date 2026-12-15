"""Private storage for podcast audio and transcript PDFs.

The app's default storage serves R2 objects through a public custom domain.
These files must not be public: we have no right to redistribute them (see the
models' docstring). So they get their own storage:

  * no custom domain, and object keys are random UUIDs under `private/podcasts/`;
  * the browser never sees the object key or an R2 URL. Audio and PDFs are
    reached through `EpisodeMediaView`, which checks a signed token and access,
    then redirects to a storage URL signed for a few minutes.

`PODCASTS_R2_BUCKET` moves the files into a separate, non-public bucket when one
exists. Without R2 configured (local dev, tests) files go to MEDIA_ROOT/private_podcasts.
"""

from __future__ import annotations

import uuid

from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.utils.functional import LazyObject


def _r2_configured() -> bool:
    return bool(
        settings.R2_ACCESS_KEY and settings.R2_SECRET_KEY and settings.R2_ACCOUNT_ID and settings.R2_BUCKET
    )


def build_storage():
    if _r2_configured():
        from storages.backends.s3 import S3Storage

        return S3Storage(
            bucket_name=getattr(settings, "PODCASTS_R2_BUCKET", "") or settings.R2_BUCKET,
            access_key=settings.R2_ACCESS_KEY,
            secret_key=settings.R2_SECRET_KEY,
            endpoint_url=f"https://{settings.R2_ACCOUNT_ID}.r2.cloudflarestorage.com",
            region_name="auto",
            custom_domain=None,
            location="private/podcasts",
            querystring_auth=True,
            default_acl=None,
            file_overwrite=False,
        )
    return FileSystemStorage(location=settings.MEDIA_ROOT / "private_podcasts", base_url=None)


class _PrivateStorage(LazyObject):
    def _setup(self):
        self._wrapped = build_storage()


private_storage = _PrivateStorage()


def get_private_storage():
    """Passed to FileField as a callable, so migrations don't freeze any settings."""
    return private_storage


def media_upload_to(instance, filename: str) -> str:
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else "bin"
    return f"{uuid.uuid4().hex}.{ext}"
