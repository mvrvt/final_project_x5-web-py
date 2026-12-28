from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.types import DatabaseText


class TokenRequest(BaseModel):
    username: DatabaseText = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
