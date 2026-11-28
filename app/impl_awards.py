"""
Module for award-related functions.
"""
from typing import Any

from sqlalchemy import func
from sqlalchemy.exc import SQLAlchemyError
from marshmallow import exceptions

from app.route_helpers import new_session
from app.impl import ResponseType, check_int
from app.impl_links import links_have_changed
from app.impl_logs import log_changes
from app.model import (AwardBriefSchema, AwardCategorySchema,
                       AwardSchema, AwardedSchema)
from app.orm_decl import (Award, AwardCategories, AwardCategory, AwardLink,
                          Awarded, Person, ShortStory, StoryContributor,
                          WorkContributor, Work)
from app.types import HttpResponseCode

from app import app


def list_awards() -> ResponseType:
    """
    List all awards.

    Returns:
      list: A list of Award objects.
    """
    session = new_session()
    try:
        awards = session.query(Award).order_by(Award.name).all()
    except SQLAlchemyError as exp:
        app.logger.error(f'Db error: {exp}.')
        return ResponseType(f'list_awards tietokantavirhe: {exp}.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)
    try:
        schema = AwardBriefSchema(many=True)
        awards = schema.dump(awards)
    except exceptions.MarshmallowError as exp:
        app.logger.error(f'Schema error: {exp}.')
        return ResponseType(f'list_awards skeemavirhe: {exp}.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    # The new list page shows each award's winners and years (awards.md).
    try:
        counts = {r[0]: r[1:] for r in session.query(
            Awarded.award_id, func.count(Awarded.id), func.min(Awarded.year),
            func.max(Awarded.year)).group_by(Awarded.award_id).all()}
    except SQLAlchemyError as exp:
        app.logger.error(f'Db error: {exp}.')
        return ResponseType(f'list_awards tietokantavirhe: {exp}.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)
    for award in awards:
        n, first, last = counts.get(award['id'], (0, None, None))
        award['winner_count'] = n
        award['first_year'] = first
        award['last_year'] = last

    return ResponseType(awards, HttpResponseCode.OK.value)


def get_award(award_id: int) -> ResponseType:
    """
    Get an award.

    Args:
      award_id (int): The ID of the award to retrieve.

    Returns:
      Award: The retrieved award object.
    """
    session = new_session()

    try:
        award = session.query(Award).filter(Award.id == award_id).first()
    except SQLAlchemyError as exp:
        app.logger.error(f'Db error: {exp}.')
        return ResponseType(
            f'Tietokantavirhe. id={award_id}: {exp}.',
            HttpResponseCode.INTERNAL_SERVER_ERROR.value)
    if award is None:
        return ResponseType(f'get_award: Palkintoa ei löydy. id={award_id}',
                            HttpResponseCode.NOT_FOUND.value)
    try:
        schema = AwardSchema()
        retval = schema.dump(award)
    except exceptions.MarshmallowError as exp:
        app.logger.error(f'Schema error: {exp}.')
        return ResponseType(f'get_award: Skeemavirhe. {exp}.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    # Whether this award can import winners. sfadb is the active source
    # (ISFDB blocks datacenter IPs) and is tried first; a Wikipedia
    # wikitable (WIKIPEDIA_AWARD_SOURCES) is the fallback for awards sfadb
    # doesn't track at all (domestic Finnish awards, the Nobel Prize in
    # Literature) - see preview_import's own dispatch, which this mirrors.
    from app.impl_award_import import (SFADB_AWARD_SLUGS,
                                       SFADB_PERSON_AWARD_SLUGS,
                                       WIKIPEDIA_AWARD_SOURCES,
                                       get_import_source_info)
    retval['has_import_source'] = (award.name in SFADB_AWARD_SLUGS
                                   or award.name in SFADB_PERSON_AWARD_SLUGS
                                   or award.name in WIKIPEDIA_AWARD_SOURCES)
    retval['import_source'] = get_import_source_info(award.name)

    return ResponseType(retval, HttpResponseCode.OK)


def get_awards_by_filter(filter: str) -> ResponseType:
    """
    Get all awards that match a given filter.

    Args:
        filter (str): The filter to apply to the awards.

    Returns:
        ResponseType: The list of awards that match the given filter.
    """
    session = new_session()

    try:
        awards = session.query(Award)\
            .filter(Award.name.ilike(f'%{filter}%'))\
            .order_by(Award.name)\
            .all()
    except SQLAlchemyError as exp:
        app.logger.error(f'Db error: {exp}.')
        return ResponseType(f'get_awards_by_filter: Tietokantavirhe. {exp}.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    try:
        schema = AwardBriefSchema(many=True)
        retval = schema.dump(awards)
    except exceptions.MarshmallowError as exp:
        app.logger.error(f'Schema error: {exp}.')
        return ResponseType(f'get_awards_by_filter: Skeemavirhe. {exp}.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    return ResponseType(retval, HttpResponseCode.OK.value)


def get_awards_for_work(work_id: int) -> ResponseType:
    """
    Get the awards for a specific work.

    Args:
        work_id (int): The ID of the work.

    Returns:
        ResponseType: The list of awards for the work.
    """
    session = new_session()

    try:
        awards = session.query(Awarded)\
            .filter(Awarded.work_id == work_id)\
            .order_by(Awarded.year)\
            .all()
    except SQLAlchemyError as exp:
        app.logger.error(f'Db error: {exp}.')
        return ResponseType(f'get_awards_for_work: Tietokantavirhe. {exp}.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    try:
        schema = AwardedSchema(many=True)
        retval = schema.dump(awards)
    except exceptions.MarshmallowError as exp:
        app.logger.error(f'Schema error: {exp}.')
        return ResponseType(f'get_awards_for_work: Skeemavirhe. {exp}.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    return ResponseType(retval, HttpResponseCode.OK.value)


def get_person_awards(person_id: int) -> ResponseType:
    """
    Get the awards for a specific person.

    This also includes awards for works and shorts.

    Args:
        person_id (int): The ID of the person.

    Returns:
        ResponseType: The list of awards for the person.
    """
    session = new_session()

    try:
        person_awards = session.query(Awarded)\
            .filter(Awarded.person_id == person_id)\
            .order_by(Awarded.year)\
            .all()

        work_awards = session.query(Awarded)\
            .join(Work)\
            .filter(Awarded.work_id == Work.id)\
            .join(WorkContributor,
                  WorkContributor.work_id == Work.id)\
            .filter(WorkContributor.person_id == person_id)\
            .filter(WorkContributor.role_id == 1)\
            .distinct()\
            .order_by(Awarded.year)\
            .all()

        short_awards = session.query(Awarded)\
            .join(ShortStory,
                  Awarded.story_id == ShortStory.id)\
            .join(StoryContributor,
                  StoryContributor.shortstory_id == ShortStory.id)\
            .filter(StoryContributor.person_id == person_id)\
            .filter(StoryContributor.role_id == 1)\
            .distinct()\
            .order_by(Awarded.year)\
            .all()
    except SQLAlchemyError as exp:
        app.logger.error(f'Db error: {exp}.')
        return ResponseType(f'get_person_awards: Tietokantavirhe. {exp}.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    all_awards = person_awards + work_awards + short_awards

    try:
        schema = AwardedSchema(many=True)
        retval = schema.dump(all_awards)
    except exceptions.MarshmallowError as exp:
        app.logger.error(f'Schema error: {exp}.')
        return ResponseType(f'get_person_awards: Skeemavirhe. {exp}.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)
    return ResponseType(retval, HttpResponseCode.OK.value)


def get_awards_for_short(story_id: int) -> ResponseType:
    """
    Get the awards for a specific story.

    Args:
        story_id (int): The ID of the story.

    Returns:
        ResponseType: The list of awards for the story.
    """
    session = new_session()

    try:
        awards = session.query(Awarded)\
            .filter(Awarded.story_id == story_id)\
            .order_by(Awarded.year)\
            .all()
    except SQLAlchemyError as exp:
        app.logger.error(f'Db error: {exp}.')
        return ResponseType(f'get_story_awards: Tietokantavirhe. {exp}.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    try:
        schema = AwardedSchema(many=True)
        retval = schema.dump(awards)
    except exceptions.MarshmallowError as exp:
        app.logger.error('Schema error: {exp}.')
        return ResponseType(f'get_story_awards: Skeemavirhe. {exp}.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)
    return ResponseType(retval, HttpResponseCode.OK.value)


def get_categories_for_type(type: str) -> ResponseType:
    session = new_session()

    if type == 'person':
        type = 0
    elif type == 'work':
        type = 1
    elif type == 'story':
        type = 2
    else:
        app.logger.error('get_categories_for_type: Unknown award type: '
                         f'{type}.')
        return ResponseType('get_categories_for_type: Virheellinen '
                            f'palkintotyyppi: {type}.',
                            HttpResponseCode.BAD_REQUEST.value)

    try:
        categories = session.query(AwardCategory)\
            .filter(AwardCategory.type == type)\
            .all()
    except SQLAlchemyError as exp:
        app.logger.error(f'Db error: {exp}.')
        return ResponseType(
            f'get_categories_for_type: Tietokantavirhe. {exp}.',
            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    try:
        schema = AwardCategorySchema(many=True)
        retval = schema.dump(categories)
    except exceptions.MarshmallowError as exp:
        app.logger.error(f'Schema error: {exp}.')
        return ResponseType(f'get_categories_for_type: Skeemavirhe. {exp}.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)
    return ResponseType(retval, HttpResponseCode.OK.value)


def get_awards_for_type(award_type: str) -> ResponseType:
    """
    Get the awards for a specific type of object.

    Args:
        award_type (str): The type of object to get the awards for.
        id (int): The ID of the object.

    Returns:
        ResponseType: The list of awards for the object.
    """
    session = new_session()

    type_ids = {'person': 0, 'work': 1, 'story': 2}
    if award_type in type_ids:
        type_id = type_ids[award_type]
    else:
        app.logger.error('get_awards_for_type: Unknown award type: '
                         f'{award_type}.')
        return ResponseType('get_awards_for_type: Virheellinen '
                            f'palkintotyyppi: {award_type}.',
                            HttpResponseCode.BAD_REQUEST.value)
    try:
        awards = session.query(Award)\
            .join(AwardCategories)\
            .filter(Award.id == AwardCategories.award_id)\
            .join(AwardCategory)\
            .filter(AwardCategories.category_id == AwardCategory.id)\
            .filter(AwardCategory.type == type_id)\
            .distinct()\
            .all()
    except SQLAlchemyError as exp:
        app.logger.error(f'Db error: {exp}.')
        return ResponseType(f'get_awards_for_type: Tietokantavirhe. {exp}.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    try:
        schema = AwardBriefSchema(many=True)
        retval = schema.dump(awards)
    except exceptions.MarshmallowError as exp:
        app.logger.error(f'Schema error: {exp}.')
        return ResponseType(f'get_awards_for_type: Skeemavirhe. {exp}.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)
    return ResponseType(retval, HttpResponseCode.OK.value)


def _awards_string(session: Any, condition: Any) -> str:
    """ The awards matching condition as text, for the change log. """
    rows = session.query(Award.name, AwardCategory.name, Awarded.year)\
        .select_from(Awarded)\
        .join(Award, Award.id == Awarded.award_id)\
        .outerjoin(AwardCategory, AwardCategory.id == Awarded.category_id)\
        .filter(condition)\
        .order_by(Awarded.year, Award.name, Awarded.id)\
        .all()
    return '; '.join(
        ' '.join(str(x) for x in row if x is not None) for row in rows)


# Item types of save_awarded (0 person, 1 work, 2 story): class, the
# Awarded column and the attribute holding the item's name.
_AWARD_ITEMS = {
    'person': (Person, Awarded.person_id, 'name'),
    'work': (Work, Awarded.work_id, 'title'),
    'story': (ShortStory, Awarded.story_id, 'title'),
}


def _log_awards(session: Any, item_type: str, item_id: Any,
                old_awards: str) -> None:
    """ Log changed awards of a person, work or story.

    Call after the changes have been added to the session.
    """
    model, column, name_field = _AWARD_ITEMS[item_type]
    if _awards_string(session, column == item_id) == old_awards:
        return
    item = session.query(model).filter(model.id == item_id).first()
    if item:
        log_changes(session, obj=item, name_field=name_field,
                    old_values={'Palkinnot': old_awards})


def save_work_awards(params: any) -> ResponseType:
    """
    Save the awards for a work.

    Args:
        params (any): The parameters for the operation.

    Returns:
        ResponseType: The response type indicating the status of the operation.
    """
    session = new_session()
    work_id = params['work_id']
    awards = params['awards']
    try:
        old_awards = session.query(Awarded)\
            .filter(Awarded.work_id == work_id)\
            .all()
    except SQLAlchemyError as exp:
        app.logger.error(exp)
        return ResponseType(f'save_work_awards: Tietokantavirhe. {exp}.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    # Check if there are any changes
    changed = False
    if len(old_awards) != len(awards):
        changed = True
    else:
        for idx, old_award in enumerate(old_awards):
            if (old_award.year != awards[idx]['year'] or
                    old_award.category_id != awards[idx]['category_id'] or
                    old_award.award_id != awards[idx]['award_id'] or
                    old_award.person_id != awards[idx]['person_id'] or
                    old_award.work_id != awards[idx]['work_id'] or
                    old_award.story_id != awards[idx]['story_id']):
                changed = True
                break
    if not changed:
        # Nothing changed, skip rest
        return ResponseType('OK', HttpResponseCode.OK.value)

    # Save changes
    try:
        old_text = _awards_string(session, Awarded.work_id == work_id)
        for award in old_awards:
            session.delete(award)
        for award in awards:
            new = Awarded()
            new.year = award['year']
            new.award_id = award['award_id']
            new.category_id = award['category_id']
            new.work_id = award['work_id']
            session.add(new)
        _log_awards(session, 'work', work_id, old_text)
        session.commit()
    except SQLAlchemyError as exp:
        session.rollback()
        app.logger.error(exp)
        return ResponseType(f'save_work_awards: Tietokantavirhe. {exp}.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    return ResponseType('OK', HttpResponseCode.OK.value)


def save_person_awards(params: any) -> ResponseType:
    """
    Save the awards for a person.

    Args:
        params (any): The parameters for the operation.

    Returns:
        ResponseType: The response type indicating the status of the operation.
    """
    session = new_session()
    person_id = params['person_id']
    awards = params['awards']
    try:
        old_awards = session.query(Awarded)\
            .filter(Awarded.person_id == person_id)\
            .all()
    except SQLAlchemyError as exp:
        app.logger.error(exp)
        return ResponseType(f'save_person_awards: Tietokantavirhe. {exp}.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    # Check if there are any changes
    changed = False
    if len(old_awards) != len(awards):
        changed = True
    else:
        for idx, old_award in enumerate(old_awards):
            if (old_award.year != awards[idx]['year'] or
                    old_award.category_id != awards[idx]['category_id'] or
                    old_award.award_id != awards[idx]['award_id'] or
                    old_award.person_id != awards[idx]['person_id'] or
                    old_award.work_id != awards[idx]['work_id'] or
                    old_award.story_id != awards[idx]['story_id']):
                changed = True
                break
    if not changed:
        # Nothing changed, skip rest
        return ResponseType('OK', HttpResponseCode.OK.value)

    # Save changes
    try:
        old_text = _awards_string(session, Awarded.person_id == person_id)
        for award in old_awards:
            session.delete(award)
        for award in awards:
            new = Awarded()
            new.year = award['year']
            new.award_id = award['award_id']
            new.category_id = award['category_id']
            new.person_id = award['person_id']
            session.add(new)
        _log_awards(session, 'person', person_id, old_text)
        session.commit()
    except SQLAlchemyError as exp:
        session.rollback()
        app.logger.error(exp)
        return ResponseType(f'save_person_awards: Tietokantavirhe. {exp}.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    return ResponseType('OK', HttpResponseCode.OK.value)


def save_awarded(params: any):
    session = new_session()
    awards = params["awards"]
    itemId = params['id']
    typeId = params['type']

    if typeId == 0:
        itemType = 'person'
    elif typeId == 1:
        itemType = 'work'
    elif typeId:
        itemType = 'story'
    else:
        app.logger.error('save_awarded: Unknown item type.')
        return ResponseType('save_awarded: Tuntematon palkintotyyppi.',
                            HttpResponseCode.BAD_REQUEST.value)

    old_text = _awards_string(session,
                              _AWARD_ITEMS[itemType][1] == itemId)

    try:
        for award in awards:
            # Check if award field is a string, if it is, create a new award
            if isinstance(award['award'], str):
                # Save the award name to the database
                new_award = Award()
                new_award.name = award['award']
                new_award.domestic = False

                session.add(new_award)
                session.flush()
                log_changes(session, obj=new_award, action='Uusi')
                # Select categories for this award
                # Give the new award the categories for this kind of item
                # (0 person, 1 work, 2 story).
                categories = session.query(AwardCategory)\
                    .filter(AwardCategory.type == typeId)\
                    .all()
                for category in categories:
                    new_category = AwardCategories()
                    new_category.award_id = new_award.id
                    new_category.category_id = category.id
                    session.add(new_category)
                session.flush()
                award['award'] = {'id': new_award.id, 'name': new_award.name}
    except SQLAlchemyError as exp:
        session.rollback()
        app.logger.error(f'save_awarded: Tietokantavirhe. {exp}.')
        return ResponseType(f'Tietokantavirhe. {exp}.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)
    except KeyError as exp:
        app.logger.error(f'save_awarded: KeyError. {exp}.')
        return ResponseType(f'Puuttuva tieto: {exp}.',
                            HttpResponseCode.BAD_REQUEST.value)

    # Check if award was removed
    try:
        # Find awards that are not in the new data and that belong to this
        # person, work or story
        ids = [x['id'] for x in awards]
        # Delete awards that are not in the new data
        # and that belong to this person, work or story
        query = session.query(Awarded)
        if itemType == 'person':
            query = query.filter(Awarded.person_id == itemId)
        elif itemType == 'work':
            query = query.filter(Awarded.work_id == itemId)
        elif itemType == 'story':
            query = query.filter(Awarded.story_id == itemId)
        else:
            app.logger.error('save_awarded: Unknown item type.')
            return ResponseType('Tuntematon palkintotyyppi.',
                                HttpResponseCode.BAD_REQUEST.value)
        if len(ids) > 0:
            query = query.filter(Awarded.id.notin_(ids))
        query = query.delete()
        session.flush()
    except SQLAlchemyError as exp:
        session.rollback()
        app.logger.error(f'save_awarded: Tietokantavirhe. {exp}.')
        return ResponseType(f'Tietokantavirhe. {exp}.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)
    except KeyError as exp:
        app.logger.error(f'save_awarded: KeyError. {exp}.')
        return ResponseType(f'Puuttuva tieto: {exp}.',
                            HttpResponseCode.BAD_REQUEST.value)
    except AttributeError as exp:
        app.logger.error(f'save_awarded: AttributeError. {exp}.')
        return ResponseType(f'AttributeError. {exp}.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    try:
        for award in awards:
            # Add new awards
            if award['id'] == 0:
                new = Awarded()
                new.year = award['year']
                new.award_id = award['award']['id']
                new.category_id = award['category']['id']
                if itemType == 'person':
                    new.person_id = award['person']['id']
                elif itemType == 'work':
                    new.work_id = award['work']['id']
                elif itemType == 'story':
                    new.story_id = award['story']['id']
                session.add(new)
            else:
                # Update existing awards
                existing = session.query(Awarded)\
                    .filter(Awarded.id == award['id'])\
                    .first()
                if existing is None:
                    app.logger.error(
                        f'save_awarded: Award not found: {award["id"]}.')
                    return ResponseType('Palkintoa ei löydy.',
                                        HttpResponseCode.BAD_REQUEST.value)
                existing.year = award['year']
                existing.award_id = award['award']['id']
                existing.category_id = award['category']['id']
                if itemType == 'person':
                    existing.person_id = award['person']['id']
                elif itemType == 'work':
                    existing.work_id = award['work']['id']
                elif itemType == 'story':
                    existing.story_id = award['story']['id']
        _log_awards(session, itemType, itemId, old_text)
    except SQLAlchemyError as exp:
        session.rollback()
        app.logger.error(f'save_awarded: Tietokantavirhe. {exp}.')
        return ResponseType(f'Tietokantavirhe. {exp}.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)
    except KeyError as exp:
        app.logger.error(f'save_awarded: KeyError. {exp}.')
        return ResponseType(f'Puuttuva tieto: {exp}.',
                            HttpResponseCode.BAD_REQUEST.value)

    try:
        session.commit()
    except SQLAlchemyError as exp:
        session.rollback()
        app.logger.error(f'save_awarded: Tietokantavirhe. {exp}.')
        return ResponseType(f'save_awarded: Tietokantavirhe. {exp}.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)
    return ResponseType('OK', HttpResponseCode.OK.value)


def create_award(params: Any) -> ResponseType:
    """
    Create a new Award record.

    Endpoint: POST /api/awards
    Auth: Admin JWT required

    Request body (JSON):
      {
        "data": {
          "name":        <str>     required — Award name (non-empty)
          "description": <str>     optional — Free-text description
          "domestic":    <bool>    optional — True = Finnish/domestic award
          "links": [               optional — Initial link list
            {
              "link":        <str>   required — URL
              "description": <str>   optional — Label shown in the UI
            },
            ...
          ]
        }
      }

    Behaviour:
      - "name" is required and must not be empty.
      - "links" with an empty "link" value are ignored.
      - Returns HTTP 201 with the new award ID as a plain string on
        success.
      - Returns HTTP 400 for validation errors (missing/empty name).
      - Returns HTTP 500 on unexpected database errors.

    Args:
        params (Any): Parsed JSON body with a top-level 'data' key.

    Returns:
        ResponseType: New award ID string on success, error message on
        failure.
    """
    session = new_session()
    data = params['data']

    name = data.get('name')
    if not name or len(name.strip()) == 0:
        return ResponseType(
            'create_award: Nimi ei voi olla tyhjä.',
            HttpResponseCode.BAD_REQUEST.value
        )

    award = Award(
        name=name.strip(),
        description=data.get('description') or None,
        domestic=bool(data.get('domestic'))
    )

    try:
        session.add(award)
        session.flush()

        new_links = [
            lnk for lnk in data.get('links', [])
            if lnk.get('link', '').strip()
        ]
        for lnk in new_links:
            session.add(AwardLink(
                award_id=award.id,
                link=lnk['link'].strip(),
                description=lnk.get('description') or None
            ))

        log_changes(session=session, obj=award, name_field='name',
                    action='Uusi')
        session.commit()
    except SQLAlchemyError as exp:
        session.rollback()
        app.logger.error(f'create_award: Tietokantavirhe. {exp}.')
        return ResponseType(
            f'create_award: Tietokantavirhe. {exp}.',
            HttpResponseCode.INTERNAL_SERVER_ERROR.value
        )

    return ResponseType(str(award.id), HttpResponseCode.CREATED.value)


def update_award(params: Any) -> ResponseType:
    """
    Update an Award record.

    Endpoint: PUT /api/awards
    Auth: Admin JWT required

    Request body (JSON):
      {
        "data": {
          "id":          <int>     required — Award ID to update
          "name":        <str>     optional — Award name (non-empty)
          "description": <str>     optional — Free-text description
          "domestic":    <bool>    optional — True = Finnish/domestic award
          "links": [               optional — Replace the full link list
            {
              "link":        <str>   required — URL
              "description": <str>   optional — Label shown in the UI
            },
            ...
          ]
        }
      }

    Behaviour:
      - Only fields present in the request are updated; omitted fields
        are left unchanged.
      - "links" replaces the complete link list for the award.  Send an
        empty array ([]) to remove all links.
      - "name" must not be an empty string.
      - Returns HTTP 200 with the award ID as a plain string on success.
      - Returns HTTP 400 for validation errors (missing/empty name,
        invalid id format).
      - Returns HTTP 404 when no award with the given id exists.
      - Returns HTTP 500 on unexpected database errors.

    Examples:
      Rename an award:
        {"data": {"id": 2, "name": "Hugo Award"}}

      Set domestic flag and description:
        {"data": {"id": 8, "domestic": true,
                  "description": "Suomalainen tieteiskirjallisuuspalkinto"}}

      Add two links:
        {"data": {"id": 2, "links": [
          {"link": "https://www.thehugoawards.org",
           "description": "Hugo Awards official site"},
          {"link": "https://en.wikipedia.org/wiki/Hugo_Award",
           "description": "Wikipedia"}
        ]}}

      Remove all links:
        {"data": {"id": 2, "links": []}}

    Args:
        params (Any): Parsed JSON body with a top-level 'data' key.

    Returns:
        ResponseType: Award ID string on success, error message on
        failure.
    """
    session = new_session()
    data = params['data']

    award_id = check_int(data.get('id'), False, False)
    if award_id is None:
        app.logger.error(
            f'update_award: Invalid id: {data.get("id")}.'
        )
        return ResponseType(
            f'update_award: Virheellinen id {data.get("id")}.',
            HttpResponseCode.BAD_REQUEST.value
        )

    award = session.query(Award).filter(
        Award.id == award_id
    ).first()
    if not award:
        app.logger.error(
            f'update_award: Award not found. Id = {award_id}.'
        )
        return ResponseType(
            f'update_award: Palkintoa ei löydy. id={award_id}.',
            HttpResponseCode.NOT_FOUND.value
        )

    old_values: dict = {}

    if 'name' in data:
        if not data['name'] or len(data['name'].strip()) == 0:
            return ResponseType(
                'update_award: Nimi ei voi olla tyhjä.',
                HttpResponseCode.BAD_REQUEST.value
            )
        if data['name'] != award.name:
            old_values['Nimi'] = award.name
            award.name = data['name']

    if 'description' in data:
        if data['description'] != award.description:
            old_values['Kuvaus'] = award.description
            award.description = data['description']

    if 'domestic' in data:
        domestic = bool(data['domestic'])
        if domestic != award.domestic:
            old_values['Kotimainen'] = award.domestic
            award.domestic = domestic

    if 'links' in data:
        existing_links = session.query(AwardLink).filter(
            AwardLink.award_id == award_id
        ).all()
        new_links = [
            lnk for lnk in data['links']
            if lnk.get('link', '').strip()
        ]
        if links_have_changed(existing_links, new_links):
            old_values['Linkit'] = ', '.join(
                lnk.link for lnk in existing_links
            )
            for lnk in existing_links:
                session.delete(lnk)
            for lnk in new_links:
                session.add(AwardLink(
                    award_id=award_id,
                    link=lnk['link'].strip(),
                    description=lnk.get('description') or None
                ))

    if not old_values:
        return ResponseType(str(award_id), HttpResponseCode.OK.value)

    log_changes(session=session, obj=award, name_field='name',
                action='Päivitys', old_values=old_values)

    try:
        session.commit()
    except SQLAlchemyError as exp:
        session.rollback()
        app.logger.error(f'update_award: Tietokantavirhe. {exp}.')
        return ResponseType(
            f'update_award: Tietokantavirhe. {exp}.',
            HttpResponseCode.INTERNAL_SERVER_ERROR.value
        )

    return ResponseType(str(award_id), HttpResponseCode.OK.value)
