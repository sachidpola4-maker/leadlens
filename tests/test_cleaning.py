from app.cleaning import (
    clean_leads, clean_row, company_key, is_valid_email, normalize_email, normalize_name,
)


def lead(name="Jane Doe", email="jane@acme.com", company="Acme", **extra):
    return {"name": name, "email": email, "company": company} | extra


def test_normalize_email_trims_and_lowercases():
    assert normalize_email("  Jane.Doe@ACME.com ") == "jane.doe@acme.com"


def test_valid_emails():
    for email in ("jane@acme.com", "j.doe+sales@mail.acme.co.uk", "a_b@x-y.io"):
        assert is_valid_email(email), email


def test_invalid_emails():
    for email in ("", "jane", "jane@acme", "jane@@acme.com", "jane@.com",
                  "jane doe@acme.com", "jane@acme..com", "@acme.com"):
        assert not is_valid_email(email), email


def test_normalize_name_fixes_case_and_spacing():
    assert normalize_name("  jANE   doe ") == "Jane Doe"


def test_company_key_ignores_suffixes_and_punctuation():
    assert company_key("Acme, Inc.") == company_key("ACME") == "acme"
    assert company_key("Clarke Plumbing Co") == "clarke plumbing"
    # A company literally named after a suffix still gets a key.
    assert company_key("The Group") == "the"
    assert company_key("Group LLC") == "group llc"


def test_clean_row_matches_headers_in_any_case():
    row = {" Name ": " jane doe", "EMAIL": "Jane@Acme.com ", "Company": "Acme", "Extra": "ignored"}
    cleaned = clean_row(row)
    assert cleaned["name"] == "Jane Doe"
    assert cleaned["email"] == "jane@acme.com"
    assert cleaned["title"] == ""          # missing columns become empty text
    assert "Extra" not in cleaned and "extra" not in cleaned


def test_duplicate_email_is_dropped_even_with_different_case():
    report = clean_leads([lead(), lead(email=" JANE@acme.com")])
    assert report.kept == 1
    assert report.duplicates == 1


def test_same_person_same_company_different_email_is_a_duplicate():
    report = clean_leads([
        lead(email="jane@acme.com", company="Acme Inc."),
        lead(email="j.doe@acme.com", company="ACME"),
    ])
    assert report.kept == 1
    assert report.duplicates == 1


def test_same_name_at_different_companies_is_two_people():
    report = clean_leads([
        lead(email="jane@acme.com", company="Acme"),
        lead(email="jane@globex.com", company="Globex"),
    ])
    assert report.kept == 2


def test_same_name_with_no_company_is_not_merged():
    report = clean_leads([
        lead(email="john1@mail.com", name="John Smith", company=""),
        lead(email="john2@mail.com", name="John Smith", company=""),
    ])
    assert report.kept == 2


def test_invalid_and_missing_rows_are_counted():
    report = clean_leads([
        lead(),
        lead(email="not-an-email"),
        lead(name="   ", email="x@y.com"),
    ])
    assert report.summary() == {"kept": 1, "invalid_email": 1, "duplicates": 0, "missing_name": 1}


def test_emails_already_in_database_count_as_duplicates():
    report = clean_leads([lead()], already_seen_emails={"jane@acme.com"})
    assert report.kept == 0
    assert report.duplicates == 1


def test_people_already_in_database_count_as_duplicates():
    # Same person, new email address, second upload.
    report = clean_leads(
        [lead(email="j.doe@acme.com", company="Acme Inc.")],
        already_seen_emails={"jane@acme.com"},
        already_seen_people={("jane doe", "acme")},
    )
    assert report.kept == 0
    assert report.duplicates == 1


def test_empty_list():
    assert clean_leads([]).summary() == {"kept": 0, "invalid_email": 0, "duplicates": 0, "missing_name": 0}
