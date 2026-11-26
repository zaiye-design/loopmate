from uuid import UUID
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, AwareDatetime, field_validator

class AchievementFields(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    description: str | None = Field(None,max_length=10000)
    project_id: UUID | None = None
    task_ids: list[UUID] = Field(default_factory=list,max_length=100)
    completed_at: AwareDatetime | None = None
    achievement_type: str = Field('工作交付',min_length=1,max_length=50)
    tags: list[str] = Field(default_factory=list,max_length=20)
    status: Literal['draft','confirmed','archived'] = 'draft'
    situation: str | None = Field(None,max_length=10000)
    responsibility: str | None = Field(None,max_length=10000)
    action: str | None = Field(None,max_length=10000)
    result: str | None = Field(None,max_length=10000)
    impact_summary: str | None = Field(None,max_length=10000)

    @field_validator('tags')
    @classmethod
    def tags_valid(cls, values):
        if any(not x.strip() or len(x.strip()) > 40 for x in values):
            raise ValueError('标签需为 1–40 个字符')
        return list(dict.fromkeys(x.strip() for x in values))

    @field_validator('task_ids')
    @classmethod
    def unique_tasks(cls, values):
        return list(dict.fromkeys(values))


class AchievementInput(AchievementFields):
    title: str = Field(min_length=1, max_length=200)


class AchievementUpdate(AchievementFields):
    # The default only represents omission; supplied values must be non-empty strings.
    title: str = Field(default_factory=str, min_length=1, max_length=200)
