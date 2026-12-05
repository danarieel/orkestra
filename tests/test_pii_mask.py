from __future__ import annotations

import unittest

from src.pii_mask import mask_sensitive_text, scan_text


class SensitiveTextMaskingTests(unittest.TestCase):
    def test_masks_email_without_preserving_local_part_or_domain(self) -> None:
        email = "kirby" + "@example.test"
        masked = mask_sensitive_text("Contact " + email)
        self.assertIn("[REDACTED_EMAIL_ADDRESS]", masked)
        self.assertNotIn(email, masked)

    def test_masks_international_phone_number(self) -> None:
        phone = "+370 612 34567"
        masked = mask_sensitive_text("Call " + phone)
        self.assertIn("[REDACTED_PHONE_NUMBER]", masked)
        self.assertNotIn("612", masked)

    def test_masks_ipv4_address(self) -> None:
        masked = mask_sensitive_text("Client address: 203.0.113." + "42")
        self.assertIn("[REDACTED_IPV4_ADDRESS]", masked)
        self.assertNotIn("203.0.113." + "42", masked)

    def test_masks_bearer_and_github_tokens(self) -> None:
        bearer = "Bearer " + ("A" * 24)
        github = "ghp_" + ("B" * 30)
        masked = mask_sensitive_text(bearer + " " + github)
        self.assertIn("[REDACTED_AUTHORIZATION_TOKEN]", masked)
        self.assertIn("[REDACTED_GITHUB_TOKEN]", masked)
        self.assertNotIn("A" * 24, masked)
        self.assertNotIn("B" * 30, masked)

    def test_masks_jwt(self) -> None:
        token = "eyJ" + ("a" * 12) + "." + ("b" * 12) + "." + ("c" * 12)
        masked = mask_sensitive_text("session=" + token)
        self.assertIn("[REDACTED_JWT]", masked)
        self.assertNotIn(token, masked)

    def test_masks_secret_assignments(self) -> None:
        masked = mask_sensitive_text("api_key=" + "synthetic-secret-value")
        self.assertIn("[REDACTED_SECRET]", masked)
        self.assertNotIn("synthetic-secret-value", masked)

    def test_masks_multiline_private_key_block(self) -> None:
        private_key = (
            "-----BEGIN PRIVATE KEY-----\n"
            + ("SYNTHETICKEYMATERIAL" * 2)
            + "\n-----END PRIVATE KEY-----"
        )
        masked = mask_sensitive_text(private_key)
        self.assertIn("[REDACTED_PRIVATE_KEY]", masked)
        self.assertNotIn("SYNTHETICKEYMATERIAL", masked)

    def test_masks_prefixed_environment_secret_assignments(self) -> None:
        masked = mask_sensitive_text("N8N_ENCRYPTION_KEY=" + "synthetic-encryption-key")
        self.assertIn("[REDACTED_SECRET]", masked)
        self.assertNotIn("synthetic-encryption-key", masked)

    def test_does_not_join_numbers_across_lines_into_a_phone_number(self) -> None:
        value = "reference 1234\n5678\n9012"
        self.assertEqual(mask_sensitive_text(value), value)
        self.assertEqual(scan_text("date=2026-12-05"), [])
        self.assertEqual(scan_text("numeric duration 33000000000"), [])
        self.assertEqual(
            [finding.category for finding in scan_text("phone=37061234567")],
            ["phone number"],
        )

    def test_scanner_ignores_safe_placeholders_and_docs_addresses(self) -> None:
        self.assertEqual(scan_text("GRAFANA_DB_PASSWORD=${GRAFANA_DB_PASSWORD}"), [])
        self.assertEqual(scan_text("api_key=" + "synthetic-secret-value"), [])
        self.assertEqual(scan_text("localhost=127.0.0.1"), [])
        self.assertEqual(scan_text("example=203.0.113." + "42"), [])
        self.assertEqual(
            [finding.category for finding in scan_text("external=1.2.3." + "4")],
            ["IPv4 address"],
        )

    def test_scanner_only_ignores_known_git_ssh_addresses(self) -> None:
        self.assertEqual(scan_text("remote=git@github.com"), [])
        findings = scan_text("contact=" + "git@" + "internal" + "." + "example")
        self.assertEqual([finding.category for finding in findings], ["email address"])

    def test_scanner_detects_phone_numbers_in_plain_text(self) -> None:
        findings = scan_text("Call +370 612 34567")
        self.assertEqual([finding.category for finding in findings], ["phone number"])

    def test_scanner_reports_categories_and_lines_only(self) -> None:
        text = "first line\ncontact " + "person" + "@synthetic.invalid"
        findings = scan_text(text)
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].category, "email address")
        self.assertEqual(findings[0].line_number, 2)
        self.assertFalse(hasattr(findings[0], "value"))


if __name__ == "__main__":
    unittest.main()
