# !/usr/bin/env python3
# -*- coding:utf-8 -*-
"""Least-privilege guards for MySQL application database accounts.

The agentUniverse request store (``[DB] system_db_uri``) and SQLDBWrapper must
not run with an instance-wide DBA account. This module rejects accounts that
hold SUPER, FILE, CREATE USER/ROLE, SYSTEM_VARIABLES_ADMIN, GRANT OPTION or
ALL PRIVILEGES ON *.* and refuses plaintext passwords embedded in config.
"""
import os
import re
from typing import Iterable, List, Optional
from urllib.parse import urlsplit

MYSQL_GRANTS_QUERY = "SHOW GRANTS FOR CURRENT_USER()"

_DANGEROUS_PATTERNS = (
    (re.compile(r"\bALL\s+PRIVILEGES\s+ON\s+\*\.\*", re.IGNORECASE),
     "ALL PRIVILEGES ON *.* (instance-wide DBA)"),
    (re.compile(r"\bWITH\s+GRANT\s+OPTION\b", re.IGNORECASE), "WITH GRANT OPTION"),
    (re.compile(r"\bSUPER\b", re.IGNORECASE), "SUPER"),
    (re.compile(r"\bFILE\b", re.IGNORECASE), "FILE"),
    (re.compile(r"\bCREATE\s+USER\b", re.IGNORECASE), "CREATE USER"),
    (re.compile(r"\bCREATE\s+ROLE\b", re.IGNORECASE), "CREATE ROLE"),
    (re.compile(r"\bSYSTEM_VARIABLES_ADMIN\b", re.IGNORECASE), "SYSTEM_VARIABLES_ADMIN"),
)


class DatabasePrivilegeError(RuntimeError):
    """Raised when the configured application DB account is over-privileged."""


def has_inline_password(uri: Optional[str]) -> bool:
    """Return True when a DB URI embeds a non-empty password."""
    if not uri or "://" not in uri:
        return False
    try:
        return bool(urlsplit(uri).password)
    except ValueError:
        return False


def validate_db_uri_secret(uri: Optional[str], raw_uri: Optional[str] = None,
                           allow_plaintext: bool = False, label: str = "DB") -> None:
    """Reject plaintext passwords in config unless sourced from a placeholder/env.

    ``raw_uri`` is the value before ``${ENV_VAR}`` resolution. Placeholder-based
    credentials and values supplied through ``*_uri_env`` are accepted; literal
    passwords in config.toml/yaml require an explicit opt-out.
    """
    if not has_inline_password(uri):
        return
    if allow_plaintext:
        return
    if raw_uri and "${" in str(raw_uri):
        return
    raise ValueError(
        f"{label} URI contains an embedded plaintext password. Do not store DB "
        "credentials in config files: set the *system_db_uri_env* option (or "
        "db_uri_env) to the name of an environment variable, or use a "
        "${ENV_VAR} placeholder. Set allow_plaintext_credentials=true only as a "
        "temporary migration escape hatch."
    )


def resolve_db_uri_env(env_name: Optional[str], env=None) -> Optional[str]:
    """Resolve a DB URI from an environment variable name."""
    if not env_name:
        return None
    environ = env if env is not None else os.environ
    value = environ.get(env_name)
    if not value:
        raise ValueError(
            f"Database URI environment variable {env_name!r} is not set."
        )
    return value


def find_mysql_grant_violations(grants: Iterable[str]) -> List[str]:
    """Return dangerous privileges found in SHOW GRANTS output."""
    violations: List[str] = []
    for grant in grants:
        text = str(grant)
        for pattern, label in _DANGEROUS_PATTERNS:
            if label not in violations and pattern.search(text):
                violations.append(label)
    return violations


def _execute_sql(connection, sql: str):
    if hasattr(connection, "exec_driver_sql"):
        return connection.exec_driver_sql(sql)
    return connection.execute(sql)


def fetch_mysql_grants(connection) -> List[str]:
    result = _execute_sql(connection, MYSQL_GRANTS_QUERY)
    rows = result.fetchall() if hasattr(result, "fetchall") else result
    grants = []
    for row in rows or []:
        if isinstance(row, (tuple, list)):
            value = row[0] if row else ""
        elif hasattr(row, "_mapping"):
            value = next(iter(row._mapping.values()))
        else:
            value = row
        grants.append(str(value))
    return grants


def enforce_mysql_least_privilege(connection, allow_privileged: bool = False) -> List[str]:
    """Inspect SHOW GRANTS and raise when the app account is DBA-equivalent."""
    violations = find_mysql_grant_violations(fetch_mysql_grants(connection))
    if violations and not allow_privileged:
        raise DatabasePrivilegeError(
            "Application MySQL account is over-privileged ("
            + ", ".join(violations)
            + "). Use a dedicated account with DML/DDL only on the application "
              "schema; remove *.*, SUPER, FILE, CREATE USER, GRANT OPTION. Set "
              "allow_privileged_account=true only as an explicit temporary "
              "migration escape hatch."
        )
    return violations
