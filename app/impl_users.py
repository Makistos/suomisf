""" Functions related to users. """
import json
import hashlib
from typing import Dict, List, Optional
from flask.wrappers import Response
from flask import make_response, jsonify
from flask_jwt_extended import (create_access_token, create_refresh_token,
                                get_jwt_identity, get_jwt,
                                set_access_cookies)
from itsdangerous import (URLSafeTimedSerializer, BadSignature,
                          SignatureExpired)
from sqlalchemy import func, or_, text
from sqlalchemy.exc import SQLAlchemyError
from marshmallow import exceptions
from app.route_helpers import new_session
from app.orm_decl import (
    User, Work, WorkGenre, Genre, UserBook, UserWork, Language, WorkType,
    Edition, Publisher, EditionShortStory
)
from app.model import (UserSchema)
from app.impl import ResponseType
from app.impl_email import send_email
from app.types import (HttpResponseCode)
from app import app


# One rule for every place a password is set (registration, reset).
# The cap keeps hashing cost bounded for absurdly long inputs.
PASSWORD_MIN_LENGTH = 8
PASSWORD_MAX_LENGTH = 128


def password_error(password: str) -> Optional[str]:
    """Return why the password is not acceptable, or None if it is."""
    if len(password) < PASSWORD_MIN_LENGTH:
        return (f'Salasanan on oltava vähintään {PASSWORD_MIN_LENGTH} '
                'merkkiä')
    if len(password) > PASSWORD_MAX_LENGTH:
        return (f'Salasana saa olla enintään {PASSWORD_MAX_LENGTH} '
                'merkkiä')
    return None


def create_token(user: User, password: str) -> Response:
    """
    Creates a token for the given username.

    Args:
        user (User): The user for which to create the token.
        password (str): The password of the user.

    Returns:
        Response: The response containing the access token, refresh token,
                  user name, role, and user ID. If the login fails, a response
                  with a code of 401 and an error message is returned.
    """
    token = user.validate_user(password)
    if token:
        if user.is_admin:
            role = 'admin'
            claims = {"is_administrator": True,
                      "role": "admin",
                      "name": user.name}
        elif user.name == 'demo_admin':
            role = 'demo_admin'
            claims = {"is_administrator": True,
                      "role": "demo_admin",
                      "name": user.name}
        else:
            role = 'user'
            claims = {"is_administrator": False,
                      "role": "user",
                      "name": user.name}
        access_token = create_access_token(
            identity=str(user.id),
            additional_claims=claims)
        refreshtoken = create_refresh_token(
            identity=str(user.id),
            additional_claims=claims)
        data = jsonify(access_token=access_token,
                       refresh_token=refreshtoken,
                       name=user.name,
                       role=role,
                       id=user.id)
        resp = make_response(data, HttpResponseCode.OK.value)
        resp.headers['Content-Type'] = 'application/json'
        return resp

    app.logger.warning(f'Failed login for {user.name}.')
    return make_response(
        json.dumps({'msg': 'Väärä salasana'}),
        HttpResponseCode.UNAUTHORIZED.value)


def login_user(options: Dict[str, str]) -> Response:
    """
    Logs in a user with the provided options.

    Args:
        options (Dict[str, str]): A dictionary containing the user's login
                                  options.
            - 'username' (str): The username of the user.
            - 'password' (str): The password of the user.

    Returns:
        Response: The response containing the token for the logged-in user.
    """
    session = new_session()
    name = options['username']
    password = options['password']

    user = session.query(User).filter(User.name == name).first()
    if not user:
        return make_response(
            json.dumps({'msg': 'Tuntematon käyttäjä'}),
            HttpResponseCode.UNAUTHORIZED.value)

    resp = create_token(user, password)
    return resp


