import unittest

from ..utils import SECRET_STRING_DISPLAY, SecretString


class TestSecretString(unittest.TestCase):
    def test_obfuscates_string(self) -> None:
        s = SecretString("secret val")
        self.assertEqual("'**********'", repr(s))

    def test_uses_secret_string_display(self) -> None:
        s = SecretString("another secret")
        self.assertEqual(SECRET_STRING_DISPLAY, repr(s))
        self.assertEqual("another secret", str(s))
