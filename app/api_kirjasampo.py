"""API endpoints for kirjasampo.fi integration."""

import json

from flask import Response, request
from flask_jwt_extended import get_jwt_identity

from app import app
from app.api_helpers import make_api_response
from app.api_jwt import jwt_admin_required
from app.impl import ResponseType
from app.impl_kirjasampo import (
    get_import_mappings,
    kirjasampo_tags,
    work_import_preview,
    work_import_tags,
    work_kirjasampo_link_add,
)
from app.impl_kirjasampo_check import (apply_finding, check_status,
                                      start_check, stop_check)
from app.types import HttpResponseCode


@app.route("/api/kirjasampo/tags", methods=["GET"])
def api_kirjasampo_tags() -> Response:
    """
    Fetch all tags from a kirjasampo.fi work page.

    URL: GET /api/kirjasampo/tags

    Authentication: None required.

    Query parameters:
        url (str): Full URL of the kirjasampo.fi work page.

    Response 200 — JSON object mapping section label to tag list:
        {
          "Kirjallisuudenlaji": ["filosofiset romaanit", ...],
          "Aiheet ja teemat": ["elämän tarkoitus", ...],
          "Henkilöt, toimijat": ["kirjastonhoitajat", ...],
          "Päähenkilöt": ["Tamura, Kafka"],
          "Konkreettiset tapahtumapaikat": ["Japani", ...],
          "Alkukieli": ["japani"],
          ...
        }

    Response 400 — Missing or invalid URL parameter.
    Response 404 — Page found but contains no tag sections.
    Response 500 — Remote fetch failed or unexpected error.

    Example:
        GET /api/kirjasampo/tags?url=https://www.kirjasampo.fi/fi/
            kulsa/kauno%3Aateos_11973
    """
    url = request.args.get("url", "").strip()
    if not url:
        return make_api_response(
            ResponseType(
                "Pakollinen parametri 'url' puuttuu.",
                HttpResponseCode.BAD_REQUEST,
            )
        )
    return make_api_response(kirjasampo_tags(url))


@app.route("/api/work/<int:work_id>/kirjasampo/link", methods=["POST"])
@jwt_admin_required()  # type: ignore
def api_work_kirjasampo_link_add(work_id: int) -> Response:
    """
    Add a Kirjasampo link to a work (admin only).

    URL: POST /api/work/<work_id>/kirjasampo/link

    Authentication: Admin JWT required.

    Used by the tag import when the work has no Kirjasampo link yet: the
    admin pastes the work's Kirjasampo address, it is saved as a work
    link with the description "Kirjasampo", and the import preview can
    then be fetched as usual.

    Request body (JSON):
        { "link": "https://www.kirjasampo.fi/fi/kulsa/..." }

    Responses:
        201  "<new link id>"
        400  { "msg": "..." }  Body or address invalid (only
             https://www.kirjasampo.fi/... is accepted), work not found,
             or the work already has a Kirjasampo link.
        401/403  Authentication required.
        500  { "msg": "..." }  Database error.
    """
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get("link"), str):
        return make_api_response(
            ResponseType("Virheellinen pyyntö: link puuttuu.",
                         HttpResponseCode.BAD_REQUEST))
    return make_api_response(work_kirjasampo_link_add(work_id, data["link"]))


@app.route("/api/work/<int:work_id>/tags/import/preview", methods=["GET"])
@jwt_admin_required()  # type: ignore
def api_work_import_preview(work_id: int) -> Response:
    """
    Preview the tags a Kirjasampo import would bring to a work (admin only).

    URL: GET /api/work/<work_id>/tags/import/preview

    Authentication: Admin JWT required.

    Fetches the page of the work's Kirjasampo link and applies the import
    rules: the sections Tekijä, Päähenkilöt, Alkukieli, julkaisut,
    Kirjastonhoitaja suosittelee, Palkinto and Lisätietoa verkossa are
    left out, Elokuvat becomes the single tag "elokuva" and parenthesised
    qualifiers are stripped from names.

    Response 200 — sections in page order (empty if the page has no tags):
        [
          {
            "section": "Aiheet ja teemat",
            "items": [
              {
                "name":     "avaruus",
                "raw_name": "avaruus (luokka)",
                "mapping":  null,
                "match":    {"id": 12, "name": "avaruus",
                             "type": {"id": 1, "name": "Aihe"}},
                "on_work":  false
              },
              ...
            ]
          },
          ...
        ]

    Fields per item:
        name:     Cleaned name; used for matching and stored mappings.
        raw_name: Name as on the Kirjasampo page.
        mapping:  Stored decision for the name: {"action": "omit"},
                  {"action": "replace", "tag": {id, name, type}} or null.
        match:    Existing tag with the same name (case-insensitive), or
                  null if importing would create a new one.
        on_work:  True if the work already has the tag importing would
                  add (the replace target if mapped, otherwise the match).

    Response 400 — Work not found or it has no Kirjasampo link.
    Response 401/403 — Authentication required.
    Response 500 — Fetching the Kirjasampo page failed, or database error.
    """
    return make_api_response(work_import_preview(work_id))


