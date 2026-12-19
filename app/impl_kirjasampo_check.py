"""Kirjasampo check: has Kirjasampo added the works we have tagged
puuttuu_kirjasammosta?

An admin starts a check; it runs in a background thread of the backend,
one call to kirjasampo.fi a minute, and lists the tagged works Kirjasampo
now has. Nothing in the works is changed. Design: suomisf-ui
docs/ui-redesign/implementation/2026-12-19-kirjasampo-check.md.

A check has one item per author of the tagged works and one per tagged
work with no author. An author with a Kirjasampo link has their Kirjasampo
page read; one without is searched by name, and when found the link is
saved, so the next check skips the search. The tagged works are matched by
title against the works on the author's page. A work with no author is
searched by title ("title only" finding).

Running: the runner holds a PostgreSQL advisory lock on its own
connection, so one check runs at a time across the gunicorn workers.
Progress is saved per item; each worker's watcher thread (started from
wsgi.py) picks up a running check whose runner died with its worker.
"""

import datetime
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable, List, Optional
from urllib.parse import quote

import requests
from bs4 import BeautifulSoup
from sqlalchemy import exists, text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app import app
from app.impl import ResponseType
from app.impl_kirjasampo import LINK_DESCRIPTION, _is_valid_kirjasampo_url
from app.impl_links import links_old_value
from app.impl_logs import log_changes, log_tag_change
# By id, as the 'kirjasampo_link' search: the tag may be renamed.
from app.impl_works import KIRJASAMPO_MISSING_TAG_ID
from app.orm_decl import (KirjasampoCheck, KirjasampoCheckFinding,
                          KirjasampoCheckItem, Person, PersonLink, User,
                          Work, WorkContributor, WorkLink, WorkTag, engine)
from app.route_helpers import new_session
from app.types import HttpResponseCode

# Seconds between calls to kirjasampo.fi (owner, 2026-12-19).
CALL_INTERVAL = 60
# pg_advisory_lock key: one check per database at a time (7301001-3 are
# the similarity and adaptations jobs).
RUN_LOCK = 7301004
# How often a watcher looks for a running check without a runner.
WATCH_INTERVAL = 60

BASE_URL = "https://www.kirjasampo.fi"
_HEADERS = {
    "User-Agent": (
        "SF-Bibliografia/1.0 (yp@sf-bibliografia.fi) Python requests"
    )
}
_TIMEOUT = 30
_AUTHOR_ROLE_ID = 1

STATUS_RUNNING, STATUS_DONE, STATUS_STOPPED = "running", "done", "stopped"
ITEM_PENDING, ITEM_DONE, ITEM_FAILED = "pending", "done", "failed"
NOTE_NOT_FOUND = "ei Kirjasammossa"
NOTE_LINKED = "linkki tallennettu"


class FetchError(Exception):
    """A call to kirjasampo.fi failed (network, timeout, HTTP error)."""


@dataclass
class Hit:
    """A person or work on a Kirjasampo page: its name and address."""
    title: str
    url: str


@dataclass
class SearchResult:
    """A search page's hits: people, and works of every kind."""
    people: List[Hit] = field(default_factory=list)
    works: List[Hit] = field(default_factory=list)


def search_url(words: str) -> str:
    """The Kirjasampo search page for the given words."""
    return f"{BASE_URL}/fi/search/kulsa/{quote(words)}"


def fetch_page(url: str) -> str:
    """GET a kirjasampo.fi page; FetchError on any failure."""
    try:
        resp = requests.get(url, headers=_HEADERS, timeout=_TIMEOUT)
    except requests.RequestException as exc:
        raise FetchError(exc.__class__.__name__) from exc
    if resp.status_code != 200:
        raise FetchError(f"HTTP {resp.status_code}")
    return resp.text


def _absolute(href: str) -> str:
    return href if href.startswith("http") else BASE_URL + href


def _clean_text(text_: str) -> str:
    return " ".join(text_.split())


