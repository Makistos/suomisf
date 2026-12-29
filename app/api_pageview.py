"""Pageview logging and visitor statistics endpoints."""
from datetime import datetime, timedelta, timezone

from flask import abort, request
from flask.wrappers import Response
from flask_jwt_extended import get_jwt, jwt_required
from sqlalchemy import text

from app import app
from app.api_helpers import make_api_response
from app.impl import ResponseType
from app.impl_pageview import (BOT_BROWSER_RE, BOT_UA_RE, _get_location,
                               _parse_ua)
from app.route_helpers import new_session

VALID_PATHS = {
    '/', '/awards', '/bookindex', '/faq', '/shortstoryindex',
    '/people', '/magazines', '/bookseries', '/pubseries', '/publishers',
    '/tags', '/login', '/changes', '/latest', '/nonfiction', '/stats',
    '/home-alt',
}
VALID_PREFIXES = (
    '/awards/', '/people/', '/magazines/', '/issues/', '/articles/', '/works/',
    '/editions/', '/bookseries/', '/pubseries/', '/publishers/', '/shorts/',
    '/tags/', '/users/',
)


def _is_valid_path(path: str) -> bool:
    return path in VALID_PATHS or any(
        path.startswith(p) for p in VALID_PREFIXES
    )


def _cutoff(days: int) -> datetime:
    return datetime.now(timezone.utc) - timedelta(days=days)


@app.route('/api/p', methods=['POST'])
def api_pageview() -> Response:
    try:
        data = request.get_json(silent=True) or {}
        path = data.get('path', '')
        if not path or not _is_valid_path(path):
            app.logger.info(f"No path: {data}")
            return Response('', status=204)

        ua_string = request.headers.get('User-Agent', '')
        if not ua_string or BOT_UA_RE.search(ua_string):
            return Response('', status=204)

        ip = request.headers.get('X-Forwarded-For', request.remote_addr or '')
        if ',' in ip:
            ip = ip.split(',')[0].strip()
        app.logger.info(f"pageview ip={ip!r} path={path!r}")
        browser, os_name, device_type = _parse_ua(ua_string)
        if browser and BOT_BROWSER_RE.search(browser):
            return Response('', status=204)

        session = new_session()
        city, country = _get_location(ip, session)

        session.execute(
            text("""
                INSERT INTO suomisf.pageview
                    (ip, path, user_agent, city, country, browser, os,
                    device_type)
                VALUES
                    (:ip, :path, :ua, :city, :country, :browser, :os,
                    :device_type)
            """),
            {
                'ip': ip,
                'path': path,
                'ua': ua_string or None,
                'city': city,
                'country': country,
                'browser': browser,
                'os': os_name,
                'device_type': device_type,
            },
        )
        session.commit()
        session.close()
    except Exception as e:
        app.logger.exception(e)

    return Response('', status=204)


def _require_admin() -> None:
    if not get_jwt().get('is_administrator', False):
        abort(403)


def _days_param(default: int = 30) -> int:
    try:
        return min(int(request.args.get('days', default)), 365)
    except (ValueError, TypeError):
        return default


@app.route('/api/stats/site/daily', methods=['GET'])
@jwt_required()
def api_stats_visitors_daily() -> Response:
    _require_admin()
    days = _days_param(30)
    session = new_session()
    rows = session.execute(
        text("""
            SELECT DATE(created_at AT TIME ZONE 'Europe/Helsinki') AS date,
                   COUNT(DISTINCT ip) AS visitors,
                   COUNT(*) AS pageviews
            FROM suomisf.pageview
            WHERE created_at >= :cutoff
            GROUP BY 1 ORDER BY 1
        """),
        {'cutoff': _cutoff(days)},
    ).fetchall()
    session.close()
    return make_api_response(
        ResponseType(
            [
                {
                    'date': str(r.date),
                    'visitors': r.visitors,
                    'pageviews': r.pageviews,
                }
                for r in rows
            ],
            200,
        )
    )


@app.route('/api/stats/site/locations', methods=['GET'])
@jwt_required()
def api_stats_visitors_locations() -> Response:
    _require_admin()
    days = _days_param(90)
    session = new_session()
    rows = session.execute(
        text("""
            SELECT COALESCE(city, country, '?') AS location,
                   COUNT(DISTINCT ip) AS visitors
            FROM suomisf.pageview
            WHERE created_at >= :cutoff
            GROUP BY 1 ORDER BY visitors DESC LIMIT 20
        """),
        {'cutoff': _cutoff(days)},
    ).fetchall()
    session.close()
    return make_api_response(ResponseType(
        [{'location': r.location, 'visitors': r.visitors} for r in rows],
        200,
    ))


