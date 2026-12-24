# !/usr/bin/env python3
# -*- coding:utf-8 -*-
"""Least-privilege guards for PostgreSQL application database accounts.

An application DSN must not run as a PostgreSQL superuser or as a member of
server-side execution/file roles. A superuser can escalate SQL access to OS
command execution via COPY ... TO/FROM PROGRAM and read/write server files via
pg_read_file/pg_ls_dir/pg_read_server_files. This module rejects those accounts
and refuses plaintext passwords embedded in config files.
"""
import os
import re
from typing import Any, Iterable, List, Optional
from urllib.parse import urlsplit

POSTGRES_PRIVILEGE_QUERY = (
    "SELECT current_user, r.rolsuper, r.rolcreaterole, r.rolcreatedb, "
    "r.rolbypassrls, "
    "pg_has_role(current_user, 'pg_execute_server_program', 'MEMBER') AS pg_execute_server_program, "
    "pg_has_role(current_user, 'pg_read_server_files', 'MEMBER') AS pg_read_server_files, "
    "pg_has_role(current_user, 'pg_write_server_files', 'MEMBER') AS pg_write_server_files "
    "FROM pg_roles r WHERE r.rolname = current_user"
)

_BOOLEAN_FLAGS = (
    ("rolsuper", "superuser (rolsuper)"),
    ("rolcreaterole", "CREATEROLE"),
    ("rolcreatedb", "CREATEDB"),
    ("rolbypassrls", "BYPASSRLS"),
    ("pg_execute_server_program", "pg_execute_server_program membership (COPY ... PROGRAM)"),
    ("pg_read_server_files", "pg_read_server_files membership"),
    ("pg_write_server_files", "pg_write_server_files membership"),
)


class DatabasePrivilegeError(RuntimeError):
    """Raised when the configured application DB account is over-privileged."""


def has_inline_password(uri: Optional[str]) -> bool:
    if not uri or "://" not in uri:
        return False
    try:
        return bool(urlsplit(uri).password)
    except ValueError:
        return False


def validate_db_uri_secret(uri: Optional[str], raw_uri: Optional[str] = None,
                           allow_plaintext: bool = False, label: str = "DB") -> None:
    if not has_inline_password(uri):
        return
    if allow_plaintext:
        return
    if raw_uri and "${" in str(raw_uri):
        return
    raise ValueError(
        f"{label} URI contains an embedded plaintext password. Do not store DB "
        "credentials in config files: set the *system_db_uri_env* option (or "
        "db_uri_env/pg_uri_env) to the name of an environment variable, or use a "
        "${ENV_VAR} placeholder. Set allow_plaintext_credentials=true only as a "
        "temporary migration escape hatch."
    )


def resolve_db_uri_env(env_name: Optional[str], env=None) -> Optional[str]:
    if not env_name:
        return None
    environ = env if env is not None else os.environ
    value = environ.get(env_name)
    if not value:
        raise ValueError(
            f"Database URI environment variable {env_name!r} is not set."
        )
    return value


def _row_to_dict(row: Any) -> dict:
    if isinstance(row, dict):
        return row
    if hasattr(row, "_mapping"):
        return dict(row._mapping)
    if isinstance(row, (tuple, list)):
        names = ("current_user",) + tuple(name for name, _ in _BOOLEAN_FLAGS)
        return dict(zip(names, row))
    return {}


def _is_true(value: Any) -> bool:
    if isinstance(value, str):
        return value.strip().lower() in ("t", "true", "1", "yes", "on")
    return bool(value)


def find_postgres_privilege_violations(row: Any) -> List[str]:
    """Return dangerous PostgreSQL privileges from the audit row."""
    data = _row_to_dict(row)
    violations: List[str] = []
    for key, label in _BOOLEAN_FLAGS:
        if _is_true(data.get(key)):
            violations.append(label)
    return violations


def _execute_sql(connection, sql: str):
    if hasattr(connection, "exec_driver_sql"):
        return connection.exec_driver_sql(sql)
    return connection.execute(sql)


def fetch_postgres_privileges(connection) -> Any:
    result = _execute_sql(connection, POSTGRES_PRIVILEGE_QUERY)
    if hasattr(result, "fetchone"):
        row = result.fetchone()
        if row is not None:
            return row
    if hasattr(result, "fetchall"):
        rows = result.fetchall()
        return rows[0] if rows else None
    return result


def enforce_postgres_least_privilege(connection, allow_privileged: bool = False) -> List[str]:
    """Inspect pg_roles/role memberships and reject superuser-like accounts."""
    row = fetch_postgres_privileges(connection)
    violations = find_postgres_privilege_violations(row)
    if violations and not allow_privileged:
        raise DatabasePrivilegeError(
            "Application PostgreSQL account is over-privileged ("
            + ", ".join(violations)
            + "). Use a dedicated non-superuser role with only schema DML "
              "(SELECT/INSERT/UPDATE/DELETE) and sequence rights; revoke "
              "pg_execute_server_program, pg_read_server_files and "
              "pg_write_server_files. Set allow_privileged_account=true only as "
              "an explicit temporary migration escape hatch."
        )
    return violations
