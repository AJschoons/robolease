"""The security page, `SECURITY.md`, and the signers file it names, `.github/allowed_signers`.

The signers file is one line in OpenSSH's allowed-signers form: the principal, the namespace option,
the key type and the key. The page says how to report a vulnerability, what is signed and the two
commands that check it, and keeps the trust model's words. Its recipe fence runs against this
repository's own history, so `tests/test_docs.py` skips it and the change's evidence records its run.
"""
import base64
import binascii
import re
import unittest
from pathlib import Path

from tests.test_docs import sh_fences

ROOT = Path(__file__).resolve().parent.parent
SECURITY = "SECURITY.md"
SIGNERS = ".github/allowed_signers"
NOREPLY_PRINCIPAL = re.compile(r"^[0-9]+\+[A-Za-z0-9-]+" + "@" + r"users\.noreply\.github\.com$")
RECIPE = (
    "git -c gpg.ssh.allowedSignersFile=.github/allowed_signers verify-tag v0.1.2",
    "git -c gpg.ssh.allowedSignersFile=.github/allowed_signers verify-commit HEAD",
)
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+" + "@" + r"[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
LINE_LIMIT = 70
# Every release tag, in the plural or as "every" or "each" one (robolease-035 D5).
SIGNED_TAGS = re.compile(r"(?i)\brelease tags\b|\b(?:every|each) release tag\b")


def read(relpath):
    return (ROOT / relpath).read_text(encoding="utf-8")


def section_of(text, heading):
    """The lines under the heading line `heading`, up to the next `## ` heading, joined; "" when there
    is no such heading."""
    lines = text.splitlines()
    if heading not in lines:
        return ""
    start = lines.index(heading) + 1
    end = next((index for index in range(start, len(lines)) if lines[index].startswith("## ")), len(lines))
    return "\n".join(lines[start:end])


class SignersFile(unittest.TestCase):
    """D9: one line, four fields, no comment."""

    def setUp(self):
        self.lines = read(SIGNERS).splitlines()

    def fields(self):
        return self.lines[0].split(" ")

    def test_holds_one_line(self):
        """one signing key under one principal — a second line would vouch for a key nobody named (D9)"""
        self.assertEqual(1, len(self.lines))

    def test_holds_four_fields__no_comment(self):
        """principal, option, key type and key, and no comment field — the comment of the key file is not published (D9)"""
        self.assertEqual(4, len(self.fields()))

    def test_names_a_github_noreply_principal(self):
        """the principal is the noreply address the tag's tagger line shows, never a private address (D2, D9)"""
        self.assertRegex(self.fields()[0], NOREPLY_PRINCIPAL)

    def test_limits_the_key_to_git_signatures(self):
        """`namespaces="git"` — the key is trusted for git's signatures only (D9)"""
        self.assertEqual('namespaces="git"', self.fields()[1])

    def test_names_an_ed25519_key(self):
        """the key type is `ssh-ed25519`, the type the signing key is (D9)"""
        self.assertEqual("ssh-ed25519", self.fields()[2])

    def test_key_is_base64_of_an_ed25519_blob(self):
        """the key decodes, and names its own type first — a truncated or mangled copy would verify nothing (D9)"""
        try:
            blob = base64.b64decode(self.fields()[3], validate=True)
        except binascii.Error as error:
            self.fail("not base64: %s" % error)

        self.assertEqual(b"\x00\x00\x00\x0bssh-ed25519", blob[:15])


class SecurityPage(unittest.TestCase):
    """D6 and D7: the page at the root, its recipe, the trust model's words, and its bound."""

    def setUp(self):
        self.text = read(SECURITY)

    def test_says_leasing_is_not_access_control__and_links_the_limits_page(self):
        """the trust model keeps the words `not access control` and links `docs/limits.md` — a security page must not read as a promise of isolation (D6)"""
        self.assertIn("not access control", self.text)
        self.assertIn("](docs/limits.md)", self.text)

    def test_first_sh_fence_is_the_two_recipe_commands(self):
        """the first `sh` fence holds the tag check and the commit check, both naming `.github/allowed_signers` (D7)"""
        fence = sh_fences(SECURITY)[0]

        self.assertEqual(list(RECIPE), [line for line in fence.splitlines() if line.startswith("git ")])

    def test_says_the_release_tags_are_signed__not_one_tag(self):
        """the signed-history section says the release tags carry a signature, not the one tag `v0.1.0` — a reader of 0.1.1 must know its tag is signed too (robolease-035 D5 "the security page says the release tags are signed") (assumed Q13)"""
        section = " ".join(section_of(self.text, "## Signed commits and tags").split())

        self.assertRegex(section, SIGNED_TAGS)

    def test_holds_no_email_address(self):
        """reports go through GitHub's private reporting; the page publishes no address (D3, D6)"""
        self.assertEqual([], EMAIL.findall(self.text))

    def test_names_the_private_reporting_button(self):
        """a reporter is sent to the Security tab's "Report a vulnerability" button — the one route D3 opens"""
        self.assertIn("Report a vulnerability", self.text)

    def test_names_the_second_source_for_the_key(self):
        """the page names the key GitHub lists for the account — the file alone proves only that the key is constant (D7)"""
        self.assertIn("https://api.github.com/users/AJschoons/ssh_signing_keys", self.text)

    def test_fits_in_70_lines(self):
        """the page is at most 70 lines (D6)"""
        self.assertLessEqual(len(self.text.splitlines()), LINE_LIMIT)


if __name__ == "__main__":
    unittest.main()