def parse_search(html: str) -> SearchResult:
    """The hits of a search page. Hits are grouped in
    div#result-group-<kind>: "author" holds people, every other group a
    kind of work (novels, collections, stories, non-fiction...)."""
    soup = BeautifulSoup(html, "html.parser")
    result = SearchResult()
    for group in soup.select("div.ctools-collapsible-container"):
        hits = []
        for link in group.select("li.result-item .result-title a[href]"):
            title = _clean_text(link.get_text(" "))
            if title:
                hits.append(Hit(title, _absolute(link["href"])))
        if group.get("id") == "result-group-author":
            result.people.extend(hits)
        else:
            result.works.extend(hits)
    return result


def parse_person_works(html: str) -> List[Hit]:
    """The works listed under Teokset on a person's page (all of them: the
    page isn't split into parts, 145 for Leena Krohn)."""
    soup = BeautifulSoup(html, "html.parser")
    return [
        Hit(_clean_text(a.get_text(" ")), _absolute(a["href"]))
        for a in soup.select(
            "div.kulsa-field-name-bibliography_work a[href]")
        if _clean_text(a.get_text(" "))
    ]


_QUOTES = "“”‘’\"'«»"


def _title_forms(title: Optional[str]) -> set:
    low = (title or "").lower()
    for q in _QUOTES:
        low = low.replace(q, "")
    forms = {_clean_text(low), _clean_text(low.split(":", 1)[0])}
    forms.discard("")
    return forms


def titles_match(ours: Optional[str], theirs: Optional[str]) -> bool:
    """Same title, ignoring case, quote marks and spacing; a subtitle after
    ":" may be missing on either side."""
    return bool(_title_forms(ours) & _title_forms(theirs))


def _flip(name: str) -> str:
    """'Last, First' -> 'First Last'."""
    if "," not in name:
        return name
    last, _, first = name.partition(",")
    return f"{first.strip()} {last.strip()}"


def person_search_words(person: Any) -> str:
    """How to search a person: 'First Last', as Kirjasampo finds them."""
    return _clean_text(person.alt_name or _flip(person.name))


def person_name_matches(kirjasampo_name: str, person: Any) -> bool:
    """Whether a Kirjasampo person ('Last, First') is our person: the same
    name, or the same as our alt name once turned around. Exact, so that a
    saved link never points at a namesake with a longer name."""
    theirs = _clean_text(kirjasampo_name).lower()
    if theirs == _clean_text(person.name or "").lower():
        return True
    alt = _clean_text(person.alt_name or "").lower()
    return bool(alt) and _clean_text(_flip(theirs)) == alt


class Pacer:
    """Keeps calls at least `interval` seconds apart."""

    def __init__(self, interval: float,
                 clock: Callable[[], float] = time.monotonic,
                 sleep: Callable[[float], None] = time.sleep) -> None:
        self.interval = interval
        self.clock = clock
        self.sleep = sleep
        self.last: Optional[float] = None

    def wait(self) -> None:
        """Sleep until the next call may go, then mark it as made."""
        if self.last is not None:
            remaining = self.interval - (self.clock() - self.last)
            if remaining > 0:
                self.sleep(remaining)
        self.last = self.clock()


# --- building a check -----------------------------------------------------

def _tagged_works_query(session: Any) -> Any:
    return session.query(Work).join(
        WorkTag, WorkTag.work_id == Work.id).filter(
        WorkTag.tag_id == KIRJASAMPO_MISSING_TAG_ID)


def _has_author():
    return exists().where(WorkContributor.work_id == Work.id,
                          WorkContributor.role_id == _AUTHOR_ROLE_ID)


def _plan(session: Any) -> tuple[List[int], List[int], int]:
    """Authors of the tagged works, tagged works without an author, and
    the number of tagged works."""
    tagged = _tagged_works_query(session)
    person_ids = sorted({
        pid for (pid,) in session.query(WorkContributor.person_id)
        .filter(WorkContributor.role_id == _AUTHOR_ROLE_ID,
                WorkContributor.work_id.in_(tagged.with_entities(Work.id)))})
    work_ids = sorted(
        wid for (wid,) in tagged.filter(~_has_author())
        .with_entities(Work.id))
    return person_ids, work_ids, tagged.count()


