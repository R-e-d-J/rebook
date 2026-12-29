"""What each document type asks to k2pdfopt"""
import pytest

from app import profiles


def options(document="article", device="kp3", size=3, pages=None):
    return profiles.options(document, device, size, pages)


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


def test_only_some_pages_can_be_converted():
    assert value(options(pages=[4]), "-p") == "4"
    assert value(options(pages=[2, 3, 4, 6]), "-p") == "2-4,6"
    assert "-p" not in options()


def test_exclusions_use_the_real_page_numbers():
    common, special = (PAGE, (0, 0, 0, 0)), (PAGE, (0, 72, 0, 0))
    assert profiles.exclusions({3: common, 4: special}) == [
        "-ibox4", "0.000,0.000,10.000,1.000",
    ]  # fmt: skip


def test_the_device_describes_its_screen():
    assert value(options(device="kobo-libra-colour"), "-h").endswith("p")


def test_colors_are_kept_on_request():
    assert "-c" in profiles.options("article", "kp3", color=True)
    assert "-c" not in profiles.options("article", "kp3")


PAGE = (720, 720)  # points: 10 x 10 inches


def exclusions(pages, blocks=None):
    """Exclusions of consecutive pages, from the first one"""
    return profiles.exclusions(dict(enumerate(pages, 1)), blocks)


def test_exclusions_are_sent_after_the_mode_which_would_reset_them():
    args = profiles.options("article", "kp3", exclusions=["-mt", "1.000in"])
    assert args.index("-mt") > args.index("-mode")


def test_same_margins_on_every_page():
    pages = [(PAGE, (0, 72, 0, 36))] * 3
    assert exclusions(pages) == ["-mt", "1.000in", "-mb", "0.500in"]


def test_nothing_to_exclude():
    assert exclusions([(PAGE, (0, 0, 0, 0))] * 3) == []


def test_a_page_which_excludes_more_gets_its_own_areas():
    common, special = (PAGE, (0, 72, 0, 0)), (PAGE, (0, 144, 0, 36))
    assert exclusions([common, special, common]) == [
        "-mt", "1.000in",
        "-ibox2", "0.000,0.000,10.000,2.000",
        "-ibox2", "0.000,9.500,10.000,0.500",
    ]  # fmt: skip


def test_a_page_which_excludes_less_keeps_its_content():
    common, special = (PAGE, (72, 0, 36, 0)), (PAGE, (0, 0, 0, 0))
    assert exclusions([common, common, special, common]) == [
        "-ibox1-2,4", "0.000,0.000,1.000,10.000",
        "-ibox1-2,4", "9.500,0.000,0.500,10.000",
    ]  # fmt: skip


def test_too_many_areas_are_refused_rather_than_ignored():
    pages = [(PAGE, (0, 10 + number, 0, 0)) for number in range(33)]
    assert len(exclusions(pages)) == 2 + 2 * 32
    pages.append((PAGE, (0, 100, 0, 0)))
    with pytest.raises(profiles.TooManyAreas):
        exclusions(pages)


def test_blocks_are_excluded_from_their_page():
    pages = [(PAGE, (0, 72, 0, 0))] * 2
    assert exclusions(pages, {2: [(72, 144, 216, 36)]}) == [
        "-mt", "1.000in",
        "-ibox2", "1.000,2.000,3.000,0.500",
    ]  # fmt: skip


def test_blocks_count_in_the_limit():
    blocks = {1: [(number, 0, 10, 10) for number in range(33)]}
    with pytest.raises(profiles.TooManyAreas):
        exclusions([(PAGE, (0, 0, 0, 0))], blocks)


def test_article_keeps_the_horizontal_lines_of_its_figures():
    assert "-ehl" not in options("article")


@pytest.mark.parametrize("document", ["article", "book", "layout"])
def test_pages_are_never_rotated_by_mistake(document):
    # k2pdfopt guesses wrong when a picture takes most of the page
    assert value(options(document), "-rt") == "0"


def test_a_scan_can_be_sideways():
    assert "-rt" not in options("scan")


# Figures kept whole


def test_a_figure_gets_its_own_copy_of_the_page():
    common = (PAGE, (0, 72, 0, 0))
    pages, args = profiles.keep_whole({1: common, 2: common, 3: common}, {}, {2: [(72, 144, 216, 36)]})
    assert pages == [1, 2, 2, 3]  # the third one only shows the figure
    assert args == [
        "-cbox1-2,4", "0.000,1.000,10.000,9.000",
        "-ibox2", "1.000,2.000,3.000,0.500",
        "-cbox3", "1.000,2.000,3.000,0.500",
        "-bpl", "3",
    ]  # fmt: skip


def test_figures_of_a_page_stay_in_order():
    page = {5: (PAGE, (0, 0, 0, 0))}
    figures = {5: [(0, 360, 720, 72), (0, 72, 720, 72)]}  # drawn from the bottom
    pages, args = profiles.keep_whole(page, {}, figures)
    assert pages == [5, 5, 5]
    assert value(args, "-cbox2") == "0.000,1.000,10.000,1.000"
    assert value(args, "-cbox3") == "0.000,5.000,10.000,1.000"
    assert value(args, "-bpl") == "2-3"


