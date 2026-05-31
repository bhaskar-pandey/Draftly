from app.services.gmail_service import GmailService


def test_extract_domain_from_sender_with_plain_email() -> None:
    assert GmailService.extract_domain_from_sender("user@example.com") == "example.com"


def test_extract_domain_from_sender_with_name_and_case() -> None:
    assert GmailService.extract_domain_from_sender("User Name <USER@Example.COM>") == "example.com"


def test_extract_domain_from_sender_invalid_values() -> None:
    assert GmailService.extract_domain_from_sender("invalid") is None
    assert GmailService.extract_domain_from_sender("") is None


def test_normalize_domain_list() -> None:
    domains = GmailService.normalize_domain_list([" Example.com ", "example.com", "Partner.ORG"])
    assert domains == {"example.com", "partner.org"}
