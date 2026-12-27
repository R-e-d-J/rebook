"""Each option chosen in the window must reach the k2pdfopt command line"""
import json

import pytest

import app.constant as cst


def options(frame):
    """Current command line, as a list of arguments"""
    return frame.generate_command_argument_string().split()


def value_of(frame, name):
    """Value following an option in the command line (None if the option is absent)"""
    args = options(frame)
    return args[args.index(name) + 1] if name in args else None


# Numbers typed in a field


@pytest.mark.parametrize("columns", ["1", "2", "4"])
def test_maximum_columns_is_sent(frame, columns):
    frame.is_column_num_checked.set(True)
    frame.strvar_column_num.set(columns)
    frame.gui_column_num()
    assert value_of(frame, "-col") == columns


def test_fixed_font_size_is_sent(frame):
    frame.is_fixed_font_size_checked.set(True)
    frame.strvar_fixed_font_size.set("14")
    frame.gui_fixed_font_size()
    assert value_of(frame, "-fs") == "14"


def test_dpi_is_sent(frame):
    frame.is_dpi_checked.set(True)
    frame.strvar_device_screen_dpi.set("212")
    frame.gui_dpi()
    assert value_of(frame, "-dpi") == "212"


def select_other_device(frame, unit, width, height):
    """Choose `Other` in the device list and describe the screen"""
    frame.strvar_device.set("Other (specify width & height)")
    frame.strvar_screen_unit.set(unit)
    frame.strvar_device_screen_width.set(width)
    frame.strvar_device_screen_height.set(height)
    frame.gui_width_height()


def test_other_device_sends_its_size_in_pixels(frame):
    select_other_device(frame, "Pixels", "1200", "1600")
    assert value_of(frame, "-w") == "1200p"
    assert value_of(frame, "-h") == "1600p"
    assert "-dev" not in options(frame)


def test_other_device_accepts_a_size_in_inches(frame):
    select_other_device(frame, "Inches", "3.6", "4.8")
    assert value_of(frame, "-w") == "3.6in"
    assert value_of(frame, "-h") == "4.8in"


def test_height_is_checked_against_its_own_limits(frame):
    select_other_device(frame, "Pixels", "1200", "99999")
    assert value_of(frame, "-h") is None


# Checkboxes


def test_unchecking_reflow_disables_it(frame):
    frame.is_reflow_text_checked.set(False)
    frame.gui_reflow_text()
    assert "-wrap-" in options(frame)


def test_native_pdf_disables_reflow(frame):
    frame.is_native_pdf_checked.set(True)
    frame.gui_native_pdf()
    assert "-n" in options(frame)
    assert "-wrap-" in options(frame)


def test_fast_preview_does_not_change_the_conversion(frame):
    assert frame.is_fast_preview_checked.get()
    assert "-rt" not in options(frame)


# Settings files


def save_settings(frame, tmp_path, **changes):
    """Write a settings file made of the default values and some changes"""
    settings = {**frame.default_var_map, **changes}
    path = tmp_path / "settings.json"
    path.write_text(json.dumps(settings), encoding="UTF-8")
    return str(path)


def test_loading_settings_keeps_avoid_overlap(frame, tmp_path):
    path = save_settings(frame, tmp_path, **{"-bp": [False, True]})
    frame.load_custom_preset(path)
    assert value_of(frame, "-bp") == "m"


def test_loading_settings_applies_the_crop_areas(frame, tmp_path):
    path = save_settings(
        frame, tmp_path, cbox_2=[True, "0.5", "6.1", "3.5", "2.3", "1"]
    )
    frame.load_custom_preset(path)
    assert value_of(frame, "-cbox1") == "0.5,6.1,3.5,2.3"


def test_resetting_settings_removes_the_crop_areas(frame, tmp_path):
    path = save_settings(
        frame, tmp_path, cbox_2=[True, "0.5", "6.1", "3.5", "2.3", "1"]
    )
    frame.load_custom_preset(path)
    frame.restore_default_values()
    assert value_of(frame, "-cbox1") is None


def test_older_settings_file_without_checkbox_values_is_readable(frame, tmp_path):
    path = save_settings(frame, tmp_path, **{"-cg": ["0.1"], "-ch": ["2.5"]})
    frame.load_custom_preset(path)
    # a default value needs no option, a customised one must be sent
    assert value_of(frame, "-cg") is None
    assert value_of(frame, "-ch") == "2.5"


def test_unknown_option_in_a_settings_file_is_ignored(frame, tmp_path):
    path = save_settings(frame, tmp_path, **{"-from-the-future": [True]})
    assert frame.load_custom_preset(path)


def test_invalid_crop_area_message_names_the_right_area(frame, dialogs):
    frame.strvar_page_range_cropbox_3.set("abc")
    frame.ui_cropbox_margin(3)
    assert "cropbox 3" in dialogs["error"][0]


def test_default_command_line(frame):
    assert frame.generate_command_argument_string() == (
        "-mode def -ehl 1 -evl 1 -ws 0.200 -sm -wrap+ -dev kp3 -a- -ui- -x"
    )
    assert cst.PREVIEW_OUTPUT_ARG_NAME not in options(frame)


def test_loading_settings_keeps_a_custom_dpi(frame, tmp_path):
    path = save_settings(frame, tmp_path, **{"-dpi": [True, "212"]})
    frame.load_custom_preset(path)
    assert value_of(frame, "-dpi") == "212"


def write_settings(tmp_path, **settings):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps(settings), encoding="UTF-8")
    return str(path)


def test_older_settings_file_with_only_the_checkbox_uses_the_default_value(
    frame, tmp_path
):
    frame.load_custom_preset(write_settings(tmp_path, **{"-ac": [True]}))
    assert value_of(frame, "-ac") == "0.1"


def test_options_absent_from_a_settings_file_get_their_default_value(frame, tmp_path):
    frame.strvar_tesseract_language.set("")
    # both options describe the same checkbox and are always saved together
    ocr = {"-ocr": [True, "50"], "-nt": [True, "50"]}
    frame.load_custom_preset(write_settings(tmp_path, **ocr))
    assert value_of(frame, "-ocrlang") == "eng"


def test_loading_settings_keeps_the_output_folder(frame, tmp_path):
    frame.strvar_output_file_path.set("/my/folder")
    frame.load_custom_preset(write_settings(tmp_path, **{"-o": ["/other/file.pdf"]}))
    assert frame.strvar_output_file_path.get() == "/my/folder"