def create_check(session: Any, user_id: Optional[int],
                 person_ids: List[int], work_ids: List[int]) -> Any:
    """Add a running check with the given items (not committed)."""
    check = KirjasampoCheck(
        started_at=datetime.datetime.now(), started_by=user_id,
        status=STATUS_RUNNING, total=len(person_ids) + len(work_ids),
        done=0)
    session.add(check)
    session.flush()
    session.add_all(
        [KirjasampoCheckItem(check_id=check.id, person_id=pid,
                             status=ITEM_PENDING) for pid in person_ids]
        + [KirjasampoCheckItem(check_id=check.id, work_id=wid,
                               status=ITEM_PENDING) for wid in work_ids])
    return check


def start_check(user_id: int) -> ResponseType:
    """Start a check of every tagged work (409 if one is running)."""
    session = new_session()
    try:
        if session.query(KirjasampoCheck).filter(
                KirjasampoCheck.status == STATUS_RUNNING).count():
            return _already_running()
        person_ids, work_ids, _works = _plan(session)
        check = create_check(session, user_id, person_ids, work_ids)
        session.commit()
        check_id = check.id
    except IntegrityError:
        # Another admin started one at the same moment (unique index).
        session.rollback()
        return _already_running()
    except SQLAlchemyError as exc:
        session.rollback()
        app.logger.error(f"start_check: {exc}")
        return ResponseType("Tietokantavirhe.",
                            HttpResponseCode.INTERNAL_SERVER_ERROR)
    finally:
        session.close()
    spawn_runner()
    return ResponseType({"id": check_id}, HttpResponseCode.CREATED)


def _already_running() -> ResponseType:
    return ResponseType("Tarkistus on jo käynnissä.",
                        HttpResponseCode.CONFLICT)


def stop_check() -> ResponseType:
    """Ask the running check to stop; the runner stops before its next
    call (409 if none is running)."""
    session = new_session()
    try:
        check = session.query(KirjasampoCheck).filter(
            KirjasampoCheck.status == STATUS_RUNNING).first()
        if check is None:
            return ResponseType("Tarkistus ei ole käynnissä.",
                                HttpResponseCode.CONFLICT)
        _finish(check, STATUS_STOPPED)
        session.commit()
        return ResponseType({"id": check.id}, HttpResponseCode.OK)
    except SQLAlchemyError as exc:
        session.rollback()
        app.logger.error(f"stop_check: {exc}")
        return ResponseType("Tietokantavirhe.",
                            HttpResponseCode.INTERNAL_SERVER_ERROR)
    finally:
        session.close()


def _finish(check: Any, status: str) -> None:
    check.status = status
    check.finished_at = datetime.datetime.now()
    check.current = None


# --- running a check ------------------------------------------------------

def _still_tagged(session: Any, work_ids: Optional[List[int]] = None,
                  person_id: Optional[int] = None) -> List[Any]:
    """Tagged works now (an admin may have removed the tag since the start),
    of a person or of the given ids."""
    query = _tagged_works_query(session)
    if person_id is not None:
        query = query.join(
            WorkContributor, WorkContributor.work_id == Work.id).filter(
            WorkContributor.person_id == person_id,
            WorkContributor.role_id == _AUTHOR_ROLE_ID)
    if work_ids is not None:
        query = query.filter(Work.id.in_(work_ids))
    return query.all()


def _kirjasampo_link(person: Any) -> Optional[str]:
    # Links are typed by admins: only www.kirjasampo.fi pages are fetched.
    for pl in person.links:
        if _is_valid_kirjasampo_url((pl.link or "").strip()):
            return pl.link.strip()
    return None


