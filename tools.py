""" This script define tools function used by the GUI """
import re


def check_page_nums(page_range):
    """ Check all page ranges from the gui """
    page_num_list = re.split(',', page_range)
    pattern = re.compile(r"^([0-9]*)(-[0-9]*)?[oe]?$")
    return all(pattern.match(page_num) for page_num in page_num_list)


def is_acceptable_number(number, type, minval, maxval):
    """ Check if a number, or the text typed in a field, is in the limits

    An `int` value is not accepted as a `float`, but the text "1" is.
    """
    if type == 'int' and isinstance(number, float):
        return False
    if type == 'float' and isinstance(number, int):
        return False
    try:
        number = int(number) if type == 'int' else float(number)
    except ValueError:
        return False

    return minval <= number <= maxval
