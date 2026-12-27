"""What may be changed. A deck joined through a share link belongs to the
viewer's account (their schedule lives in it) but its content is the owner's,
so every endpoint that writes content asks here first."""
from rest_framework.exceptions import PermissionDenied


class ViewOnlyDeck(PermissionDenied):
    default_detail = "This deck was shared with you view-only: only its owner can change it."
    default_code = "view_only"


def ensure_editable(deck) -> None:
    if deck is not None and deck.view_only:
        raise ViewOnlyDeck()
