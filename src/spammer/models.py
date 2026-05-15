"""Pydantic schema for an account in the messaging system."""

from __future__ import annotations

from pydantic import BaseModel, Field


class Account(BaseModel):
    """Canonical account schema.

    The finder algorithm operates on integer IDs to stay decoupled from this
    schema, but tests and any external surface use this model.
    """

    id: int = Field(ge=1, description="1-indexed account identifier.")
    name: str | None = Field(default=None, max_length=100)
    email: str | None = Field(default=None, max_length=320)

    model_config = {"frozen": True}