_PAGEVIEW_FILTER_COLS = frozenset(
    {'ip', 'path', 'city', 'country', 'browser', 'os', 'device_type'}
)
_PAGEVIEW_LOCATION_FILTER_COLS = frozenset({'operator'})


@app.route('/api/stats/site/log', methods=['GET'])
@jwt_required()
def api_stats_visitors_pageviews() -> Response:
    _require_admin()
    try:
        page = max(int(request.args.get('page', 0)), 0)
        per_page = min(max(int(request.args.get('per_page', 50)), 1), 200)
    except (ValueError, TypeError):
        page, per_page = 0, 50

    params: dict = {}
    where_parts: list = []
    for col in _PAGEVIEW_FILTER_COLS:
        val = request.args.get(col, '').strip()
        if val:
            where_parts.append(f"p.{col} ILIKE :{col}_f")
            params[f'{col}_f'] = f'%{val}%'
    for col in _PAGEVIEW_LOCATION_FILTER_COLS:
        val = request.args.get(col, '').strip()
        if val:
            where_parts.append(f"l.{col} ILIKE :{col}_f")
            params[f'{col}_f'] = f'%{val}%'

    where_sql = ('WHERE ' + ' AND '.join(where_parts)) if where_parts else ''

    session = new_session()
    total = session.execute(
        text(f"""
            SELECT COUNT(*)
            FROM suomisf.pageview p
            LEFT JOIN suomisf.ip_location l ON l.ip = p.ip
            {where_sql}
        """),
        params,
    ).scalar()
    rows = session.execute(
        text(f"""
            SELECT p.id,
                   (p.created_at AT TIME ZONE 'Europe/Helsinki') AS ts,
                   p.ip, p.path, p.city, p.country,
                   p.browser, p.os, p.device_type,
                   l.operator
            FROM suomisf.pageview p
            LEFT JOIN suomisf.ip_location l ON l.ip = p.ip
            {where_sql}
            ORDER BY p.id DESC
            LIMIT :lim OFFSET :off
        """),
        {**params, 'lim': per_page, 'off': page * per_page},
    ).fetchall()
    session.close()
    return make_api_response(ResponseType({
        'rows': [{
            'id': r.id,
            'created_at': r.ts.isoformat() if r.ts else None,
            'ip': r.ip, 'path': r.path,
            'city': r.city, 'country': r.country,
            'browser': r.browser, 'os': r.os, 'device_type': r.device_type,
            'operator': r.operator,
        } for r in rows],
        'total': total,
    }, 200))


@app.route('/api/stats/site/breakdown', methods=['GET'])
@jwt_required()
def api_stats_visitors_breakdown() -> Response:
    _require_admin()
    days = _days_param(90)
    session = new_session()

    def _col(column: str) -> list:
        rows = session.execute(
            text(f"""
                SELECT COALESCE({column}, '?') AS label, COUNT(*) AS count
                FROM suomisf.pageview
                WHERE created_at >= :cutoff
                  AND {column} IS NOT NULL
                GROUP BY 1 ORDER BY count DESC LIMIT 10
            """),
            {'cutoff': _cutoff(days)},
        ).fetchall()
        return [{'label': r.label, 'count': r.count} for r in rows]

    def _col_location(column: str) -> list:
        rows = session.execute(
            text(f"""
                SELECT COALESCE(l.{column}, '?') AS label, COUNT(*) AS count
                FROM suomisf.pageview p
                LEFT JOIN suomisf.ip_location l ON l.ip = p.ip
                WHERE p.created_at >= :cutoff
                  AND l.{column} IS NOT NULL
                GROUP BY 1 ORDER BY count DESC LIMIT 10
            """),
            {'cutoff': _cutoff(days)},
        ).fetchall()
        return [{'label': r.label, 'count': r.count} for r in rows]

    result = {
        'browsers': _col('browser'),
        'os': _col('os'),
        'devices': _col('device_type'),
        'operators': _col_location('operator'),
    }
    session.close()
    return make_api_response(ResponseType(result, 200))
