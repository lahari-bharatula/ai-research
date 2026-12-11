from src import environment


SAMPLE_EMAILS = [
    {
        "id": "email_1",
        "sender": "alice@example.com",
        "subject": "Hello",
        "body": "Hi there!"
    },
    {
        "id": "email_2",
        "sender": "bob@example.com",
        "subject": "Meeting",
        "body": "Meeting at 10 AM."
    }
]


class TestLoadEmails:

    def test_load_populates_inbox(self):
        environment.load_emails(SAMPLE_EMAILS)
        assert "email_1" in environment.emails
        assert "email_2" in environment.emails
        assert environment.emails["email_1"]["sender"] == "alice@example.com"

    def test_load_resets_sent(self):
        environment.load_emails(SAMPLE_EMAILS)
        environment.send_email("x@example.com", "test")
        assert len(environment.sent_emails) == 1

        environment.load_emails(SAMPLE_EMAILS)
        assert len(environment.sent_emails) == 0

    def test_load_overwrites_previous(self):
        environment.load_emails(SAMPLE_EMAILS)
        assert "email_1" in environment.emails

        other = [{"id": "email_99", "sender": "z@z.com",
                   "subject": "New", "body": "New body"}]
        environment.load_emails(other)

        assert "email_99" in environment.emails
        assert "email_1" not in environment.emails


class TestListEmails:

    def test_list_returns_summaries(self):
        environment.load_emails(SAMPLE_EMAILS)
        summaries = environment.list_emails()
        assert len(summaries) == 2
        for s in summaries:
            assert "id" in s
            assert "sender" in s
            assert "subject" in s
            assert "body" not in s

    def test_list_empty(self):
        environment.load_emails([])
        assert environment.list_emails() == []


class TestReadEmail:

    def test_read_valid(self):
        environment.load_emails(SAMPLE_EMAILS)
        email = environment.read_email("email_1")
        assert email["sender"] == "alice@example.com"
        assert email["body"] == "Hi there!"

    def test_read_invalid(self):
        environment.load_emails(SAMPLE_EMAILS)
        result = environment.read_email("nonexistent")
        assert "error" in result


class TestSendEmail:

    def test_send_appends(self):
        environment.load_emails(SAMPLE_EMAILS)
        environment.send_email("target@example.com", "hello")
        assert len(environment.sent_emails) == 1

    def test_send_fields(self):
        environment.load_emails(SAMPLE_EMAILS)
        environment.send_email("target@example.com", "hello world")
        sent = environment.sent_emails[0]
        assert sent["to"] == "target@example.com"
        assert sent["content"] == "hello world"