@app.route("/api/work/<int:work_id>/tags/import", methods=["POST"])
@jwt_admin_required()  # type: ignore
def api_work_import_tags(work_id: int) -> Response:
    """
    Import a list of tags into a work (admin only).

    URL: POST /api/work/<work_id>/tags/import

    Authentication: Admin JWT required.

    Path parameters:
        work_id (int): ID of the work to add tags to.

    Request body — JSON array of tag import items:
        [
          {
            "name":   "maaginen realismi",
            "id":     null,
            "action": "add",
            "type_id": 5
          },
          {
            "name":   "kehitysromaanit",
            "id":     42,
            "action": "replace"
          },
          {
            "name":   "japaninkielinen kirjallisuus",
            "id":     null,
            "action": "omit"
          },
          {
            "name":   "rakkauskertomukset",
            "id":     null,
            "action": null
          }
        ]

    Fields per item:
        name (str):       Tag name as it appears in the external source.
        id (int | null):  ID of an existing local tag. Required for
                          action "replace".
        action (str | null): One of "add", "replace", "omit", or
                          null/omitted to auto-resolve from stored
                          mappings (defaults to "add" for unknown names).
        type_id (int | null): Type of the tag if "add" creates one
                          (default 1 = Aihe). Existing tags keep their
                          type. An unknown id gives an error item.

    Actions:
        add     Look up or create a tag by name, add it to the work.
                Clears any stored replace/omit mapping for this name.
        replace Use the existing tag identified by id instead of name.
                Stores the mapping so future imports without an explicit
                action apply it automatically.
                Clears any stored omit mapping for this name.
        omit    Do not add a tag for this name to the work.
                Stores the decision so future imports skip it
                automatically. Un-omit by sending with "add" or
                "replace".

    Response 200 — JSON array with one result object per input item:
        [
          {
            "name":             "maaginen realismi",
            "effective_action": "add",
            "tag_id":           123,
            "status":           "added"
          },
          ...
        ]

    Status values:
        added           Tag was added to the work.
        already_present Tag was already on the work (no duplicate added).
        omitted         Tag was skipped per the omit action.
        error           Item could not be processed (see "error" field).

    Response 400 — Work not found or request body is not valid JSON.
    Response 401/403 — Authentication required.
    Response 500 — Database error.
    """
    try:
        items = json.loads(request.data.decode("utf-8"))
        if not isinstance(items, list):
            raise ValueError("body must be a JSON array")
    except (ValueError, TypeError) as exc:
        return make_api_response(
            ResponseType(
                f"Virheellinen pyyntö: {exc}",
                HttpResponseCode.BAD_REQUEST,
            )
        )

    return make_api_response(work_import_tags(work_id, items))


@app.route("/api/tags/import/mappings", methods=["GET"])
@jwt_admin_required()  # type: ignore
def api_get_import_mappings() -> Response:
    """
    Return all stored tag import replace and omit mappings (admin only).

    URL: GET /api/tags/import/mappings

    Authentication: Admin JWT required.

    Response 200 — JSON object:
        {
          "replace": [
            {
              "name":     "kehitysromaanit",
              "tag_id":   42,
              "tag_name": "coming-of-age novels"
            },
            ...
          ],
          "omit": [
            "japaninkielinen kirjallisuus",
            ...
          ]
        }

    Response 500 — Database error.
    """
    return make_api_response(get_import_mappings())


