"""Regressions for PostgreSQL superuser guard and DB credential externalization."""

import unittest
from types import SimpleNamespace
from unittest.mock import patch

from agentuniverse.database.postgres_privilege_guard import (
    DatabasePrivilegeError,
    enforce_postgres_least_privilege,
    find_postgres_privilege_violations,
    has_inline_password,
    resolve_db_uri_env,
    validate_db_uri_secret,
)
from agentuniverse.database.sqldb_wrapper import SQLDBWrapper


class _FakeResult:
    def __init__(self, row):
        self._row = row

    def fetchone(self):
        return self._row


class _FakeConnection:
    def __init__(self, row):
        self.row = row
        self.sql = None

    def exec_driver_sql(self, sql):
        self.sql = sql
        return _FakeResult(self.row)


class _FakeContext:
    def __init__(self, connection):
        self.connection = connection

    def __enter__(self):
        return self.connection

    def __exit__(self, *exc):
        return False


# current_user, rolsuper, rolcreaterole, rolcreatedb, rolbypassrls,
# pg_execute_server_program, pg_read_server_files, pg_write_server_files
LEAST = ("app_user", False, False, False, False, False, False, False)
SUPERUSER = ("au", True, True, True, True, True, True, True)


class PostgresLeastPrivilegeTest(unittest.TestCase):
    def test_superuser_row_is_rejected(self):
        violations = find_postgres_privilege_violations(SUPERUSER)
        self.assertIn("superuser (rolsuper)", violations)
        self.assertIn("pg_execute_server_program membership (COPY ... PROGRAM)", violations)
        with self.assertRaises(DatabasePrivilegeError) as ctx:
            enforce_postgres_least_privilege(_FakeConnection(SUPERUSER))
        self.assertIn("over-privileged", str(ctx.exception))

    def test_program_role_membership_alone_is_rejected(self):
        row = ("app_user", False, False, False, False, True, False, False)
        violations = find_postgres_privilege_violations(row)
        self.assertEqual(
            violations,
            ["pg_execute_server_program membership (COPY ... PROGRAM)"],
        )
        with self.assertRaises(DatabasePrivilegeError):
            enforce_postgres_least_privilege(_FakeConnection(row))

    def test_least_privilege_role_passes(self):
        conn = _FakeConnection(LEAST)
        self.assertEqual(find_postgres_privilege_violations(LEAST), [])
        self.assertEqual(enforce_postgres_least_privilege(conn), [])
        self.assertIn("pg_has_role(current_user, 'pg_execute_server_program'", conn.sql)

    def test_mapping_row_is_supported(self):
        row = {
            "current_user": "app_user",
            "rolsuper": True,
            "rolcreaterole": False,
            "rolcreatedb": False,
            "rolbypassrls": False,
            "pg_execute_server_program": False,
            "pg_read_server_files": False,
            "pg_write_server_files": False,
        }
        self.assertEqual(find_postgres_privilege_violations(row), ["superuser (rolsuper)"])

    def test_explicit_opt_out_returns_violations_without_raising(self):
        violations = enforce_postgres_least_privilege(_FakeConnection(SUPERUSER), allow_privileged=True)
        self.assertIn("superuser (rolsuper)", violations)

    def test_sqldb_wrapper_audits_pg_account(self):
        wrapper = SQLDBWrapper()
        wrapper.db_wrapper_configer = SimpleNamespace(allow_privileged_account=False)
        fake_engine = SimpleNamespace(
            dialect=SimpleNamespace(name="postgresql"),
            connect=lambda: _FakeContext(_FakeConnection(LEAST)),
        )
        wrapper._SQLDBWrapper__sql_database = SimpleNamespace(_engine=fake_engine)
        with patch("agentuniverse.database.sqldb_wrapper.enforce_postgres_least_privilege") as audit:
            wrapper._SQLDBWrapper__enforce_postgres_least_privilege()
        audit.assert_called_once()

    def test_sqldb_wrapper_skips_non_pg_and_explicit_opt_out(self):
        wrapper = SQLDBWrapper()
        wrapper.db_wrapper_configer = SimpleNamespace(allow_privileged_account=False)
        wrapper._SQLDBWrapper__sql_database = SimpleNamespace(
            _engine=SimpleNamespace(dialect=SimpleNamespace(name="sqlite"), connect=lambda: None)
        )
        with patch("agentuniverse.database.sqldb_wrapper.enforce_postgres_least_privilege") as audit:
            wrapper._SQLDBWrapper__enforce_postgres_least_privilege()
        audit.assert_not_called()

        wrapper.db_wrapper_configer = SimpleNamespace(allow_privileged_account=True)
        wrapper._SQLDBWrapper__sql_database = SimpleNamespace(
            _engine=SimpleNamespace(dialect=SimpleNamespace(name="postgresql"), connect=lambda: None)
        )
        with patch("agentuniverse.database.sqldb_wrapper.enforce_postgres_least_privilege") as audit:
            wrapper._SQLDBWrapper__enforce_postgres_least_privilege()
        audit.assert_not_called()


class PostgresSecretExternalizationTest(unittest.TestCase):
    def test_inline_password_detection(self):
        self.assertTrue(has_inline_password("postgresql+psycopg2://au:secret@127.0.0.1:5432/agentuniverse"))
        self.assertFalse(has_inline_password("sqlite:///tmp/app.db"))
        self.assertFalse(has_inline_password("postgresql://au@127.0.0.1/agentuniverse"))

    def test_literal_password_in_config_is_rejected(self):
        uri = "postgresql+psycopg2://au:plaintext@127.0.0.1:5432/agentuniverse"
        with self.assertRaises(ValueError) as ctx:
            validate_db_uri_secret(uri, raw_uri=uri)
        self.assertIn("plaintext password", str(ctx.exception))

    def test_placeholder_and_env_sources_are_accepted(self):
        uri = "postgresql+psycopg2://au:fromenv@127.0.0.1:5432/agentuniverse"
        validate_db_uri_secret(uri, raw_uri="postgresql+psycopg2://au:${PG_PASSWORD}@127.0.0.1:5432/agentuniverse")
        self.assertEqual(resolve_db_uri_env("PG_APP_URI", env={"PG_APP_URI": uri}), uri)
        with self.assertRaises(ValueError):
            resolve_db_uri_env("MISSING_PG_URI", env={})


if __name__ == "__main__":
    unittest.main()
