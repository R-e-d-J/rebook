"""What each document type asks to k2pdfopt"""
import pytest

from app import profiles


def options(document="article", device="kp3", size=3, page=None):
    return profiles.options(document, device, size, page)


def value(args, name):
    return args[args.index(name) + 1]


def test_article_is_reflowed_and_its_columns_are_detected():
    assert "-wrap+" in options("article")
    assert "-col" not in options("article")  # k2pdfopt looks for two columns


def test_book_is_reflowed_as_a_single_column():
    assert "-wrap+" in options("book")
    assert value(options("book"), "-col") == "1"


def test_scan_is_straightened():
    assert "-as" in options("scan")
    assert "-as" not in options("article")


def test_layout_is_kept_without_reflow_and_one_page_per_page():
    args = options("layout")
    assert "-wrap-" in args and "-wrap+" not in args
    assert value(args, "-f2p") == "-2"


@pytest.mark.parametrize("document", profiles.DOCUMENT_TYPES)
def test_every_type_runs_without_asking_questions(document):
    args = options(document)
    assert value(args, "-dev") == "kp3"
    assert args[-3:] == ["-a-", "-ui-", "-x"]


def test_text_size_changes_the_magnification():
    sizes = [float(value(options(size=size), "-mag")) for size in (1, 2, 4, 5)]
    assert sizes == sorted(sizes) and sizes[1] < 1 < sizes[2]
    assert "-mag" not in options(size=3)


def test_text_size_does_not_apply_when_the_layout_is_kept():
    assert "-mag" not in options("layout", size=5)
    assert not profiles.has_text_size("layout")
    assert profiles.has_text_size("article")


def test_a_single_page_can_be_converted():
    assert value(options(page=4), "-p") == "4"
    assert "-p" not in options()


def test_devices_have_a_name_and_a_k2pdfopt_code():
    devices = dict(profiles.DEVICES)
    assert devices["kp3"] == "Kindle Paperwhite 3"
    assert None not in devices


def test_excluded_margins_are_sent_after_the_mode_which_would_reset_them():
    args = profiles.options("article", "kp3", margins=(0, 66.24, 0, 63.36))
    assert value(args, "-mt") == "0.920in"
    assert value(args, "-mb") == "0.880in"
    assert "-ml" not in args and "-mr" not in args
    assert args.index("-mt") > args.index("-mode")


def test_article_keeps_the_horizontal_lines_of_its_figures():
    assert "-ehl" not in options("article")
