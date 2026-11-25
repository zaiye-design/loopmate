from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
SkillName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
Short = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
Original = Annotated[str, Field(min_length=1, max_length=16000, pattern=r'\S')]
Quote = Annotated[str, Field(min_length=1, max_length=1500, pattern=r'\S')]


class Input(BaseModel):
    model_config = ConfigDict(extra='forbid')

    @field_validator('*')
    @classmethod
    def valid_text(cls, value):
        if isinstance(value, str) and '\x00' in value:
            raise ValueError('文本包含无效字符')
        return value


class FeedbackInput(Input):
    title: Name
    kind: Literal['导师评价', '项目复盘', '工作总结', '其他']
    raw: Original
    project_id: UUID | None = None
    task_id: UUID | None = None


class Observation(Input):
    kind: Literal['strength', 'improvement']
    skill: SkillName
    category: Name
    conclusion: Short
    quote: Quote
    suggestion: Short


class FeedbackAnalysis(Input):
    findings: list[Observation] = Field(max_length=24)


class Review(Input):
    state: Literal['accepted', 'rejected']
    edit: Observation | None = None
    confirmed_gap: bool = False


class SkillInput(Input):
    name: SkillName
    description: Short | None = None
    category: Name | None = None


class Target(Input):
    role: Name
    mode: Literal['jd', 'manual']
    source: Original


class Requirement(Input):
    requirement: Quote
    skill: Name
    matched_skill: Name | None
    evidence_keys: list[Name] = Field(max_length=8)
    action: Short


class Requirements(Input):
    requirements: list[Requirement] = Field(max_length=40)


class Action(Input):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
