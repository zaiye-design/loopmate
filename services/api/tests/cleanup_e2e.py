"""Delete only exact accounts created by this E2E invocation, never arbitrary users."""
import json
import re
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sqlalchemy import select, delete
from app.core.database import SessionLocal
from app.models import Account, AuthSession, Profile, Workspace, WorkspaceMember, SourceItem
from app.models.evidence import AchievementEvidence, AchievementTask, AchievementSkill, Artifact, Skill
from app.models.work import TaskEvent, AuditLog, Achievement, Task, Project
from app.models import InboxCandidate

emails = json.loads(sys.stdin.read())
assert emails and all(re.fullmatch(r'e2e-[a-z0-9-]+@loopmate\.test', email) for email in emails)
with SessionLocal.begin() as db:
    ids = list(db.scalars(select(Account.user_id).join(Profile, Profile.id == Account.user_id).where(Account.email.in_(emails), Profile.display_name == '林小满（自动化测试）')))
    workspaces = list(db.scalars(select(Workspace.id).where(Workspace.owner_id.in_(ids))))
    keys=list(db.scalars(select(Artifact.storage_path).where(Artifact.workspace_id.in_(workspaces))))
    db.execute(delete(InboxCandidate).where(InboxCandidate.source_id.in_(
        select(SourceItem.id).where(SourceItem.workspace_id.in_(workspaces)))))
    for model in [AuthSession, AchievementEvidence, AchievementTask, AchievementSkill, TaskEvent, AuditLog, Achievement, Artifact, Skill, Task, Project, SourceItem, WorkspaceMember]:
        db.execute(delete(model).where(model.workspace_id.in_(workspaces)))
    db.execute(delete(Workspace).where(Workspace.id.in_(workspaces)))
    db.execute(delete(Account).where(Account.user_id.in_(ids)))
    db.execute(delete(Profile).where(Profile.id.in_(ids)))
from app.services.files import storage_path
for key in keys:
    storage_path(key).unlink(missing_ok=True)
print(f'Cleaned {len(ids)} E2E accounts from this run')
