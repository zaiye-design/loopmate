from datetime import date
from typing import Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, AwareDatetime, model_validator, field_validator

Priority = Literal['low', 'medium', 'high', 'urgent']
ProjectStatus = Literal['planning', 'active', 'paused', 'completed', 'archived']
TaskStatus = Literal['todo', 'in_progress', 'waiting', 'blocked', 'done', 'cancelled']


class Input(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)


class ProjectInput(Input):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=10000)
    status: ProjectStatus = 'planning'
    priority: Priority = 'medium'
    start_date: date | None = None
    due_date: date | None = None

    @model_validator(mode='after')
    def date_order(self):
        if self.start_date and self.due_date and self.due_date < self.start_date:
            raise ValueError('截止日期不能早于开始日期')
        return self


class ProjectUpdate(Input):
    name: str | None = None
    description: str | None = None
    status: ProjectStatus | None = None
    priority: Priority | None = None
    start_date: date | None = None
    due_date: date | None = None


class TaskInput(Input):
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=10000)
    status: TaskStatus = 'todo'
    priority: Priority = 'medium'
    project_id: UUID | None = None
    start_at: AwareDatetime | None = None
    due_at: AwareDatetime | None = None

    @model_validator(mode='after')
    def date_order(self):
        if self.start_at and self.due_at and self.due_at < self.start_at:
            raise ValueError('截止时间不能早于开始时间')
        return self


class TaskUpdate(Input):
    title: str | None = None
    description: str | None = None
    status: TaskStatus | None = None
    priority: Priority | None = None
    project_id: UUID | None = None
    start_at: AwareDatetime | None = None
    due_at: AwareDatetime | None = None
