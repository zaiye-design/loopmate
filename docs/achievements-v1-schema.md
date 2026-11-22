# 成果档案 V1 实际数据库结构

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
|description|TEXT|True|
|completed_at|TIMESTAMP|True|
|achievement_type|TEXT|False|

## achievement_tasks

|字段|类型|可空|
|---|---|---|
|achievement_id|UUID|False|
|task_id|UUID|False|
|workspace_id|UUID|False|

## skills

|字段|类型|可空|
|---|---|---|
|name|TEXT|False|
|description|TEXT|True|
|category|TEXT|True|
|id|UUID|False|
|workspace_id|UUID|False|
|created_at|TIMESTAMP|False|

## achievement_skills

|字段|类型|可空|
|---|---|---|
|achievement_id|UUID|False|
|skill_id|UUID|False|
|workspace_id|UUID|False|

## artifacts

|字段|类型|可空|
|---|---|---|
|title|TEXT|False|
|artifact_type|TEXT|False|
|storage_path|TEXT|False|
|external_url|TEXT|True|
|description|TEXT|True|
|created_by|UUID|False|
|size_bytes|INTEGER|False|
|sha256|TEXT|False|
|media_type|TEXT|False|
|id|UUID|False|
|workspace_id|UUID|False|
|created_at|TIMESTAMP|False|

## achievement_evidence

|字段|类型|可空|
|---|---|---|
|achievement_id|UUID|False|
|artifact_id|UUID|False|
|quote|TEXT|True|
|id|UUID|False|
|workspace_id|UUID|False|
|created_at|TIMESTAMP|False|
