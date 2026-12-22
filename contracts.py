"""Public JSON contracts. Business validation and authorization stay in the route services."""
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field


class Payload(BaseModel):
    model_config = ConfigDict(strict=True, extra="ignore", hide_input_in_errors=True)


class Credentials(Payload):
    email: str
    password: str = Field(repr=False, json_schema_extra={"writeOnly":True})


class Registration(Credentials):
    name: str
    role: Literal["applicant","recruiter"] = "applicant"
    invite: str = ""


class Verification(Payload):
    code: str = Field(repr=False, json_schema_extra={"writeOnly":True})


class Posting(Payload):
    title: str
    team: str
    description: str
    type: str
    mode: str
    skills: list[str]
    experience: int
    open: bool
    deadline: str | None = None


class Publication(Payload):
    archived: bool


class Decision(Payload):
    previous: str
    status: str


class Progress(Payload):
    step: str
    done: bool