def _save_person_link(session: Any, person: Any, url: str,
                      user_id: Optional[int]) -> None:
    old = links_old_value(person.links)
    session.add(PersonLink(person_id=person.id, link=url,
                           description=LINK_DESCRIPTION))
    log_changes(session, obj=person, old_values={"Linkit": old},
                user_id=user_id)
    session.commit()


def _add_findings(session: Any, check_id: int, works: List[Any],
                  hits: List[Hit], title_only: bool) -> int:
    found = 0
    for work in works:
        hit = next((h for h in hits if titles_match(work.title, h.title)),
                   None)
        if hit:
            session.add(KirjasampoCheckFinding(
                check_id=check_id, work_id=work.id, url=hit.url,
                kirjasampo_title=hit.title[:500], title_only=title_only))
            found += 1
    return found


def _found_note(found: int, note: Optional[str] = None) -> str:
    parts = [note] if note else []
    parts.append(f"löytyi {found}")
    return ", ".join(parts)


def _process_person(session: Any, check: Any, item: Any,
                    fetch: Callable[[str], str],
                    before_call: Callable[[], None]) -> str:
    person = session.get(Person, item.person_id)
    works = _still_tagged(session, person_id=item.person_id)
    if person is None or not works:
        return "ei merkittyjä teoksia"
    note = None
    page = _kirjasampo_link(person)
    if page is None:
        before_call()
        result = parse_search(fetch(search_url(
            person_search_words(person))))
        # The hit is saved and fetched: only www.kirjasampo.fi pages.
        hit = next((h for h in result.people
                    if person_name_matches(h.title, person)
                    and _is_valid_kirjasampo_url(h.url)), None)
        if hit is None:
            return NOTE_NOT_FOUND
        _save_person_link(session, person, hit.url, check.started_by)
        page, note = hit.url, NOTE_LINKED
    before_call()
    hits = parse_person_works(fetch(page))
    return _found_note(_add_findings(session, check.id, works, hits, False),
                       note)


def _process_work(session: Any, check: Any, item: Any,
                  fetch: Callable[[str], str],
                  before_call: Callable[[], None]) -> str:
    works = _still_tagged(session, work_ids=[item.work_id])
    if not works:
        return "ei merkitty"
    before_call()
    result = parse_search(fetch(search_url(works[0].title)))
    return _found_note(
        _add_findings(session, check.id, works, result.works, True))


def _item_label(session: Any, item: Any) -> str:
    if item.person_id:
        person = session.get(Person, item.person_id)
        return person.name if person else str(item.person_id)
    work = session.get(Work, item.work_id)
    return work.title if work else str(item.work_id)


class _Stopped(Exception):
    pass


def run_pending(fetch: Callable[[str], str], pacer: Any) -> None:
    """Work through the running check's pending items, if there is a
    running check. Returns when it is done or stopped. The caller holds
    RUN_LOCK."""
    session = new_session()
    try:
        check = session.query(KirjasampoCheck).filter(
            KirjasampoCheck.status == STATUS_RUNNING).first()
        if check is None:
            return
        check_id = check.id

        def before_call() -> None:
            # Wait for our turn, then make sure nobody stopped the check.
            pacer.wait()
            session.expire(check, ["status"])
            if check.status != STATUS_RUNNING:
                raise _Stopped()

        while True:
            session.refresh(check)
            if check.status != STATUS_RUNNING:
                return
            item = session.query(KirjasampoCheckItem).filter(
                KirjasampoCheckItem.check_id == check_id,
                KirjasampoCheckItem.status == ITEM_PENDING).order_by(
                KirjasampoCheckItem.id).first()
            if item is None:
                _finish(check, STATUS_DONE)
                session.commit()
                return
            check.current = _item_label(session, item)[:300]
            session.commit()
            process = _process_person if item.person_id else _process_work
            try:
                note = process(session, check, item, fetch, before_call)
                item.status = ITEM_DONE
            except _Stopped:
                session.rollback()
                return
            except FetchError as exc:
                session.rollback()
                note = f"haku epäonnistui: {exc}"
                item.status = ITEM_FAILED
            item.note = note[:300]
            check.done = check.done + 1
            session.commit()
    except SQLAlchemyError as exc:
        session.rollback()
        app.logger.error(f"kirjasampo check: {exc}")
    finally:
        session.close()


