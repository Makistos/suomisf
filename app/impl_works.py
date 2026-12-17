""" Implementations for work related functions.
"""
import html
import random
from typing import Dict, List, Any, Union
import bleach
from sqlalchemy import or_, and_, func, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import aliased, selectinload
from marshmallow import exceptions
from app.impl_helpers import objects_differ, str_differ
from app.impl_logs import log_changes, log_list_change, log_tag_change
from app.route_helpers import new_session
from app.impl_adaptations import ADAPTATION_TAGS, stored_wikipedia_links
from app.impl import (ResponseType, set_language, check_int,
                      get_join_changes)
from app.orm_decl import (Awarded, AntikvaariWorkProduct, Edition,
                          EditionContributor, EditionImage,
                          EditionShortStory, Genre,
                          Omnibus, Tag, Work, WorkContributor, WorkType,
                          WorkTag, WorkGenre, WorkLink, UserBook, UserWork,
                          WorkReview, Bookseries, ShortStory, Person)
from app.model import (OmnibusSchema, WorkBriefSchema, WorkTypeBriefSchema,
                       ShortBriefSchema)
from app.model_bookindex import (BookIndexSchema)
from app.model import TagBriefSchema, WorkSchema
from app.impl_contributors import (update_work_contributors,
                                   contributors_have_changed,
                                   get_contributors_string,
                                   has_contribution_role)
from app.impl_genres import genresHaveChanged
from app.impl_tags import tags_have_changed
from app.impl_links import links_have_changed, links_old_value
from app.impl_editions import create_first_edition
from app.impl_genres import checkGenreField
from app.impl_editions import delete_edition
from app.impl_bookseries import add_bookseries
from app.types import ContributorTarget, HttpResponseCode

from app import app
from app.names import clean_name


# Tag (by id, so it can be renamed) for works known to be missing from
# Kirjasampo; the 'kirjasampo_link' search leaves them out.
KIRJASAMPO_MISSING_TAG_ID = 4323


def _set_bookseries(
        session: Any, work: Work, data: Any,
        old_values: Union[Dict[str, Any], None]) -> Union[ResponseType, None]:
    """
    Sets the book series for a given work.

    Args:
        session (Any): The session object for the database connection.
        work (Work): The work object to set the book series for.
        data (Any): The data object containing the book series information.
        old_values (Union[Dict[str, Any], None]): The old values of the work
        object.

    Returns:
        Union[ResponseType, None]: The response type if there is an error,
                                   otherwise None.
    """
    if objects_differ(data['bookseries'], work.bookseries):
        bs_id = None
        if old_values is not None:
            old_values['Kirjasarja'] = (work.bookseries.name
                                        if work.bookseries else '')
        if (data['bookseries'] != "" and data['bookseries'] is not None and
                isinstance(data['bookseries'], str)):
            # User added a new bookseries. Front returns this as a string
            # in the bookseries field so we need to add this bookseries to
            # the database first.
            bs_id = add_bookseries(data['bookseries'])
        else:
            series = data['bookseries']
            if (not series or
                    (not series.get('id') and not series.get('name'))):
                # User cleared the field -> remove bookseries
                work.bookseries_id = None
                return None
            bs_id = check_int(data['bookseries']['id'], zeros_allowed=False,
                              negative_values=False)
            if bs_id is not None:
                bs = session.query(Bookseries)\
                    .filter(Bookseries.id == bs_id)\
                    .first()
                if not bs:
                    app.logger.error(f'''WorkSave: Bookseries not found. Id =
                                     {data["bookseries"]["id"]}.''')
                    return ResponseType('Kirjasarjaa ei löydy',
                                        HttpResponseCode.BAD_REQUEST.value)
        work.bookseries_id = bs_id
    return None


def _set_tags(
        session: Any, work: Work, tags: Any,
        old_values: Union[Dict[str, Any], None]) -> Union[ResponseType, None]:
    """
    Sets the tags for a given work.

    Args:
        session (Any): The session object for the database connection.
        work (Work): The work object to set the tags for.
        data (Any): The data object containing the tags information.
        old_values (Union[Dict[str, Any], None]): The old values of the work
        object.

    Returns:
        Union[ResponseType, None]: The response type if there is an error,
                                   otherwise None.
    """
    if tags_have_changed(work.tags, tags):
        # Check if we need to create new tags
        try:
            for tag in tags:
                if tag['id'] == 0:
                    already_exists = session.query(Tag)\
                        .filter(Tag.name == clean_name(tag['name']))\
                        .first()
                    if not already_exists:
                        new_tag = Tag(name=tag['name'], type_id=1)
                        session.add(new_tag)
                        session.flush()
                        log_changes(session, obj=new_tag, action='Uusi')
                        tag['id'] = new_tag.id
                    else:
                        tag['id'] = already_exists.id
        except SQLAlchemyError as exp:
            app.logger.error(f'{exp}')
            return ResponseType('Uusia asiasanoja ei saatu talletettua.',
                                HttpResponseCode.INTERNAL_SERVER_ERROR.value)

        existing_tags = session.query(WorkTag)\
            .filter(WorkTag.work_id == work.id)\
            .all()
        # (to_add, to_remove) = get_join_changes(
        #     [x.tag_id for x in existing_tags],
        #     [x['id'] for x in data['tags']])
        if len(existing_tags) > 0:
            for tag in existing_tags:
                session.delete(tag)
        for tag in tags:
            st = WorkTag(tag_id=tag['id'], work_id=work.id)
            session.add(st)
        old_tags = session.query(Tag.name)\
            .filter(Tag.id.in_([x.tag_id for x in existing_tags]))\
            .all()
        if old_values is not None:
            old_values['Asiasanat'] = ','.join([str(x[0]) for x in old_tags])

    return None


def _set_description(
        work: Work,
        data: Any,
        old_values: Union[Dict[str, Any], None]) -> Union[ResponseType, None]:
    """
    Set the description of a work.

    Args:
        work (Work): The work object to set the description for.
        data (Any): The data containing the new description.
        old_values (Union[Dict[str, Any], None]): The old values of the work,
        if available.

    Returns:
        Union[ResponseType, None]: The response type if there was an error,
                                   otherwise None.
    """
    try:
        if data['description']:
            html_text = html.unescape(data['description'])
        else:
            html_text = ''
    except (TypeError) as exp:
        app.logger.error('WorkSave: Failed to unescape html: ' +
                         data["description"] + '.' + str(exp))
        return ResponseType('Kuvauksen html-muotoilu epäonnistui',
                            HttpResponseCode.BAD_REQUEST.value)
    if str_differ(html_text, work.description):
        if old_values is not None:
            old_values['Kuvaus'] = (work.description[0:200]
                                    if work.description else '')
        work.description = html_text
    return None


def _set_work_type(
        work: Any,
        data: Any,
        old_values: Union[Dict[str, Any], None]) -> Union[ResponseType, None]:
    """
    Sets the work type for a given work.

    Args:
        work (Any): The work object to set the work type for.
        data (Any): The data containing the work type information.
        old_values (Union[Dict[str, Any], None]): The old values of the work
        type, if any.

    Returns:
        Union[ResponseType, None]: The response type if an error occurs,
                                   None otherwise.
    """
    if data['work_type'] is not None:
        if 'id' in data['work_type']:
            work_type_id = check_int(data['work_type']['id'],
                                     zeros_allowed=False,
                                     negative_values=False)

            if work_type_id is None:
                app.logger.error('WorkSave: Invalid work_type id.')
                return ResponseType('WorkSave: Virheellinen teostyyppi.',
                                    HttpResponseCode.BAD_REQUEST.value)
            if old_values is not None:
                if work.work_type.id != work_type_id:
                    if work.work_type:
                        old_values['Tyyppi'] = work.work_type.name
                    else:
                        old_values['Tyyppi'] = ''
            work.type = work_type_id
    return None



def similar_description(
        descr1: Union[str, None], descr2: Union[str, None]) -> bool:
    """
    Check if two descriptions are similar. Empty string and None values are
    considered same.

    Args:
        descr1 (Union[str, None]): The first description.
        descr2 (Union[str, None]): The second description.

    Returns:
        bool: True if the descriptions are similar, False otherwise.
    """
    if descr1 == '':
        descr1 = None
    if descr2 == '':
        descr2 = None

    return descr1 == descr2


def _work_list_loaders() -> List[Any]:
    """Relationships a work's serialization touches for each edition and
    contributor; loaded up front instead of one lazy query each."""
    def contributors(rel: Any, model: Any) -> Any:
        return rel.options(selectinload(model.person),
                           selectinload(model.real_person),
                           selectinload(model.role))
    return [
        contributors(selectinload(Work.contributions), WorkContributor),
        selectinload(Work.editions).options(
            contributors(
                selectinload(Edition.contributions), EditionContributor
            ),
            selectinload(Edition.images),
            selectinload(Edition.publisher),
            selectinload(Edition.owners),
            selectinload(Edition.wishlisted),
        ),
        selectinload(Work.genres),
        selectinload(Work.language_name),
    ]


OMNIBUS_TYPE = 6  # worktype Kokoomateos


