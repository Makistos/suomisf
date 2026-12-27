""" Bookseries related functions. """
from typing import Any, Union
from sqlalchemy.exc import SQLAlchemyError
from marshmallow import exceptions
from app.impl_links import links_have_changed, links_old_value
from app.impl_logs import log_and_commit, log_changes, log_tag_change

from app.orm_decl import (Bookseries, BookseriesLink, BookseriesTag, Tag,
                          Work)
from app.model import (BookseriesSchema, BookseriesBriefSchema)
from app.route_helpers import new_session
from app.impl import ResponseType, check_int
from app import app
from app.types import HttpResponseCode
from app.names import clean_name


def _set_tags(session: Any, bookseries: Bookseries, tags: Any,
              old_values: Union[dict, None]) -> Union[ResponseType, None]:
    """Make the series' tags the given [{id}|{name}] list.

    A tag without an id (or id 0) is created, as the work save does, unless
    a tag with the name exists. Changed tags are added to old_values.
    Nothing is committed.
    """
    if not isinstance(tags, list) or \
            not all(isinstance(x, dict) for x in tags):
        return ResponseType('Virheelliset asiasanat.',
                            HttpResponseCode.BAD_REQUEST.value)
    try:
        ids = []
        for tag in tags:
            tag_id = tag.get('id') or 0
            if tag_id != 0 and (not isinstance(tag_id, int)
                                or session.get(Tag, tag_id) is None):
                return ResponseType(f'Asiasanaa ei löydy: {tag_id}.',
                                    HttpResponseCode.BAD_REQUEST.value)
            if tag_id == 0:
                name = clean_name(tag.get('name') or '')
                if name == '':
                    continue
                found = session.query(Tag).filter(Tag.name == name).first()
                if not found:
                    found = Tag(name=name, type_id=1)
                    session.add(found)
                    session.flush()
                    log_changes(session, obj=found, action='Uusi')
                tag_id = found.id
            if tag_id not in ids:
                ids.append(tag_id)
        existing = session.query(BookseriesTag)\
            .filter(BookseriesTag.bookseries_id == bookseries.id).all()
        old_ids = [x.tag_id for x in existing]
        if set(old_ids) == set(ids):
            return None
        for row in existing:
            if row.tag_id not in ids:
                session.delete(row)
        for tag_id in ids:
            if tag_id not in old_ids:
                session.add(BookseriesTag(bookseries_id=bookseries.id,
                                          tag_id=tag_id))
        if old_values is not None:
            old_names = session.query(Tag.name)\
                .filter(Tag.id.in_(old_ids)).order_by(Tag.name).all()
            old_values['Asiasanat'] = ','.join(x[0] for x in old_names)
    except SQLAlchemyError as exp:
        session.rollback()
        app.logger.error(f'Exception in bookseries _set_tags: {exp}')
        return ResponseType('Tietokantavirhe tallennettaessa asiasanoja.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)
    return None


def filter_bookseries(query: str) -> ResponseType:
    """
    Filter book series based on a query string.

    Args:
        query (str): The query string used to filter the book series.

    Returns:
        ResponseType: An object representing the response of the function.
            If successful, it contains the filtered book series.
            If an error occurs, it contains an error message and status code.
    """
    session = new_session()
    try:
        bookseries = session.query(Bookseries)\
            .filter(Bookseries.name.ilike(query + '%'))\
            .order_by(Bookseries.name)\
            .all()
    except SQLAlchemyError as exp:
        app.logger.error(
            f'Exception in FilterBookseries (query: {query}): ' + str(exp))
        return ResponseType('FilterBookseries: Tietokantavirhe.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)
    try:
        schema = BookseriesBriefSchema(many=True)
        retval = schema.dump(bookseries)
    except exceptions.MarshmallowError as exp:
        app.logger.error(
            f'FilterBookseries schema error (query: {query}): ' + str(exp))
        return ResponseType('FilterBookseries: Skeemavirhe.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    return ResponseType(retval, HttpResponseCode.OK.value)


def get_bookseries(series_id: int) -> ResponseType:
    """
    Retrieves a book series from the database based on the provided series ID.

    Args:
        series_id (int): The ID of the book series to retrieve.

    Returns:
        ResponseType: The retrieved book series object or an error response.
    """
    session = new_session()

    try:
        bookseries = session.query(Bookseries).filter(
            Bookseries.id == series_id).first()
    except SQLAlchemyError as exp:
        app.logger.error('Exception in GetBookseries: ' + str(exp))
        return ResponseType(f'GetBookseries: Tietokantavirhe. id={series_id}',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)
    if bookseries is None:
        return ResponseType(f'GetBookseries: Sarjaa ei löydy. id={series_id}',
                            HttpResponseCode.NOT_FOUND.value)
    try:
        schema = BookseriesSchema()
        retval = schema.dump(bookseries)
    except exceptions.MarshmallowError as exp:
        app.logger.error('GetBookseries schema error: ' + str(exp))
        return ResponseType('GetBookseries: Skeemavirhe.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    return ResponseType(retval, HttpResponseCode.OK.value)


def list_bookseries() -> ResponseType:
    """
    Retrieves a list of all book series from the database.

    Returns:
        ResponseType: The response object containing the list of book series.
    """
    session = new_session()

    try:
        bookseries = session.query(Bookseries).all()
    except SQLAlchemyError as exp:
        app.logger.error('Exception in ListBookseries: ' + str(exp))
        return ResponseType(f'ListBookseries: Tietokantavirhe. id={id}',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    try:
        schema = BookseriesBriefSchema(many=True)
        retval = schema.dump(bookseries)
    except exceptions.MarshmallowError as exp:
        app.logger.error('ListBookseries schema error: ' + str(exp))
        return ResponseType('ListBookseries: Skeemavirhe.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    return ResponseType(retval, HttpResponseCode.OK.value)


def _set_parent(session: Any, bookseries: Bookseries, partof: Any,
                old_values: Union[dict, None]) -> Union[ResponseType, None]:
    """
    Set the series this one is part of. partof is the picked series, a name
    typed without picking it, or empty for none.

    Returns:
        Union[ResponseType, None]: The error to answer, None if it was set.
    """
    if isinstance(partof, dict):
        partof = partof.get('id')
        found = Bookseries.id == check_int(partof)
    else:
        partof = clean_name(partof)
        found = Bookseries.name == partof
    parent = None
    if partof:
        parent = session.query(Bookseries).filter(found).first()
        if parent is None:
            app.logger.error(f'Bookseries: Unknown parent {partof}.')
            return ResponseType(f'Yläsarjaa ei löydy: {partof}. '
                                'Valitse sarja luettelosta.',
                                HttpResponseCode.BAD_REQUEST.value)
    parent_id = parent.id if parent else None
    if parent_id != bookseries.parent_id:
        if old_values is not None:
            old = bookseries.partof
            old_values['Kuuluu sarjaan'] = old.name if old else ''
        bookseries.parent_id = parent_id
    return None


def bookseries_create(params: Any) -> ResponseType:
    """
    Creates a new book series with the given parameters.

    Args:
        params (Any): The parameters for creating the book series.

    Returns:
        ResponseType: The response containing the ID of the created book series
                      or an error message.

    Raises:
        SQLAlchemyError: If there is an error during the database transaction.
    """
    session = new_session()
    data = params['data']

    if 'name' not in data:
        app.logger.error('BookseriesCreate: Name is missing.')
        return ResponseType('BookseriesCreate: Nimi puuttuu.',
                            HttpResponseCode.BAD_REQUEST.value)

    bs = session.query(Bookseries)\
        .filter(Bookseries.name == clean_name(data['name'])).first()
    if bs:
        app.logger.error('BookseriesCreate: Name already exists.')
        return ResponseType('BookseriesCreate: Nimi on jo olemassa.',
                            HttpResponseCode.BAD_REQUEST.value)

    bookseries = Bookseries()
    bookseries.name = data['name']

    if 'orig_name' in data:
        if data['orig_name'] == '':
            orig_name = None
        else:
            orig_name = data['orig_name']
        bookseries.orig_name = orig_name

    if 'important' in data:
        if data['important'] == 0:
            important = False
        else:
            important = True
        bookseries.important = important

    if 'description' in data:
        if data['description'] == '':
            description = None
        else:
            description = data['description']
        bookseries.description = description

    if 'partof' in data:
        error = _set_parent(session, bookseries, data['partof'], None)
        if error:
            return error

    try:
        session.add(bookseries)
        session.commit()
    except SQLAlchemyError as exp:
        session.rollback()
        app.logger.error('Exception in BookseriesCreate: ' + str(exp))
        return ResponseType('BookseriesCreate: Tietokantavirhe.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    if 'links' in data:
        new_links = [x for x in data['links'] if x['link'] != '']
        for link in new_links:
            if link['link'] != '':
                new_link = BookseriesLink(bookseries_id=bookseries.id,
                                          link=link['link'],
                                          description=link['description'])
                session.add(new_link)
        try:
            session.commit()
        except SQLAlchemyError as exp:
            session.rollback()
            app.logger.error('Exception in BookseriesCreate (links): '
                             + str(exp))
            return ResponseType('Tietokantavirhe.',
                                HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    if data.get('tags'):
        error = _set_tags(session, bookseries, data['tags'], None)
        if error:
            return error
        try:
            session.commit()
        except SQLAlchemyError as exp:
            session.rollback()
            app.logger.error('Exception in BookseriesCreate (tags): '
                             + str(exp))
            return ResponseType('BookseriesCreate: Tietokantavirhe.',
                                HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    log_and_commit(session, obj=bookseries, action='Uusi')

    return ResponseType(str(bookseries.id), HttpResponseCode.CREATED.value)


def bookseries_update(params: Any) -> ResponseType:
    """
    Updates a book series with the given parameters.

    Args:
        params (Any): The parameters for the update.

    Returns:
        ResponseType: The response indicating the success or failure of the
                      update.

    Raises:
        ValueError: If the book series ID is invalid.
        ValueError: If the book series ID does not exist.
        ValueError: If the name is empty.
        ValueError: If the name already exists.
        ValueError: If there is an exception during the database commit.
    """
    session = new_session()
    data = params['data']
    old_values = {}

    bookseries_id = check_int(data['id'],
                              negative_values=False,
                              zeros_allowed=False)
    if bookseries_id is None:
        app.logger.error('BookseriesUpdate: Invalid id.')
        return ResponseType('BookseriesUpdate: Virheellinen id.',
                            HttpResponseCode.BAD_REQUEST.value)

    bookseries = session.query(Bookseries)\
        .filter(Bookseries.id == bookseries_id).first()
    if not bookseries:
        app.logger.error('BookseriesUpdate: Unknown bookseries id.')
        return ResponseType('BookseriesUpdate: Tuntematon id.',
                            HttpResponseCode.BAD_REQUEST.value)

    if 'name' in data:
        if clean_name(data['name']) == '':
            app.logger.error('BookseriesUpdate: Name cannot be empty.')
            return ResponseType('BookseriesUpdate: Nimi ei voi olla tyhjä.',
                                400)
        bs = session.query(Bookseries)\
            .filter(Bookseries.name == clean_name(data['name']))\
            .filter(Bookseries.id != bookseries_id)\
            .first()
        if bs:
            app.logger.error('BookseriesCreate: Name already exists.')
            return ResponseType('BookseriesCreate: Nimi on jo olemassa.',
                                HttpResponseCode.BAD_REQUEST.value)
        if data['name'] != bookseries.name:
            old_values['Nimi'] = bookseries.name
            bookseries.name = data['name']

    if 'orig_name' in data:
        if data['orig_name'] != bookseries.orig_name:
            old_values['Alkukielinen nimi'] = bookseries.orig_name
            if data['orig_name'] == '':
                bookseries.orig_name = None
            else:
                bookseries.orig_name = data['orig_name']

    if 'description' in data:
        if data['description'] != bookseries.description:
            old_values['Kuvaus'] = bookseries.description
            if data['description'] == '':
                bookseries.description = None
            else:
                bookseries.description = data['description']

    if 'important' in data:
        if data['important'] != bookseries.important:
            old_values['Tärkeä'] = bookseries.important
            bookseries.important = data['important']

    if 'partof' in data:
        error = _set_parent(session, bookseries, data['partof'], old_values)
        if error:
            return error

    try:
        session.commit()
    except SQLAlchemyError as exp:
        session.rollback()
        app.logger.error('Exception in BookseriesUpdate: ' + str(exp))
        return ResponseType('BookseriesUpdate: Tietokantavirhe.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    if 'links' in data:
        new_links = [x for x in data['links'] if x['link'] != '']
        if links_have_changed(bookseries.links, new_links):
            existig_links = session.query(BookseriesLink)\
                .filter(BookseriesLink.bookseries_id == bookseries.id).all()
            for link in existig_links:
                session.delete(link)
            # Add new links
            for link in new_links:
                if link['link'] != '':
                    new_link = BookseriesLink(bookseries_id=bookseries_id,
                                              link=link['link'],
                                              description=link['description'])
                    session.add(new_link)
            old_values['Linkit'] = links_old_value(existig_links)
            try:
                session.commit()
            except SQLAlchemyError as exp:
                session.rollback()
                app.logger.error('Exception in BookseriesUpdate (links): '
                                 + str(exp))
                return ResponseType(
                    'BookseriesUpdate: Tietokantavirhe.',
                    HttpResponseCode.INTERNAL_SERVER_ERROR.value)
    if 'tags' in data:
        error = _set_tags(session, bookseries, data['tags'], old_values)
        if error:
            return error
        try:
            session.commit()
        except SQLAlchemyError as exp:
            session.rollback()
            app.logger.error('Exception in BookseriesUpdate (tags): '
                             + str(exp))
            return ResponseType(
                'BookseriesUpdate: Tietokantavirhe.',
                HttpResponseCode.INTERNAL_SERVER_ERROR.value)
    log_id = log_and_commit(session,
                            obj=bookseries,
                            old_values=old_values,
                            action='Päivitys')

    if old_values and log_id == 0:
        app.logger.error('BookseriesUpdate: Failed to log changes.')

    return ResponseType('OK', HttpResponseCode.OK.value)


def bookseries_delete(series_id: str) -> ResponseType:
    """
    Deletes a book series from the database.

    Parameters:
        series_id (str): The ID of the book series to be deleted.

    Returns:
        ResponseType: The response indicating the status of the deletion
                      operation.
    """
    session = new_session()
    old_values = {}

    bookseries_id = check_int(series_id,
                              negative_values=False,
                              zeros_allowed=False)
    if bookseries_id is None:
        app.logger.error('BookseriesDelete: Invalid id.')
        return ResponseType('BookseriesDelete: Virheellinen id.',
                            HttpResponseCode.BAD_REQUEST.value)

    bookseries = session.query(Bookseries)\
        .filter(Bookseries.id == bookseries_id).first()
    if not bookseries:
        app.logger.error('BookseriesDelete: Unknown bookseries id.')
        return ResponseType('BookseriesDelete: Tuntematon id.',
                            HttpResponseCode.NOT_FOUND.value)
    old_values['Nimi'] = bookseries.name

    works = session.query(Work)\
        .filter(Work.bookseries_id == bookseries_id).all()
    if works:
        app.logger.error('BookseriesDelete: Bookseries has works.')
        return ResponseType('BookseriesDelete: Kirjasarjalla on teoksia.',
                            HttpResponseCode.BAD_REQUEST.value)

    try:
        log_id = log_changes(session,
                             obj=bookseries,
                             action='Poisto',
                             old_values=old_values)
        if log_id == 0:
            app.logger.error('BookseriesDelete: Failed to log changes.')
        # Links reference the series (no cascade), so they go first.
        session.query(BookseriesLink)\
            .filter(BookseriesLink.bookseries_id == bookseries_id)\
            .delete()
        session.query(BookseriesTag)\
            .filter(BookseriesTag.bookseries_id == bookseries_id)\
            .delete()
        session.delete(bookseries)
        session.commit()
    except SQLAlchemyError as exp:
        session.rollback()
        app.logger.error('Exception in BookseriesDelete: ' + str(exp))
        return ResponseType('BookseriesDelete: Tietokantavirhe.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    return ResponseType('OK', HttpResponseCode.OK.value)


def add_bookseries(name: str) -> Union[int, None]:
    """
    Add a book series to the database.

    Parameters:
        name (str): The name of the book series.

    Returns:
        Union[int, None]: The ID of the newly added book series if successful,
                          None otherwise.
    """
    session = new_session()
    existing = session.query(Bookseries)\
        .filter(Bookseries.name == clean_name(name))\
        .first()
    if existing:
        return existing.id
    try:
        bs = Bookseries(name=name)
        session.add(bs)
        log_changes(session, obj=bs, action='Uusi')
        session.commit()
        return bs.id
    except SQLAlchemyError as exp:
        session.rollback()
        app.logger.error('Exception in AddBookseries: ' + str(exp))
        return None


def bookseries_tag_add(series_id: int, tag_id: int) -> ResponseType:
    """Add a tag to a book series (PUT /api/bookseries/<id>/tags/<tagid>)."""
    session = new_session()
    try:
        series = session.query(Bookseries)\
            .filter(Bookseries.id == series_id).first()
        if not series:
            return ResponseType('Kirjasarjaa ei löydy',
                                HttpResponseCode.NOT_FOUND.value)
        if not session.query(Tag).filter(Tag.id == tag_id).first():
            return ResponseType('Asiasanaa ei löydy',
                                HttpResponseCode.NOT_FOUND.value)
        if session.query(BookseriesTag).filter(
                BookseriesTag.bookseries_id == series_id,
                BookseriesTag.tag_id == tag_id).first():
            return ResponseType('Asiasana on jo kirjasarjalla',
                                HttpResponseCode.OK.value)
        session.add(BookseriesTag(bookseries_id=series_id, tag_id=tag_id))
        log_tag_change(session, series, tag_id, True)
        session.commit()
    except SQLAlchemyError as exp:
        session.rollback()
        app.logger.error('Exception in BookseriesTagAdd: ' + str(exp))
        return ResponseType('BookseriesTagAdd: Tietokantavirhe.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)
    return ResponseType('Asiasana lisätty kirjasarjalle',
                        HttpResponseCode.OK.value)


def bookseries_tag_remove(series_id: int, tag_id: int) -> ResponseType:
    """Remove a tag from a series (DELETE /api/bookseries/<id>/tags/<tagid>).
    """
    session = new_session()
    try:
        row = session.query(BookseriesTag).filter(
            BookseriesTag.bookseries_id == series_id,
            BookseriesTag.tag_id == tag_id).first()
        if not row:
            return ResponseType(
                'Asiasanaa ei löydy kirjasarjalta. '
                f'series_id={series_id}, tag_id={tag_id}.',
                HttpResponseCode.BAD_REQUEST.value)
        series = session.query(Bookseries)\
            .filter(Bookseries.id == series_id).first()
        session.delete(row)
        log_tag_change(session, series, tag_id, False)
        session.commit()
    except SQLAlchemyError as exp:
        session.rollback()
        app.logger.error('Exception in BookseriesTagRemove: ' + str(exp))
        return ResponseType('BookseriesTagRemove: Tietokantavirhe.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)
    return ResponseType('Asiasana poistettu kirjasarjalta',
                        HttpResponseCode.OK.value)
