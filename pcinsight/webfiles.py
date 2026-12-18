"""File responses contain only server-generated names and bytes."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Download:
    name: str
    data: bytes
