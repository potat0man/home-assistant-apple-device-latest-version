"""Model identifiers, as people know them and as Apple's feed has them."""

from __future__ import annotations

from .device_names import MAC_BOARDS


def canonical_model(model: str) -> str:
    """Return the identifier of a model, such as Mac16,8 for the board J614sAP.

    Apple's feed lists Macs by board ID, and those with a T2 chip under two of
    them. Everything else is listed by identifier already.
    """
    return MAC_BOARDS.get(model.upper(), model)
