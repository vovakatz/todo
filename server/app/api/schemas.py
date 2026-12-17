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