def _parts_tags(work: Work) -> List[Dict[str, Any]]:
    """ A Kokoomateos's parts' tags (issue #111), each once and none the
    omnibus has itself, in the parts' order: shown with its own tags, kept
    apart so the edit form doesn't save them onto the omnibus. Empty for
    other works. """
    if work.type != OMNIBUS_TYPE:
        return []
    seen = {tag.id for tag in work.tags}
    tags = []
    for part in work.consists_of:
        for tag in (part.work.tags if part.work else []):
            if tag.id not in seen:
                seen.add(tag.id)
                tags.append(tag)
    return TagBriefSchema(only=('id', 'name', 'type'), many=True).dump(tags)


def get_work(work_id: int) -> ResponseType:
    """
    Retrieves a specific work from the database based on the provided work ID.

    Args:
        work_id (int): The ID of the work to retrieve.

    Returns:
        ResponseType: The response object containing the retrieved work if
        successful, or an error message with a status code if unsuccessful.
    """
    # Closed here, not only at the request's end: a caller looping over
    # works (get_random_incomplete_works) held one connection per work and
    # ran the server out of them at 100 works.
    session = new_session()
    try:
        return _get_work(session, work_id)
    finally:
        session.close()


def _get_work(session: Any, work_id: int) -> ResponseType:
    """ get_work with the caller's session. """
    try:
        work = session.query(Work).options(*_work_list_loaders())\
            .filter(Work.id == work_id).first()
    except SQLAlchemyError as exp:
        app.logger.error('Exception in GetWork: ' + str(exp))
        return ResponseType(f'GetWork: Tietokantavirhe. id={work_id}',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    if not work:
        app.logger.error(f'GetWork: Work not found {work_id}.')
        return ResponseType(f'Teosta ei löytynyt. id={work_id}.',
                            HttpResponseCode.NOT_FOUND.value)
    try:
        work.contributions = sorted(
            work.contributions, key=lambda x: x.role.id)
        contributions: List[Any] = []
        for short in work.stories:
            for contributor in short.contributors:
                already_added = False
                for contribution in contributions:
                    if (contribution.person_id == contributor.person_id and
                        contribution.role_id == contributor.role_id and
                        contribution.real_person_id ==
                        contributor.real_person_id and
                        similar_description(contribution.description,
                                            contributor.description)):
                        already_added = True
                if not already_added:
                    contributions.append(contributor)
            short.contributors = contributions
            contributions = []
        schema = WorkSchema()
        retval = schema.dump(work)
        retval['parts_tags'] = _parts_tags(work)
    except exceptions.MarshmallowError as exp:
        app.logger.error('GetWork schema error: ' + str(exp))
        return ResponseType('GetWork: Skeemavirhe.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    return ResponseType(retval, HttpResponseCode.OK.value)


# def get_works_by_author(author: int) -> ResponseType:
#     session = new_session()

#     return ResponseType('', 200)


# Most works one random (suggestion) request returns.
MAX_RANDOM_COUNT = 50

# The search parameters that narrow the list (the rest only shape it).
NARROWING_SEARCH_PARAMS = (
    'author', 'title', 'orig_name', 'printyear_first', 'printyear_last',
    'pubyear_first', 'pubyear_last', 'genre', 'nationality', 'type',
    'decades', 'length', 'tag_groups', 'award_only')


def _narrows(params: Dict[str, Any]) -> bool:
    """ Whether a search limits the works at all. Without a filter the list
    is every work in the database: a worker hung for 30 s building it. Only
    owned/read=True narrow (False leaves nearly every work). """
    for key in NARROWING_SEARCH_PARAMS:
        value = params.get(key)
        if value in (None, '', [], {}, False):
            continue
        if key.endswith(('year_first', 'year_last')):
            # a year that is no number is skipped by the search
            try:
                int(value)
            except (ValueError, TypeError):
                continue
        return True
    return bool(params.get('user_id')) and (
        params.get('owned') is True or params.get('read') is True)


def search_books(params: Dict[str, str]) -> ResponseType:
    """
    Searches for books based on the given parameters.

    Args:
        params (Dict[str, str]): A dictionary containing the search parameters:
            - author: Author name or alternate name
            - title: Book title
            - orig_name: Original title
            - printyear_first: Earliest print year
            - printyear_last: Latest print year
            - genre: Genre ID
            - nationality: Author nationality ID
            - type: Work type ID
            - decades: List of decade start years (publication era, e.g.
              [1960, 1980]); matched against the first edition pubyear
            - length: 'short' (<200 pp), 'medium' (200-500), 'long' (>500)
            - tag_groups: List of tag-id groups (one per facet); a work must
              match at least one tag in every group
            - award_only: If truthy, only award-winning works
            - owned: If True, only works the user owns; if False, only works
              the user does not own. Requires user_id.
            - read: If True, only works the user has marked read; if False,
              only works the user has not read. Requires user_id.
            - user_id: Current user id, used by the owned and read filters
            - exclude: List of work IDs to exclude from the results
            - random: If truthy, return a random sample instead of an
              alphabetically ordered list (suggestion mode)
            - count: Number of results to return in random mode (default 10)
            - facets: If truthy, return the available options for the current
              filters instead of the works: tags as a {tag_id: match_count}
              map, genres/nationalities/decades/lengths as id lists and
              total, the number of matching works

    Returns:
        ResponseType: An object representing the response of the search;
        400 for a list (not random, not facets) that no filter narrows.
    """
    if not params.get('random') and not params.get('facets') \
            and not _narrows(params):
        return ResponseType('Anna vähintään yksi hakuehto.',
                            HttpResponseCode.BAD_REQUEST.value)
    session = new_session()

    try:
        # Start base query
        query = session.query(Work).distinct()

        # Add author filter
        if 'author' in params and params['author']:
            author = bleach.clean(str(params['author']))
            query = query\
                .join(WorkContributor,
                      Work.id == WorkContributor.work_id)\
                .join(Person,
                      or_(
                        Person.id == WorkContributor.person_id,
                        Person.id == WorkContributor.real_person_id
                      ))\
                .filter(
                    and_(
                        WorkContributor.role_id == 1,
                        or_(
                            Person.name.ilike(f'{author}%'),
                            Person.alt_name.ilike(f'{author}%')
                        )
                    )
                )

        # Add print year filters with explicit join conditions for first
        # editions
        if any(key in params and params[key] for key in
               ['printyear_first', 'printyear_last']):
            # Create subquery to get first editions
            first_editions = session.query(
                Edition.work_id,
                func.min(Edition.id).label('first_edition_id')
            ).group_by(Edition.work_id).subquery()

            # Join with first editions only
            query = query.join(
                first_editions, Work.id == first_editions.c.work_id
            ).join(
                Edition, Edition.id == first_editions.c.first_edition_id
            )

            if 'printyear_first' in params and params['printyear_first']:
                try:
                    year = int(params['printyear_first'])
                    query = query.filter(Edition.pubyear >= year)
                except (ValueError, TypeError):
                    app.logger.error('Failed to convert printyear_first')

            if 'printyear_last' in params and params['printyear_last']:
                try:
                    year = int(params['printyear_last'])
                    query = query.filter(Edition.pubyear <= year)
                except (ValueError, TypeError):
                    app.logger.error('Failed to convert printyear_last')

        # Add genre filter with explicit join to handle multiple genres
        if 'genre' in params and params['genre']:
            try:
                # Handle genre IDs that come as a list
                genre_ids = params['genre'] \
                    if isinstance(params['genre'], list) else [params['genre']]
                # Clean and convert each ID to int
                genre_ids = [int(bleach.clean(str(gid)))
                             for gid in genre_ids if gid]

                if genre_ids:
                    query = query.join(WorkGenre, Work.id ==
                                       WorkGenre.work_id)\
                        .filter(WorkGenre.genre_id.in_(genre_ids))
            except (ValueError, AttributeError) as exp:
                app.logger.error(f'Failed to convert genre ids: {exp}')
                return ResponseType(
                    'Virheellinen genre-id',
                    HttpResponseCode.BAD_REQUEST.value
                )

        # Add nationality filter with explicit joins and alias. Accepts a
        # single id or a list of ids (author from any of the countries).
        if 'nationality' in params and params['nationality']:
            nat_param = params['nationality']
            nat_ids = nat_param if isinstance(nat_param, list) else [nat_param]
            try:
                nat_ids = [int(bleach.clean(str(nid)))
                           for nid in nat_ids if nid]
            except (ValueError, AttributeError):
                app.logger.error('Failed to convert nationality ids')
                nat_ids = []
            if nat_ids:
                wc_alias = aliased(WorkContributor)
                person_alias = aliased(Person)

                query = query.join(
                    wc_alias, Work.id == wc_alias.work_id
                ).join(
                    person_alias, person_alias.id == wc_alias.person_id
                ).filter(
                    wc_alias.role_id == 1,
                    person_alias.nationality_id.in_(nat_ids)
                )

        # Add title filters
        if 'title' in params and params['title']:
            title = bleach.clean(str(params['title']))
            query = query.filter(
                or_(
                    Work.title.ilike(f'{title}%'),
                    Work.title.ilike(f'% {title}%')
                )
            )

        if 'orig_name' in params and params['orig_name']:
            orig_name = bleach.clean(str(params['orig_name']))
            query = query.filter(
                or_(
                    Work.orig_title.ilike(f'{orig_name}%'),
                    Work.orig_title.ilike(f'% {orig_name}%')
                )
            )

        # Add publication year filters
        if 'pubyear_first' in params and params['pubyear_first']:
            try:
                year = int(params['pubyear_first'])
                query = query.filter(Work.pubyear >= year)
            except (ValueError, TypeError):
                app.logger.error('Failed to convert pubyear_first')

        if 'pubyear_last' in params and params['pubyear_last']:
            try:
                year = int(params['pubyear_last'])
                query = query.filter(Work.pubyear <= year)
            except (ValueError, TypeError):
                app.logger.error('Failed to convert pubyear_last')

        # Add work type filter
        if 'type' in params and params['type']:
            query = query.filter(Work.type == int(params['type']))

        # Add decade filter (original publication era) based on the work's
        # original publication year, not the edition print year (which can
        # differ by a century, e.g. Wells reprinted in the 1990s).
        # 'decades' is a list of decade start years, e.g. [1960, 1980] means
        # works originally published in the 1960s OR the 1980s.
        if 'decades' in params and params['decades']:
            # Keep 0 (the "before 1900" bucket); only drop None/empty.
            decade_starts = []
            for d in params['decades']:
                if d is None or str(d) == '':
                    continue
                try:
                    decade_starts.append(int(bleach.clean(str(d))))
                except (ValueError, AttributeError):
                    app.logger.error('Failed to convert decades')
            if decade_starts:
                # A start of 0 is the "before 1900" bucket.
                conds = []
                for start in decade_starts:
                    if start == 0:
                        conds.append(Work.pubyear < 1900)
                    else:
                        conds.append(and_(Work.pubyear >= start,
                                          Work.pubyear <= start + 9))
                query = query.filter(or_(*conds))

        # Add length filter based on edition page count. A work qualifies if
        # any of its editions falls in the selected bucket.
        if 'length' in params and params['length']:
            length = str(params['length']).lower()
            length_ed = aliased(Edition)
            query = query.join(length_ed, length_ed.work_id == Work.id)
            if length == 'short':
                query = query.filter(length_ed.pages < 200)
            elif length == 'medium':
                query = query.filter(and_(length_ed.pages >= 200,
                                          length_ed.pages <= 500))
            elif length == 'long':
                query = query.filter(length_ed.pages > 500)

        # Add tag filters. 'tag_groups' is a list of groups (one per facet,
        # e.g. subgenre, style, subject); a work must match at least one tag
        # in EVERY group (AND across groups, OR within a group).
        if 'tag_groups' in params and params['tag_groups']:
            for group in params['tag_groups']:
                try:
                    group_ids = [int(bleach.clean(str(t)))
                                 for t in group if t]
                except (ValueError, AttributeError):
                    app.logger.error('Failed to convert tag ids')
                    continue
                if group_ids:
                    tag_alias = aliased(WorkTag)
                    query = query.join(
                        tag_alias, tag_alias.work_id == Work.id
                    ).filter(tag_alias.tag_id.in_(group_ids))

        # Restrict to award-winning works only.
        if params.get('award_only'):
            award_subq = session.query(Awarded.work_id).filter(
                Awarded.work_id.isnot(None))
            query = query.filter(Work.id.in_(award_subq))

        # Ownership filter. 'owned' is True (only works the user owns) or
        # False (only works the user does not own). Requires 'user_id'.
        if 'owned' in params and params['owned'] is not None \
                and params.get('user_id'):
            try:
                uid = int(params['user_id'])
                # owned = condition K1-K5; K0 (id 6) is the wishlist
                owned_subq = session.query(Edition.work_id).join(
                    UserBook, UserBook.edition_id == Edition.id
                ).filter(UserBook.user_id == uid,
                         UserBook.condition_id.between(1, 5))
                if params['owned']:
                    query = query.filter(Work.id.in_(owned_subq))
                else:
                    query = query.filter(Work.id.notin_(owned_subq))
            except (ValueError, TypeError):
                app.logger.error('Failed to convert user_id for owned filter')

        # Read filter. 'read' is True (only works the user has marked read) or
        # False (only works the user has not read). Requires 'user_id'. Lets
        # the suggestion UI hide works the user has already read.
        if 'read' in params and params['read'] is not None \
                and params.get('user_id'):
            try:
                uid = int(params['user_id'])
                read_subq = session.query(UserWork.work_id).filter(
                    UserWork.user_id == uid)
                if params['read']:
                    query = query.filter(Work.id.in_(read_subq))
                else:
                    query = query.filter(Work.id.notin_(read_subq))
            except (ValueError, TypeError):
                app.logger.error('Failed to convert user_id for read filter')

        # Never recommend a work the user has disliked (userwork.opinion = -1).
        # Scoped to recommendation mode ('random') so the general work search,
        # which shares this endpoint, is unaffected. Requires 'user_id'.
        if params.get('random') and params.get('user_id'):
            try:
                uid = int(params['user_id'])
                disliked_subq = session.query(UserWork.work_id).filter(
                    UserWork.user_id == uid,
                    UserWork.opinion == -1)
                query = query.filter(Work.id.notin_(disliked_subq))
            except (ValueError, TypeError):
                app.logger.error(
                    'Failed to convert user_id for disliked filter')

        # Facet mode: instead of works, return the option ids that still have
        # matches for the current filter set, so the UI can constrain later
        # steps (e.g. only show subgenres/styles that exist in the chosen
        # genre). Computed before exclude/random so it reflects the full pool.
        if params.get('facets'):
            matching = query.with_entities(Work.id).distinct()
            # tag id -> number of matching works carrying that tag
            tag_counts = dict(session.query(
                    WorkTag.tag_id,
                    func.count(func.distinct(WorkTag.work_id)))
                .filter(WorkTag.work_id.in_(matching))
                .group_by(WorkTag.tag_id).all())
            genre_ids = [r[0] for r in session.query(WorkGenre.genre_id)
                         .filter(WorkGenre.work_id.in_(matching))
                         .distinct().all()]
            nat_ids = [r[0] for r in session.query(Person.nationality_id)
                       .join(WorkContributor,
                             and_(WorkContributor.person_id == Person.id,
                                  WorkContributor.role_id == 1))
                       .filter(WorkContributor.work_id.in_(matching),
                               Person.nationality_id.isnot(None))
                       .distinct().all()]
            years = [r[0] for r in session.query(Work.pubyear)
                     .filter(Work.id.in_(matching),
                             Work.pubyear.isnot(None)).distinct().all()]
            decades = sorted({0 if y < 1900 else (y // 10) * 10
                              for y in years if y})
            lengths = set()
            for (pages,) in session.query(Edition.pages).filter(
                    Edition.work_id.in_(matching),
                    Edition.pages.isnot(None)).distinct().all():
                if pages < 200:
                    lengths.add('short')
                elif pages <= 500:
                    lengths.add('medium')
                else:
                    lengths.add('long')
            return ResponseType({
                'tags': tag_counts,
                'genres': genre_ids,
                'nationalities': nat_ids,
                'decades': decades,
                'lengths': sorted(lengths),
                # how many works match, for "N teosta sopii valintoihin"
                'total': matching.count(),
            }, HttpResponseCode.OK.value)

        # Exclude already-seen works (used by suggestion "shuffle").
        if 'exclude' in params and params['exclude']:
            try:
                exclude_ids = [int(x) for x in params['exclude'] if x]
            except (ValueError, TypeError):
                app.logger.error('Failed to convert exclude ids')
                exclude_ids = []
            if exclude_ids:
                query = query.filter(Work.id.notin_(exclude_ids))

        if params.get('random'):
            # Suggestion mode: return a random sample. Fetch the distinct
            # matching ids and shuffle in Python to avoid combining
            # SELECT DISTINCT with ORDER BY random().
            try:
                count = int(params.get('count', 10))
            except (ValueError, TypeError):
                count = 10
            # the pages ask for 10; a huge count would be every work again
            count = max(1, min(count, MAX_RANDOM_COUNT))
            work_ids = [wid for (wid,) in
                        query.with_entities(Work.id).distinct().all()]
            random.shuffle(work_ids)
            chosen = work_ids[:count]
            works = session.query(Work).filter(Work.id.in_(chosen)).all()
        else:
            # Add ordering
            query = query.order_by(Work.author_str, Work.title)
            # Execute query
            works = query.all()

        # Serialize results
        schema = WorkBriefSchema(many=True)
        retval = schema.dump(works)

        # Flag works that have at least one award (single bulk query).
        work_ids = [w.id for w in works]
        if work_ids:
            award_ids = {r[0] for r in session.query(Awarded.work_id)
                         .filter(Awarded.work_id.in_(work_ids)).distinct()}
            for work_dict in retval:
                work_dict['has_awards'] = work_dict.get('id') in award_ids

        return ResponseType(retval, HttpResponseCode.OK.value)

    except SQLAlchemyError as exp:
        app.logger.error(f'Exception in search_books: {exp}')
        return ResponseType(
            f'Tietokantavirhe: {exp}',
            HttpResponseCode.INTERNAL_SERVER_ERROR.value
        )
    except exceptions.MarshmallowError as exp:
        app.logger.error(f'Schema error in search_books: {exp}')
        return ResponseType(
            f'Skeemavirhe: {exp}',
            HttpResponseCode.INTERNAL_SERVER_ERROR.value
        )


def search_works_by_authorstr(params: Dict[str, str]) -> ResponseType:
    """
    Search for works by author.

    Args:
        params (Dict[str, str]): A dictionary of parameters for the search.

    Returns:
        ResponseType: The response type containing the search results.

    Raises:
        SQLAlchemyError: If there is an error in the SQLAlchemy query.
        exceptions.MarshmallowError: If there is an error in the Marshmallow
                                     schema.

    """
    session = new_session()

    try:
        works = session.query(Work)\
            .filter(Work.author_str.ilike(params['letter'] + '%'))\
            .order_by(Work.author_str).all()
    except SQLAlchemyError as exp:
        app.logger.error(exp)
        return ResponseType('Tietokantavirhe',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)
    # queries = get_recorded_queries()
    # app.logger.debug(queries)
    try:
        # schema = WorkBriefSchema(many=True)
        schema = BookIndexSchema(many=True)
        retval = schema.dump(works)
    except exceptions.MarshmallowError as exp:
        app.logger.error(exp)
        return ResponseType('Skeemavirhe.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    return ResponseType(retval, HttpResponseCode.OK.value)


def get_author_works(author_id: int) -> ResponseType:
    """
    Retrieves works associated with a specific author.

    Args:
        author_id (int): The ID of the author whose works are to be retrieved.

    Returns:
        ResponseType: The response containing the author's works or an error
                      message if the operation fails.
    """
    session = new_session()

    try:
        works = session.query(Work).distinct()\
            .join(WorkContributor, Work.id == WorkContributor.work_id)\
            .filter(
                and_(
                    WorkContributor.role_id == 1,
                    or_(
                        WorkContributor.person_id == author_id,
                        WorkContributor.real_person_id == author_id
                    )
                )
            )\
            .order_by(Work.author_str, Work.title).all()
    except SQLAlchemyError as exp:
        app.logger.error('Exception in GetAuthorWorks: ' + str(exp))
        return ResponseType(f'GetAuthorWorks: Tietokantavirhe. \
                            author_id={author_id}',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    try:
        schema = WorkBriefSchema(many=True)
        retval = schema.dump(works)
    except exceptions.MarshmallowError as exp:
        app.logger.error('GetAuthorWorks schema error: ' + str(exp))
        return ResponseType('GetAuthorWorks: Skeemavirhe.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    return ResponseType(retval, HttpResponseCode.OK.value)


def works_by_type(work_type: int) -> ResponseType:
    """
    Get all works by type.
    """

    session = new_session()
    works = []

    try:
        works = session.query(Work).options(*_work_list_loaders()).filter(
            Work.type == work_type).all()
    except SQLAlchemyError as exp:
        app.logger.error(exp)

    try:
        schema = BookIndexSchema(many=True)
        retval = schema.dump(works)
    except exceptions.MarshmallowError as exp:
        app.logger.error(exp)
        return ResponseType('Skeemavirhe.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    return ResponseType(retval, HttpResponseCode.OK.value)


def _cover_label(session: Any, image_id: Union[int, None]) -> str:
    """The change log's name for a cover: its printing, or "oletus"."""
    if image_id is None:
        return 'oletus'
    image = session.query(EditionImage).filter(
        EditionImage.id == image_id).first()
    if not image or not image.edition:
        return f'kuva {image_id}'
    edition = image.edition
    number = f'{edition.editionnum}. painos ' if edition.editionnum else ''
    return f'{number}{edition.pubyear} (kuva {image_id})'


def work_cover_set(work_id: int,
                   image_id: Union[int, None]) -> ResponseType:
    """
    Sets the cover the work page shows (Work.cover_image_id).

    Args:
        work_id (int): The work.
        image_id (int | None): A cover of one of the work's printings, or
            None to let the page pick one itself.

    Returns:
        ResponseType: 200 on success, 400 if the image isn't a cover of
        this work, 404 if the work doesn't exist.
    """
    session = new_session()
    try:
        work = session.query(Work).filter(Work.id == work_id).first()
        if not work:
            return ResponseType('Teosta ei löydy',
                                HttpResponseCode.NOT_FOUND.value)
        if image_id is not None:
            owner = session.query(Edition.work_id).join(
                EditionImage, EditionImage.edition_id == Edition.id).filter(
                EditionImage.id == image_id).scalar()
            if owner != work_id:
                app.logger.error(
                    f'work_cover_set: image {image_id} is not a cover of '
                    f'work {work_id}.')
                return ResponseType('Kuva ei ole tämän teoksen kansi',
                                    HttpResponseCode.BAD_REQUEST.value)
        if work.cover_image_id == image_id:
            return ResponseType('OK', HttpResponseCode.OK.value)
        old = _cover_label(session, work.cover_image_id)
        work.cover_image_id = image_id  # type: ignore[assignment]
        log_changes(session, obj=work, name_field='title',
                    action='Päivitys', old_values={'Pääkuva': old})
        session.commit()
    except SQLAlchemyError as exp:
        session.rollback()
        app.logger.error(f'work_cover_set: {exp}')
        return ResponseType(f'work_cover_set: Tietokantavirhe. id={work_id}',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)
    finally:
        session.close()
    return ResponseType('OK', HttpResponseCode.OK.value)


def work_tag_add(work_id: int, tag_id: int) -> ResponseType:
    """
    Adds a tag to a work.

    Args:
        work_id (int): The ID of the work to add the tag to.
        tag_id (int): The ID of the tag to add to the work.

    Returns
        ResponseType: The response indicating the success or failure of the
        operation.
    """
    session = new_session()

    try:
        work = session.query(Work).filter(
            Work.id == work_id).first()
        if not work:
            app.logger.error(
                f'WorkTagAdd: Work not found. Id = {work_id}.')
            return ResponseType(
                'Teosta ei löydy', HttpResponseCode.NOT_FOUND.value
            )
        if not session.query(Tag).filter(Tag.id == tag_id).first():
            return ResponseType(
                'Asiasanaa ei löydy', HttpResponseCode.NOT_FOUND.value
            )

        work_tag = WorkTag()
        work_tag.work_id = work_id
        work_tag.tag_id = tag_id
        session.add(work_tag)
        log_tag_change(session, work, tag_id, True, name_field='title')
        session.commit()
    except SQLAlchemyError as exp:
        app.logger.error(
            'Exception in WorkTagAdd(): ' + str(exp))
        return ResponseType(f'''WorkTagAdd: Tietokantavirhe. work_id={work_id},
                            tag_id={tag_id}.''',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    return ResponseType('', HttpResponseCode.OK.value)


def work_tag_remove(work_id: int, tag_id: int) -> ResponseType:
    """
    Remove a tag from a work.

    Parameters:
        work_id (int): The ID of the work.
        tag_id (int): The ID of the tag.

    Returns:
        ResponseType: An instance of the ResponseType class containing the
        result of the operation.
    """
    session = new_session()

    try:
        work_tag = session.query(WorkTag)\
            .filter(WorkTag.work_id == work_id, WorkTag.tag_id == tag_id)\
            .first()
        if not work_tag:
            app.logger.error(
                f'WorkTagRemove: Short has no such tag: work_id {work_id},\
                      tag {tag_id}.'
            )
            return ResponseType(f'WorkTagRemove: Tagia ei löydy novellilta. \
                                work_id={work_id}, tag_id={tag_id}.',
                                HttpResponseCode.INTERNAL_SERVER_ERROR.value)
        session.delete(work_tag)
        work = session.query(Work).filter(Work.id == work_id).first()
        log_tag_change(session, work, tag_id, False, name_field='title')
        session.commit()
    except SQLAlchemyError as exp:
        app.logger.error(
            'Exception in WorkTagRemove(): ' + str(exp))
        return ResponseType(f'WorkTagRemove: Tietokantavirhe. \
                            work_id={work_id}, tag_id={tag_id}.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    return ResponseType('OK', HttpResponseCode.OK.value)


def work_add(params: Any) -> ResponseType:
    """
    A function that adds a new work to the database.

    Parameters:
    - params (Any): The parameters for the work.

    Returns:
    - ResponseType: The response containing the result of the operation.
    """
    session = new_session()

    data = params['data']

    work = Work()

    if len(data['title']) == 0:
        app.logger.error('WorkAdd: Empty title.')
        return ResponseType('Tyhjä nimi', HttpResponseCode.BAD_REQUEST.value)

    if 'contributions' not in data:
        app.logger.error('WorkAdd: No contributions.')
        return ResponseType('Ei kirjoittajaa tai toimittajaa',
                            HttpResponseCode.BAD_REQUEST.value)

    if not (has_contribution_role(data['contributions'], 1) or
            has_contribution_role(data['contributions'], 3)):
        app.logger.error('WorkAdd: No author or editor.')
        return ResponseType('Ei kirjoittajaa tai toimittajaa',
                            HttpResponseCode.BAD_REQUEST.value)

    # Validate links and genres before anything is saved: the work and its
    # first edition are committed before these are added, so a bad link
    # used to answer 400 and leave a half-created work behind.
    if any('link' not in link for link in data.get('links') or []):
        app.logger.error('WorkAdd: Link missing link.')
        return ResponseType('Linkin tiedot puutteelliset',
                            HttpResponseCode.BAD_REQUEST.value)
    if any('id' not in genre for genre in data.get('genres') or []):
        app.logger.error('WorkAdd: Genre missing id.')
        return ResponseType('Genren tiedot puutteelliset',
                            HttpResponseCode.BAD_REQUEST.value)

    work.title = data['title']
    if 'subtitle' in data:
        work.subtitle = data['subtitle']
    else:
        work.subtitle = work.title

    if 'orig_title' in data:
        work.orig_title = data['orig_title']
    else:
        work.orig_title = ''

    if 'pubyear' in data:
        work.pubyear = check_int(data['pubyear'])
    else:
        work.pubyear = None

    if 'bookseriesnum' in data:
        work.bookseriesnum = data['bookseriesnum']
    else:
        work.bookseriesnum = ''
    if 'bookseries' in data:
        result = _set_bookseries(session, work, data, None)
        if result:
            return result
    if 'bookseriesorder' in data:
        work.bookseriesorder = check_int(data['bookseriesorder'])
    else:
        work.bookseriesorder = None

    if 'language' in data:
        result = set_language(session, work, data, None)
        if result:
            return result
    # Work type is required and defaults to 1 (book)
    work.type = 1
    if 'work_type' in data:
        result = _set_work_type(work, data, None)

    if 'description' in data:
        result = _set_description(work, data, None)
        if result:
            return result
    if 'descr_attr' in data:
        work.descr_attr = data['descr_attr']
    if 'misc' in data:
        work.misc = data['misc']
    if 'imported_string' in data:
        work.imported_string = data['imported_string']

    try:
        session.add(work)
        session.commit()
    except SQLAlchemyError as exp:
        app.logger.error('Exception in WorkAdd: ' + str(exp))
        return ResponseType(f'WorkAdd: Tietokantavirhe teoksessa. \
                             work_id={work.id}',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    # Add first edition (requires work id)
    new_edition = create_first_edition(work)
    try:
        session.add(new_edition)
        session.commit()
    except SQLAlchemyError as exp:
        app.logger.error('Exception in WorkAdd: ' + str(exp))
        return ResponseType(f'WorkAdd: Tietokantavirhe painoksessa. \
                            work_id={work.id}',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    # Add contributors (requires work id)
    update_work_contributors(session, work.id, data['contributions'])

    # Add tags (requires work id)
    if 'tags' in data:
        result = _set_tags(session, work, data['tags'], None)
        if result:
            return result

    # Add links (requires work id)
    if 'links' in data:
        for link in data['links']:
            if 'link' not in link:
                app.logger.error('WorkAdd: Link missing link.')
                return ResponseType('Linkin tiedot puutteelliset',
                                    HttpResponseCode.BAD_REQUEST.value)
            if link['link'] != '' and link['link'] is not None:
                # Description is not a required field
                if 'description' in link:
                    description = link['description']
                else:
                    description = None
                if 'link' in link:
                    new_link = WorkLink(work_id=work.id, link=link['link'],
                                        description=description)
                    session.add(new_link)

    # Add genres (requires work id)
    if 'genres' in data:
        for genre in data['genres']:
            is_ok = checkGenreField(session, genre)
            if not is_ok:
                app.logger.error('WorkAdd: Genre missing id.')
                return ResponseType(
                    'Genren tiedot puutteelliset',
                    HttpResponseCode.INTERNAL_SERVER_ERROR.value)
            new_genre = WorkGenre(work_id=work.id, genre_id=genre['id'])
            session.add(new_genre)

    try:
        session.commit()
    except SQLAlchemyError as exp:
        app.logger.error('Exception in WorkAdd: ' + str(exp))
        return ResponseType(f'WorkAdd: Tietokantavirhe asiasanoissa, linkeissä\
                            tai genreissä. work_id={work.id}',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    # Update author string
    try:
        author_str = work.update_author_str()
        work.author_str = author_str
        session.commit()
    except SQLAlchemyError as exp:
        app.logger.error('Exception in WorkAdd: ' + str(exp))
        return ResponseType(f'WorkAdd: Tietokantavirhe tekijänimissä. \
                            work_id={work.id}',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    log_changes(session, obj=work, action='Uusi')
    log_changes(session, obj=new_edition, action='Uusi')
    session.commit()
    return ResponseType(str(work.id), HttpResponseCode.CREATED.value)


# This is a simple function, splitting it to fit standards would make no sense.
# pylint: disable-next=too-many-locals,too-many-branches,too-many-statements,too-many-return-statements # noqa: E501
def work_update(
        params: Any) -> ResponseType:
    """
    Updates the work information based on the given parameters.

    Parameters:
    - params (Any): The parameters for the update.

    Returns:
    - ResponseType: The response type object indicating the status of the
    update.
    """
    retval = ResponseType('OK', HttpResponseCode.OK.value)
    session = new_session()
    old_values = {}
    work: Any = None
    data = params['data']
    work_id = check_int(data['id'])

    work = session.query(Work).filter(Work.id == work_id).first()
    if not work:
        app.logger.error(f'WorkSave: Work not found. Id = {work_id}.')
        return ResponseType('Teosta ei löydy',
                            HttpResponseCode.NOT_FOUND.value)

    if 'title' in data:
        if str_differ(data['title'], work.title):
            if len(data['title']) == 0:
                app.logger.error(f'WorkSave: Empty title. Id = {work_id}.')
                return ResponseType('Tyhjä nimi',
                                    HttpResponseCode.BAD_REQUEST.value)
            old_values['Nimeke'] = work.title
            work.title = data['title']

    if 'subtitle' in data:
        if str_differ(data['subtitle'], work.subtitle):
            old_values['Alaotsikko'] = work.subtitle
            work.subtitle = data['subtitle']

    if 'orig_title' in data:
        if str_differ(data['orig_title'], work.orig_title):
            old_values['Alkukielinen nimi'] = work.orig_title
            work.orig_title = data['orig_title']

    if 'pubyear' in data:
        if data['pubyear'] != work.pubyear:
            old_values['Julkaisuvuosi'] = work.pubyear
            work.pubyear = check_int(data['pubyear'])

    if 'bookseriesnum' in data:
        if data['bookseriesnum'] != work.bookseriesnum:
            old_values['Kirjasarjan numero'] = work.bookseriesnum
            work.bookseriesnum = data['bookseriesnum']

    if 'bookseriesorder' in data:
        if data['bookseriesorder'] != work.bookseriesorder:
            old_values['Kirjasarjan järjestys'] = work.bookseriesorder
            work.bookseriesorder = check_int(data['bookseriesorder'])

    if 'misc' in data:
        if str_differ(data['misc'], work.misc):
            old_values['Muuta'] = work.misc
            work.misc = data['misc']

    if 'description' in data:
        result = _set_description(work, data, old_values)
        if result:
            return result

    if 'descr_attr' in data:
        if str_differ(data['descr_attr'], work.descr_attr):
            old_values['Kuvauksen lähde'] = work.descr_attr
            work.descr_attr = data['descr_attr']

    if 'imported_string' in data:
        if str_differ(data['imported_string'], work.imported_string):
            old_values['Lähde'] = work.imported_string
            work.imported_string = data['imported_string']

    # Language
    if 'language' in data:
        result = set_language(session, work, data, old_values)
        if result:
            return result

    # Bookseries
    if 'bookseries' in data:
        result = _set_bookseries(session, work, data, old_values)
        if result:
            return result

    # Worktype
    if 'work_type' in data:
        result = _set_work_type(work, data, old_values)
        if result:
            return result

    # Contributors
    if 'contributions' in data:
        if contributors_have_changed(work.contributions,
                                     data['contributions']):
            old_values['Tekijät'] = get_contributors_string(
                work.contributions, ContributorTarget.WORK)
            update_work_contributors(session, work.id, data['contributions'])

    # Genres
    if 'genres' in data:
        if genresHaveChanged(work.genres, data['genres']):
            existing_genres = session.query(WorkGenre)\
                .filter(WorkGenre.work_id == work_id)\
                .all()
            (to_add, to_remove) = get_join_changes(
                [x.genre_id for x in existing_genres],
                [x['id'] for x in data['genres']])
            if len(existing_genres) > 0:
                for genre in existing_genres:
                    session.delete(genre)
            for genre in data['genres']:
                sg = WorkGenre(genre_id=genre['id'], work_id=work.id)
                session.add(sg)
            old_genres = session.query(Genre.name)\
                .filter(Genre.id.in_([x.genre_id for x in existing_genres]))\
                .all()
            # to_add = session.query(Genre.name)\
            #     .filter(Genre.id.in_(to_add))\
            #     .all()
            old_values['Genret'] = ','.join([str(x[0]) for x in old_genres])
            # if (len(to_add) > 0 and len(to_remove) > 0):
            #     old_values['Genret'] += '\n'
            # old_values['Genret'] += ' +' + ','.join([str(x[0]) for x in
            # to_remove])

    # Tags
    if 'tags' in data:
        result = _set_tags(session, work, data['tags'], old_values)
        if result:
            return result

    # Links
    if 'links' in data:
        new_links = [x for x in data['links'] if x['link'] != '']
        if links_have_changed(work.links, new_links):
            existing_links = session.query(WorkLink)\
                .filter(WorkLink.work_id == work_id)\
                .all()
            if len(existing_links) > 0:
                for link in existing_links:
                    session.delete(link)
            for link in new_links:
                if 'link' not in link:
                    app.logger.error('work_update: Link missing address.')
                    return ResponseType('work_update: Linkin tiedot \
                                        puutteelliset', 400)
                sl = WorkLink(work_id=work.id, link=link['link'],
                              description=link['description'])
                session.add(sl)
            old_values['Linkit'] = links_old_value(existing_links)

    # Awards

    if len(old_values) == 0:
        # Nothing has changed.
        return retval

    log_changes(session=session, obj=work, action='Päivitys',
                old_values=old_values)

    try:
        session.add(work)
    except SQLAlchemyError as exp:
        session.rollback()
        app.logger.error('Exception in WorkSave(): ' + str(exp))
        return ResponseType(f'WorkSave: Tietokantavirhe. id={work.id}',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    try:
        # Flush pending changes so WorkContributor rows are visible,
        # then expire only the relationship caches so
        # update_author_str() reloads them from DB while keeping the
        # scalar attribute changes (title etc.) intact.
        session.flush()
        session.expire(work, ['authors', 'contributions'])
        author_str = work.update_author_str()
        work.author_str = author_str
        session.commit()
    except SQLAlchemyError as exp:
        session.rollback()
        app.logger.error('Exception in WorkSave() commit: ' + str(exp))
        return ResponseType(f'WorkSave: Tietokantavirhe. id={work.id}',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    return retval


def worktype_get_all() -> ResponseType:
    """
    Retrieves all work types from the database and returns them as a response.

    Returns:
        ResponseType: The response object containing the result of the
        operation.
    """
    session = new_session()

    try:
        worktypes = session.query(WorkType).order_by(WorkType.id).all()
    except SQLAlchemyError as exp:
        app.logger.error('Exception in WorkTypeGetAll(): ' + str(exp))
        return ResponseType('WorkTypeGetAll: Tietokantavirhe',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    try:
        schema = WorkTypeBriefSchema(many=True)
        retval = schema.dump(worktypes)
    except exceptions.MarshmallowError as exp:
        app.logger.error('Exception in WorkTypeGetAll(): ' + str(exp))
        return ResponseType('WorkTypeGetAll: Serialisointivirhe',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    return ResponseType(retval, HttpResponseCode.OK.value)


def work_delete(work_id: int) -> ResponseType:
    """
    Deletes a work from the database and all related records.

    Args:
        id (int): The ID of the work to be deleted.

    Returns:
        ResponseType: The response indicating the success or failure of the
            deletion operation.
            - If the work is successfully deleted, returns a response with
              status code 200 and the message 'WorkDelete: Teos poistettu'.
            - If the work is not found, returns a response with status code
              404 and the message 'WorkDelete: Teosta ei löydy'.
            - If there is a database error while deleting the work or its
              related records, returns a response with status code 400 and the
              message 'WorkDelete: Tietokantavirhe'.
    """
    session = new_session()
    old_values = {}

    try:
        work = session.query(Work).filter(Work.id == work_id).first()
    except SQLAlchemyError as exp:
        app.logger.error('Exception in WorkDelete(): ' + str(exp))
        return ResponseType('WorkDelete: Tietokantavirhe',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    if work is None:
        app.logger.error('Exception in WorkDelete(): Work not found.')
        return ResponseType('WorkDelete: Teosta ei löydy',
                            HttpResponseCode.NOT_FOUND.value)

    # Delete everything related to the work
    try:
        editions = session.query(Edition)\
            .filter(Edition.work_id == work_id)\
            .all()
    except SQLAlchemyError as exp:
        app.logger.error(f'Exception in WorkDelete() deleting editions: {exp}')
        return ResponseType('WorkDelete: Tietokantavirhe',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)
    for edition in editions:
        success = delete_edition(session, edition.id)
        if not success:
            session.rollback()
            return ResponseType('WorkDelete: Tietokantavirhe',
                                HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    try:
        old_values['Nimi'] = work.title
        log_changes(session, obj=work, action='Poisto', old_values=old_values)
        session.query(WorkGenre).filter(WorkGenre.work_id == work_id).delete()
        session.query(WorkTag).filter(WorkTag.work_id == work_id).delete()
        session.query(WorkLink).filter(WorkLink.work_id == work_id).delete()
        session.query(WorkContributor)\
            .filter(WorkContributor.work_id == work_id).delete()
        session.query(WorkReview)\
            .filter(WorkReview.work_id == work_id).delete()
        session.query(UserWork).filter(UserWork.work_id == work_id).delete()
        session.query(Awarded).filter(Awarded.work_id == work_id).delete()
        session.query(AntikvaariWorkProduct)\
            .filter(AntikvaariWorkProduct.work_id == work_id).delete()
        session.query(Omnibus).filter(
            or_(Omnibus.work_id == work_id,
                Omnibus.omnibus_id == work_id)
        ).delete()
        session.query(Work).filter(Work.id == work_id).delete()
    except SQLAlchemyError as exp:
        session.rollback()
        app.logger.error(f'Exception in WorkDelete() deleting work: {exp}')
        return ResponseType('WorkDelete: Tietokantavirhe',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    try:
        session.commit()
    except SQLAlchemyError as exp:
        session.rollback()
        app.logger.error(f'Exception in WorkDelete() commit: {exp}')
        return ResponseType('WorkDelete: Tietokantavirhe',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    return ResponseType('WorkDelete: Teos poistettu',
                        HttpResponseCode.OK.value)


def get_work_shorts(work_id: int) -> ResponseType:
    """
    Retrieves the short stories associated with a work.

    Uses the first edition (editionnum=1, version=1 or null) as
    the canonical source via EditionShortStory.

    Args:
        work_id (int): The ID of the work.

    Returns:
        ResponseType: The response containing the serialized shorts.
    """
    session = new_session()
    try:
        first_edition = session.query(Edition)\
            .filter(Edition.work_id == work_id)\
            .filter(Edition.editionnum == 1)\
            .filter(or_(Edition.version == 1,
                        Edition.version.is_(None)))\
            .first()
        if not first_edition:
            return ResponseType([], HttpResponseCode.OK.value)
        shorts = session.query(ShortStory)\
            .join(EditionShortStory,
                  EditionShortStory.shortstory_id == ShortStory.id)\
            .filter(
                EditionShortStory.edition_id == first_edition.id)\
            .order_by(EditionShortStory.order_num)\
            .all()
    except SQLAlchemyError as exp:
        app.logger.error(f'get_work_shorts: {exp}')
        return ResponseType('WorkShorts: Tietokantavirhe',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)
    schema = ShortBriefSchema(many=True)
    retval = schema.dump(shorts)
    return ResponseType(retval, HttpResponseCode.OK.value)


def save_work_shorts(params: Any) -> ResponseType:
    """
    Saves short stories to a work.

    Replaces the short story list for ALL editions of the work in
    EditionShortStory. Contributors in StoryContributor are not
    affected. Old Part rows with shortstory_id are deleted as cleanup.

    Args:
        params (Any): A dictionary containing:
            - 'work_id': The ID of the work.
            - 'shorts': A list of short story IDs to associate.

    Returns:
        ResponseType: The response indicating the success of the
                      operation.
    """
    session = new_session()

    work_id = params['work_id']
    new_shorts_list = params['shorts']

    # Find all edition IDs for this work
    try:
        work_edition_ids = [
            row[0] for row in
            session.query(Edition.id)
            .filter(Edition.work_id == work_id)
            .all()
        ]
    except SQLAlchemyError as exp:
        app.logger.error(
            f'save_work_shorts() editions: {work_id} {exp}')
        return ResponseType(f'Tietokantavirhe: {exp}',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    try:
        # The list before the change, from the work's first edition.
        old_ids = [row[0] for row in
                   session.query(EditionShortStory.shortstory_id)
                   .filter(EditionShortStory.edition_id.in_(
                       work_edition_ids[:1]))
                   .order_by(EditionShortStory.order_num).all()]
        # Full replacement: delete all EditionShortStory for all
        # editions of this work, then re-add the new list
        if work_edition_ids:
            session.query(EditionShortStory)\
                .filter(EditionShortStory.edition_id.in_(
                    work_edition_ids))\
                .delete(synchronize_session='fetch')

    except SQLAlchemyError as exp:
        session.rollback()
        app.logger.error(
            f'save_work_shorts() delete: {work_id} {exp}')
        return ResponseType(f'Tietokantavirhe: {exp}',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    # Add new shorts to all editions
    try:
        for order_num, short_id in enumerate(new_shorts_list, 1):
            for edition_id in work_edition_ids:
                ess = EditionShortStory(
                    edition_id=edition_id,
                    shortstory_id=short_id,
                    order_num=order_num)
                session.add(ess)
        work = session.query(Work).filter(Work.id == work_id).first()
        if work:
            log_list_change(session, work, 'Novellit', old_ids,
                            new_shorts_list, ShortStory,
                            name_field='title')
        session.commit()
    except SQLAlchemyError as exp:
        session.rollback()
        app.logger.error(
            f'save_work_shorts() insert: {work_id} {exp}')
        return ResponseType(f'Tietokantavirhe: {exp}',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    return ResponseType('OK', HttpResponseCode.OK.value)


def get_latest_works(count: int) -> ResponseType:
    """
    Returns the latest works.

    Args:
        count (number): The number of works to return.

    Returns:
        ResponseType: The response containing the list of works.
    """
    session = new_session()
    # Batch-load everything WorkBriefSchema touches so serializing doesn't
    # issue a lazy-load query per relationship per row (same fix as the
    # eager-load options in impl_stats.py's work-filtering query).
    works = (
        session.query(Work)
        .options(
            selectinload(Work.contributions).selectinload(
                WorkContributor.person
            ),
            selectinload(Work.contributions).selectinload(
                WorkContributor.real_person
            ),
            selectinload(Work.contributions).selectinload(
                WorkContributor.role
            ),
            selectinload(Work.editions).selectinload(Edition.editors),
            selectinload(Work.editions).selectinload(Edition.translators),
            selectinload(Work.editions)
            .selectinload(Edition.contributions)
            .selectinload(EditionContributor.person),
            selectinload(Work.editions)
            .selectinload(Edition.contributions)
            .selectinload(EditionContributor.real_person),
            selectinload(Work.editions)
            .selectinload(Edition.contributions)
            .selectinload(EditionContributor.role),
            selectinload(Work.editions).selectinload(Edition.images),
            selectinload(Work.editions).selectinload(Edition.publisher),
            selectinload(Work.editions).selectinload(Edition.owners),
            selectinload(Work.editions).selectinload(Edition.wishlisted),
            selectinload(Work.genres),
            selectinload(Work.bookseries),
            selectinload(Work.tags),
            selectinload(Work.language_name),
        )
        .order_by(Work.id.desc())
        .limit(count)
        .all()
    )
    try:
        schema = WorkBriefSchema(many=True)
        retval = schema.dump(works)
    except exceptions.MarshmallowError as exp:
        app.logger.error(f'Exception in get_latest_works(): {exp}')
        return ResponseType('get_latest_works: Skeemavirhe',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    return ResponseType(retval, HttpResponseCode.OK.value)


def get_random_incomplete_works(params: Dict[str, Any]) -> ResponseType:
    """
    Get random works that are missing specified data fields.

    Args:
        params (dict): Parameters containing:
            - count (int, optional): Number of works to return
                                     (1-100, default: 1)
            - missing_fields (list, optional): Fields to check for missing data

    Returns:
        ResponseType: Response containing random incomplete works or error
                      message.
    """
    session = new_session()
    try:
        # Validate and extract parameters
        count = params.get('count', 1)
        missing_fields = params.get('missing_fields', [])

        # Validate count
        if not isinstance(count, int) or count < 1 or count > 100:
            return ResponseType("Invalid count: must be between 1 and 100",
                                HttpResponseCode.BAD_REQUEST.value)

        # Validate missing_fields
        valid_work_fields = {'description', 'links', 'tags', 'genres',
                             'language', 'stories', 'kirjasampo_tags',
                             'kirjasampo_link', 'adaptation_link'}
        valid_edition_fields = {'page_count', 'size', 'binding', 'image'}
        valid_fields = valid_work_fields | valid_edition_fields

        if missing_fields and not isinstance(missing_fields, list):
            return ResponseType("missing_fields must be an array",
                                HttpResponseCode.BAD_REQUEST.value)

        invalid_fields = set(missing_fields) - valid_fields
        if invalid_fields:
            return ResponseType(f"Invalid fields: {list(invalid_fields)}. "
                                f"Valid fields: {sorted(valid_fields)}",
                                HttpResponseCode.BAD_REQUEST.value)

        # Build the WHERE conditions
        conditions = []
        query_params: Dict[str, Any] = {}

        # Work-level conditions
        work_fields = set(missing_fields) & valid_work_fields
        for field in work_fields:
            if field == 'description':
                conditions.append(
                    "(w.description IS NULL OR w.description = '')")
            elif field == 'links':
                conditions.append("wl.work_id IS NULL")
            elif field == 'tags':
                conditions.append("wt.work_id IS NULL")
            elif field == 'genres':
                conditions.append("wg.work_id IS NULL")
            elif field == 'language':
                conditions.append("w.language IS NULL")
            elif field == 'stories':
                # Check if collection (type 2) is missing short stories
                conditions.append("""(w.type = 2 AND NOT EXISTS (
                    SELECT 1 FROM work_shortstory ws
                    WHERE ws.work_id = w.id
                ))""")
            elif field == 'kirjasampo_tags':
                # Has a Kirjasampo link but tags were never imported from
                # it; a Kokoomateos shows its parts' tags, so it's left out
                conditions.append(f"""(
                    w.type IS DISTINCT FROM {int(OMNIBUS_TYPE)}
                    AND w.kirjasampo_imported IS NULL AND EXISTS (
                        SELECT 1 FROM worklink wl2
                        WHERE wl2.work_id = w.id
                        AND wl2.link LIKE '%kirjasampo.fi%'
                    ))""")
            elif field == 'kirjasampo_link':
                # No Kirjasampo link, not marked missing from it, and no
                # Kokoomateos (it shows its parts' tags)
                conditions.append(f"""(
                    w.type IS DISTINCT FROM {int(OMNIBUS_TYPE)}
                    AND NOT EXISTS (
                        SELECT 1 FROM worklink wl3
                        WHERE wl3.work_id = w.id
                        AND wl3.link LIKE '%kirjasampo.fi%'
                    ) AND NOT EXISTS (
                        SELECT 1 FROM worktag wt3
                        WHERE wt3.work_id = w.id
                        AND wt3.tag_id = {int(KIRJASAMPO_MISSING_TAG_ID)}
                    ))""")

            elif field == 'adaptation_link':
                # Sovitukset: tagged elokuva / tv-sarja but no TMDb, IMDb or
                # Wikidata link, or Wikipedia article stored as a film or
                # series, to read the adaptation from; neither on the work
                # nor on its book series or a series above it, whose
                # adaptation shows on the work's page
                tag_ids = ', '.join(str(int(t)) for t in ADAPTATION_TAGS)
                query_params['wikipedia_links'] = stored_wikipedia_links(
                    session)

                def adaptation(link: str) -> str:
                    return f"""({link} ILIKE '%themoviedb.org/%'
                             OR {link} ILIKE '%imdb.com/%'
                             OR {link} ILIKE '%wikidata.org/%'
                             OR {link} = ANY(
                                 CAST(:wikipedia_links AS text[])))"""
                conditions.append(f"""(
                    EXISTS (
                        SELECT 1 FROM worktag wt4
                        WHERE wt4.work_id = w.id AND wt4.tag_id IN ({tag_ids})
                    ) AND NOT EXISTS (
                        SELECT 1 FROM worklink wl4
                        WHERE wl4.work_id = w.id
                        AND {adaptation('wl4.link')}
                    ) AND NOT EXISTS (
                        WITH RECURSIVE chain(id) AS (
                            SELECT w.bookseries_id
                            WHERE w.bookseries_id IS NOT NULL
                            UNION SELECT bs4.parent_id FROM bookseries bs4
                            JOIN chain ON bs4.id = chain.id
                            WHERE bs4.parent_id IS NOT NULL
                        )
                        SELECT 1 FROM chain
                        JOIN bookserieslink bl4
                        ON bl4.bookseries_id = chain.id
                        WHERE {adaptation('bl4.link')}
                    ))""")

        # Edition-level conditions (except image which needs special handling)
        edition_fields = set(missing_fields) & valid_edition_fields
        edition_conditions = []

        # Handle image field separately
        if 'image' in edition_fields:
            # Check if work has NO images for ANY editions
            conditions.append("""NOT EXISTS (
                SELECT 1 FROM edition e2
                JOIN editionimage ei ON e2.id = ei.edition_id
                WHERE e2.work_id = w.id
            )""")
            # Remove from edition_fields to avoid duplicate processing
            edition_fields.remove('image')

        # Handle other edition fields
        for field in edition_fields:
            if field == 'page_count':
                edition_conditions.append("e2.pages IS NULL")
            elif field == 'size':
                edition_conditions.append("(e2.size IS NULL OR e2.size = 0)")
            elif field == 'binding':
                # Binding type 1 is "Ei tietoa/muu", the default for a new
                # edition, so it counts as missing.
                edition_conditions.append(
                    "(e2.binding_id IS NULL OR e2.binding_id IN (0, 1))")

        # Build the query
        if not missing_fields:
            # No filters specified — total is all works
            total_count = session.execute(
                text("SELECT COUNT(*) FROM work")).scalar() or 0

            query = """
            SELECT w.id
            FROM work w
            ORDER BY RANDOM()
            LIMIT :count
            """
            work_ids = session.execute(
                text(query), {'count': count}).fetchall()
        else:
            # Build query with conditions
            joins = []
            if 'links' in work_fields:
                joins.append("LEFT JOIN worklink wl ON w.id = wl.work_id")
            if 'tags' in work_fields:
                joins.append("LEFT JOIN worktag wt ON w.id = wt.work_id")
            if 'genres' in work_fields:
                joins.append("LEFT JOIN workgenre wg ON w.id = wg.work_id")

            if edition_conditions:
                # For edition conditions, we want works where ANY edition is
                # missing data
                edition_subquery = f"""
                w.id IN (
                    SELECT DISTINCT e2.work_id
                    FROM edition e2
                    WHERE e2.work_id = w.id
                    AND ({' OR '.join(edition_conditions)})
                )
                """
                conditions.append(edition_subquery)

            join_clause = ' '.join(joins) if joins else ''
            where_clause = ' AND '.join(conditions) if conditions else '1=1'

            count_query = f"""
            SELECT COUNT(DISTINCT w.id)
            FROM work w
            {join_clause}
            WHERE {where_clause}
            """
            total_count = session.execute(
                text(count_query), query_params).scalar() or 0

            query = f"""
            SELECT w.id
            FROM work w
            {join_clause}
            WHERE {where_clause}
            ORDER BY RANDOM()
            LIMIT :count
            """

            work_ids = session.execute(
                text(query), {'count': count, **query_params}).fetchall()

        if not work_ids:
            return ResponseType("No works found matching the criteria",
                                HttpResponseCode.NOT_FOUND.value)

        # Get full work objects
        works = []
        for work_id_tuple in work_ids:
            work_id = work_id_tuple[0]
            work_response = get_work(work_id)
            if work_response.status == HttpResponseCode.OK.value:
                works.append(work_response.response)

        if not works:
            return ResponseType("No works could be retrieved",
                                HttpResponseCode.NOT_FOUND.value)

        return ResponseType({'works': works, 'total': total_count},
                            HttpResponseCode.OK.value)

    except Exception as e:
        app.logger.error(f'get_random_incomplete_works: Database error: {e}')
        return ResponseType("Database error occurred",
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)


def get_omnibus(omnibus_id: int) -> ResponseType:
    """
    Retrieves the omnibus edition containing multiple works.

    Args:
        omnibus_id (int): The ID of the omnibus edition.

    Returns:
        ResponseType: The response object containing the omnibus edition
                      details.
    """
    session = new_session()
    try:
        omnibus_parts = session.query(Omnibus)\
            .filter(Omnibus.omnibus_id == omnibus_id)\
            .order_by(Omnibus.order_num)\
            .distinct()\
            .all()
    except SQLAlchemyError as exp:
        app.logger.error(exp)
        return ResponseType('get_omnibus: Tietokantavirhe',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    try:
        schema = OmnibusSchema(many=True)
        retval = schema.dump(omnibus_parts)
    except exceptions.MarshmallowError as exp:
        app.logger.error(f'Exception in get_omnibus(): {str(exp)}')
        return ResponseType('get_omnibus: Serialisointivirhe',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    return ResponseType(retval, HttpResponseCode.OK.value)


def save_omnibus(params: Any) -> ResponseType:
    """
    Saves an omnibus edition containing multiple works.

    Args:
        params (Any): A dictionary containing the parameters for saving the
                      omnibus edition.

    Returns:
        ResponseType: The response object indicating the success or failure of
                      the operation.
    """
    session = new_session()
    data = params

    if 'omnibus' not in data:
        return ResponseType('Puuttuva kokoomateos',
                            HttpResponseCode.BAD_REQUEST.value)
    if 'works' not in data:
        return ResponseType('Teokset puuttuvat',
                            HttpResponseCode.BAD_REQUEST.value)

    omnibus_id = check_int(data['omnibus'])
    if not omnibus_id or omnibus_id <= 0:
        return ResponseType('Virheellinen kokoomateos',
                            HttpResponseCode.BAD_REQUEST.value)
    work_ids = [{'id': check_int(x['id']),
                 'explanation': x.get('explanation') or None}
                for x in data['works']]
    if omnibus_id in [x['id'] for x in work_ids]:
        return ResponseType('Kokoomateos ei voi sisältää itseään',
                            HttpResponseCode.BAD_REQUEST.value)
    # if len(work_ids) == 0:
    #     return ResponseType('Teoksia ei ole valittu',
    #                         HttpResponseCode.BAD_REQUEST.value)
    if len(work_ids) > 50:
        return ResponseType('Enintään 50 teosta kerrallaan',
                            HttpResponseCode.BAD_REQUEST.value)
    for wid in work_ids:
        if not wid or wid['id'] <= 0:
            return ResponseType('Virheellinen teos',
                                HttpResponseCode.BAD_REQUEST.value)
    try:
        old_ids = [x[0] for x in session.query(Omnibus.work_id)
                   .filter(Omnibus.omnibus_id == omnibus_id)
                   .order_by(Omnibus.order_num).all()]
        # Start by removing existing omnibus parts
        session.query(Omnibus)\
            .filter(Omnibus.omnibus_id == omnibus_id).delete()
        for idx, wid in enumerate(work_ids):
            ob = Omnibus(omnibus_id=omnibus_id,
                         work_id=wid['id'],
                         explanation=wid.get('explanation') or None,
                         order_num=idx+1)
            session.add(ob)
        omnibus = session.query(Work).filter(Work.id == omnibus_id).first()
        if omnibus:
            log_list_change(session, omnibus, 'Kokoomateos', old_ids,
                            [x['id'] for x in work_ids], Work,
                            name_field='title')
        session.commit()
    except SQLAlchemyError as exp:
        session.rollback()
        app.logger.error({exp})
        return ResponseType('save_omnibus: Tietokantavirhe',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    return ResponseType('OK', HttpResponseCode.OK.value)


def work_read_list(userid: int) -> ResponseType:
    """
    List the works a user has marked as read, with their opinion.

    Returns a plain list of dicts (work_id, opinion, description, title,
    author_str, pubyear). The frontend uses it both for a "read works"
    listing and to build a client-side set of read work ids.
    """
    session = new_session()
    retval = []
    try:
        rows = session.query(UserWork, Work)\
            .join(Work, Work.id == UserWork.work_id)\
            .filter(UserWork.user_id == userid)\
            .order_by(Work.author_str, Work.title)\
            .all()
    except SQLAlchemyError as exp:
        app.logger.error(f"work_read_list: {str(exp)}")
        return ResponseType("work_read_list: Tietokantavirhe.",
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    for userwork, work in rows:
        retval.append({'work_id': work.id,
                       'opinion': userwork.opinion,
                       'description': userwork.description,
                       'title': work.title,
                       'author_str': work.author_str,
                       'pubyear': work.pubyear})

    return ResponseType(retval, HttpResponseCode.OK.value)


def work_read_set(params: dict) -> ResponseType:
    """
    Mark a work read for a user, or update the opinion if already read.

    Expected params: work_id, user_id and an optional opinion (-1 = didn't
    like, 0 = it was ok, 1 = liked; null/omitted = read with no opinion).
    An optional description sets the user's note; when it is omitted the
    note is kept, so changing the opinion does not erase it.
    """
    try:
        workid = check_int(params.get("work_id"))
        userid = check_int(params.get("user_id"))
    except (ValueError, TypeError):
        return ResponseType("Invalid parameters.",
                            HttpResponseCode.BAD_REQUEST.value)
    if not workid or not userid:
        return ResponseType("Invalid parameters.",
                            HttpResponseCode.BAD_REQUEST.value)

    opinion = params.get("opinion")
    if opinion is not None:
        try:
            opinion = check_int(opinion, negative_values=True)
        except (ValueError, TypeError):
            return ResponseType("Invalid parameters.",
                                HttpResponseCode.BAD_REQUEST.value)
        if opinion not in (-1, 0, 1):
            return ResponseType("Invalid parameters.",
                                HttpResponseCode.BAD_REQUEST.value)

    has_description = "description" in params
    description = params.get("description")
    if description is not None:
        if not isinstance(description, str):
            return ResponseType("Invalid parameters.",
                                HttpResponseCode.BAD_REQUEST.value)
        description = description.strip()[:500] or None

    session = new_session()
    try:
        userwork = session.query(UserWork)\
            .filter(UserWork.work_id == workid)\
            .filter(UserWork.user_id == userid)\
            .first()
        if not userwork:
            userwork = UserWork(work_id=workid, user_id=userid)
            session.add(userwork)
        userwork.opinion = opinion
        if has_description:
            userwork.description = description
        session.commit()
    except SQLAlchemyError as exp:
        session.rollback()
        app.logger.error(f"work_read_set: {str(exp)}")
        return ResponseType("work_read_set: Tietokantavirhe.",
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    return ResponseType(None, HttpResponseCode.OK.value)


def work_read_remove(workid: int, userid: int) -> ResponseType:
    """
    Unmark a work as read for a user.
    """
    session = new_session()
    try:
        userwork = session.query(UserWork)\
            .filter(UserWork.work_id == workid)\
            .filter(UserWork.user_id == userid)\
            .first()
        if userwork:
            session.delete(userwork)
            session.commit()
    except SQLAlchemyError as exp:
        session.rollback()
        app.logger.error(f"work_read_remove: {str(exp)}")
        return ResponseType("work_read_remove: Tietokantavirhe.",
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    return ResponseType(None, HttpResponseCode.OK.value)