def register_user(options: Dict[str, str]) -> Response:
    """
    Registers a new user with the provided options.

    Args:
        options (Dict[str, str]): A dictionary containing the user's
                                    registration options.
                - 'username' (str): The username of the user.
                - 'password' (str): The password of the user.
    Returns:
        Response: The response containing the token for the registered user.
    """
    session = new_session()
    name = options['username']
    password = options['password']
    email = (options.get('email') or '').strip() or None

    error = password_error(password)
    if error:
        return make_response(
            json.dumps({'msg': error}),
            HttpResponseCode.BAD_REQUEST.value)

    user = session.query(User).filter(User.name == name).first()
    if user:
        return make_response(
            json.dumps({'msg': 'Käyttäjä on jo olemassa'}),
            HttpResponseCode.UNAUTHORIZED.value)

    if email:
        existing = session.query(User).filter(User.email == email).first()
        if existing:
            return make_response(
                json.dumps({'msg': 'Sähköpostiosoite on jo käytössä'}),
                HttpResponseCode.UNAUTHORIZED.value)

    user = User(name=name)  # type: ignore
    user.email = email
    user.set_password(password)
    try:
        session.add(user)
        session.commit()
    except SQLAlchemyError as exp:
        app.logger.error('RegisterUser: ' + str(exp))
        return make_response(
            json.dumps({'msg': 'Tietokantavirhe'}),
            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    resp = create_token(user, password)
    return resp


def _reset_serializer() -> URLSafeTimedSerializer:
    """Serializer for signed, time-limited password-reset tokens."""
    return URLSafeTimedSerializer(app.config['SECRET_KEY'], salt='pw-reset')


def _password_fingerprint(user: User) -> str:
    """
    Short hash of the user's current password hash. Embedded in the reset
    token so a link becomes single-use: once the password changes, the
    fingerprint no longer matches and the token is rejected.
    """
    return hashlib.sha256(
        (user.password_hash or '').encode('utf-8')).hexdigest()[:16]


def request_password_reset(options: Dict[str, str]) -> Response:
    """
    Handle a "forgot password" request: email a reset link if the address
    belongs to a user. Always returns 200 so callers cannot tell whether an
    address is registered (no account enumeration).

    Args:
        options (Dict[str, str]): Must contain 'email'.

    Returns:
        Response: Generic success response.
    """
    session = new_session()
    email = (options.get('email') or '').strip()
    generic = make_response(
        json.dumps({'msg': 'ok'}), HttpResponseCode.OK.value)
    if not email:
        return generic

    user = session.query(User).filter(User.email == email).first()
    if user:
        token = _reset_serializer().dumps(
            {'uid': user.id, 'fp': _password_fingerprint(user)})
        reset_url = (f"{app.config['FRONTEND_URL']}"
                     f"/reset-password?token={token}")
        subject = 'SuomiSF: salasanan palautus'
        body = (
            'Saat tämän viestin, koska sinun tunnuksellesi pyydettiin '
            'salasanan palautusta.\n\n'
            f'Vaihda salasanasi tästä linkistä:\n{reset_url}\n\n'
            'Linkki on voimassa yhden tunnin. Jos et pyytänyt palautusta, '
            'voit jättää tämän viestin huomiotta.')
        send_email(user.email, subject, body)

    return generic


def reset_password(options: Dict[str, str]) -> Response:
    """
    Set a new password from a reset token.

    Args:
        options (Dict[str, str]): Must contain 'token' and 'password'.

    Returns:
        Response: 200 on success; 400 for an invalid/expired token or a
        password outside PASSWORD_MIN_LENGTH..PASSWORD_MAX_LENGTH.
    """
    session = new_session()
    token = options.get('token')
    password = options.get('password')

    if not token or not password:
        return make_response(
            json.dumps({'msg': 'Virheellinen pyyntö'}),
            HttpResponseCode.BAD_REQUEST.value)

    error = password_error(password)
    if error:
        return make_response(
            json.dumps({'msg': error}),
            HttpResponseCode.BAD_REQUEST.value)

    max_age = app.config.get('PASSWORD_RESET_MAX_AGE', 3600)
    try:
        data = _reset_serializer().loads(token, max_age=max_age)
    except SignatureExpired:
        return make_response(
            json.dumps({'msg': 'Linkki on vanhentunut'}),
            HttpResponseCode.BAD_REQUEST.value)
    except BadSignature:
        return make_response(
            json.dumps({'msg': 'Virheellinen linkki'}),
            HttpResponseCode.BAD_REQUEST.value)

    user = session.query(User).filter(User.id == data.get('uid')).first()
    if not user or _password_fingerprint(user) != data.get('fp'):
        # Fingerprint mismatch: token already used or password changed.
        return make_response(
            json.dumps({'msg': 'Linkki ei ole enää voimassa'}),
            HttpResponseCode.BAD_REQUEST.value)

    user.set_password(password)
    try:
        session.commit()
    except SQLAlchemyError as exp:
        app.logger.error('reset_password: ' + str(exp))
        return make_response(
            json.dumps({'msg': 'Tietokantavirhe'}),
            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    return make_response(
        json.dumps({'msg': 'Salasana vaihdettu'}),
        HttpResponseCode.OK.value)


@app.after_request
def refresh_jwts(response):
    try:
        identity = get_jwt_identity()
        if identity is None:
            return response
        claims = get_jwt()
        access_token = create_access_token(
            identity=identity, additional_claims=claims)
        set_access_cookies(response, access_token)
        return response
    except (RuntimeError, KeyError):
        return response


def refresh_token() -> Response:
    """
    Refreshes the access token using claims from the current refresh token.

    Returns:
        Response: The response object containing the new access token and
                  other information.
    """
    userid = get_jwt_identity()
    claims = get_jwt()
    role = claims.get("role", "user")
    name = claims.get("name", "")
    is_admin = claims.get("is_administrator", False)
    app.logger.info(
        f"userid: {userid}, name: {name}, role: {role}, is_admin {is_admin}")
    token_claims = {"is_administrator": is_admin,
                    "role": role,
                    "name": name}
    access_token = create_access_token(
        identity=userid,
        additional_claims=token_claims)
    refreshtoken = create_refresh_token(
        identity=userid,
        additional_claims=token_claims)
    data = jsonify(access_token=access_token,
                   refresh_token=refreshtoken,
                   name=name,
                   role=role,
                   id=int(userid))
    resp = make_response(data, HttpResponseCode.OK.value)
    return resp


def get_user(user_id: int) -> ResponseType:
    """
    Retrieves a user from the database based on the specified user ID.

    Parameters:
        user_id (int): The ID of the user to retrieve.

    Returns:
        ResponseType: The response object containing the user data if found, or
                      an error message if not found or an exception occurred.
    """
    session = new_session()
    try:
        user = session.query(User)\
            .filter(User.id == user_id)\
            .first()
    except SQLAlchemyError as exp:
        app.logger.error('Exception in GetUser: ' + str(exp))
        return ResponseType(f'GetUser: Tietokantavirhe. id={user_id}',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    if not user:
        app.logger.error(f'GetUser: Unknown user {user_id}.')
        return ResponseType(f'Käyttäjää ei löytynyt. id={user_id}.',
                            HttpResponseCode.NOT_FOUND.value)

    try:
        schema = UserSchema()
        retval = schema.dump(user)
    except exceptions.MarshmallowError as exp:
        app.logger.error('GetUser schema error: ' + str(exp))
        return ResponseType('GetUser: Skeemavirhe.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    return ResponseType(retval, HttpResponseCode.OK.value)


def list_users() -> ResponseType:
    """
    Lists all users with the size of their collection and reading list.

    Email addresses are left out: the list is public.

    Returns:
        ResponseType: A list of dicts with id, name, is_admin, owned (owned
                      editions), wishlist (wished editions) and read (read
                      works), sorted by name; or an error message and status
                      code if an error occurs.
    """
    session = new_session()

    def per_user(column, *conditions):
        return session.query(column.label('user_id'),
                             func.count().label('count'))\
            .filter(*conditions)\
            .group_by(column)\
            .subquery()

    owned = per_user(UserBook.user_id, UserBook.condition_id.between(1, 5))
    wished = per_user(UserBook.user_id, UserBook.condition_id == 6)
    read = per_user(UserWork.user_id)

    try:
        rows = session.query(
            User.id, User.name, User.is_admin,
            func.coalesce(owned.c.count, 0),
            func.coalesce(wished.c.count, 0),
            func.coalesce(read.c.count, 0))\
            .outerjoin(owned, owned.c.user_id == User.id)\
            .outerjoin(wished, wished.c.user_id == User.id)\
            .outerjoin(read, read.c.user_id == User.id)\
            .order_by(func.lower(User.name))\
            .all()
    except SQLAlchemyError as exp:
        app.logger.error('Exception in ListUsers: ' + str(exp))
        return ResponseType('ListUsers: Tietokantavirhe.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    retval = [{'id': row[0], 'name': row[1], 'is_admin': bool(row[2]),
               'owned': row[3], 'wishlist': row[4], 'read': row[5]}
              for row in rows]
    return ResponseType(retval, HttpResponseCode.OK.value)


def get_current_user() -> ResponseType:
    """
    Returns the currently authenticated user's name and admin status
    from the JWT token claims.

    The JWT token must be present in the Authorization header as a
    Bearer token. The token is set during login and contains the
    following claims used here:
      - name (str): The username of the authenticated user.
      - is_administrator (bool): True if the user has admin rights.

    Returns:
        ResponseType: On success, a dict with:
            {
                "name": "<username>",
                "is_admin": true|false
            }
        On error, an error message with status 401 or 500.

    Example response (200 OK):
        {
            "name": "testuser",
            "is_admin": false
        }
    """
    claims = get_jwt()
    name = claims.get('name', '')
    is_admin = claims.get('is_administrator', False)
    # the caller's own email, for prefilling forms (Palaute)
    email = None
    session = new_session()
    try:
        user = session.query(User).get(int(get_jwt_identity()))
        email = user.email if user else None
    except (ValueError, TypeError, SQLAlchemyError):
        email = None
    finally:
        session.close()
    return ResponseType(
        {'name': name, 'is_admin': is_admin, 'email': email},
        HttpResponseCode.OK.value
    )


def user_genres(user_id: int) -> ResponseType:
    """
    Retrieves the genre counts associated with the specified user.

    Parameters:
        user_id (int): The ID of the user whose genres to retrieve.

    Returns:
        ResponseType: The response object containing the list of genres if
                      successful, or an error message and status code if an
                      error occurs.
    """
    session = new_session()
    try:
        # genres = session.query(Genre.name, Genre.abbr, Genre.id,
        #                        func.count(Genre.id).label("count"))\
        #     .join(WorkGenre)\
        #     .filter(WorkGenre.work_id == Work.id)\
        #     .join(Work)\
        #     .filter(Work.id == WorkGenre.work_id)\
        #     .join(Part)\
        #     .filter(Part.work_id == Work.id)\
        #     .join(Edition)\
        #     .filter(Edition.id == Part.edition_id)\
        #     .join(UserBook)\
        #     .filter(UserBook.user_id == user_id)\
        #     .filter(UserBook.edition_id == Edition.id)\
        #     .group_by(Genre.id)\
        #     .all()
        # works, not editions, and only owned ones: K0 (condition 6) is the
        # wishlist; the same set stats/filterworks?owner= lists
        stmt = 'SELECT genre.name, genre.abbr, genre.id, '
        stmt += 'count(DISTINCT work.id) as count '
        stmt += 'FROM genre '
        stmt += 'INNER JOIN workgenre ON workgenre.genre_id = genre.id '
        stmt += 'INNER JOIN work ON work.id = workgenre.work_id '
        stmt += 'INNER JOIN edition ON edition.work_id = work.id '
        stmt += 'INNER JOIN userbook ON userbook.edition_id = edition.id '
        stmt += 'WHERE userbook.user_id = :user_id '
        stmt += 'AND userbook.condition_id BETWEEN 1 AND 5 '
        stmt += 'GROUP BY genre.id, genre.name, genre.abbr'
        genres = session.execute(text(stmt), {'user_id': user_id}).all()
    except SQLAlchemyError as exp:
        app.logger.error(f"user_genres: {str(exp)}")
        return ResponseType("user_genres: Tietokantavirhe.",
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)
    retval = []
    if genres:
        for genre in genres:
            retval.append({'count': int(genre.count),
                           'abbr': str(genre.abbr),
                           'id': int(genre.id),
                           'name': str(genre.name)})

    return ResponseType(retval, HttpResponseCode.OK.value)


def user_read_genres(user_id: int) -> ResponseType:
    """
    Retrieves genre counts for the works the given user has marked read
    (userwork table), independent of ownership/editions.

    Parameters:
        user_id (int): The ID of the user whose read-genre counts to
            retrieve.

    Returns:
        ResponseType: List of {id, abbr, name, count} dicts, one per genre,
            counting distinct works read in that genre.
    """
    session = new_session()
    try:
        rows = (
            session.query(Genre.id, Genre.name, Genre.abbr,
                          func.count(func.distinct(Work.id)))
            .join(WorkGenre, WorkGenre.genre_id == Genre.id)
            .join(Work, Work.id == WorkGenre.work_id)
            .join(UserWork, UserWork.work_id == Work.id)
            .filter(UserWork.user_id == user_id)
            .group_by(Genre.id, Genre.name, Genre.abbr)
            .all()
        )
    except SQLAlchemyError as exp:
        app.logger.error(f"user_read_genres: {str(exp)}")
        return ResponseType("user_read_genres: Tietokantavirhe.",
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    retval = [
        {
            'id': int(gid),
            'abbr': str(abbr),
            'name': str(name),
            'count': int(count),
        }
        for gid, name, abbr, count in rows
    ]
    return ResponseType(retval, HttpResponseCode.OK.value)


def user_read_stats(user_id: int) -> ResponseType:
    """
    Composition statistics for the works a user has marked read (userwork
    table), shaped like user_collection_stats() so the frontend can reuse
    the same chart components.

    Unlike ownership, "read" is a work-level fact with no specific edition
    attached, so publisher/page-count/short-story figures are approximated
    from each read work's first edition (editionnum 1 or NULL, version 1 or
    NULL) rather than an actually-owned copy.
    """
    session = new_session()
    try:
        read_work_ids = [
            row[0] for row in
            session.query(UserWork.work_id)
            .filter(UserWork.user_id == user_id).all()
        ]

        total_read = len(read_work_ids)
        if total_read == 0:
            return ResponseType({
                'total_read': 0,
                'publisher_distribution': [],
                'language_distribution': [],
                'worktype_distribution': [],
                'short_story_count': 0,
                'total_pages': 0,
                'shelf_width_meters': 0.0,
                'editions_by_year': [],
                'origworks_by_year': [],
            }, HttpResponseCode.OK)

        works = (
            session.query(Work)
            .filter(Work.id.in_(read_work_ids))
            .all()
        )

        language_ids = {w.language for w in works if w.language}
        languages_map: Dict[int, str] = {
            lang.id: lang.name
            for lang in session.query(Language)
            .filter(Language.id.in_(language_ids)).all()
        }
        worktype_ids = {w.type for w in works if w.type}
        worktypes_map: Dict[int, str] = {
            t.id: t.name
            for t in session.query(WorkType)
            .filter(WorkType.id.in_(worktype_ids)).all()
        }

        lang_counts: Dict[int, int] = {}
        type_counts: Dict[int, int] = {}
        ow_year_counts: Dict[tuple, int] = {}
        for w in works:
            if w.language:
                lang_counts[w.language] = lang_counts.get(w.language, 0) + 1
            if w.type:
                type_counts[w.type] = type_counts.get(w.type, 0) + 1
            if w.pubyear is not None:
                key = (w.pubyear, w.language)
                ow_year_counts[key] = ow_year_counts.get(key, 0) + 1

        language_distribution = sorted(
            ({'id': lid, 'name': languages_map[lid], 'count': c}
             for lid, c in lang_counts.items() if lid in languages_map),
            key=lambda x: (-x['count'], x['name'])
        )
        worktype_distribution = sorted(
            ({'id': tid, 'name': worktypes_map[tid], 'count': c}
             for tid, c in type_counts.items() if tid in worktypes_map),
            key=lambda x: (-x['count'], x['name'])
        )
        origworks_by_year = [
            {'year': y, 'count': c, 'language_id': lid,
             'language_name': languages_map.get(lid) if lid else None}
            for (y, lid), c in sorted(ow_year_counts.items())
        ]

        # One "first edition" per read work (approximation for
        # publisher/pages/short-story figures — see docstring).
        candidate_editions = (
            session.query(Edition)
            .filter(Edition.work_id.in_(read_work_ids),
                    or_(Edition.editionnum == 1, Edition.editionnum.is_(None)),
                    or_(Edition.version == 1, Edition.version.is_(None)))
            .order_by(Edition.work_id, Edition.id)
            .all()
        )
        first_edition_by_work: Dict[int, Edition] = {}
        for e in candidate_editions:
            if e.work_id not in first_edition_by_work:
                first_edition_by_work[e.work_id] = e

        works_by_id = {w.id: w for w in works}

        publisher_ids = {
            e.publisher_id for e in first_edition_by_work.values()
            if e.publisher_id
        }
        publishers_map: Dict[int, str] = {
            p.id: p.name
            for p in session.query(Publisher)
            .filter(Publisher.id.in_(publisher_ids)).all()
        }

        # Genres per read work, for the per-genre publisher breakdown.
        work_genres: Dict[int, List[str]] = {}
        for wid, abbr in (
                session.query(WorkGenre.work_id, Genre.abbr)
                .join(Genre, Genre.id == WorkGenre.genre_id)
                .filter(WorkGenre.work_id.in_(read_work_ids)).all()):
            work_genres.setdefault(wid, []).append(abbr)

        pub_counts: Dict[int, int] = {}
        pub_genres: Dict[int, Dict[str, int]] = {}
        ed_year_counts: Dict[tuple, int] = {}
        total_pages = 0
        for work_id, e in first_edition_by_work.items():
            if e.publisher_id and e.publisher_id in publishers_map:
                pid = e.publisher_id
                pub_counts[pid] = pub_counts.get(pid, 0) + 1
                genres = pub_genres.setdefault(pid, {})
                for abbr in work_genres.get(work_id, []):
                    genres[abbr] = genres.get(abbr, 0) + 1
            if e.pages:
                total_pages += e.pages
            if e.pubyear is not None:
                lang_id = (
                    works_by_id[work_id].language
                    if work_id in works_by_id
                    else None
                )
                key = (e.pubyear, lang_id)
                ed_year_counts[key] = ed_year_counts.get(key, 0) + 1

        publisher_distribution = sorted(
            ({'id': pid, 'name': publishers_map[pid], 'count': c,
              'genres': pub_genres.get(pid, {})}
             for pid, c in pub_counts.items()),
            key=lambda x: (-x['count'], x['name'])
        )
        editions_by_year = [
            {'year': y, 'count': c, 'language_id': lid,
             'language_name': languages_map.get(lid) if lid else None}
            for (y, lid), c in sorted(ed_year_counts.items())
        ]

        first_edition_ids = [e.id for e in first_edition_by_work.values()]
        short_story_count = (
            session.query(func.count(EditionShortStory.shortstory_id))
            .filter(EditionShortStory.edition_id.in_(first_edition_ids))
            .scalar() or 0) if first_edition_ids else 0

        shelf_width_meters = round((total_pages / 100) * 0.015, 2)

    except SQLAlchemyError as exp:
        app.logger.error(f"user_read_stats: {str(exp)}")
        return ResponseType("user_read_stats: Tietokantavirhe.",
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    return ResponseType({
        'total_read': total_read,
        'publisher_distribution': publisher_distribution,
        'language_distribution': language_distribution,
        'worktype_distribution': worktype_distribution,
        'short_story_count': int(short_story_count),
        'total_pages': int(total_pages),
        'shelf_width_meters': shelf_width_meters,
        'editions_by_year': editions_by_year,
        'origworks_by_year': origworks_by_year,
    }, HttpResponseCode.OK)


# Owned = a userbook row in condition K1-K5; K0 (id 6) is the wishlist.
_OWNED_WORKS = ('SELECT DISTINCT e.work_id FROM userbook ub '
                'JOIN edition e ON e.id = ub.edition_id '
                'WHERE ub.user_id = :uid '
                'AND ub.condition_id BETWEEN 1 AND 5 '
                'AND e.work_id IS NOT NULL')
_READ_WORKS = 'SELECT work_id FROM userwork WHERE user_id = :uid'
# How many of the biggest are listed (authors, nationalities, series).
MORE_STATS_TOP = 10


def user_more_stats(user_id: int, which: str) -> ResponseType:
    """ The profile's Tilastot beyond the composition charts, for the
    owned works (which='owned') or the read ones ('read'): editions per
    condition (owned only), the most-collected writers and their
    nationalities (works, top MORE_STATS_TOP), how many of the works have
    won an award, the book series the user has at least two works of,
    with how many of the series' works that is, and likewise the
    publisher series (owned: editions of the series' editions; read:
    works of the works it has an edition of). """
    if which not in ('owned', 'read'):
        return ResponseType('Virheellinen lista.',
                            HttpResponseCode.BAD_REQUEST.value)
    works = _OWNED_WORKS if which == 'owned' else _READ_WORKS
    params = {'uid': user_id, 'top': MORE_STATS_TOP}
    session = new_session()
    try:
        conditions = []
        if which == 'owned':
            conditions = [
                {'name': r.name, 'count': int(r.count)}
                for r in session.execute(text(
                    'SELECT c.name, count(*) AS count FROM userbook ub '
                    'JOIN bookcondition c ON c.id = ub.condition_id '
                    'WHERE ub.user_id = :uid '
                    'AND ub.condition_id BETWEEN 1 AND 5 '
                    'GROUP BY c.id, c.name, c.value '
                    'ORDER BY c.value DESC'), params)]
        authors = [
            {'id': int(r.id), 'name': r.name, 'count': int(r.count)}
            for r in session.execute(text(
                'SELECT p.id, coalesce(p.alt_name, p.name) AS name, '
                'count(DISTINCT wc.work_id) AS count '
                'FROM workcontributor wc '
                'JOIN person p ON p.id = wc.person_id '
                f'WHERE wc.role_id = 1 AND wc.work_id IN ({works}) '
                'GROUP BY p.id ORDER BY count DESC, name LIMIT :top'),
                params)]
        nationalities = [
            {'id': int(r.id), 'name': r.name, 'count': int(r.count)}
            for r in session.execute(text(
                'SELECT c.id, c.name, count(DISTINCT wc.work_id) AS count '
                'FROM workcontributor wc '
                'JOIN person p ON p.id = wc.person_id '
                'JOIN country c ON c.id = p.nationality_id '
                f'WHERE wc.role_id = 1 AND wc.work_id IN ({works}) '
                'GROUP BY c.id ORDER BY count DESC, c.name LIMIT :top'),
                params)]
        awarded = session.execute(text(
            'SELECT count(*) AS total, count(*) FILTER (WHERE EXISTS '
            '(SELECT 1 FROM awarded a WHERE a.work_id = w.work_id)) '
            f'AS awarded FROM ({works}) w'), params).one()
        mine = f'w.id IN ({works})'
        series_rows = session.execute(text(
            f'SELECT bs.id, bs.name, count(*) FILTER (WHERE {mine}) '
            'AS have, count(*) AS total FROM work w '
            'JOIN bookseries bs ON bs.id = w.bookseries_id '
            'GROUP BY bs.id, bs.name '
            f'HAVING count(*) FILTER (WHERE {mine}) >= 2 '
            'ORDER BY have DESC, total, bs.name'), params).all()
        # publisher series run by volume: owned editions of the series'
        # editions; read works of the works it has an edition of
        if which == 'owned':
            unit = 'e.id'
            have = ('EXISTS (SELECT 1 FROM userbook ub WHERE '
                    'ub.user_id = :uid AND ub.edition_id = e.id '
                    'AND ub.condition_id BETWEEN 1 AND 5)')
        else:
            unit = 'e.work_id'
            have = f'e.work_id IN ({works})'
        pubseries_rows = session.execute(text(
            f'SELECT ps.id, ps.name, count(DISTINCT {unit}) FILTER '
            f'(WHERE {have}) AS have, count(DISTINCT {unit}) AS total '
            'FROM edition e JOIN pubseries ps ON ps.id = e.pubseries_id '
            'GROUP BY ps.id, ps.name '
            f'HAVING count(DISTINCT {unit}) FILTER (WHERE {have}) >= 2 '
            'ORDER BY have DESC, total, ps.name'), params).all()
    except SQLAlchemyError as exp:
        app.logger.error(f'user_more_stats: {exp}')
        return ResponseType('Tietokantavirhe.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)
    return ResponseType({
        'conditions': conditions,
        'authors': authors,
        'nationalities': nationalities,
        'works': int(awarded.total),
        'awarded_works': int(awarded.awarded),
        'series': [{'id': int(r.id), 'name': r.name, 'have': int(r.have),
                    'total': int(r.total)}
                   for r in series_rows[:MORE_STATS_TOP]],
        'series_count': len(series_rows),
        'series_complete': sum(1 for r in series_rows
                               if r.have == r.total),
        'pubseries': [{'id': int(r.id), 'name': r.name,
                       'have': int(r.have), 'total': int(r.total)}
                      for r in pubseries_rows[:MORE_STATS_TOP]],
        'pubseries_count': len(pubseries_rows),
        'pubseries_complete': sum(1 for r in pubseries_rows
                                  if r.have == r.total),
    }, HttpResponseCode.OK.value)
