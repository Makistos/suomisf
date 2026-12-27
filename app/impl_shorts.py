""" Functions related to short stories. """
from typing import Dict, Any, List, Union
from sqlalchemy.exc import SQLAlchemyError
from marshmallow import exceptions

from app.impl import (ResponseType, check_int, get_join_changes,
                      add_language)
from app.impl_helpers import str_differ
from app.impl_links import links_have_changed, links_old_value
from app.impl_logs import log_changes, log_tag_change
from app.route_helpers import new_session
from app.orm_decl import (
    Genre,
    ShortStory,
    StoryTag,
    StoryType,
    Tag,
    StoryGenre,
    Language,
    Awarded,
    IssueContent,
    EditionShortStory,
    StoryContributor,
    StoryLink,
)
from app.model import ShortSchema, StoryTypeSchema, ShortBriefSchema
from app.impl_contributors import (update_short_contributors,
                                   contributors_have_changed,
                                   get_contributors_string,
                                   repeated_contributor)
from app.types import ContributorTarget, HttpResponseCode
from app import app


def _set_language(
        session: Any,
        item: Any,
        data: Any,
        old_values: Union[Dict[str, Any], None]) -> Union[ResponseType, None]:
    """
    Sets the language of an item for a short.

    Args:
        session (Any): The session object.
        item (Any): The item object to set the language for.
        data (Any): The data object containing the new language information.
        old_values (Union[Dict[str, Any], None]): The old values of the item,
        or None if no old values are available.

    Returns:
        Union[ResponseType, None]: The response type if an error occurs, or
        None if the language is set successfully.
    """
    if 'lang' not in data:
        return None
    if not isinstance(data['lang'], dict) or 'id' not in data['lang']:
        # Empty, or a new language typed in the form (a plain string).
        # Was a substring test on the string, so a name containing "id"
        # (e.g. "jiddiš") was taken for an object and crashed.
        lang_id = None
        name = (
            data['lang']
            if isinstance(data['lang'], str) and data['lang']
            else None
        )
    else:
        lang_id = check_int(data['lang']['id'])
        name = data['lang'].get('name')
    if lang_id is None and name is not None:
        # User added a new language. Front returns this as a string in the
        # language field, so add it (or find it by name) first. Done before
        # the comparison below: a new story's language is None too, so a
        # typed language used to be dropped.
        lang_id = add_language(name)
    if lang_id != item.language:
        if old_values is not None:
            old_values['Kieli'] = (item.lang.name
                                   if item.lang is not None else '')
        if name is None or isinstance(data['lang'], dict):
            if lang_id is not None:
                lang = session.query(Language)\
                    .filter(Language.id == lang_id)\
                    .first()
                if not lang:
                    app.logger.error(f'SetLanguage: Language not found. Id = \
                                      {data["lang"]["id"]}.')
                    return ResponseType('Kieltä ei löydy',
                                        HttpResponseCode.BAD_REQUEST.value)
        item.language = lang_id
    return None


def _set_links(session: Any, story: ShortStory, links: Any,
               old_values: Union[Dict[str, Any], None]) -> None:
    """ Replaces the story's links with the given ones (rows with an
    empty address are dropped), as a book series save does. A change is
    added to old_values as Linkit. """
    new_links = [{'link': x['link'].strip(),
                  'description': x.get('description')}
                 for x in links or []
                 if (x.get('link') or '').strip()]
    existing = session.query(StoryLink)\
        .filter(StoryLink.shortstory_id == story.id)\
        .order_by(StoryLink.id).all()
    if not links_have_changed(existing, new_links):
        return
    if old_values is not None:
        old_values['Linkit'] = links_old_value(existing)
    for link in existing:
        session.delete(link)
    for link in new_links:
        session.add(StoryLink(shortstory_id=story.id, link=link['link'],
                              description=link['description']))


def check_story_type(session: Any, story_type: Any) -> bool:
    """
    Check the story type.

    Args:
        session (Any): The session object.
        story_type (Any): The story type.

    Returns:
        bool: True if the story type exists, False otherwise.
    """
    st = check_int(story_type)
    if st is None:
        return False
    t = session.query(StoryType).filter(StoryType.id == st).first()
    if not t:
        return False
    return True


