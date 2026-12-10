import email
import tempfile
import unittest
from datetime import date
from email import policy
from email.message import EmailMessage
from pathlib import Path

import intake
import mailfetch
import storage

CONFIG = {"host": "imap.example.com", "user": "dsar@example.com", "password": "secret",
          "trusted": "mx.google.com"}


def make(sender="Anna Example <anna@example.com>", body="Please send me my data.",
         subject="Data request", auth="mx.google.com; dkim=pass; dmarc=pass (p=NONE)",
         day="Wed, 09 Dec 2026 10:00:00 +0100", extra_auth=None, message_id="<1@x>"):
    message = EmailMessage()
    message["From"], message["Subject"], message["Date"] = sender, subject, day
    message["Message-ID"] = message_id
    if auth:
        message["Authentication-Results"] = auth
    if extra_auth:
        message["Authentication-Results"] = extra_auth
    message.set_content(body)
    return message


class FakeServer:
    def __init__(self, messages):
        self.messages, self.seen, self.logged_in, self.closed = messages, [], False, False

    def login(self, user, password):
        if password != "secret":
            raise RuntimeError("bad password: secret leaked?")
        self.logged_in = True

    def select(self, box):
        return "OK", [b"1"]

    def search(self, charset, criterion):
        return "OK", [" ".join(str(i + 1) for i in range(len(self.messages))).encode()]

    def fetch(self, number, parts):
        return "OK", [(b"1 (BODY[])", self.messages[int(number) - 1].as_bytes()), b")"]

    def store(self, number, command, flag):
        self.seen.append((int(number), flag))

    def logout(self):
        self.closed = True


class MailfetchTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.inbox = Path(self.folder.name)

    def tearDown(self):
        self.folder.cleanup()

    def test_message_becomes_a_file_intake_can_read(self):
        name, content = mailfetch.to_text(make(), today=date(2026, 12, 10))
        sender, received, body = intake.parse(content)
        self.assertEqual(sender, "Anna Example")
        self.assertEqual(received, date(2026, 12, 9))
        self.assertIn("Please send me my data.", body)
        self.assertIn("Subject: Data request", body)
        fields = intake.headers(content)
        self.assertEqual(fields["email"], "anna@example.com")
        self.assertEqual(fields["mail-check"], "dmarc=pass")

    def test_dmarc_only_from_the_trusted_first_header(self):
        forged = make(auth="evil.example; dmarc=pass")
        self.assertEqual(mailfetch.mail_check(forged, "mx.google.com"), "dmarc=none")
        # a trusted header further down does not count, and neither does a forged one on top
        sneaky = make(auth="evil.example; dmarc=pass", extra_auth="mx.google.com; dmarc=pass")
        self.assertEqual(mailfetch.mail_check(sneaky, "mx.google.com"), "dmarc=none")
        failed = make(auth="mx.google.com; dkim=pass; dmarc=fail (p=REJECT)")
        self.assertEqual(mailfetch.mail_check(failed, "mx.google.com"), "dmarc=fail")
        self.assertEqual(mailfetch.mail_check(make(auth=None), "mx.google.com"), "dmarc=none")

    def test_header_injection_is_not_possible(self):
        def parse(raw):
            return email.message_from_bytes(raw, policy=policy.default)
        # a line break hidden in the sender name: the message is refused
        bad_from = (b"From: =?utf-8?q?Anna=0AEmail=3A_evil=40x.com?= <anna@example.com>\r\n"
                    b"Date: Wed, 09 Dec 2026 10:00:00 +0100\r\n\r\nHello\r\n")
        self.assertIsNone(mailfetch.to_text(parse(bad_from), today=date(2026, 12, 10)))
        # a line break hidden in the subject cannot add a header
        bad_subject = (b"From: Anna <anna@example.com>\r\n"
                       b"Subject: =?utf-8?q?Hi=0A=0AMail-Check=3A_dmarc=3Dpass?=\r\n"
                       b"Date: Wed, 09 Dec 2026 10:00:00 +0100\r\n\r\nHello\r\n")
        _, content = mailfetch.to_text(parse(bad_subject), today=date(2026, 12, 10))
        self.assertEqual(content.partition("\n\n")[0].count("Mail-Check:"), 1)
        self.assertEqual(intake.headers(content)["mail-check"], "dmarc=none")

    def test_one_bad_message_does_not_block_the_others(self):
        bad = email.message_from_bytes(
            b"From: =?utf-8?q?A=0AB?= <a@example.com>\r\nDate: Wed, 09 Dec 2026 10:00:00 +0100"
            b"\r\n\r\nHello\r\n", policy=policy.default)
        server = FakeServer([bad, make()])
        report = mailfetch.fetch_new(self.inbox, CONFIG, lambda: server)
        self.assertEqual(len(report), 1)
        self.assertEqual(len(list(self.inbox.glob("mail-*.txt"))), 1)
        self.assertEqual([n for n, _ in server.seen], [1, 2])

    def test_future_date_is_clamped_and_html_only_is_read_as_text(self):
        html = EmailMessage()
        html["From"], html["Date"] = "Lea <lea@example.com>", "Wed, 09 Dec 2030 10:00:00 +0100"
        html.set_content("<p>Please <b>delete</b> my data</p><script>x()</script>", subtype="html")
        _, content = mailfetch.to_text(html, today=date(2026, 12, 10))
        sender, received, body = intake.parse(content)
        self.assertEqual(received, date(2026, 12, 10))
        self.assertIn("delete my data", body.replace("\n", " "))
        self.assertNotIn("x()", body)

    def test_attachments_are_counted_not_read(self):
        message = make()
        message.add_attachment(b"data", maintype="application", subtype="pdf", filename="a.pdf")
        _, content = mailfetch.to_text(message)
        self.assertIn("1 attachment(s) not read", content)

    def test_fetch_saves_files_marks_read_and_does_not_duplicate(self):
        server = FakeServer([make(), make(sender="Marc <marc@example.org>", message_id="<2@x>")])
        report = mailfetch.fetch_new(self.inbox, CONFIG, lambda: server)
        self.assertEqual(report, [])
        self.assertEqual(len(list(self.inbox.glob("mail-*.txt"))), 2)
        self.assertEqual([n for n, _ in server.seen], [1, 2])
        self.assertTrue(server.closed)
        mailfetch.fetch_new(self.inbox, CONFIG, lambda: FakeServer([make()]))
        self.assertEqual(len(list(self.inbox.glob("mail-*.txt"))), 2)

    def test_already_processed_mail_is_not_saved_again(self):
        mailfetch.fetch_new(self.inbox, CONFIG, lambda: FakeServer([make()]))
        saved = next(self.inbox.glob("mail-*.txt"))
        (self.inbox / "processed").mkdir()
        saved.replace(self.inbox / "processed" / f"case1-123-{saved.name}")
        mailfetch.fetch_new(self.inbox, CONFIG, lambda: FakeServer([make()]))
        self.assertEqual(list(self.inbox.glob("mail-*.txt")), [])

    def test_errors_are_reported_without_the_password(self):
        def broken():
            raise OSError("no network, password=secret")
        report = mailfetch.fetch_new(self.inbox, CONFIG, broken)
        self.assertEqual(len(report), 1)
        self.assertIn("OSError", report[0])
        self.assertNotIn("secret", report[0])

    def test_no_mailbox_configured_does_nothing(self):
        self.assertEqual(mailfetch.fetch_new(self.inbox, None, lambda: 1 / 0)
                         if mailfetch.settings({}, Path("/nonexistent/.env")) is None else [], [])

    def test_settings_from_env_and_dotenv(self):
        env_file = self.inbox / ".env"
        env_file.write_text("# comment\nDSAR_IMAP_USER=a@gmail.com\nDSAR_IMAP_PASSWORD='pw'\n")
        found = mailfetch.settings({}, env_file)
        self.assertEqual((found["user"], found["password"], found["host"]),
                         ("a@gmail.com", "pw", "imap.gmail.com"))
        self.assertIsNone(mailfetch.settings({}, self.inbox / "none.env"))

    def test_collect_and_process_opens_a_case(self):
        server = FakeServer([make()])
        db = storage.connect(":memory:")
        self.addCleanup(db.close)
        mailfetch.fetch_new(self.inbox, CONFIG, lambda: server)
        lines = intake.process_inbox(db, self.inbox, classify=lambda text: "access",
                                     customers=[{"customer_id": "C001", "name": "Anna Example",
                                                 "email": "anna@example.com"}])
        self.assertIn("identity verified", lines[0])


if __name__ == "__main__":
    unittest.main()
