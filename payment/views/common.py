"""Helpers shared by the payment view modules."""


def _phone_digits(value):
    return "".join(character for character in str(value or "") if character.isdigit())


def _phones_match(expected, actual):
    expected_digits = _phone_digits(expected)
    actual_digits = _phone_digits(actual)
    if not expected_digits or not actual_digits:
        return False
    if expected_digits == actual_digits:
        return True
    return (
        len(expected_digits) >= 9
        and len(actual_digits) >= 9
        and expected_digits[-9:] == actual_digits[-9:]
    )
