"""
API related functions for book series.
This module provides API endpoints for managing book series, including
listing, creating, updating, deleting, and filtering book series.
It includes route handlers for various HTTP methods and integrates with
the application's implementation layer to perform the necessary operations.
It also includes error handling and response formatting for API responses.
This module is part of the application's API and is used to interact with
the book series data in a structured manner.
"""

from app import app
from app.api_jwt import jwt_admin_required
from app.api_helpers import make_api_response
from app.impl import ResponseType
from app.impl_bookseriespage import bookseries_index, bookseries_summary
from app.impl_bookseries import (list_bookseries, bookseries_create,
                                 bookseries_update, bookseries_delete,
                                 get_bookseries, filter_bookseries,
                                 bookseries_tag_add, bookseries_tag_remove)
from app.impl_adaptations import read_new_adaptations
from app.types import HttpResponseCode
import json
import bleach
from flask import Response, request


@app.route('/api/bookseries', methods=['get'])
def api_listbookseries() -> Response:
    """
    This function is a route handler for the '/api/bookseries' endpoint. It
    accepts GET requests and returns a Response object.

    Parameters:
        None

    Returns:
        Response: The response object containing the list of book series.
    """
    return make_api_response(list_bookseries())


@app.route('/api/bookseriesindex', methods=['get'])
def api_bookseriesindex() -> Response:
    """
    Every book series with its parent, writers, number of works and years,
    for the new list page (no works).
    """
    return make_api_response(bookseries_index())


@app.route('/api/bookseries/<bookseriesid>/summary', methods=['get'])
def api_bookseriessummary(bookseriesid: str) -> Response:
    """
    A book series' facts, genres and subseries for the new series page.
    The books come from GET /api/bookindex?bookseries=<id>.
    """
    return make_api_response(bookseries_summary(bookseriesid))


@app.route('/api/bookseries', methods=['post', 'put'])
@jwt_admin_required()   # type: ignore
def api_bookseriescreateupdate() -> Response:
    """
    Create or update a book series.

    This function is responsible for handling the '/api/bookseries' endpoint
    with both 'POST' and 'PUT' methods. It expects a JSON payload containing
    the book series data.

    Parameters:
        None

    Returns:
        Response: The API response containing the result of the operation.

    Raises:
        None
    """
    try:
        params = json.loads(request.data.decode('utf-8'))
    except (TypeError, ValueError):
        app.logger.error('api_bookseriescreateupdate: Invalid JSON.')
        response = ResponseType(
            'api_bookseriescreateupdate: Virheelliset parametrit.',
            status=HttpResponseCode.BAD_REQUEST.value)
        return make_api_response(response)
    # try:
    #     validate(instance=params, schema=BookseriesSchema)
    # except jsonschema.exceptions.ValidationError:
    #     app.logger.error('api_bookseriescreateupdate: Invalid JSON.')
    #     response = ResponseType(
    #         'api_bookseriescreateupdate: Virheelliset parametrit.',
    #         status=HttpResponseCode.BAD_REQUEST.value)
    #     return make_api_response(response)
    if request.method == 'POST':
        result = bookseries_create(params)
        if int(result.status) < 300 and str(result.response).isdigit():
            read_new_adaptations(int(str(result.response)),
                                 kind='bookseries')
        retval = make_api_response(result)
    elif request.method == 'PUT':
        result = bookseries_update(params)
        series_id = (params.get('data') or {}).get('id') \
            if isinstance(params, dict) else None
        if int(result.status) < 300 and str(series_id).isdigit():
            read_new_adaptations(int(series_id), kind='bookseries')
        retval = make_api_response(result)
    else:
        app.logger.error(
            f'api_bookseriescreateupdate: Invalid method {request.method}.')
        response = ResponseType(
            'api_bookseriescreateupdate: Virheellinen metodin kutsu.',
            status=HttpResponseCode.BAD_REQUEST.value)
        return make_api_response(response)

    return retval


@app.route('/api/bookseries/<bookseriesid>', methods=['delete'])
@jwt_admin_required()  # type: ignore
def api_bookseriesdelete(bookseriesid: str) -> Response:
    """
    Delete a book series by its ID.

    Args:
        bookseriesId (str): The ID of the book series to be deleted.

    Returns:
        Response: The API response indicating the success or failure of the
                  deletion.
    """
    return make_api_response(bookseries_delete(bookseriesid))


@app.route('/api/bookseries/<bookseriesid>', methods=['get'])
def api_getbookseries(bookseriesid: str) -> Response:
    """
    Get a book series by its ID.

    Args:
        bookseriesId (str): The ID of the book series.

    Returns:
        Response: The response object containing the book series data.

    Raises:
        TypeError: If the book series ID is not a valid integer.
        ValueError: If the book series ID is not a valid integer.

    Example:
        >>> api_GetBookseries('123')
        <Response [200]>
    """

    try:
        int_id = int(bookseriesid)
    except (TypeError, ValueError):
        app.logger.error(f'api_getbookseries: Invalid id {bookseriesid}.')
        response = ResponseType(
           f'api_getbookseries: Virheellinen tunniste {bookseriesid}.',
           status=HttpResponseCode.BAD_REQUEST.value)
        return make_api_response(response)

    return make_api_response(get_bookseries(int_id))


@app.route('/api/filter/bookseries/<pattern>', methods=['get'])
def api_filterbookseries(pattern: str) -> Response:
    """
    Filters book series based on a given pattern.

    Args:
        pattern (str): The pattern to filter the book series.

    Returns:
        Response: The response object containing the filtered book series.

    Raises:
        None
    """
    pattern = bleach.clean(pattern)
    if len(pattern) < 2:
        app.logger.error('FilterBookseries: Pattern too short.')
        response = ResponseType(
            'Liian lyhyt hakuehto', status=HttpResponseCode.BAD_REQUEST.value)
        return make_api_response(response)
    retval = filter_bookseries(pattern)
    return make_api_response(retval)


@app.route('/api/bookseries/<seriesid>/tags/<tagid>',
           methods=['put', 'delete'])
@jwt_admin_required()  # type: ignore
def api_tagtobookseries(seriesid: str, tagid: str) -> Response:
    """
    Add a tag to a book series (PUT) or remove it (DELETE). Admin only.

    Returns 400 for a bad id, 404 for an unknown series or tag (PUT), 400 if
    the series has no such tag (DELETE). The change is logged.
    """
    try:
        series_id = int(seriesid)
        tag_id = int(tagid)
    except (TypeError, ValueError):
        app.logger.error(
            f'api_tagtobookseries: Invalid id. {seriesid}, {tagid}.')
        return make_api_response(ResponseType(
            'Virheellinen tunniste', HttpResponseCode.BAD_REQUEST.value))
    func = bookseries_tag_add if request.method == 'PUT' \
        else bookseries_tag_remove
    result = func(series_id, tag_id)
    if func is bookseries_tag_add and int(result.status) < 300:
        read_new_adaptations(series_id, kind='bookseries')
    return make_api_response(result)