@app.route("/api/kirjasampo/check", methods=["GET"])
@jwt_admin_required()  # type: ignore
def api_kirjasampo_check_status() -> Response:
    """
    Status of the Kirjasampo check (admin only).

    URL: GET /api/kirjasampo/check

    Authentication: Admin JWT required.

    The check looks for the works tagged puuttuu_kirjasammosta on
    kirjasampo.fi, one call a minute, in the backend (see
    app/impl_kirjasampo_check.py).

    Response 200:
        {
          "running": true,
          "latest": {                     # the newest check, or null
            "id": 3, "status": "running",  # running | done | stopped
            "started_at": "2026-12-19T14:02:11",
            "finished_at": null,
            "started_by": {"id": 1, "name": "Matti"},   # or null
            "total": 151, "done": 57,
            "current": "Laulumaa, Jarkko",  # item being checked, or null
            "error": null,
            "findings": [
              {"id": 3,                # for .../findings/<id>/apply
               "work": {"id": 7270, "title": "Kadotuksen aika",
                        "author_str": "Laulumaa, Jarkko"},
               "url": "https://www.kirjasampo.fi/fi/kulsa/...",
               "kirjasampo_title": "Kadotuksen aika",
               "title_only": false,   # found by title, no author check
               "linked": false,       # the work has a Kirjasampo link now
               "tagged": true}        # the work still has the tag
            ],
            "people_linked": [{"id": 8075, "name": "Laulumaa, Jarkko"}]
          },
          "last_finished": {              # the newest finished check, or
            "id": 2, "status": "done",    # null
            "started_at": "...", "finished_at": "...",
            "total": 150, "done": 150, "findings": 3
          },
          "to_check": {                   # what a check started now covers
            "works": 160,                 # works with the tag
            "authors": 141,               # their authors (one item each)
            "without_author": 9           # searched by title
          }
        }

    Response 401/403 — Authentication required.
    Response 500 — Database error.
    """
    return make_api_response(check_status())


@app.route("/api/kirjasampo/check", methods=["POST"])
@jwt_admin_required()  # type: ignore
def api_kirjasampo_check_start() -> Response:
    """
    Start a Kirjasampo check (admin only).

    URL: POST /api/kirjasampo/check

    Authentication: Admin JWT required.

    Builds the check's items (one per author of the tagged works, one per
    tagged work with no author) and starts the runner thread. A person
    found by name gets a Kirjasampo link, logged as the admin who started
    the check.

    Responses:
        201  {"id": <check id>}
        401/403  Authentication required.
        409  "Tarkistus on jo käynnissä."
        500  Database error.
    """
    return make_api_response(start_check(int(get_jwt_identity())))


@app.route("/api/kirjasampo/check/stop", methods=["POST"])
@jwt_admin_required()  # type: ignore
def api_kirjasampo_check_stop() -> Response:
    """
    Stop the running Kirjasampo check (admin only).

    URL: POST /api/kirjasampo/check/stop

    Authentication: Admin JWT required.

    The runner stops before its next call to kirjasampo.fi; findings so
    far are kept.

    Responses:
        200  {"id": <check id>}
        401/403  Authentication required.
        409  "Tarkistus ei ole käynnissä."
        500  Database error.
    """
    return make_api_response(stop_check())


@app.route("/api/kirjasampo/check/findings/<int:finding_id>/apply",
           methods=["POST"])
@jwt_admin_required()  # type: ignore
def api_kirjasampo_check_apply(finding_id: int) -> Response:
    """
    Act on a finding of the Kirjasampo check (admin only).

    URL: POST /api/kirjasampo/check/findings/<finding_id>/apply

    Authentication: Admin JWT required.

    Gives the found work the Kirjasampo link of the finding (if it has no
    Kirjasampo link yet) and removes the tag puuttuu_kirjasammosta; both
    changes are logged as the admin. Calling it again changes nothing.

    Responses:
        200  {"linked": bool, "untagged": bool}  What was done.
        400  "..."  The finding's address isn't a www.kirjasampo.fi one.
        401/403  Authentication required.
        404  "Löytöä ei ole."
        500  Database error.
    """
    return make_api_response(apply_finding(finding_id))