def run_worker(fetch: Callable[[str], str] = fetch_page,
               pacer: Any = None) -> bool:
    """Run the running check if this process gets RUN_LOCK. Returns False
    if another runner has it."""
    with engine.connect() as lock:
        if not lock.execute(text("SELECT pg_try_advisory_lock(:k)"),
                            {"k": RUN_LOCK}).scalar():
            return False
        try:
            run_pending(fetch, pacer or Pacer(CALL_INTERVAL))
        finally:
            lock.execute(text("SELECT pg_advisory_unlock(:k)"),
                         {"k": RUN_LOCK})
    return True


def _safe_run() -> None:
    try:
        run_worker()
    except Exception as exc:  # a dying thread would only print it
        app.logger.error(f"kirjasampo check runner: {exc}")


def spawn_runner() -> None:
    """Start the runner in a background thread of this worker."""
    threading.Thread(target=_safe_run, name="kirjasampo-check",
                     daemon=True).start()


_watcher_started = False
_watcher_lock = threading.Lock()


def _running_check_exists() -> bool:
    session = new_session()
    try:
        return session.query(KirjasampoCheck).filter(
            KirjasampoCheck.status == STATUS_RUNNING).count() > 0
    finally:
        session.close()


def _watch() -> None:
    while True:
        time.sleep(WATCH_INTERVAL)
        try:
            if _running_check_exists():
                run_worker()
        except Exception as exc:
            app.logger.error(f"kirjasampo check watcher: {exc}")


def start_watcher() -> None:
    """Start this worker's watcher thread once (called from wsgi.py, so
    each gunicorn worker has one and scripts and tests none)."""
    global _watcher_started
    with _watcher_lock:
        if _watcher_started:
            return
        _watcher_started = True
    threading.Thread(target=_watch, name="kirjasampo-check-watcher",
                     daemon=True).start()


def apply_finding(finding_id: int) -> ResponseType:
    """Act on a finding for the admin: give the work the Kirjasampo link
    found (unless it has one) and remove the tag; both logged as the
    admin. Doing it again changes nothing.

    Returns 200 {"linked": bool, "untagged": bool} (what was done), 404
    for an unknown finding, 400 if the stored address isn't a Kirjasampo
    one.
    """
    session = new_session()
    try:
        finding = session.get(KirjasampoCheckFinding, finding_id)
        if finding is None:
            return ResponseType("Löytöä ei ole.", HttpResponseCode.NOT_FOUND)
        url = (finding.url or "").strip()
        if not _is_valid_kirjasampo_url(url):
            return ResponseType("Löydön osoite ei ole Kirjasammon.",
                                HttpResponseCode.BAD_REQUEST)
        work = session.get(Work, finding.work_id)
        linked = not any("kirjasampo.fi" in (wl.link or "")
                         for wl in work.links)
        if linked:
            old_links = links_old_value(work.links)
            session.add(WorkLink(work_id=work.id, link=url,
                                 description=LINK_DESCRIPTION))
            session.flush()
            log_changes(session, obj=work, name_field="title",
                        old_values={"Linkit": old_links})
        work_tag = session.get(WorkTag,
                               (work.id, KIRJASAMPO_MISSING_TAG_ID))
        if work_tag is not None:
            session.delete(work_tag)
            log_tag_change(session, work, KIRJASAMPO_MISSING_TAG_ID, False,
                           name_field="title")
        session.commit()
        return ResponseType({"linked": linked,
                             "untagged": work_tag is not None},
                            HttpResponseCode.OK)
    except SQLAlchemyError as exc:
        session.rollback()
        app.logger.error(f"apply_finding: {exc}")
        return ResponseType("Tietokantavirhe.",
                            HttpResponseCode.INTERNAL_SERVER_ERROR)
    finally:
        session.close()


