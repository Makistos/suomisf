"""
The change log for the new changes page (GET /api/changefeed): grouped by
object, day, action and user, with the changed fields joined, per-day
counts for the period and paging by day. User names go to admins only
(owner, 2026-11-23); old values are not in the feed (the history dialog
has them). GET /api/changes keeps serving the current page.
"""

from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import Date, cast, func
from sqlalchemy.exc import SQLAlchemyError

from app import app
from app.impl import ResponseType
from app.orm_decl import Edition, Log, User
from app.route_helpers import new_session
from app.types import HttpResponseCode

# the type chips (latest-changes.md); "muut" is every other table
MAIN_TYPES = ('Teos', 'Painos', 'Asiasana', 'Henkilö')
ACTIONS = {'lisatty': ('Uusi',), 'muutettu': ('Päivitys', 'Tyyppi',
                                              'Kansikuva', 'Kuva'),
           'poistettu': ('Poisto',)}
DEFAULT_PERIOD = 30
DEFAULT_DAYS = 3


class BadParameter(ValueError):
    """A parameter that can't be used; reported as 400."""


def _positive(params: Dict[str, str], name: str, default: int) -> int:
    value = (params.get(name) or '').strip()
    if not value:
        return default
    if not value.isdigit() or int(value) < 1:
        raise BadParameter(name)
    return int(value)


def _filtered(session: Any, params: Dict[str, str], admin: bool) -> Any:
    period = _positive(params, 'period', DEFAULT_PERIOD)
    query = session.query(Log).filter(
        Log.date >= datetime.now() - timedelta(days=period))
    q = (params.get('q') or '').strip()
    if q:
        query = query.filter(Log.object_name.ilike(f'%{q}%'))
    types = [t.strip() for t in (params.get('type') or '').split(',')
             if t.strip()]
    if types:
        named = [t for t in types if t != 'muut']
        cond = Log.table_name.in_(named) if named else None
        if 'muut' in types:
            other = Log.table_name.notin_(MAIN_TYPES)
            cond = other if cond is None else (cond | other)
        query = query.filter(cond)
    action = (params.get('action') or '').strip()
    if action:
        if action not in ACTIONS:
            raise BadParameter('action')
        query = query.filter(Log.action.in_(ACTIONS[action]))
    user = (params.get('userid') or '').strip()
    if user and admin:
        if not user.isdigit():
            raise BadParameter('userid')
        query = query.filter(Log.user_id == int(user))
    return query


def _is_admin(session: Any, user_id: Optional[int]) -> bool:
    if user_id is None:
        return False
    return bool(session.query(User.is_admin).filter(
        User.id == user_id).scalar())


def change_feed(params: Dict[str, str],
                user_id: Optional[int] = None) -> ResponseType:
    """
    The change log as a feed of days.

    Args:
        params: period (days back, default 30); q (part of the object's
            name); type (comma-separated table names: Teos, Painos,
            Asiasana, Henkilö, or muut for the rest); action (lisatty,
            muutettu, poistettu); userid (admins only); days (days with
            changes in one page, default 3); before (YYYY-MM-DD: the days
            older than this, for "Vanhemmat muutokset").
        user_id: the logged-in user; an admin also gets user names.

    Returns:
        ResponseType: {total, per_day: [{date, count}] (the whole period,
        newest first), days: [{date, count, items: [{table_name, table_id,
        object_name, action, fields, count, time, work_id, user (admins)}]}],
        next_before, users (admins: [{id, name}] in the period)}; 400 for a
        parameter that can't be used.
    """
    try:
        days_n = _positive(params, 'days', DEFAULT_DAYS)
        before_raw = (params.get('before') or '').strip()
        before: Optional[date] = None
        if before_raw:
            try:
                before = date.fromisoformat(before_raw)
            except ValueError as exp:
                raise BadParameter('before') from exp
        session = new_session()
        try:
            admin = _is_admin(session, user_id)
            query = _filtered(session, params, admin)
            day = cast(Log.date, Date)
            per_day = [{'date': d.isoformat(), 'count': n} for d, n in
                       query.with_entities(day, func.count(Log.id))
                       .group_by(day).order_by(day.desc()).all()]
            total = sum(d['count'] for d in per_day)
            shown = [d for d in per_day
                     if before is None or d['date'] < before.isoformat()]
            page_days = [d['date'] for d in shown[:days_n]]
            next_before = page_days[-1] if len(shown) > days_n else None
            logs = query.filter(day.in_(page_days)).order_by(
                Log.date.desc()).all() if page_days else []
            users = []
            if admin:
                users = [{'id': i, 'name': n} for i, n in query.join(
                    User, User.id == Log.user_id).with_entities(
                    User.id, User.name).distinct().order_by(User.name).all()]
            edition_ids = {g.table_id for g in logs
                           if g.table_name == 'Painos' and g.table_id}
            work_of = dict(session.query(Edition.id, Edition.work_id).filter(
                Edition.id.in_(edition_ids)).all()) if edition_ids else {}
            names = dict(session.query(User.id, User.name).filter(
                User.id.in_({g.user_id for g in logs if g.user_id})).all()) \
                if admin and logs else {}
        finally:
            session.close()
    except BadParameter as exp:
        return ResponseType(f'Virheellinen parametri: {exp}',
                            HttpResponseCode.BAD_REQUEST.value)
    except SQLAlchemyError as exp:
        app.logger.error(f'change_feed: {exp}')
        return ResponseType('change_feed: Tietokantavirhe.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    days: Dict[str, Dict[Tuple[Any, ...], Dict[str, Any]]] = {}
    for g in logs:
        key = (g.table_name, g.table_id, g.action, g.user_id)
        group = days.setdefault(g.date.date().isoformat(), {})
        if key not in group:
            item: Dict[str, Any] = {
                'table_name': g.table_name, 'table_id': g.table_id,
                'object_name': g.object_name, 'action': g.action,
                'fields': [], 'count': 0, 'time': g.date.isoformat(),
                'work_id': (g.table_id if g.table_name == 'Teos'
                            else work_of.get(g.table_id)
                            if g.table_name == 'Painos' else None),
            }
            if admin:
                item['user'] = ({'id': g.user_id,
                                 'name': names.get(g.user_id)}
                                if g.user_id else None)
            group[key] = item
        item = group[key]
        item['count'] += 1
        if g.field_name and g.field_name not in item['fields']:
            item['fields'].append(g.field_name)
    counts = {d['date']: d['count'] for d in per_day}
    feed: List[Dict[str, Any]] = [
        {'date': d, 'count': counts[d],
         'items': list(days.get(d, {}).values())} for d in page_days]
    return ResponseType({'total': total, 'per_day': per_day, 'days': feed,
                         'next_before': next_before, 'users': users},
                        HttpResponseCode.OK.value)