def test_blocks_are_still_excluded_with_figures():
    page = {5: (PAGE, (0, 0, 0, 0))}
    _pages, args = profiles.keep_whole(
        page, {5: [(0, 0, 72, 72)]}, {5: [(0, 360, 720, 72)]}
    )
    assert ["-ibox1", "0.000,0.000,1.000,1.000"] == args[2:4]


def test_too_many_figures_are_refused():
    page = {1: (PAGE, (0, 0, 0, 0))}
    figures = [(0, 20 * number, 720, 10) for number in range(16)]
    with pytest.raises(profiles.TooManyAreas):
        profiles.keep_whole(page, {}, {1: figures})
    profiles.keep_whole(page, {}, {1: figures[:15]})


# Figures turned to fill the screen


ONE_PAGE = (PAGE, (0, 0, 0, 0))
SETTINGS = {"document": "article", "device": "kp3"}


def test_without_figures_there_is_one_part():
    pages = {1: ONE_PAGE, 2: ONE_PAGE}
    (part,) = profiles.parts(pages, {}, {}, {}, True, **SETTINGS)
    assert part.pages is None and "-p" not in part.options
    (part,) = profiles.parts(pages, {}, {}, {}, False, **SETTINGS)
    assert part.pages is None and value(part.options, "-p") == "1-2"


def test_a_turned_figure_follows_the_text_of_its_page():
    pages = {number: ONE_PAGE for number in (1, 2, 3)}
    turned = {2: [(72, 144, 360, 36)]}
    before, figure, after = profiles.parts(pages, {}, {}, turned, True, **SETTINGS)
    assert (before.pages, figure.pages, after.pages) == ([1, 2], [2], [3])
    assert [part.is_turned for part in (before, figure, after)] == [False, True, False]
    # not in the text
    assert value(before.options, "-ibox2") == "1.000,2.000,5.000,0.500"
    assert "-bpl" not in before.options
    # once turned: its top is on the left, its right side at the top
    assert value(figure.options, "-cbox1") == "2.000,4.000,0.500,5.000"
    assert value(figure.options, "-f2p") == "-2"


def test_turned_and_upright_figures_can_share_a_page():
    upright, turned = {1: [(0, 360, 720, 72)]}, {1: [(0, 0, 720, 72)]}
    text, figure = profiles.parts(
        {1: ONE_PAGE}, {}, upright, turned, True, **SETTINGS
    )
    assert text.pages == [1, 1] and value(text.options, "-bpl") == "2"
    assert figure.is_turned


def test_turned_figures_keep_the_colors_and_a_scan_is_straightened():
    turned = {1: [(0, 0, 720, 72)]}
    figure = profiles.parts(
        {1: ONE_PAGE}, {}, {}, turned, True, document="scan", device="kp3", color=True
    )[1]
    assert "-c" in figure.options and "-as" in figure.options


def test_nothing_is_turned_when_the_layout_is_kept():
    turned = {1: [(0, 0, 720, 72)]}
    parts = profiles.parts(
        {1: ONE_PAGE}, {}, {}, turned, True, document="layout", device="kp3"
    )
    assert len(parts) == 1 and not parts[0].is_turned


def test_turning_is_only_useful_for_wide_figures():
    assert profiles.is_better_turned(300, 100)
    assert not profiles.is_better_turned(300, 290)
    assert not profiles.is_better_turned(100, 300)


# Screen breaks


def test_a_break_is_a_mark_on_the_copy_of_its_page():
    pages = {number: ONE_PAGE for number in (3, 4)}
    line = (72, 144, 200, 2)
    (part,) = profiles.parts(
        pages, {}, {}, {}, True, {4: [line]}, (0, 0, 1), **SETTINGS
    )
    assert part.pages == [3, 4]
    assert part.marks == {2: [line]} and part.mark_color == (0, 0, 1)
    assert value(part.options, "-bpm1") == "0,0,1"


def test_breaks_are_only_on_the_text_when_there_are_figures():
    pages = {number: ONE_PAGE for number in (1, 2, 3)}
    first, last = (72, 144, 200, 2), (72, 288, 200, 2)
    upright, turned = {1: [(0, 360, 720, 72)]}, {2: [(0, 0, 720, 72)]}
    before, figure, after = profiles.parts(
        pages, {}, upright, turned, True, {2: [first], 3: [last]}, **SETTINGS
    )
    assert before.pages == [1, 1, 2] and before.marks == {3: [first]}
    assert not figure.marks and "-bpm1" not in figure.options
    assert after.marks == {1: [last]}


def test_without_breaks_no_mark_is_looked_for():
    (part,) = profiles.parts({1: ONE_PAGE}, {}, {}, {}, True, {1: []}, **SETTINGS)
    assert part.pages is None and "-bpm1" not in part.options


def test_breaks_change_nothing_when_the_layout_is_kept():
    (part,) = profiles.parts(
        {1: ONE_PAGE}, {}, {}, {}, True, {1: [(0, 9, 9, 1)]},
        document="layout", device="kp3",
    )  # fmt: skip
    assert part.pages is None and not part.marks
