import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from agent.auth import AuthError, AuthManager


class TestAuth(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.auth = AuthManager(
            path=os.path.join(self.tmp.name, "auth.db"),
            users_dir=os.path.join(self.tmp.name, "users"),
        )

    def tearDown(self):
        self.auth.conn.close()
        self.tmp.cleanup()

    def test_register_and_login(self):
        user = self.auth.register("wangluyao", "password123", "大瑶")
        self.assertEqual(user["username"], "wangluyao")
        logged, token = self.auth.login("wangluyao", "password123")
        self.assertEqual(logged["id"], user["id"])
        self.assertTrue(token)

    def test_duplicate_username(self):
        self.auth.register("wangluyao", "password123", "大瑶")
        with self.assertRaises(AuthError):
            self.auth.register("wangluyao", "password456", "另一个人")

    def test_weak_password(self):
        with self.assertRaises(AuthError):
            self.auth.register("abc", "123", "短密码")

    def test_wrong_password(self):
        self.auth.register("wangluyao", "password123", "大瑶")
        with self.assertRaises(AuthError):
            self.auth.login("wangluyao", "wrongpass")

    def test_token_and_logout(self):
        user = self.auth.register("wangluyao", "password123", "大瑶")
        _, token = self.auth.login("wangluyao", "password123")
        self.assertEqual(self.auth.get_user_by_token(token)["id"], user["id"])
        self.auth.logout(token)
        self.assertIsNone(self.auth.get_user_by_token(token))

    def test_users_have_separate_db_paths(self):
        u1 = self.auth.register("user_one", "password123", "一号")
        u2 = self.auth.register("user_two", "password123", "二号")
        p1 = self.auth.db_path_for(u1)
        p2 = self.auth.db_path_for(u2)
        self.assertNotEqual(p1, p2)
        self.assertIn("user_", p1.name)

    def test_password_not_stored_plaintext(self):
        self.auth.register("wangluyao", "password123", "大瑶")
        row = self.auth.conn.execute(
            "SELECT password_hash, salt FROM users WHERE username = ?", ("wangluyao",)
        ).fetchone()
        self.assertNotEqual(row["password_hash"], "password123")
        self.assertGreaterEqual(len(row["salt"]), 16)


if __name__ == "__main__":
    unittest.main(verbosity=2)
