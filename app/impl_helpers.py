""" Helper functions. """


from typing import Any, Dict, Optional

from sqlalchemy import String


def str_differ(str1: Optional[str], str2: Optional[str]) -> bool:
    """
    Check if two strings match. Emptry string and None are considered equal.

    Parameters:
        str1 (str): The first string to compare.
        str2 (str): The second string to compare.

    Returns:
        bool: False if the strings match, True otherwise.
    """
    if str1 is None:
        str1 = ''
    if str2 is None:
        str2 = ''
    if str1 == str2:
        return False
    return True


def objects_differ(
        obj1: Optional[Dict[str, Any]], obj2: Any) -> bool:
    """
    Check if two objects match.

    Parameters:
        obj1 (Any): The first object to compare. This is a dict, None, an
                    empty string, or a non-empty string — AutoComplete
                    fields with forceSelection off (bookseries, publisher)
                    submit a plain string when the user types a name that
                    isn't an existing row, so the field doesn't have an id
                    to compare yet.
        obj2 (Any): The second object to compare. This is a Python object.

    Returns:
        bool: False if the objects match, True otherwise.
    """
    if obj1 is None or obj1 == '':
        return obj2 is not None
    if obj2 is None:
        return True
    if isinstance(obj1, str):
        return obj1 != getattr(obj2, 'name', None)
    return obj1['id'] != getattr(obj2, 'id', None)


def apply_fields(obj: Any, data: Dict[str, Any], fields: Dict[str, str],
                 old_values: Optional[Dict[str, Any]] = None) -> None:
    """
    Set the plain fields (text, number) found in data on a database object.

    Create and update share one table of fields, so that a field is added
    or corrected in one place.

    Parameters:
        obj (Any): The database object, new or stored.
        data (Dict[str, Any]): The request's values by column name. Columns
                               not in fields are left alone.
        fields (Dict[str, str]): Column names and their names in the change
                                 log.
        old_values (Optional[Dict[str, Any]]): Gets the old value of each
                    changed field, for log_changes. None for a new object,
                    which takes every value as given.
    """
    for field, label in fields.items():
        if field not in data:
            continue
        old, new = getattr(obj, field), data[field]
        if old_values is not None:
            # An empty text and a missing one are the same, 0 and a missing
            # number are not.
            is_text = isinstance(getattr(type(obj), field).type, String)
            if not (str_differ(new, old) if is_text else new != old):
                continue
            old_values[label] = old
        setattr(obj, field, new)