def get_short_types() -> ResponseType:
    """
    Retrieves the short types from the database.

    Returns:
        ResponseType: The response object containing the result of the
        operation.
    """
    session = new_session()

    try:
        types = session.query(StoryType).all()
    except SQLAlchemyError as exp:
        app.logger.error(f'Exception in get_short_types: {exp}.')
        return ResponseType(
            f'get_short_types: Tietokantavirhe. id={id}: {exp}.',
            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    try:
        schema = StoryTypeSchema(many=True)
        retval = schema.dump(types)
    except exceptions.MarshmallowError as exp:
        app.logger.error(f'get_short_types schema error: {exp}.')
        return ResponseType(f'get_short_types: Skeemavirhe: {exp}.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    return ResponseType(retval, HttpResponseCode.OK.value)


def get_short(short_id: int) -> ResponseType:
    """
    Retrieves a short story from the database based on the provided ID.

    Args:
        id (int): The ID of the short story to retrieve.

    Returns:
        ResponseType: The response containing the retrieved short story.

    Raises:
        SQLAlchemyError: If there is an error querying the database.
        exceptions.MarshmallowError: If there is an error with the schema.
    """
    session = new_session()

    try:
        short = session.query(ShortStory).filter(
            ShortStory.id == short_id).first()
    except SQLAlchemyError as exp:
        app.logger.error(f'get_short exception: {exp}.')
        return ResponseType(
            f'get_short: Tietokantavirhe. id={short_id}: {exp}.',
            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    if not short:
        app.logger.error(f'get_short: Short story not found. id={short_id}.')
        return ResponseType(
            f'Novellia ei löydy. id={short_id}.',
            HttpResponseCode.NOT_FOUND.value)

    contributions: List[Any] = []
    for contributor in short.contributors:
        already_added = False
        for contribution in contributions:
            if (contribution.person_id == contributor.person_id and
                contribution.role_id == contributor.role_id and
                contribution.real_person_id == contributor.real_person_id
                and not str_differ(contribution.description,
                                   contributor.description)):
                already_added = True
        if not already_added:
            contributions.append(contributor)
    contributions.sort(key=lambda x: x.role.id)
    short.contributions = contributions
    try:
        schema = ShortSchema()
        retval = schema.dump(short)
    except exceptions.MarshmallowError as exp:
        app.logger.error(f'get_short schema error: {exp}.')
        return ResponseType('get_short: Skeemavirhe.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    return ResponseType(retval, HttpResponseCode.OK.value)


def story_add(data: Any) -> ResponseType:
    """
    Adds a story to the database.

    Args:
        data (Any): The data to be added to the database.

    Returns:
        ResponseType: The response indicating the success status of the
        operation.
    """
    session = new_session()

    data = data['data']

    story = ShortStory()

    if ('title' not in data or len(data['title']) == 0
            or data['title'] is None):
        app.logger.error('story_add: Title is empty.')
        return ResponseType('Otsikko ei voi olla tyhjä.',
                            HttpResponseCode.BAD_REQUEST.value)
    story.title = data['title']

    error = repeated_contributor(session, data.get('contributors'))
    if error:
        return error

    if 'orig_title' in data:
        story.orig_title = data['orig_title']

    if 'notes' in data:
        story.notes = data['notes']

    if 'type' not in data:
        typ = 1  # default, short story
    else:
        if not check_story_type(session, data['type']['id']):
            app.logger.error(
                f'StoryUpdate exception. Not a type: {data["type"]}.')
            return ResponseType(
                f'Virheellinen tyyppi {data["type"]}.',
                HttpResponseCode.BAD_REQUEST.value)
        typ = data["type"]['id']
    story.story_type = typ

    if 'pubyear' in data:
        pubyear = check_int(data['pubyear'])
        story.pubyear = pubyear

    result = _set_language(session, story, data, old_values=None)
    if result:
        return result

    try:
        session.add(story)
        log_changes(session=session, obj=story, name_field='title',
                    action='Uusi')
        session.commit()
    except SQLAlchemyError as exp:
        session.rollback()
        app.logger.error(f'Exception in story_add(): {exp}.')
        return ResponseType(f'Tietokantavirhe: {exp}.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    if 'contributors' not in data:
        app.logger.error('story_add: No contributors.')
        return ResponseType('Tekijä puuttuu.',
                            HttpResponseCode.BAD_REQUEST.value)

    # Add contributors directly to StoryContributor
    update_short_contributors(session, story.id, data['contributors'])

    # Add genres
    for genre in data['genres']:
        g = StoryGenre(shortstory_id=story.id, genre_id=genre['id'])
        session.add(g)

    # Add tags
    for tag in data['tags']:
        t = StoryTag(shortstory_id=story.id, tag_id=tag['id'])
        session.add(t)

    if 'links' in data:
        _set_links(session, story, data['links'], None)

    try:
        session.commit()
    except SQLAlchemyError as exp:
        session.rollback()
        app.logger.error(f'Exception in story_add(): {exp}.')
        return ResponseType(f'Tietokantavirhe: {exp}.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    return ResponseType(str(story.id), HttpResponseCode.CREATED.value)


def _names(session: Any, model: Any, ids: List[int]) -> str:
    """ The names of these genres or tags, as logged. """
    rows = session.query(model.name).filter(model.id.in_(ids)).all()
    return ','.join(sorted(name for (name,) in rows))


def story_updated(params: Any) -> ResponseType:
    """
    Updates a story in the database based on the given parameters.

    Parameters:
    - params (Any): The parameters for updating the story.

    Returns:
    - ResponseType: The response indicating the success or failure of the
    update operation.
    """
    session = new_session()
    old_values = {}
    story: Any = None
    data = params['data']
    short_id = check_int(data['id'])

    short_id = check_int(data['id'], False, False)
    if short_id is None:
        app.logger.error(f'StoryUpdate: Invalid id: {data["id"]}.')
        return ResponseType(f'StoryUpdate: virheellinen id {data["id"]}.',
                            HttpResponseCode.BAD_REQUEST.value)

    story = session.query(ShortStory).filter(
        ShortStory.id == short_id).first()
    if not story:
        app.logger.error(f'StoryUpdate: Story not found. Id = {short_id}.')
        return ResponseType(f'StoryUpdate: Novellia ei löydy. id={short_id}.',
                            HttpResponseCode.BAD_REQUEST.value)

    error = repeated_contributor(session, data.get('contributors'))
    if error:
        return error

    # Save title
    if 'title' in data:
        if data['title'] is None or len(data['title']) == 0:
            app.logger.error('StoryUpdate: Title is a required field.')
            return ResponseType('StoryUpdate: Nimi on pakollinen tieto.',
                                HttpResponseCode.BAD_REQUEST.value)
        if data['title'] != story.title:
            old_values['Nimi'] = story.title
            story.title = data['title']

    # Save original title
    if 'orig_title' in data:
        if data['orig_title'] != story.orig_title:
            old_values['Alkukielinen nimi'] = story.orig_title
            story.orig_title = data['orig_title']

    # Save notes
    if 'notes' in data:
        if data['notes'] != story.notes:
            old_values['Muistiinpanot'] = story.notes
            story.notes = data['notes']

    # Save original (first) publication year
    if 'pubyear' in data:
        if data['pubyear'] != story.pubyear:
            pubyear = check_int(data['pubyear'])
            old_values['Julkaistu'] = story.pubyear
            story.pubyear = pubyear

    # Save story type
    if 'type' in data:
        if data['type']['id'] != story.type.id:
            if not check_story_type(session, data['type']['id']):
                app.logger.error(
                    f'StoryUpdate exception. Not a type: {data["type"]}.')
                return ResponseType(
                    f'StoryUpdate: virheellinen tyyppi {data["type"]}.',
                    HttpResponseCode.BAD_REQUEST.value)
            old_values['Tyyppi'] = story.type.name
            story.story_type = data["type"]['id']

    # Save original language
    if 'lang' in data:
        result = _set_language(session, story, data, old_values)
        if result:
            return result

    try:
        session.add(story)
    except SQLAlchemyError as exp:
        session.rollback()
        app.logger.error(f'Exception in StoryUpdate: {exp}.')
        return ResponseType('StoryUpdate: Tietokantavirhe.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    # Save contributors
    if 'contributors' in data:
        if contributors_have_changed(story.contributors, data['contributors']):
            try:
                contributor_str = get_contributors_string(
                    story.contributors, ContributorTarget.SHORT)
            except ValueError as exp:
                session.rollback()
                app.logger.error(f'Exception in StoryUpdate: {exp}.')
                return ResponseType(
                    f'StoryUpdate: Tietokantavirhe: {exp}.',
                    HttpResponseCode.INTERNAL_SERVER_ERROR.value)
            update_short_contributors(
                session, story.id, data['contributors'])
            old_values['Tekijät'] = contributor_str

    # Save genres
    if 'genres' in data:
        existing_genres = session.query(StoryGenre)\
            .filter(StoryGenre.shortstory_id == story.id) \
            .all()
        old_ids = [x.genre_id for x in existing_genres]
        (to_add, to_remove) = get_join_changes(
            old_ids, [x['id'] for x in data['genres']])
        for genre_id in to_remove:
            dg = session.query(StoryGenre)\
                .filter(StoryGenre.genre_id == genre_id)\
                .filter(StoryGenre.shortstory_id == story.id)\
                .first()
            session.delete(dg)
        for genre_id in to_add:
            sg = StoryGenre(genre_id=genre_id, shortstory_id=story.id)
            session.add(sg)
        if len(to_add) > 0 or len(to_remove) > 0:
            old_values['Genret'] = _names(session, Genre, old_ids)

    # Save tags
    if 'tags' in data:
        existing_tags = session.query(StoryTag)\
            .filter(StoryTag.shortstory_id == story.id)\
            .all()
        old_ids = [x.tag_id for x in existing_tags]
        (to_add, to_remove) = get_join_changes(
            old_ids, [x['id'] for x in data['tags']])
        for tag_id in to_remove:
            dt = session.query(StoryTag)\
                .filter(StoryTag.tag_id == tag_id)\
                .filter(StoryTag.shortstory_id == story.id)\
                .first()
            session.delete(dt)
        for tag_id in to_add:
            st = StoryTag(tag_id=tag_id, shortstory_id=story.id)
            session.add(st)
        if len(to_add) > 0 or len(to_remove) > 0:
            old_values['Asiasanat'] = _names(session, Tag, old_ids)

    # Save links
    if 'links' in data:
        _set_links(session, story, data['links'], old_values)

    if len(old_values) == 0:
        return ResponseType(str(story.id), HttpResponseCode.OK.value)

    log_changes(session=session, obj=story, name_field="title",
                action="Päivitys", old_values=old_values)

    try:
        session.commit()
    except SQLAlchemyError as exp:
        session.rollback()
        app.logger.error(f'Exception in StoryUpdate commit: {exp}.')
        return ResponseType('StoryUpdate: Tietokantavirhe tallennettaessa.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    return ResponseType(str(story.id), HttpResponseCode.OK.value)


def story_delete(short_id: int) -> ResponseType:
    """
    Delete a story with the given short ID.

    Args:
        short_id (int): The short ID of the story to be deleted.

    Returns:
        ResponseType: The response indicating the result of the deletion.
    """

    session = new_session()
    awarded = session.query(Awarded)\
        .filter(Awarded.story_id == short_id)\
        .all()
    if len(awarded) > 0:
        app.logger.error(
            f'StoryDelete: Story has been awarded. short_id={short_id}.')
        return ResponseType(f'story_delete: Novellilla on palkinto. \
                            id={short_id}.',
                            HttpResponseCode.BAD_REQUEST.value)

    try:
        story = session.query(ShortStory)\
            .filter(ShortStory.id == short_id)\
            .first()
    except SQLAlchemyError as exp:
        app.logger.error(f'Exception in StoryDelete: {exp}.')
        return ResponseType('StoryDelete: Tietokantavirhe.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    if not story:
        app.logger.error(f'StoryDelete: Story not found. Id = {short_id}.')
        return ResponseType(f'StoryDelete: Novellia ei löydy. id={short_id}.',
                            HttpResponseCode.NOT_FOUND.value)

    in_issues = session.query(IssueContent)\
        .filter(IssueContent.shortstory_id == short_id)\
        .all()
    for issue in in_issues:
        session.delete(issue)

    genres = session.query(StoryGenre)\
        .filter(StoryGenre.shortstory_id == short_id)\
        .all()
    for genre in genres:
        session.delete(genre)

    tags = session.query(StoryTag)\
        .filter(StoryTag.shortstory_id == short_id)\
        .all()
    for tag in tags:
        session.delete(tag)

    session.query(StoryContributor)\
        .filter(StoryContributor.shortstory_id == short_id)\
        .delete()

    # Links reference the story (no cascade).
    session.query(StoryLink)\
        .filter(StoryLink.shortstory_id == short_id)\
        .delete()

    session.query(EditionShortStory)\
        .filter(EditionShortStory.shortstory_id == short_id)\
        .delete()

    log_changes(session=session, obj=story, name_field='title',
                action='Poisto', old_values={'Nimi': story.title})
    session.delete(story)

    try:
        session.commit()
    except SQLAlchemyError as exp:
        session.rollback()
        app.logger.error(f'Exception in story_delete commit: {exp}.')
        return ResponseType('story_delete: Tietokantavirhe.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    return ResponseType('OK', HttpResponseCode.OK.value)


def story_tag_add(short_id: int, tag_id: int) -> ResponseType:
    """
    Adds a tag to a short story.

    Args:
        short_id (int): The ID of the short story.
        tag_id (int): The ID of the tag to be added.

    Returns:
        ResponseType: The response type indicating the success or failure of
        the operation.
    """
    session = new_session()

    try:
        short = session.query(ShortStory).filter(
            ShortStory.id == short_id).first()
        if not short:
            app.logger.error(
                f'StoryTagAdd: Short not found. Id = {short_id}.')
            return ResponseType(
                'Novellia ei löydy', HttpResponseCode.NOT_FOUND.value
            )
        if not session.query(Tag).filter(Tag.id == tag_id).first():
            return ResponseType(
                'Asiasanaa ei löydy', HttpResponseCode.NOT_FOUND.value
            )

        short_tag = StoryTag()
        short_tag.shortstory_id = short_id
        short_tag.tag_id = tag_id
        session.add(short_tag)
        log_tag_change(session, short, tag_id, True, name_field='title')
        session.commit()
    except SQLAlchemyError as exp:
        app.logger.error(
            'Exception in ShortTagAdd(): ' + str(exp))
        return ResponseType(f'ShortTagAdd: Tietokantavirhe. \
                            short_id={short_id}, tag_id={tag_id}.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    return ResponseType('Asiasana lisätty novellille',
                        HttpResponseCode.OK.value)


def story_tag_remove(short_id: int, tag_id: int) -> ResponseType:
    """
    Removes a tag from a story.

    Parameters:
        short_id (int): The ID of the short story.
        tag_id (int): The ID of the tag to be removed.

    Returns:
        ResponseType: The response object containing the result of the
        operation.
    """
    session = new_session()
    tag_name = ""
    try:
        short_tag = session.query(StoryTag)\
            .filter(StoryTag.shortstory_id == short_id,
                    StoryTag.tag_id == tag_id)\
            .first()
        if not short_tag:
            app.logger.error(
                'story_tag_remove: Short has no such tag: '
                'short_id {short_id}, '
                'tag {tag_id}.'
            )
            return ResponseType('story_tag_remove: '
                                'Tagia ei löydy novellilta. '
                                f'short_id={short_id}, tag_id={tag_id}.',
                                HttpResponseCode.BAD_REQUEST.value)
        tag = session.query(Tag).filter(Tag.id == tag_id).first()
        tag_name = tag.name if tag else str(tag_id)
        short = session.query(ShortStory).filter(
            ShortStory.id == short_id).first()
        session.delete(short_tag)
        log_tag_change(session, short, tag_id, False, name_field='title')
        session.commit()
    except SQLAlchemyError as exp:
        app.logger.error(f'story_tag_remove():  {exp}.')
        return ResponseType(f'story_tagremove: Tietokantavirhe. \
                            short_id={short_id}, tag_id={tag_id}.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    return ResponseType(
        f'Asiasana {tag_name} poistettu novellilta {short.title}.',
        HttpResponseCode.OK.value)


def save_short_to_edition(
        session: Any, edition_id: int, short_id: int,
        order_num: int) -> bool:
    """
    Save a short story to an edition via EditionShortStory.

    Args:
        session (Any): The session object.
        edition_id (int): The ID of the edition.
        short_id (int): The ID of the short story.
        order_num (int): The position in the edition.

    Returns:
        bool: True if saved successfully, False otherwise.
    """
    try:
        ess = EditionShortStory(edition_id=edition_id,
                                shortstory_id=short_id,
                                order_num=order_num)
        session.add(ess)
    except SQLAlchemyError as exp:
        app.logger.error(f'Exception in save_short_to_edition: {exp}')
        return False
    return True


def get_similar_shorts(short_id: int) -> ResponseType:
    """
    Gets all short stories that have the same authors and original title
    as the given short story.

    Args:
        short_id (int): The ID of the short story to find similar stories for.

    Returns:
        ResponseType: The response containing the similar stories in
        ShortBriefSchema format.
    """
    session = new_session()

    try:
        # Get the reference story
        ref_story = session.query(ShortStory)\
            .filter(ShortStory.id == short_id)\
            .first()

        if not ref_story:
            app.logger.error('get_similar_shorts: Story not found. Id = " \
                             f"{short_id}.')
            return ResponseType(
                f'Novellia ei löydy. id={short_id}.',
                HttpResponseCode.NOT_FOUND.value
            )

        # If no original title, return empty result
        if not ref_story.orig_title or ref_story.orig_title.strip() == '':
            return ResponseType([], HttpResponseCode.OK.value)

        # Get author IDs for the reference story
        ref_author_ids = session.query(StoryContributor.person_id)\
            .filter(StoryContributor.shortstory_id == short_id)\
            .filter(StoryContributor.role_id == 1)\
            .distinct()\
            .all()

        ref_author_ids = [author_id[0] for author_id in ref_author_ids
                          if author_id[0] is not None]

        if not ref_author_ids:
            return ResponseType([], HttpResponseCode.OK.value)

        # Find stories with same original title
        similar_stories = session.query(ShortStory)\
            .filter(ShortStory.orig_title == ref_story.orig_title)\
            .filter(ShortStory.id != short_id)\
            .all()

        # Filter stories that have the same authors
        matching_stories = []
        for story in similar_stories:
            story_author_ids = session.query(StoryContributor.person_id)\
                .filter(StoryContributor.shortstory_id == story.id)\
                .filter(StoryContributor.role_id == 1)\
                .distinct()\
                .all()

            story_author_ids = [author_id[0] for author_id in story_author_ids
                                if author_id[0] is not None]

            # Check if author sets match
            if set(ref_author_ids) == set(story_author_ids):
                matching_stories.append(story)

    except SQLAlchemyError as exp:
        app.logger.error({exp})
        return ResponseType(
            f'Tietokantavirhe: {exp}',
            HttpResponseCode.INTERNAL_SERVER_ERROR.value
        )

    try:
        schema = ShortBriefSchema(many=True)
        retval = schema.dump(matching_stories)
        return ResponseType(retval, HttpResponseCode.OK.value)
    except exceptions.MarshmallowError as exp:
        app.logger.error({exp})
        return ResponseType(
            f'Skeemavirhe: {exp}',
            HttpResponseCode.INTERNAL_SERVER_ERROR.value
        )
    return None
