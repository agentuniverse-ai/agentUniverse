"""Regressions for MySQL least-privilege guard and DB credential externalization."""

import unittest
from types import SimpleNamespace
from unittest.mock import patch

from agentuniverse.database.mysql_privilege_guard import (
    DatabasePrivilegeError,
    enforce_mysql_least_privilege,
    find_mysql_grant_violations,
    has_inline_password,
    resolve_db_uri_env,
    validate_db_uri_secret,
)
from agentuniverse.database.sqldb_wrapper import SQLDBWrapper


class _FakeResult:
    def __init__(self, rows):
        self._rows = rows

    def fetchall(self):
        return self._rows


class _FakeConnection:
    def __init__(self, rows):
        self.rows = rows
        self.sql = None

    def exec_driver_sql(self, sql):
        self.sql = sql
        return _FakeResult(self.rows)


class _FakeContext:
    def __init__(self, connection):
        self.connection = connection

    def __enter__(self):
        return self.connection

    def __exit__(self, *exc):
        return False


class MySQLLeastPrivilegeTest(unittest.TestCase):
    def test_dba_grant_is_rejected(self):
        grants = ["GRANT ALL PRIVILEGES ON *.* TO `au_app`@`%` WITH GRANT OPTION"]
        violations = find_mysql_grant_violations(grants)
        self.assertIn("ALL PRIVILEGES ON *.* (instance-wide DBA)", violations)
        self.assertIn("WITH GRANT OPTION", violations)
        with self.assertRaises(DatabasePrivilegeError) as ctx:
            enforce_mysql_least_privilege(_FakeConnection([(grants[0],)]))
        self.assertIn("over-privileged", str(ctx.exception))

    def test_super_file_create_user_are_rejected(self):
        grants = [
            "GRANT SELECT, INSERT, UPDATE, DELETE ON `agentuniverse`.* TO `app`@`%`",
            "GRANT SUPER, FILE, CREATE USER ON *.* TO `app`@`%`",
        ]
        violations = find_mysql_grant_violations(grants)
        self.assertIn("SUPER", violations)
        self.assertIn("FILE", violations)
        self.assertIn("CREATE USER", violations)

    def test_least_privilege_schema_account_passes(self):
        grants = ["GRANT SELECT, INSERT, UPDATE, DELETE ON `agentuniverse`.* TO `app`@`%`"]
        conn = _FakeConnection([(grants[0],)])
        self.assertEqual(find_mysql_grant_violations(grants), [])
        self.assertEqual(enforce_mysql_least_privilege(conn), [])
        self.assertEqual(conn.sql, "SHOW GRANTS FOR CURRENT_USER()")

    def test_explicit_opt_out_returns_violations_without_raising(self):
        grants = ["GRANT ALL PRIVILEGES ON *.* TO `app`@`%`"]
        violations = enforce_mysql_least_privilege(_FakeConnection([(grants[0],)]), allow_privileged=True)
        self.assertIn("ALL PRIVILEGES ON *.* (instance-wide DBA)", violations)

    def test_sqldb_wrapper_audits_mysql_account(self):
        wrapper = SQLDBWrapper()
        wrapper.db_wrapper_configer = SimpleNamespace(allow_privileged_account=False)
        fake_engine = SimpleNamespace(
            dialect=SimpleNamespace(name="mysql"),
            connect=lambda: _FakeContext(_FakeConnection([])),
        )
        wrapper._SQLDBWrapper__sql_database = SimpleNamespace(_engine=fake_engine)
        with patch("agentuniverse.database.sqldb_wrapper.enforce_mysql_least_privilege") as audit:
            wrapper._SQLDBWrapper__enforce_mysql_least_privilege()
        audit.assert_called_once()

    def test_sqldb_wrapper_skips_non_mysql_and_explicit_opt_out(self):
        wrapper = SQLDBWrapper()
        wrapper.db_wrapper_configer = SimpleNamespace(allow_privileged_account=False)
        wrapper._SQLDBWrapper__sql_database = SimpleNamespace(
            _engine=SimpleNamespace(dialect=SimpleNamespace(name="sqlite"), connect=lambda: None)
        )
        with patch("agentuniverse.database.sqldb_wrapper.enforce_mysql_least_privilege") as audit:
            wrapper._SQLDBWrapper__enforce_mysql_least_privilege()
        audit.assert_not_called()

        wrapper.db_wrapper_configer = SimpleNamespace(allow_privileged_account=True)
        wrapper._SQLDBWrapper__sql_database = SimpleNamespace(
            _engine=SimpleNamespace(dialect=SimpleNamespace(name="mysql"), connect=lambda: None)
        )
        with patch("agentuniverse.database.sqldb_wrapper.enforce_mysql_least_privilege") as audit:
            wrapper._SQLDBWrapper__enforce_mysql_least_privilege()
        audit.assert_not_called()


class DatabaseSecretExternalizationTest(unittest.TestCase):
    def test_inline_password_detection(self):
        self.assertTrue(has_inline_password("mysql+pymysql://au:secret@127.0.0.1:3306/agentuniverse"))
        self.assertFalse(has_inline_password("sqlite:///tmp/app.db"))
        self.assertFalse(has_inline_password("mysql+pymysql://au@127.0.0.1/agentuniverse"))

    def test_literal_password_in_config_is_rejected(self):
        uri = "mysql+pymysql://au:plaintext@127.0.0.1:3306/agentuniverse"
        with self.assertRaises(ValueError) as ctx:
            validate_db_uri_secret(uri, raw_uri=uri)
        self.assertIn("plaintext password", str(ctx.exception))

    def test_placeholder_and_env_sources_are_accepted(self):
        uri = "mysql+pymysql://au:fromenv@127.0.0.1:3306/agentuniverse"
        validate_db_uri_secret(uri, raw_uri="mysql+pymysql://au:${DB_PASSWORD}@127.0.0.1:3306/agentuniverse")
        validate_db_uri_secret(uri, raw_uri="", allow_plaintext=True)
        self.assertEqual(resolve_db_uri_env("APPDB_URI", env={"APPDB_URI": uri}), uri)
        with self.assertRaises(ValueError):
            resolve_db_uri_env("MISSING_DB_URI", env={})


if __name__ == "__main__":
    unittest.main()
