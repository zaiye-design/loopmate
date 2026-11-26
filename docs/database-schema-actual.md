# 实际数据库结构（第一阶段）

第一阶段快照对应迁移 `f784ee6e3ca9`。后续结构见[成果档案 V1](achievements-v1-schema.md) 与[文本收件箱](progress-20261122.md)。V3 投递版迁移 head 为 `d39f0c4d812b`，当前关系见[V3 数据库 ER 图](delivery/v3/architecture.md#数据库关系)。

## alembic_version

|字段|类型|可空|
|---|---|---|
|version_num|VARCHAR(32)|False|

## profiles

|字段|类型|可空|
|---|---|---|
|id|UUID|False|
|display_name|TEXT|False|
|avatar_url|TEXT|True|
|timezone|TEXT|False|
|created_at|TIMESTAMP|False|
|updated_at|TIMESTAMP|False|

## workspaces

|字段|类型|可空|
|---|---|---|
|id|UUID|False|
|name|TEXT|False|
|owner_id|UUID|False|
|created_at|TIMESTAMP|False|
|updated_at|TIMESTAMP|False|

## auth_sessions

|字段|类型|可空|
|---|---|---|
|token_hash|TEXT|False|
|user_id|UUID|False|
|workspace_id|UUID|False|
|expires_at|TIMESTAMP|False|

## source_items

|字段|类型|可空|
|---|---|---|
|id|UUID|False|
|workspace_id|UUID|False|
|source_type|TEXT|False|
|title|TEXT|False|
|raw_text|TEXT|True|
|storage_path|TEXT|True|
|source_url|TEXT|True|
|content_hash|TEXT|True|
|processing_status|TEXT|False|
|created_by|UUID|False|
|created_at|TIMESTAMP|False|

## workspace_members

|字段|类型|可空|
|---|---|---|
|workspace_id|UUID|False|
|user_id|UUID|False|
|role|TEXT|False|
|joined_at|TIMESTAMP|False|

## auth_accounts

|字段|类型|可空|
|---|---|---|
|user_id|UUID|False|
|email|TEXT|False|
|password_hash|TEXT|False|

## audit_logs

|字段|类型|可空|
|---|---|---|
|actor_id|UUID|False|
|action|TEXT|False|
|target_type|TEXT|False|
|target_id|UUID|False|
|before_json|JSONB|True|
|after_json|JSONB|True|
|id|UUID|False|
|workspace_id|UUID|False|
|created_at|TIMESTAMP|False|

## projects

|字段|类型|可空|
|---|---|---|
|name|TEXT|False|
|description|TEXT|True|
|status|TEXT|False|
|priority|TEXT|False|
|start_date|DATE|True|
|due_date|DATE|True|
|archived_at|TIMESTAMP|True|
|created_by|UUID|False|
|updated_at|TIMESTAMP|False|
|id|UUID|False|
|workspace_id|UUID|False|
|created_at|TIMESTAMP|False|

## tasks

|字段|类型|可空|
|---|---|---|
|project_id|UUID|True|
|parent_task_id|UUID|True|
|title|TEXT|False|
|description|TEXT|True|
|status|TEXT|False|
|priority|TEXT|False|
|start_at|TIMESTAMP|True|
|due_at|TIMESTAMP|True|
|estimate_minutes|INTEGER|True|
|actual_minutes|INTEGER|True|
|sort_order|INTEGER|False|
|created_by|UUID|False|
|completed_at|TIMESTAMP|True|
|updated_at|TIMESTAMP|False|
|id|UUID|False|
|workspace_id|UUID|False|
|created_at|TIMESTAMP|False|

## achievements

|字段|类型|可空|
|---|---|---|
|project_id|UUID|True|
|task_id|UUID|True|
|title|TEXT|False|
|situation|TEXT|True|
|responsibility|TEXT|True|
|action|TEXT|True|
|result|TEXT|True|
|impact_summary|TEXT|True|
|metrics_json|JSONB|True|
|status|TEXT|False|
|confirmed_by|UUID|True|
|confirmed_at|TIMESTAMP|True|
|updated_at|TIMESTAMP|False|
|id|UUID|False|
|workspace_id|UUID|False|
|created_at|TIMESTAMP|False|

## task_events

|字段|类型|可空|
|---|---|---|
|task_id|UUID|False|
|actor_id|UUID|False|
|event_type|TEXT|False|
|old_value|JSONB|True|
|new_value|JSONB|True|
|note|TEXT|True|
|id|UUID|False|
|workspace_id|UUID|False|
|created_at|TIMESTAMP|False|
