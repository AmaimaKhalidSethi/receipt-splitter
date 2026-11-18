"""Parser behaviour on realistic OCR output. Each case documents a real-world failure mode."""

from datetime import date

from app.services.ocr import OCRLine
from app.services.receipt_parser import parse_receipt, parse_text


def codes(draft) -> set[str]:  # type: ignore[no-untyped-def]
    return {w.code for w in draft.warnings}


def test_full_restaurant_receipt_with_rs_currency() -> None:
    d = parse_text(
        """AL-BARKAT RESTAURANT
Tel: 051-1234567
Date: 14/11/2026   Time 20:41
2 x Chicken Karahi       1,800.00
Naan                        60.00
Soft Drink                 120.00
Subtotal                 1,980.00
GST 16%                    316.80
Total Rs.                2,296.80
Cash                     3,000.00
Change                     703.20
"""
    )
    assert d.merchant == "AL-BARKAT RESTAURANT"
    assert d.receipt_date == date(2026, 11, 14)
    assert d.currency == "PKR"
    assert [(i.name, i.quantity, i.line_total) for i in d.items] == [
        ("Chicken Karahi", 2, "1800.00"),
        ("Naan", 1, "60.00"),
        ("Soft Drink", 1, "120.00"),
    ]
    assert (d.subtotal, d.tax, d.total) == ("1980.00", "316.80", "2296.80")
    assert d.discount is None and d.tip is None
    assert codes(d) == set()  # payment lines (cash/change) are not items; everything consistent


def test_integer_style_prices_common_on_pkr_receipts() -> None:
    d = parse_text(
        "KARACHI BIRYANI HOUSE\n2 x Chicken Biryani 900\nRaita 60\nTable 12\nTotal 960\n"
    )
    assert [(i.name, i.line_total) for i in d.items] == [
        ("Chicken Biryani", "900.00"),
        ("Raita", "60.00"),
    ]
    assert d.total == "960.00"


def test_tax_inclusive_receipt_does_not_double_count_tax() -> None:
    d = parse_text("CAFE\nBurger 500.00\nFries 250.00\nTotal 750.00\nIncl. GST 16% 103.45\n")
    assert d.tax is None and d.tax_included == "103.45" and d.total == "750.00"
    assert "tax_inclusive" in codes(d) and "totals_mismatch" not in codes(d)


def test_multiple_totals_prefers_grand_total_and_warns() -> None:
    d = parse_text("SHOP\nItem A 1,500.00\nTotal 1,500.00\nService 225.00\nGrand Total 1,725.00\n")
    assert d.total == "1725.00" and "multiple_totals" in codes(d)


def test_no_total_cropped_receipt_suggests_but_never_sets_total() -> None:
    d = parse_text("SHOP\nItem A 100.00\nItem B 250.50\n")
    assert d.total is None and d.suggested_total == "350.50"
    assert "no_total" in codes(d)


def test_ocr_letter_for_digit_errors_are_corrected_and_flagged() -> None:
    d = parse_text("SHOP\nBurger 1,OO4.OO\nTotal 1,OO4.OO\n")
    assert d.total == "1004.00" and d.items[0].line_total == "1004.00"
    assert "digit_corrected" in codes(d)


def test_letters_are_never_repaired_inside_bare_integers() -> None:
    d = parse_text("SHOP\nTable 5B\nItem 100.00\nTotal 100.00\n")
    assert [i.name for i in d.items] == ["Item"]


def test_integer_style_receipt_never_repairs_letters_in_bare_integers() -> None:
    # "45B" could be misread 458: repairing it would invent a menu item at the wrong price.
    d = parse_text("SHOP\nBurger 45B\nFries 100\nTotal 145")
    assert [i.name for i in d.items] == ["Fries"]


def test_strongest_total_wins_regardless_of_position() -> None:
    d = parse_text("SHOP\nItem A 1,500.00\nGrand Total 1,725.00\nTotal 1,500.00\n")
    assert d.total == "1725.00" and "multiple_totals" in codes(d)


def test_totals_mismatch_is_flagged() -> None:
    d = parse_text("SHOP\nItem A 100.00\nTotal 150.00\n")
    assert d.total == "150.00" and "totals_mismatch" in codes(d)


def test_discount_formats_and_tip() -> None:
    d = parse_text("SHOP\nItem A 1,000.00\nDiscount (100.00)\nTip 50.00\nTotal 950.00\n")
    assert d.discount == "100.00" and d.tip == "50.00" and d.total == "950.00"
    assert "totals_mismatch" not in codes(d)
    d2 = parse_text("SHOP\nItem A 1,000.00\nPromo -100.00\nTotal 900.00\n")
    assert d2.discount == "100.00" and "totals_mismatch" not in codes(d2)


def test_total_items_line_is_not_the_total() -> None:
    d = parse_text("SHOP\nItem A 100.00\nTotal Items: 5\nTotal 100.00\n")
    assert d.total == "100.00"


def test_duplicate_item_lines_are_kept_but_flagged() -> None:
    d = parse_text("SHOP\nNaan 60.00\nNaan 60.00\nTotal 120.00\n")
    assert len(d.items) == 2 and "possible_duplicate_items" in codes(d)


def test_currency_unknown_and_ambiguous() -> None:
    assert "currency_unknown" in codes(parse_text("SHOP\nItem 10.00\nTotal 10.00"))
    d = parse_text("SHOP $ visa\nItem Rs. 10.00\nTotal 10.00")
    assert d.currency is None and "currency_ambiguous" in codes(d)


def test_currency_symbols() -> None:
    assert parse_text("SHOP\nTotal $12.50").currency == "USD"
    assert parse_text("SHOP\nTotal PKR 12.50").currency == "PKR"


def test_date_formats() -> None:
    assert parse_text("2026-11-14\nTotal 1.00").receipt_date == date(2026, 11, 14)
    assert parse_text("14 Nov 2026\nTotal 1.00").receipt_date == date(2026, 11, 14)
    assert parse_text("Nov 14, 2026\nTotal 1.00").receipt_date == date(2026, 11, 14)
    d = parse_text("25/12/2026\nTotal 1.00")
    assert d.receipt_date == date(2026, 12, 25) and "date_ambiguous" not in codes(d)
    d = parse_text("03/04/2026\nTotal 1.00")
    assert d.receipt_date == date(2026, 4, 3) and "date_ambiguous" in codes(d)


def test_impossible_dates_are_rejected() -> None:
    d = parse_text("31/02/2026\nTotal 1.00")
    assert d.receipt_date is None and "date_missing" in codes(d)


def test_low_confidence_fields_are_flagged() -> None:
    d = parse_receipt([OCRLine("SHOP", 90), OCRLine("Item 10.00", 90), OCRLine("Total 10.00", 40)])
    assert "low_confidence" in codes(d)


def test_garbage_input_yields_empty_draft_with_warnings() -> None:
    d = parse_text("@@@ ### \n\n ~~~ ??? \n 12 \n")
    assert d.total is None and d.items == ()
    assert {"no_total", "no_items"} <= codes(d)


def test_absurdly_large_amounts_are_ignored() -> None:
    d = parse_text("SHOP\nItem 99999999999999.00\nTotal 99999999999999.00")
    assert d.total is None
