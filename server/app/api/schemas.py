from datetime import datetime

from pydantic import BaseModel, ConfigDict


class MemberOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    display_name: str
    avatar_url: str | None
    is_admin: bool
    active: bool
    last_login_at: datetime | None


# ---- board and cards ----
from datetime import date  # noqa: E402
from typing import Annotated  # noqa: E402

from pydantic import AfterValidator, model_validator  # noqa: E402

TITLE_MAX = 200
DESCRIPTION_MAX = 5000


def _clean_title(value: str) -> str:
    value = value.strip()
    if not value:
        raise ValueError("Title is required")
    if len(value) > TITLE_MAX:
        raise ValueError(f"Title can be at most {TITLE_MAX} characters")
    if "\n" in value or "\r" in value:
        raise ValueError("Title must be a single line")
    return value


def _clean_description(value: str | None) -> str | None:
    if value is None or not value.strip():
        return None
    if len(value) > DESCRIPTION_MAX:
        raise ValueError(f"Description can be at most {DESCRIPTION_MAX} characters")
    return value


Title = Annotated[str, AfterValidator(_clean_title)]
Description = Annotated[str | None, AfterValidator(_clean_description)]


class PriorityOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    rank: int
    color: str | None
    is_default: bool


class ColumnOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    position: int
    counts_as_done: bool
    color: str


class CardOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    description: str | None
    deadline: date | None
    priority_id: int
    assignee_id: int | None
    column_id: int
    position: int
    version: int
    created_by_id: int
    created_at: datetime


class BoardOut(BaseModel):
    columns: list[ColumnOut]
    priorities: list[PriorityOut]
    members: list[MemberOut]
    cards: list[CardOut]


class CardCreate(BaseModel):
    title: Title
    description: Description = None
    deadline: date | None = None
    priority_id: int | None = None
    assignee_id: int | None = None
    column_id: int


class CardUpdate(BaseModel):
    """Only the fields present in the request change; null clears optional ones."""

    version: int
    title: Title | None = None
    description: Description = None
    deadline: date | None = None
    priority_id: int | None = None
    assignee_id: int | None = None
    column_id: int | None = None

    @model_validator(mode="after")
    def _required_fields_not_null(self):
        for name in ("title", "priority_id", "column_id"):
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f"{name} can't be empty")
        return self


class CardMove(BaseModel):
    version: int
    column_id: int
    before_card_id: int | None = None


# ---- columns ----
from typing import Literal  # noqa: E402

COLUMN_NAME_MAX = 50


def _clean_column_name(value: str) -> str:
    value = value.strip()
    if not value:
        raise ValueError("Column name is required")
    if len(value) > COLUMN_NAME_MAX:
        raise ValueError(f"Column name can be at most {COLUMN_NAME_MAX} characters")
    return value


ColumnName = Annotated[str, AfterValidator(_clean_column_name)]


class ColumnCreate(BaseModel):
    name: ColumnName


class ColumnUpdate(BaseModel):
    name: ColumnName | None = None
    counts_as_done: bool | None = None


class ColumnMove(BaseModel):
    direction: Literal["left", "right"]


# ---- members ----
from pydantic import EmailStr, field_validator  # noqa: E402


class MemberCreate(BaseModel):
    email: EmailStr

    @field_validator("email", mode="before")
    @classmethod
    def _normalize(cls, value):
        return value.strip().lower() if isinstance(value, str) else value


class MemberUpdate(BaseModel):
    is_admin: bool
