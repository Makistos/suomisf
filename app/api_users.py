"""
API functions related to users.
"""
from flask import Response, request
from flask_jwt_extended import jwt_required
from app import app

from app.api_helpers import make_api_response, validate_positive_integer_id
from app.impl import ResponseType
from app.impl_userbooks import user_books
from app.impl_stats import stats_pagesbyperson
from app.impl_users import (get_current_user, get_user, list_users,
                             user_genres, user_more_stats, user_read_genres,
                             user_read_stats)
from app.types import HttpResponseCode


@app.route('/api/users', methods=['get'])
def api_listusers() -> Response:
    """
    This function is an API endpoint that returns a list of users. It is
    decorated with the `@app.route` decorator, which maps the URL `/api/users`
    to this function. The function accepts GET requests and returns a tuple
    containing a string and an integer. The string represents the response
    body, and the integer represents the HTTP status code. The function calls
    the `make_api_response` function, passing the result of the `list_users`
    function as an argument.
    """

    return make_api_response(list_users())


@app.route('/api/users/<userid>', methods=['get'])
def api_getuser(userid: str) -> Response:
    """
    Get a user by their ID.

    Args:
        userId (str): The ID of the user.

    Returns:
        Response: The response object containing the user information.
    """

    try:
        int_id = int(userid)
    except (TypeError, ValueError):
        app.logger.error(f'api_GetUser: Invalid id {userid}.')
        response = ResponseType(f'Virheellinen tunniste: {userid}.',
                                status=HttpResponseCode.BAD_REQUEST.value)
        return make_api_response(response)

    return make_api_response(get_user(int_id))


@app.route('/api/me', methods=['get'])
@jwt_required()
def api_me() -> Response:
    """
    Returns the currently authenticated user's name and admin status.

    Requires a valid JWT Bearer token in the Authorization header.

    **Request**
    ```
    GET /api/me
    Authorization: Bearer <access_token>
    ```

    **Response 200 OK**
    ```json
    {
        "name": "string",
        "is_admin": boolean
    }
    ```
    - `name` — the username of the logged-in user
    - `is_admin` — true if the user has administrator rights

    **Response 401 Unauthorized**
    Returned when no valid JWT token is provided.

    **Frontend usage example (JavaScript)**
    ```js
    const resp = await fetch('/api/me', {
        headers: { 'Authorization': `Bearer ${accessToken}` }
    });
    const { name, is_admin } = await resp.json();
    ```
    """
    return make_api_response(get_current_user())


@app.route('/api/users/<userid>/books', methods=['get'])
def api_userbooks(userid: str) -> Response:
    """
    One page of a user's collection, wishlist or read list for the new
    profile page.

    Query parameters (all optional): list (owned|wishlist|read), q,
    condition (comma-separated 1-5), opinion (1|0|-1|none), sort
    (author|title|year|newest|condition), page, rows (25|50).
    """
    return make_api_response(user_books(userid, request.args.to_dict()))


@app.route('/api/users/<userid>/stats/genres', methods=['get'])
def api_userstatsgenres(userid: str) -> Response:
    """
    Retrieves the genre counts associated with the specified user.

    Parameters:
        userid (str): The ID of the user whose genres to retrieve.

    Returns:
        Response: The response object containing the list of genres if
                  successful, or an error message and status code if an
                  error occurs.
    """

    (uid, err) = validate_positive_integer_id(userid, "kayttajatunnus")
    if err:
        app.logger.error(f'api_userstatsgenres: {err.response}')
        return make_api_response(err)
    elif uid is None:
        app.logger.error('api_userstatsgenres: Invalid userid.')
        response = ResponseType(
            'api_userstatsgenres: Virheellinen kayttajatunnus.',
            status=HttpResponseCode.BAD_REQUEST.value)
        return make_api_response(response)
    return make_api_response(user_genres(uid))


@app.route('/api/users/<int:userid>/stats/read-genres', methods=['get'])
def api_userstatsreadgenres(userid: int) -> Response:
    """
    Genre counts for the works the given user has marked read (userwork
    table), independent of ownership/editions.

    Parameters:
        userid (int): The ID of the user whose read-genre counts to
            retrieve.

    Returns:
        Response: List of {id, abbr, name, count} dicts, one per genre.
    """

    return make_api_response(user_read_genres(userid))


@app.route('/api/users/<int:userid>/stats/more', methods=['get'])
def api_user_more_stats(userid: int) -> Response:
    """
    The profile's Tilastot beyond the composition charts, for the owned
    works (?list=owned, the default) or the read ones (?list=read).

    URL: GET /api/users/<userid>/stats/more?list=owned|read

    Response 200 — JSON object:
        {
          "conditions": [{"name": "K5", "count": 60}, ...],  // owned only
          "authors": [{"id": 5, "name": "Philip K. Dick", "count": 22}, ...],
          "nationalities": [{"id": 2, "name": "Yhdysvallat", "count": 415}],
          "works": 1002, "awarded_works": 132,
          "series": [{"id": 12, "name": "Säätiö", "have": 7, "total": 7}],
          "series_count": 40, "series_complete": 18,
          "pubseries": [{"id": 3, "name": "LIKE Scifi", "have": 63,
                         "total": 69}],
          "pubseries_count": 38, "pubseries_complete": 9
        }
    Authors, nationalities and series: the ten biggest. Series: those with
    at least two of the user's works; publisher series: at least two
    owned editions (list=owned) or read works (list=read).
    """
    return make_api_response(
        user_more_stats(userid, request.args.get('list', 'owned')))


@app.route('/api/users/<int:userid>/stats/pages', methods=['get'])
def api_user_pages_stats(userid: int) -> Response:
    """
    The profile's Sivumäärät: works and pages per author, translator or
    editor among the user's owned printings or read works, each work once.

    URL: GET /api/users/<userid>/stats/pages?role=1|2|3&list=owned|read
    Response 200: [{"id", "name", "alt_name", "works", "pages"}], most
    pages first (as GET /api/stats/pagesbyperson).
    """
    return make_api_response(stats_pagesbyperson(
        request.args.get('role', default=0, type=int),
        user_id=userid, user_list=request.args.get('list', 'owned')))


@app.route('/api/user/<int:userid>/read/stats', methods=['get'])
def api_user_read_stats(userid: int) -> Response:
    """
    Composition statistics for the works the given user has marked read
    (userwork table), shaped like /api/user/<id>/collection/stats so the
    frontend can reuse the same chart components.

    URL: GET /api/user/<userid>/read/stats

    Response 200 — JSON object:
        {
          "total_read": 120,
          "publisher_distribution": [{"id": 387, "name": "WSOY", "count": 40,
                                      "genres": {"SF": 25, "F": 15}}, ...],
          "language_distribution": [{"id": 1, "name": "englanti", "count": 70},
          ...],
          "worktype_distribution": [{"id": 1, "name": "Romaani", "count": 100},
          ...],
          "short_story_count": 12,
          "total_pages": 30000,
          "shelf_width_meters": 4.5,
          "editions_by_year": [...],
          "origworks_by_year": [...]
        }
    """

    return make_api_response(user_read_stats(userid))
