"""
Unit tests for snapshot_helpers.sort_tag_lists: tag lists come from an
unordered relationship, so the snapshot check compares them sorted by id.
"""

from tests.snapshot_helpers import sort_tag_lists


def test_nested_tag_lists_are_sorted_by_id():
    data = {'tags': [{'id': 3}, {'id': 1}],
            'editions': [{'work': {'tags': [{'id': 9}, {'id': 2}]}}]}
    assert sort_tag_lists(data) == {
        'tags': [{'id': 1}, {'id': 3}],
        'editions': [{'work': {'tags': [{'id': 2}, {'id': 9}]}}]}


def test_other_lists_keep_their_order_and_input_is_not_changed():
    data = {'works': [{'id': 2}, {'id': 1}], 'tags': [{'id': 2}, {'id': 1}]}
    assert sort_tag_lists(data)['works'] == [{'id': 2}, {'id': 1}]
    assert data['tags'] == [{'id': 2}, {'id': 1}]