# --- status ---------------------------------------------------------------

def _iso(value: Optional[datetime.datetime]) -> Optional[str]:
    return value.isoformat(timespec="seconds") if value else None


def _findings(session: Any, check_id: int) -> List[dict]:
    rows = session.query(KirjasampoCheckFinding, Work).join(
        Work, Work.id == KirjasampoCheckFinding.work_id).filter(
        KirjasampoCheckFinding.check_id == check_id).order_by(
        Work.author_str, Work.title).all()
    linked = {
        wid for (wid,) in session.query(WorkLink.work_id).filter(
            WorkLink.work_id.in_([w.id for _f, w in rows]),
            WorkLink.link.like("%kirjasampo.fi%"))}
    tagged = {
        wid for (wid,) in session.query(WorkTag.work_id).filter(
            WorkTag.work_id.in_([w.id for _f, w in rows]),
            WorkTag.tag_id == KIRJASAMPO_MISSING_TAG_ID)}
    return [{
        "id": f.id,
        "work": {"id": w.id, "title": w.title, "author_str": w.author_str},
        "url": f.url,
        "kirjasampo_title": f.kirjasampo_title,
        "title_only": f.title_only,
        "linked": w.id in linked,
        "tagged": w.id in tagged,
    } for f, w in rows]


def _people_linked(session: Any, check_id: int) -> List[dict]:
    rows = session.query(Person).join(
        KirjasampoCheckItem, KirjasampoCheckItem.person_id == Person.id
    ).filter(KirjasampoCheckItem.check_id == check_id,
             KirjasampoCheckItem.note.like(f"{NOTE_LINKED}%")).order_by(
        Person.name).all()
    return [{"id": p.id, "name": p.name} for p in rows]


def _check_dict(session: Any, check: Any) -> dict:
    user = session.get(User, check.started_by) if check.started_by else None
    return {
        "id": check.id,
        "status": check.status,
        "started_at": _iso(check.started_at),
        "finished_at": _iso(check.finished_at),
        "started_by": {"id": user.id, "name": user.name} if user else None,
        "total": check.total,
        "done": check.done,
        "current": check.current,
        "error": check.error,
        "findings": _findings(session, check.id),
        "people_linked": _people_linked(session, check.id),
    }


def check_status() -> ResponseType:
    """The latest check (running or not) with its findings, a summary of
    the last finished one, and what a check started now would cover."""
    session = new_session()
    try:
        person_ids, work_ids, works = _plan(session)
        latest = session.query(KirjasampoCheck).order_by(
            KirjasampoCheck.id.desc()).first()
        finished = session.query(KirjasampoCheck).filter(
            KirjasampoCheck.status != STATUS_RUNNING).order_by(
            KirjasampoCheck.id.desc()).first()
        last_finished = None
        if finished is not None:
            last_finished = {
                "id": finished.id,
                "status": finished.status,
                "started_at": _iso(finished.started_at),
                "finished_at": _iso(finished.finished_at),
                "total": finished.total,
                "done": finished.done,
                "findings": session.query(KirjasampoCheckFinding).filter(
                    KirjasampoCheckFinding.check_id == finished.id).count(),
            }
        return ResponseType({
            "running": bool(latest and latest.status == STATUS_RUNNING),
            "latest": _check_dict(session, latest) if latest else None,
            "last_finished": last_finished,
            "to_check": {"works": works, "authors": len(person_ids),
                         "without_author": len(work_ids)},
        }, HttpResponseCode.OK)
    except SQLAlchemyError as exc:
        app.logger.error(f"check_status: {exc}")
        return ResponseType("Tietokantavirhe.",
                            HttpResponseCode.INTERNAL_SERVER_ERROR)
    finally:
        session.close()
