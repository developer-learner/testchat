"""Unit test verifying plain_text.NOT_TEXT drops .epub/.mobi and preserves other refusals (AC-417).

Surface gate (INV-4): imports src.services.plain_text only.
"""

import src.services.plain_text as plain_text


def test_plain_text_not_text_allows_books_and_keeps_other_refusals():
    """AC-417: .epub and .mobi removed from NOT_TEXT while out-of-scope types remain refused."""
    assert ".epub" not in plain_text.NOT_TEXT
    assert ".mobi" not in plain_text.NOT_TEXT
    for still_refused in (".doc", ".xls", ".rtf", ".ppt", ".pptx", ".pages", ".numbers", ".gif", ".exe"):
        assert still_refused in plain_text.NOT_TEXT, f"{still_refused} should remain in NOT_TEXT"
