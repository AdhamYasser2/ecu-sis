"""Write to activity_log, the table the schema already has.

Columns in the schema: log_id, user_id, action, table_name, record_id,
old_value, new_value, created_at. action is CREATE, UPDATE, DELETE, LOGIN or
PUBLISH, exactly as the schema comment lists them.
"""
import json

from app.db import execute


def log_activity(action, table_name, record_id=None, old_value=None,
                 new_value=None, user_id=None):
    """Record one change. old_value and new_value may be dicts or strings."""
    execute(
        "INSERT INTO activity_log "
        "(user_id, action, table_name, record_id, old_value, new_value) "
        "VALUES (%s, %s, %s, %s, %s, %s)",
        (user_id, action, table_name, record_id,
         _as_text(old_value), _as_text(new_value)),
    )


def _as_text(value):
    if value is None or isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False, default=str)
