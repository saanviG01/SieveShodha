from importlib.metadata import version
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.common import config
from app.db import Policy


class Limits(BaseModel):
    model_config = ConfigDict(extra="forbid")
    automatic: bool = True
    chunk_size: int = Field(500, ge=1, le=4096)
    overlap: int = Field(75, ge=0, le=4095)
    strategy: Literal["Structure", "Fixed"] = "Structure"
    seconds: int = Field(120, ge=5, le=600)
    characters: int = Field(2000000, ge=100, le=5000000)
    pages: int = Field(500, ge=1, le=2000)
    concurrency: int = Field(1, ge=1, le=4)
    retries: int = Field(2, ge=0, le=5)
    duplicates: Literal["Confirm", "Block"] = "Confirm"
    integrity: Literal["Manual", "Before processing"] = "Before processing"

    @model_validator(mode="after")
    def valid(self):
        if self.overlap >= self.chunk_size:
            raise ValueError("Overlap must be smaller than chunk size")
        return self


def policy(s):
    return s.query(Policy).order_by(Policy.created.desc()).first()


def settings(s):
    row = policy(s)
    return dict(
        **(row.data if row else Limits().model_dump()),
        configuration=row.id if row else "defaults-v1",
        tokenizer="NLTK WordPunctTokenizer",
        tokenizer_version=version("nltk"),
        upload=config(s),
    )
