""" Editions implementation """
from typing import Any, Dict, Union
import os
from werkzeug.datastructures import FileStorage
from werkzeug.utils import secure_filename
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import selectinload
from marshmallow import exceptions
from app.api_helpers import allowed_image, unique_filename
from app.covers import resize_cover
from app.impl_helpers import objects_differ, str_differ
from app.impl_logs import log_changes, log_list_change
from app.impl_publishers import add_publisher
from app.isbn import check_isbn  # type: ignore
from app.orm_decl import (
    AntikvaariPrice,
    AntikvaariWorkProduct,
    BookCondition,
    Edition,
    EditionContributor,
    EditionShortStory,
    Work,
    BindingType,
    Format,
    Publisher,
    Pubseries,
    EditionImage,
    EditionLink,
    EditionPrice,
    ShortStory,
    UserBook,
    WorkContributor
)
from app.impl_contributors import (
    contributors_have_changed,
    update_edition_contributors,
    get_contributors_string,
    get_work_contributors,
)
from app.route_helpers import new_session
from app.model import (BindingBriefSchema, EditionSchema, ShortBriefSchema,
                       EditionBriefSchema, UserBookSchema)
from app.impl import ResponseType, check_int
from app.impl_pubseries import add_pubseries
from app.types import ContributorTarget, HttpResponseCode
from app import app
from app.thumbnails import make_thumbnail_for


# Save first edition for work
def create_first_edition(work: Work) -> Edition:
    """
    Create the first edition of a work.

    Args:
        work (Work): The work object containing the details of the work.

    Returns:
        Edition: The first edition of the work.

    """
    retval = Edition()
    retval.title = work.title
    retval.subtitle = work.subtitle
    retval.pubyear = work.pubyear or 0
    retval.work_id = work.id
    retval.editionnum = 1
    retval.version = 1
    retval.binding_id = 1
    retval.dustcover = 1
    retval.coverimage = 1
    retval.format_id = 1

    return retval


def _set_publisher(
    session: Any,
    edition: Edition,
    data: Any,
    old_values: Union[Dict[str, Any], None]
) -> Union[ResponseType, None]:
    """
    Sets the publisher for the given edition and returns a response type or
    None.

    Args:
        session: The session object.
        edition: The edition object.
        data: The data object.
        old_values: The old values.

    Returns:
        Union[ResponseType, None]: The response type or None.
    """
    if (data["publisher"] == "" or data["publisher"] is None):
        app.logger.error(f'Publisher missing for edition {edition.id}')
        return ResponseType('Kustantaja on pakollinen tieto',
                            HttpResponseCode.BAD_REQUEST.value)

    if isinstance(data["publisher"], str):
        # User added a new publisher. Front returns this as a string
        # with the name of the new publisher
        pub_id = add_publisher(session, data["publisher"])
        if not pub_id:
            app.logger.error(
                f'Internal error creating publisher for {edition.id}')
            return ResponseType(
                'Uuden kustantajan luominen ei onnistunut: '
                f'{data["publisher"]}',
                HttpResponseCode.INTERNAL_SERVER_ERROR.value)
        if old_values is not None:
            old_values["Kustantaja"] = (edition.publisher.name
                                        if edition.publisher else '')
        edition.publisher_id = pub_id
        return None

    if objects_differ(data["publisher"], edition.publisher):
        if old_values is not None:
            old_values["Kustantaja"] = (edition.publisher.name
                                        if edition.publisher else '')
        if (data["publisher"] is not None and
                "id" not in data["publisher"]):
            pub_id = check_int(data["publisher"])
            if not pub_id:
                # User added a new publisher. Front returns this as a string
                # with the name of the new publisher
                pub_id = add_publisher(session, data["publisher"])
                if not pub_id:
                    app.logger.error(
                        f'Internal error creating publisher for {edition.id}')
                    return ResponseType(
                        'Uuden kustantajan luominen ei onnistunut: '
                        f'{data["publisher"]}',
                        HttpResponseCode.INTERNAL_SERVER_ERROR.value)
        else:
            pub_id = check_int(data["publisher"]["id"])  # type: ignore
            if pub_id is None:
                app.logger.error(
                    f'Publisher missing for edition {edition.id}')
                return ResponseType('Kustantaja on pakollinen tieto',
                                    HttpResponseCode.BAD_REQUEST.value)
            publisher = session.query(Publisher).filter(
                Publisher.id == pub_id
            ).first()
            if not publisher:
                app.logger.error(
                    f'Publisher missing for edition {edition.id}')
                return ResponseType('Kustantaja on pakollinen tieto',
                                    HttpResponseCode.BAD_REQUEST.value)
        edition.publisher_id = pub_id
    return None


def _set_pubseries(
    session: Any,
    edition: Edition,
    data: Any,
    old_values: Union[Dict[str, Any], None]
) -> Union[ResponseType, None]:
    """
    Sets the pubseries of an edition.

    Args:
        session (Any): The session object for database operations.
        edition (Edition): The edition object to update.
        data (Any): The data containing the new pubseries information.
        old_values (Union[Dict[str, Any], None]): The old values of the
                                                  edition object before the
                                                  update.

    Returns:
        Union[ResponseType, None]: If the pubseries was updated successfully,
                                   returns None. Otherwise, returns a
                                   ResponseType object with an error message.
    """
    new_series = data["pubseries"]
    if (isinstance(new_series, dict) and not new_series.get("id")
            and not new_series.get("name")):
        new_series = None  # The field was cleared.
    # A dict naming a series without an id is a change too.
    changed = (isinstance(new_series, dict) and "id" not in new_series) \
        or objects_differ(new_series, edition.pubseries)
    if changed:
        ps_id = None
        if old_values is not None:
            old_values["Kustantajan sarja"] = (edition.pubseries.name
                                               if edition.pubseries else '')
        if (data["pubseries"] != "" and data["pubseries"] is not None and
                isinstance(data["pubseries"], str)):
            # User added a new pubseries. Front returns this as a string
            # in the bookseries field so we need to create a new pubseries
            # to the # database first.
            if edition.publisher_id:
                ps_id = add_pubseries(data["pubseries"],
                                      edition.publisher_id)
        else:
            series = data["pubseries"]
            if (not series or
                    (not series.get("id") and not series.get("name"))):
                # User cleared the field -> remove pubseries
                edition.pubseries_id = None
                return None
            ps_id = check_int(data["pubseries"]["id"])
            if ps_id is not None:
                ps = session.query(Pubseries)\
                    .filter(Pubseries.id == ps_id).first()
                if not ps:
                    app.logger.error('_set_pubseries: Pubseries not found. '
                                     f'id={ps_id}')
                    return ResponseType('Kustantajan sarjaa ei löydy. '
                                        f'id={ps_id}',
                                        HttpResponseCode.BAD_REQUEST.value)
        edition.pubseries_id = ps_id
    return None


def get_edition(edition_id: int) -> Any:
    """
    Gets an edition from the database.

    Args:
        edition_id (int): The ID of the edition to be retrieved.

    Returns:
        Any: The retrieved edition or None if not found.
    """
    session = new_session()
    edition = session.query(Edition).filter(Edition.id == edition_id).first()
    if not edition:
        app.logger.error(f"Edition not found. id={edition_id}")
        return ResponseType("Painosta ei löydy.",
                            HttpResponseCode.NOT_FOUND.value)
    schema = EditionSchema()
    retval = schema.dump(edition)
    return ResponseType(retval, HttpResponseCode.OK.value)


# Save new edition to database. Params requires work_id parameter.
def create_edition(params: Any) -> ResponseType:
    """
    Creates a new edition based on the provided parameters.

    Args:
        params (Any): The parameters for creating the edition.

    Returns:
        ResponseType: The response containing the created edition ID or an
                      error message.
    """
    session = new_session()
    data = params["data"]

    if "work_id" not in data:
        app.logger.error("Work_id not found.")
        return ResponseType("Teoksen id (work_id) puuttuu.",
                            HttpResponseCode.BAD_REQUEST.value)

    # Check that work exists
    work_id = check_int(data["work_id"],
                        zeros_allowed=False,
                        negative_values=False)
    if not work_id:
        app.logger.error(
            'create_edition: Invalid work_id. '
            f'work_id={data["work_id"]}'
        )
        return ResponseType(f'Virheellinen teoksen id. id={data["work_id"]}',
                            HttpResponseCode.BAD_REQUEST.value)
    work = session.query(Work).filter(Work.id == work_id).first()
    if not work:
        app.logger.error(
            'Work not found. id={data["work_id"]}'
        )
        return ResponseType(f'Teosta ei löydy. id={data["work_id"]}',
                            HttpResponseCode.BAD_REQUEST.value)

    bindings = session.query(BindingType).all()
    formats = session.query(Format).all()

    edition = Edition()
    if "title" in data:
        edition.title = data["title"]
    if "subtitle" in data:
        edition.subtitle = data["subtitle"]
    # Check that pubyear exists (required)
    if "pubyear" not in data:
        app.logger.error("Pubyear not found.")
        return ResponseType("Julkaisuvuosi (pubyear) puuttuu.",
                            HttpResponseCode.BAD_REQUEST.value)
    pubyear: Union[int, None] = check_int(value=data["pubyear"])
    if not pubyear:
        app.logger.error(
            'create_edition: Invalid pubyear. '
            f'pubyear={data["pubyear"]}'
        )
        return ResponseType(
            f'Julkaisuvuosi on virheellinen. pubyear={data["pubyear"]}',
            HttpResponseCode.BAD_REQUEST.value
        )
    edition.pubyear = pubyear
    if "editionnum" in data:
        editionnum = check_int(data["editionnum"])
        # if not editionnum:
        #     app.logger.error(
        #         'create_edition: Invalid edition number. edition '
        #         f'number={data["editionnum"]}'
        #     )
        #     return ResponseType(
        #         'Painosnumero on virheellinen. '
        #         f'Painosnumero={data["editionnum"]}',
        #         HttpResponseCode.BAD_REQUEST.value
        #     )
        edition.editionnum = editionnum
    if "version" in data:
        version = check_int(data["version"])
        if not version:
            version = 1
        edition.version = version
    if "publisher" in data and data["publisher"] is not None:
        result = _set_publisher(session, edition, data, None)
        if result:
            return result

    if "isbn" in data:
        isbn = data["isbn"]
        if isbn not in [None, ""]:
            if not check_isbn(data["isbn"]):
                app.logger.error(
                    'Invalid ISBN. '
                    f'ISBN={isbn}'
                )
                return ResponseType('Virheellinen ISBN.',
                                    HttpResponseCode.BAD_REQUEST.value)
        elif isbn == "":
            isbn = None
        edition.isbn = isbn

    # Publisher's series, not required
    if "pubseries" in data:
        result = _set_pubseries(session, edition, data, None)
        if result is not None:
            app.logger.error('Failed to set pubseries for new edition')
            return result

    if "pubseriesnum" in data:
        edition.pubseriesnum = check_int(data["pubseriesnum"])
    if "coll_info" in data:
        # This is not really used anywhere, but it's here for completeness
        edition.coll_info = data["coll_info"]
    if "pages" in data:
        edition.pages = check_int(data["pages"], negative_values=False)
    if "binding" in data and "id" in data["binding"]:
        # Invalid binding id will just set binding to None
        edition.binding_id = check_int(
            data["binding"]["id"], allowed=[b.id for b in bindings]
        )
    else:
        edition.binding_id = bindings[0].id

    if "format" in data and data["format"] is not None:
        # Invalid format id will just set format to None
        edition.format_id = check_int(
            data["format"]["id"], allowed=[f.id for f in formats]
        )
    else:
        edition.format_id = formats[0].id

    if "size" in data:
        edition.size = check_int(data["size"], negative_values=False)
    if "dustcover" in data:
        dustcover: Union[int, None] = check_int(data["dustcover"],
                                                allowed=[1, 2, 3])
        if dustcover:
            edition.dustcover = dustcover
        else:
            # Default value
            edition.dustcover = 1
    if "coverimage" in data:
        coverimage: Union[int, None] = check_int(data["coverimage"],
                                                 allowed=[1, 2, 3])
        if coverimage:
            edition.coverimage = coverimage
        else:
            # Default value
            edition.coverimage = 1

    if "printedin" in data:
        printedin: Union[str, None] = data["printedin"]
        if printedin == "":
            printedin = None
        edition.printedin = printedin

    if "misc" in data:
        edition.misc = data["misc"]
    if "imported_string" in data:
        edition.imported_string = data["imported_string"]

    if "verified" in data:
        edition.verified = data["verified"]

    edition.work_id = work_id
    try:
        session.add(edition)
        session.commit()
    except SQLAlchemyError as e:
        session.rollback()
        app.logger.error(f"{e}")
        return ResponseType("Tietokantavirhe.",
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    # Contributors
    if "contributors" in data:
        contributors = get_work_contributors(session, edition.work_id)
        for contrib in data["contributors"]:
            if ("person" in contrib and "id" in contrib["person"] and
                    contrib["person"]["id"] != 0):
                contributors.append(contrib)
        update_edition_contributors(session, edition, contributors)
    try:
        session.commit()
    except SQLAlchemyError as e:
        session.rollback()
        app.logger.error({e})
        return ResponseType("Tietokantavirhe.",
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    log_changes(session, obj=edition, action="Uusi")
    session.commit()

    return ResponseType(str(edition.id), HttpResponseCode.CREATED.value)


# Save changes to edition to database.
def update_edition(params: Any) -> ResponseType:
    """ Update edition in database. """
    retval = ResponseType("", HttpResponseCode.OK.value)
    session = new_session()
    old_values = {}
    data = params["data"]
    edition_id = check_int(data["id"])

    edition = session.query(Edition).filter(Edition.id == edition_id).first()
    if not edition:
        app.logger.error(f"update_edition: Edition {edition_id} not found.")
        return ResponseType(f"Painosta {edition_id} ei löydy.",
                            HttpResponseCode.NOT_FOUND.value)

    bindings = session.query(BindingType).all()
    formats = session.query(Format).all()

    # Title, required field, cannot be empty
    if "title" in data and str_differ(data["title"], edition.title):
        if not data["title"] or not str(data["title"]).strip():
            app.logger.error("update_edition: Title is empty.")
            return ResponseType("Otsikko ei voi olla tyhjä.",
                                HttpResponseCode.BAD_REQUEST.value)
        old_values["Nimeke"] = edition.title
        edition.title = data["title"]

    # Subtitle, not required
    if "subtitle" in data and str_differ(data["subtitle"], edition.subtitle):
        old_values["Alaotsikko"] = edition.subtitle
        subtitle: Union[str, None] = data["subtitle"]
        if subtitle == "":
            subtitle = None
        edition.subtitle = subtitle

    # Pubyear, required field
    if "pubyear" in data:
        pubyear = check_int(data['pubyear'])
        if pubyear is not None:
            if pubyear != edition.pubyear:
                old_values["Kustannusvuosi"] = edition.pubyear
            edition.pubyear = pubyear
        else:
            app.logger.error("update_edition: Pubyear is empty.")
            return ResponseType("Julkaisuvuosi ei voi olla tyhjä.",
                                HttpResponseCode.BAD_REQUEST.value)

    # Publisher, required field. Has to exist in database.
    if "publisher" in data and data["publisher"] is not None:
        result = _set_publisher(session, edition, data, old_values)
        if result:
            return result

    editionnum = check_int(data["editionnum"])
    # if editionnum is None:
    #     app.logger.error("update_edition: Invalid editionnum.")
    #     return ResponseType("Virheellinen painosnumero.",
    #                         HttpResponseCode.BAD_REQUEST.value)
    if editionnum != edition.editionnum:
        old_values["Painosnro"] = edition.editionnum
    edition.editionnum = editionnum

    # Version (laitos), not required
    if "version" in data:
        if data["version"] == "":
            data["version"] = None
        if data["version"] != edition.version:
            version = check_int(data["version"])
            if version is None and data["version"] is not None:
                # Trying to set a value but it's not an integer
                app.logger.error("update_edition: Invalid version.")
                return ResponseType("Virheellinen laitos.",
                                    HttpResponseCode.BAD_REQUEST.value)
            old_values["Laitosnro"] = edition.version
            edition.version = version if version is not None else 1

    # ISBN, not required
    if "isbn" in data and str_differ(data["isbn"], edition.isbn):
        old_values["ISBN"] = edition.isbn
        isbn: Union[str, None] = data["isbn"]
        if isbn == "" or isbn is None:
            isbn = None
        else:
            if not check_isbn(isbn):
                app.logger.error("update_edition: Invalid ISBN: {isbn}.")
                return ResponseType("Virheellinen ISBN.",
                                    HttpResponseCode.BAD_REQUEST.value)
        edition.isbn = isbn

    # Number of pages, not required
    if "pages" in data and data["pages"] != edition.pages:
        pages = check_int(data["pages"], negative_values=False)
        if pages is None and data["pages"] is not None:
            # Trying to set a value but it's not an integer
            app.logger.error("update_edition: Invalid pages.")
            return ResponseType("Virheellinen sivumäärä.",
                                HttpResponseCode.BAD_REQUEST.value)
        # Either removing value or setting a new one
        old_values["Sivuja"] = edition.pages
        edition.pages = pages

    # Binding type, required field. Has to exist in database.
    if "binding" in data and data["binding"] is not None:
        if data["binding"]["id"] != edition.binding_id:
            binding_id = check_int(
                data["binding"]["id"], allowed=[b.id for b in bindings]
            )
            if binding_id is None:
                app.logger.error("update_edition: Invalid binding.")
                return ResponseType("Virheellinen sidonta.",
                                    HttpResponseCode.BAD_REQUEST.value)
            old_values["Sidonta"] = edition.binding.name
            edition.binding_id = binding_id

    # Edition format, required field. Has to exist in database.
    if ("format" in data
            and data["format"] is not None
            and "id" in data["format"]
            and data["format"]["id"] != edition.format_id):
        format_id = check_int(
            data["format"]["id"], allowed=[f.id for f in formats]
        )
        if format_id is None:
            app.logger.error("update_edition: Invalid format.")
            return ResponseType("Virheellinen formaatti.",
                                HttpResponseCode.BAD_REQUEST.value)
        old_values["Formaatti"] = edition.format.name
        edition.format_id = format_id

    # Size (height in cm), not required
    if "size" in data and data["size"] != edition.size:
        size = check_int(data["size"], negative_values=False)
        if size is None and data["size"] is not None:
            # Trying to set a value but it's not an integer
            app.logger.error("update_edition: Invalid size.")
            return ResponseType("Virheellinen koko.",
                                HttpResponseCode.BAD_REQUEST.value)
        # Either removing value or setting a new one
        old_values["Koko"] = edition.size
        edition.size = size

    # Print location, not required
    if ("printedin" in data and
            str_differ(data["printedin"], edition.printedin)):
        old_values["Painopaikka"] = edition.printedin
        printedin: Union[str, None] = data["printedin"]
        if printedin == "":
            printedin = None
        edition.printedin = printedin

    # Publisher's series, not required
    if "pubseries" in data:
        result = _set_pubseries(session, edition, data, old_values)
        if result:
            session.rollback()
            return result

    # Publisher's series number, not required
    if "pubseriesnum" in data and data["pubseriesnum"] != edition.pubseriesnum:
        pubseriesnum = check_int(data["pubseriesnum"])
        if pubseriesnum is None and data["pubseriesnum"] is not None:
            # Trying to set a value but it's not an integer
            app.logger.error("update_edition: Invalid pubseriesnum.")
            return ResponseType("Virheellinen sarjan numero.",
                                HttpResponseCode.BAD_REQUEST.value)
        old_values["Kustantajan sarjan numero"] = edition.pubseriesnum
        edition.pubseriesnum = pubseriesnum

    # Whether the book has a dustcover, not required
    if "dustcover" in data and data["dustcover"] != edition.dustcover:
        dustcover = check_int(data["dustcover"], allowed=[1, 2, 3])
        if dustcover is None:
            app.logger.error("update_edition: Invalid dustcover.")
            return ResponseType("Virheellinen kansipaperin tyyppi.",
                                HttpResponseCode.BAD_REQUEST.value)
        if edition.dustcover == 1:
            old_value = "Ei tietoa"
        elif edition.dustcover == 2:
            old_value = "Kyllä"
        else:
            old_value = "Ei"
        old_values["Kansipaperi"] = old_value
        edition.dustcover = dustcover

    # Whether the book has a cover image, not required.
    # This is used for hardcovers only.
    if "coverimage" in data and data["coverimage"] != edition.coverimage:
        coverimage = check_int(data["coverimage"], allowed=[1, 2, 3])
        if coverimage is None:
            app.logger.error("update_edition: Invalid coverimage.")
            return ResponseType("Virheellinen kansikuvan tyyppi.",
                                HttpResponseCode.BAD_REQUEST.value)
        if edition.coverimage == 1:
            old_value = "Ei tietoa"
        elif edition.coverimage == 2:
            old_value = "Ei"
        else:
            old_value = "Kyllä"
        old_values["Ylivetokansi"] = old_value
        edition.coverimage = coverimage

    # Miscellanous notes, not required
    if "misc" in data and str_differ(data["misc"], edition.misc):
        old_values["Muuta"] = edition.misc
        misc: Union[str, None] = data["misc"]
        if misc == "":
            misc = None
        edition.misc = misc

    # Holds string where data was originally extracted from. Also used for
    # source.
    if ("imported_string" in data
            and str_differ(data["imported_string"], edition.imported_string)):
        old_values["Lähde"] = edition.imported_string
        imported_string = data["imported_string"]
        if imported_string == "":
            imported_string = ''
        edition.imported_string = imported_string

    if "verified" in data and data["verified"] != edition.verified:
        if edition.verified:
            old_values["Tarkastettu"] = "Kyllä"
        else:
            old_values["Tarkastettu"] = "Ei"
        edition.verified = data["verified"]

    if "contributors" in data:
        if contributors_have_changed(edition.contributions,
                                     data["contributors"]):
            changes = update_edition_contributors(
                session, edition, data["contributors"]
            )
            if changes:
                # We check for invalid values in updateEditionContributors and
                # only log this if there were any updates.
                old_values["Tekijät"] = get_contributors_string(
                    edition.contributions, ContributorTarget.EDITION)

    if len(old_values) == 0:
        # No changes
        session.rollback()
        return retval

    log_changes(session=session,
                obj=edition,
                action="Päivitys",
                old_values=old_values)

    try:
        session.add(edition)
    except SQLAlchemyError as exp:
        session.rollback()
        app.logger.error("update_edition: " + str(exp))
        return ResponseType(
            "update_edition: Tietokantavirhe. id={edition.id}.",
            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    try:
        session.commit()
    except SQLAlchemyError as exp:
        session.rollback()
        app.logger.error("update_edition: " + str(exp))
        return ResponseType(
            f"update_edition: Tietokantavirhe. id={edition.id}",
            HttpResponseCode.INTERNAL_SERVER_ERROR.value,
        )

    return retval


def get_bindings() -> ResponseType:
    """
    Retrieves all bindings from the database.

    Returns
    -------
    ResponseType
        A ResponseType object containing the retrieved bindings.
    """
    session = new_session()
    try:
        bindings = session.query(BindingType).all()
    except SQLAlchemyError as exp:
        app.logger.error("binding_get_all: " + str(exp))
        return ResponseType("binding_get_all: Tietokantavirhe.",
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)
    try:
        schema = BindingBriefSchema(many=True)
        retval = schema.dump(bindings)
    except exceptions.MarshmallowError as exp:
        app.logger.error("binding_get_all: " + str(exp))
        return ResponseType("binding_get_all: Tietokantavirhe.",
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)
    return ResponseType(retval, HttpResponseCode.OK.value)


def delete_edition(session: Any, edition_id: int) -> bool:  # noqa: C901
    """
    Deletes an edition from the database.

    Args:
        session (Any): The database session.
        edition_id (int): The ID of the edition to be deleted.

    Returns:
        bool: True if the edition was successfully deleted, False otherwise.
    """
    try:
        session.query(EditionImage).filter(
            EditionImage.edition_id == edition_id
        ).delete()
        session.query(EditionLink)\
            .filter(EditionLink.edition_id == edition_id)\
            .delete()
        session.query(EditionPrice).filter(
            EditionPrice.edition_id == edition_id
        ).delete()
        session.query(EditionContributor).filter(
            EditionContributor.edition_id == edition_id
        ).delete()
        session.query(EditionShortStory).filter(
            EditionShortStory.edition_id == edition_id
        ).delete()
        session.query(AntikvaariPrice).filter(
            AntikvaariPrice.edition_id == edition_id
        ).delete()
        session.query(UserBook).filter(
            UserBook.edition_id == edition_id
        ).delete()
        session.query(Edition).filter(Edition.id == edition_id).delete()
    except SQLAlchemyError as exp:
        app.logger.error("delete_edition: " + str(exp))
        return False
    return True


def edition_delete(edition_id: str) -> ResponseType:
    """
    Deletes an edition with the given edition_id.

    Args:
        edition_id (str): The ID of the edition to be deleted.

    Returns:
        ResponseType: The response type indicating the success or failure of
                      the deletion.
    """
    session = new_session()
    old_values = {}
    int_id = check_int(edition_id, zeros_allowed=False, negative_values=False)
    if int_id is None:
        app.logger.error("edition_delete: Invalid id. id={id}")
        return ResponseType("edition_delete: Virheellinen id.",
                            HttpResponseCode.BAD_REQUEST.value)

    edition = session.query(Edition).filter(Edition.id == int_id).first()
    if not edition:
        app.logger.error(
            f"edition_delete: Edition not found. id={int_id}"
        )
        return ResponseType("edition_delete: Painosta ei löydy.",
                            HttpResponseCode.NOT_FOUND.value)

    # Check if this is the last edition for the work
    work_id = edition.work_id if edition else None

    if work_id:
        edition_count = session.query(Edition.id)\
            .filter(Edition.work_id == work_id)\
            .count()
        if edition_count <= 1:
            app.logger.error(
                f"edition_delete: Cannot delete last edition. "
                f"work_id={work_id}"
            )
            return ResponseType(
                "Teoksen viimeistä painosta ei voi poistaa.",
                HttpResponseCode.BAD_REQUEST.value)

    if not edition.version:
        version = "1"
    else:
        version = str(edition.version)
    old_values["Painos"] = (
        "-Painos: " + str(edition.editionnum) + ", Laitos: " + version
    )
    log_changes(
        session=session, obj=edition, action="Poisto", old_values=old_values
    )
    success = delete_edition(session, int_id)  # type: ignore
    if not success:
        # Also drops the log rows, which are in the same transaction.
        session.rollback()
        app.logger.error("Exception in edition_delete, id={edition_id}")
        return ResponseType("edition_delete: Tietokantavirhe.",
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    session.commit()

    return ResponseType("Poisto onnistui.", HttpResponseCode.OK.value)


def edition_image_upload(editionid: str, image: FileStorage) -> ResponseType:
    """
    Uploads an image for a specific edition.

    Args:
        editionid (str): The ID of the edition.
        image (FileStorage): The image file to be uploaded.

    Returns:
        ResponseType: The response object indicating the status of the upload.
    """
    old_values: Dict[str, Union[str, None]] = {}
    int_id = check_int(editionid,
                       zeros_allowed=False,
                       negative_values=False)

    if int_id is None:
        return ResponseType("edition_image_upload: Virheellinen id.",
                            HttpResponseCode.BAD_REQUEST.value)
    image_name = image.filename

    if image_name is None or image_name == "":
        return ResponseType("edition_image_upload: Kuvan nimi puuttuu.",
                            HttpResponseCode.BAD_REQUEST.value)
    assert image_name is not None

    if not allowed_image(image_name):
        return ResponseType("edition_image_upload: Virheellinen kuvan tyyppi.",
                            HttpResponseCode.BAD_REQUEST.value)

    filename = unique_filename(app.config["BOOKCOVER_SAVELOC"],
                               secure_filename(image_name))
    saved = os.path.join(app.config["BOOKCOVER_SAVELOC"], filename)
    image.save(saved)
    try:
        readable = resize_cover(saved)
    except OSError as exp:
        os.remove(saved)
        app.logger.error(f"edition_image_upload, id={int_id}: {exp}")
        return ResponseType("Tiedoston tallennus epäonnistui",
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)
    if not readable:
        os.remove(saved)
        return ResponseType("Kuvaa ei voitu lukea",
                            HttpResponseCode.BAD_REQUEST.value)

    session = new_session()
    file_loc = app.config["BOOKCOVER_DIR"] + filename
    make_thumbnail_for(file_loc)
    edition_image = EditionImage(edition_id=int_id, image_src=file_loc)
    old_values["Kansikuva"] = f"Lisätty: {edition_image.image_src}"
    try:
        session.add(edition_image)
        session.commit()
    except SQLAlchemyError as exp:
        session.rollback()
        app.logger.error(f"edition_image_upload, id={int_id}: \
                          {exp}")
        return ResponseType("edition_image_upload: Tietokantavirhe.",
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    edition = session.query(Edition).filter(Edition.id == int_id).first()
    log_changes(session=session,
                obj=edition,
                action="Päivitys",
                old_values=old_values)
    session.commit()
    return ResponseType("Kuvan lisäys onnistui.", HttpResponseCode.OK.value)


def edition_image_delete(editionid: str, imageid: str) -> ResponseType:
    """Delete image from edition.
    @param editionid: Edition id
    @param imageid: Image id
    """
    session = new_session()

    int_id = check_int(editionid,
                       zeros_allowed=False,
                       negative_values=False)
    if int_id is None:
        return ResponseType("edition_image_delete: Virheellinen painoksen id.",
                            HttpResponseCode.BAD_REQUEST.value)
    image_id = check_int(imageid, zeros_allowed=False, negative_values=False)
    if image_id is None:
        return ResponseType("edition_image_delete: Virheellinen kuvan id.",
                            HttpResponseCode.BAD_REQUEST.value)

    edition = session.query(Edition).filter(Edition.id == int_id).first()
    edition_image = session.query(EditionImage)\
        .filter(EditionImage.id == image_id)\
        .first()
    if edition_image is None:
        return ResponseType("edition_image_delete: Kuvaa ei löydy.",
                            HttpResponseCode.NOT_FOUND.value)

    old_values = {}
    old_values["Kansikuva"] = edition_image.image_src
    # The edition itself stays, so this is an update, not a deletion.
    log_id = log_changes(
        session=session, obj=edition, action="Päivitys", old_values=old_values
    )
    if log_id == 0:
        app.logger.error('edition_image_delete: Failed to log changes.')

    try:
        session.delete(edition_image)
        session.commit()
    except SQLAlchemyError as exp:
        session.rollback()
        app.logger.error(f"edition_image_delete: {exp}")
        return ResponseType("edition_image_delete: Tietokantavirhe.",
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    return ResponseType("Kuvan poisto onnistui.", HttpResponseCode.OK.value)


def edition_shorts(edition_id: str) -> ResponseType:
    """
    Retrieves a list of short stories for a given edition.

    Args:
        edition_id (str): The ID of the edition.

    Returns:
        ResponseType: A response object containing the list of short stories.
    """
    session = new_session()
    try:
        shorts = session.query(ShortStory)\
            .join(EditionShortStory,
                  EditionShortStory.shortstory_id == ShortStory.id)\
            .filter(EditionShortStory.edition_id == edition_id)\
            .order_by(EditionShortStory.order_num)\
            .all()
    except SQLAlchemyError as exp:
        app.logger.error(f'edition_shorts(): {str(exp)}')
        return ResponseType('edition_shorts: Tietokantavirhe',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    try:
        schema = ShortBriefSchema(many=True)
        retval = schema.dump(shorts)
    except exceptions.MarshmallowError as exp:
        app.logger.error(f'edition_shorts(): {str(exp)}')
        return ResponseType('edition_shorts: Tietokantavirhe',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    return ResponseType(retval, HttpResponseCode.OK.value)


def save_edition_shorts(edition_id: int, short_ids: list[int]) -> ResponseType:
    """Replace the short story list for a single edition.

    Unlike save_work_shorts, this only affects the given edition and
    leaves all other editions of the same work untouched.

    Args:
        edition_id: ID of the edition to update.
        short_ids:  Ordered list of short story IDs to associate.

    Returns:
        ResponseType: 'OK' on success, error otherwise.
    """
    session = new_session()

    try:
        edition = session.query(Edition)\
            .filter(Edition.id == edition_id).first()
        if not edition:
            return ResponseType(
                f'Painosta ei löydy: {edition_id}',
                HttpResponseCode.NOT_FOUND.value,
            )
    except SQLAlchemyError as exp:
        app.logger.error(f'save_edition_shorts() lookup: {exp}')
        return ResponseType(
            f'Tietokantavirhe: {exp}',
            HttpResponseCode.INTERNAL_SERVER_ERROR.value,
        )

    try:
        old_ids = [row[0] for row in
                   session.query(EditionShortStory.shortstory_id)
                   .filter(EditionShortStory.edition_id == edition_id)
                   .order_by(EditionShortStory.order_num).all()]
        session.query(EditionShortStory)\
            .filter(EditionShortStory.edition_id == edition_id)\
            .delete(synchronize_session='fetch')
    except SQLAlchemyError as exp:
        session.rollback()
        app.logger.error(f'save_edition_shorts() delete: {exp}')
        return ResponseType(
            f'Tietokantavirhe: {exp}',
            HttpResponseCode.INTERNAL_SERVER_ERROR.value,
        )

    try:
        for order_num, short_id in enumerate(short_ids, 1):
            ess = EditionShortStory(
                edition_id=edition_id,
                shortstory_id=short_id,
                order_num=order_num,
            )
            session.add(ess)
        log_list_change(session, edition, 'Novellit', old_ids, short_ids,
                        ShortStory)
        session.commit()
    except SQLAlchemyError as exp:
        session.rollback()
        app.logger.error(f'save_edition_shorts() insert: {exp}')
        return ResponseType(
            f'Tietokantavirhe: {exp}',
            HttpResponseCode.INTERNAL_SERVER_ERROR.value,
        )

    return ResponseType('OK', HttpResponseCode.OK.value)


def get_latest_editions(count: int) -> ResponseType:
    """
    Retrieves the latest editions from the database.

    Args:
        count (int): The number of editions to retrieve.

    Returns:
        ResponseType: The response object containing the list of editions.
    """
    session = new_session()
    try:
        # Batch-load everything EditionBriefSchema (and its nested
        # WorkBriefSchema/WorkEditionBriefSchema) touches so serializing
        # doesn't issue a lazy-load query per relationship per row — this
        # endpoint was issuing >1000 individual SELECTs for 60 editions
        # before this (same pattern as the fix in impl_stats.py).
        editions = (
            session.query(Edition)
            .options(
                selectinload(Edition.editors),
                selectinload(Edition.translators),
                selectinload(Edition.contributions).selectinload(
                    EditionContributor.person
                ),
                selectinload(Edition.contributions).selectinload(
                    EditionContributor.real_person
                ),
                selectinload(Edition.contributions).selectinload(
                    EditionContributor.role
                ),
                selectinload(Edition.images),
                selectinload(Edition.publisher),
                selectinload(Edition.owners),
                selectinload(Edition.wishlisted),
                selectinload(Edition.binding),
                selectinload(Edition.work)
                .selectinload(Work.contributions)
                .selectinload(WorkContributor.person),
                selectinload(Edition.work)
                .selectinload(Work.contributions)
                .selectinload(WorkContributor.real_person),
                selectinload(Edition.work)
                .selectinload(Work.contributions)
                .selectinload(WorkContributor.role),
                selectinload(Edition.work)
                .selectinload(Work.editions)
                .selectinload(Edition.editors),
                selectinload(Edition.work)
                .selectinload(Work.editions)
                .selectinload(Edition.translators),
                selectinload(Edition.work)
                .selectinload(Work.editions)
                .selectinload(Edition.contributions)
                .selectinload(EditionContributor.person),
                selectinload(Edition.work)
                .selectinload(Work.editions)
                .selectinload(Edition.contributions)
                .selectinload(EditionContributor.real_person),
                selectinload(Edition.work)
                .selectinload(Work.editions)
                .selectinload(Edition.contributions)
                .selectinload(EditionContributor.role),
                selectinload(Edition.work)
                .selectinload(Work.editions)
                .selectinload(Edition.images),
                selectinload(Edition.work)
                .selectinload(Work.editions)
                .selectinload(Edition.publisher),
                selectinload(Edition.work)
                .selectinload(Work.editions)
                .selectinload(Edition.owners),
                selectinload(Edition.work)
                .selectinload(Work.editions)
                .selectinload(Edition.wishlisted),
                selectinload(Edition.work).selectinload(Work.genres),
                selectinload(Edition.work).selectinload(Work.bookseries),
                selectinload(Edition.work).selectinload(Work.tags),
                selectinload(Edition.work).selectinload(Work.language_name),
            )
            .order_by(Edition.id.desc())
            .limit(count)
            .all()
        )
    except SQLAlchemyError as exp:
        app.logger.error(f'get_latest_editions: {str(exp)}')
        return ResponseType('get_latest_editions: Tietokantavirhe',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    try:
        schema = EditionBriefSchema(many=True)
        retval = schema.dump(editions)
    except exceptions.MarshmallowError as exp:
        app.logger.error(f'Exception in get_latest_editions(): {str(exp)}')
        return ResponseType('get_latest_editions: Tietokantavirhe',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    return ResponseType(retval, HttpResponseCode.OK.value)


def editionowner_get(editionid: int, userid: int) -> ResponseType:
    """
    Get the owner of an edition.
    """
    retval = []
    session = new_session()
    try:
        edition = session.query(UserBook)\
            .filter(UserBook.edition_id == editionid)\
            .filter(UserBook.user_id == userid)\
            .filter(UserBook.condition_id > 0)\
            .filter(UserBook.condition_id < 6)\
            .first()
    except SQLAlchemyError as exp:
        app.logger.error(f"editionowner_get: {str(exp)}")
    try:
        schema = UserBookSchema()
        if edition:
            retval = schema.dump(edition)
    except exceptions.MarshmallowError as exp:
        app.logger.error(f"editionowner_get: {str(exp)}")
        return ResponseType("editionowner_get: Tietokantavirhe.",
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    return ResponseType(retval, HttpResponseCode.OK.value)


def _attach_best_prices(session: Any, books: list, wishlist: bool) -> None:
    """Populate best_price, match_quality, and has_linked_products on each book
    dict in-place.
    """
    from app.impl_pricing import (  # local import avoids circularity
        calculate_match_quality, _QUALITY_RANK,
        _closest_sibling_prices, _downgrade_quality,
    )
    edition_ids = [b['edition_id'] for b in books]
    editions_map = {
        e.id: e
        for e in session.query(Edition)
        .filter(Edition.id.in_(edition_ids))
        .all()
    }

    # Collect work_ids for all editions, then find which works have linked
    # products
    work_ids = list({e.work_id for e in editions_map.values() if e.work_id})
    linked_work_ids = {
        row[0]
        for row in session.query(AntikvaariWorkProduct.work_id)
        .filter(AntikvaariWorkProduct.work_id.in_(work_ids))
        .distinct()
        .all()
    }

    # All sibling editions per work (needed for close-edition fallback)
    work_editions: dict = {}
    for e in (
        session.query(Edition).filter(Edition.work_id.in_(work_ids)).all()
    ):
        work_editions.setdefault(e.work_id, []).append(e)

    # Prices for every edition in those works (not just owned ones)
    all_sib_ids = [e.id for eds in work_editions.values() for e in eds]
    prices_by_edition: dict = {}
    for p in session.query(AntikvaariPrice).filter(
        AntikvaariPrice.edition_id.in_(all_sib_ids)
    ).all():
        prices_by_edition.setdefault(p.edition_id, []).append(p)

    for book in books:
        edition = editions_map.get(book['edition_id'])
        book['has_linked_products'] = bool(
            edition and edition.work_id in linked_work_ids
        )
        if not edition:
            continue
        price_rows = prices_by_edition.get(book['edition_id'], [])
        use_close = False
        close_edition = None
        close_levels = 1
        if not price_rows:
            sibling = _closest_sibling_prices(
                edition,
                work_editions.get(edition.work_id, []),
                prices_by_edition,
            )
            if sibling:
                close_edition, price_rows, close_levels = sibling
                use_close = True
        if not price_rows:
            continue
        # K0 (wishlisted) means no owned copy — don't use condition in matching
        target = None if wishlist else book['condition_name']
        best_rank = 999
        best_price = None
        best_quality = None
        best_updated = None
        for p in price_rows:
            q = calculate_match_quality(
                close_edition if use_close else edition,
                p.condition,
                None, None, None,
                target,
            )
            if use_close:
                q = _downgrade_quality(q, close_levels)
            rank = _QUALITY_RANK.get(q, 3)
            pval = float(p.price)
            p_ts = p.last_updated.timestamp() if p.last_updated else 0.0
            b_ts = best_updated.timestamp() if best_updated else 0.0
            newer = p_ts > b_ts
            cheaper = p_ts == b_ts and (
                best_price is None or pval < best_price
            )
            if rank < best_rank or (rank == best_rank and (newer or cheaper)):
                best_rank, best_price, best_quality, best_updated = (
                    rank,
                    pval,
                    q,
                    p.last_updated,
                )
        book['best_price'] = best_price
        book['match_quality'] = best_quality


def editionowner_getowned(userid: int, wishlist: bool = False) -> ResponseType:
    """
    Get books owned by user.
    """
    books = None
    retval = []
    session = new_session()
    stmt = 'SELECT userbook.description, edition.id as edition_id, '
    stmt += 'edition.title, edition.version, '
    stmt += 'edition.editionnum, edition.pubyear, bookcondition.value, '
    stmt += 'work.author_str, publisher_id as publisher_id, '
    stmt += 'publisher.name as publisher_name, '
    stmt += 'work.id as work_id, '
    stmt += 'bookcondition.name as condition_name '
    stmt += 'FROM userbook '
    stmt += 'JOIN edition on userbook.edition_id = edition.id '
    stmt += 'JOIN bookcondition on userbook.condition_id = bookcondition.id '
    stmt += 'JOIN work on work.id = edition.work_id '
    stmt += 'LEFT JOIN publisher on edition.publisher_id = publisher.id '
    stmt += 'WHERE userbook.user_id = :userid '
    if (wishlist is False):
        stmt += 'and userbook.condition_id > 0 and userbook.condition_id <= 5 '
    else:
        stmt += 'and userbook.condition_id = 6 '
    stmt += 'ORDER BY author_str, title, pubyear'

    try:
        books = session.execute(text(stmt), {'userid': userid}).all()
    except SQLAlchemyError as exp:
        app.logger.error(f"editionowner_getowned: {str(exp)}")
    try:

        if books:
            for book in books:
                description = book[0]
                edition_id = book[1]
                title = book[2]
                version = book[3]
                editionnum = book[4]
                pubyear = book[5]
                value = book[6]
                author_str = book[7]
                publisher_id = book[8]
                publisher_name = book[9]
                work_id = book[10]
                condition_name = book[11]
                retval.append({'description': description,
                               'edition_id': edition_id,
                               'title': title,
                               'version': version,
                               'editionnum': editionnum,
                               'pubyear': pubyear,
                               'value': value,
                               'author_str': author_str,
                               'publisher_id': publisher_id,
                               'publisher_name': publisher_name,
                               'work_id': work_id,
                               'condition_name': condition_name,
                               'best_price': None,
                               'match_quality': None,
                               'has_linked_products': False,
                               })
    except exceptions.MarshmallowError as exp:
        app.logger.error(f"editionowner_getowned: {str(exp)}")
        return ResponseType("editionowner_getowned: Tietokantavirhe.",
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    if retval:
        _attach_best_prices(session, retval, wishlist)

    return ResponseType(retval, HttpResponseCode.OK.value)


def editionowner_add(params: dict) -> ResponseType:
    """
    Add or update the owner of an edition.
    """

    # Check parameters
    try:
        editionid = check_int(params["editionid"])
        userid = check_int(params["userid"])
        condition = check_int(params["condition"])
    except (ValueError, TypeError):
        return ResponseType("Invalid parameters.",
                            HttpResponseCode.BAD_REQUEST.value)
    if not editionid or not userid or not condition:
        return ResponseType("Invalid parameters.",
                            HttpResponseCode.BAD_REQUEST.value)
    if (condition < 1 or condition > 5):
        return ResponseType("Invalid parameters.",
                            HttpResponseCode.BAD_REQUEST.value)

    session = new_session()
    try:
        userbook = session.query(UserBook)\
            .filter(UserBook.edition_id == editionid)\
            .filter(UserBook.user_id == userid)\
            .filter(UserBook.condition_id > 0)\
            .filter(UserBook.condition_id <= 5)\
            .first()
        if not userbook:
            # Not owned yet: turn a wishlist row into ownership (they share
            # one row per user and edition), or create the row.
            userbook = session.query(UserBook)\
                .filter(UserBook.edition_id == editionid)\
                .filter(UserBook.user_id == userid)\
                .first()
            if not userbook:
                userbook = UserBook(edition_id=editionid, user_id=userid)
                session.add(userbook)
    except SQLAlchemyError as exp:
        app.logger.error(f"editionowner_add: {str(exp)}")
        return ResponseType("editionowner_add: Tietokantavirhe.",
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    try:
        userbook.condition_id = condition
        if 'description' in params:
            userbook.description = params['description']
        session.commit()
    except SQLAlchemyError as exp:
        session.rollback()
        app.logger.error(f"editionowner_add: {str(exp)}")
        return ResponseType("editionowner_add: Tietokantavirhe.",
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    return ResponseType(None, HttpResponseCode.OK.value)


def editionowner_update(params: dict) -> ResponseType:
    """
    Add or update the owner of an edition.
    """
    # Check parameters
    try:
        editionid = check_int(params["edition_id"])
        userid = check_int(params["user_id"])
    except (ValueError, TypeError):
        return ResponseType("Invalid parameters.",
                            HttpResponseCode.BAD_REQUEST.value)

    if not editionid or not userid:
        return ResponseType("Invalid parameters.",
                            HttpResponseCode.BAD_REQUEST.value)

    session = new_session()
    try:
        userbook = session.query(UserBook)\
            .filter(UserBook.edition_id == editionid)\
            .filter(UserBook.user_id == userid)\
            .filter(UserBook.condition_id > 0)\
            .filter(UserBook.condition_id <= 5)\
            .first()
    except SQLAlchemyError as exp:
        app.logger.error(f"editionowner_update: {str(exp)}")
        return ResponseType("editionowner_update: Tietokantavirhe.",
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    if not userbook:
        userbook = session.query(UserBook)\
            .filter(UserBook.edition_id == editionid)\
            .filter(UserBook.user_id == userid)\
            .filter(UserBook.condition_id == 6)\
            .first()
        if not userbook:
            userbook = UserBook()
            userbook.edition_id = editionid
            userbook.user_id = userid
            session.add(userbook)

    if 'condition' in params:
        condition = check_int(params["condition"]["value"])
        if (not condition or condition < 1 or condition > 5):
            app.logger.error(
                f"editionowner_update: Invalid condition. {condition}")
            return ResponseType("Invalid parameters.",
                                HttpResponseCode.BAD_REQUEST.value)
        cond = session.query(BookCondition)\
            .filter(BookCondition.value == condition)\
            .first()
        if (cond):
            userbook.condition_id = cond.id
    if 'description' in params:
        userbook.description = params['description']

    try:
        session.commit()
    except SQLAlchemyError as exp:
        app.logger.error(f"editionowner_update: {str(exp)}")
        session.rollback()
        return ResponseType("editionowner_update: Tietokantavirhe.",
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    return ResponseType("OK", HttpResponseCode.OK.value)


def editionowner_list(editionid: int) -> ResponseType:
    """
    List the owners of an edition, including each owner's book condition.
    """
    session = new_session()
    try:
        userbooks = session.query(UserBook)\
            .filter(UserBook.edition_id == editionid)\
            .filter(UserBook.condition_id > 0)\
            .filter(UserBook.condition_id <= 5)\
            .all()
    except SQLAlchemyError as exp:
        app.logger.error(f"editionowner_list: {str(exp)}")

    try:
        schema = UserBookSchema(many=True, exclude=('book',))  # type: ignore
        retval = schema.dump(userbooks)
    except exceptions.MarshmallowError as exp:
        app.logger.error(f"editionowner_list: {str(exp)}")
        return ResponseType("editionowner_list: Tietokantavirhe.",
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    return ResponseType(retval, HttpResponseCode.OK.value)


def editionowner_remove(editionid: int, userid: int) -> ResponseType:
    """
    Remove the owner of an edition.
    """
    session = new_session()
    try:
        userbook = session.query(UserBook)\
            .filter(UserBook.edition_id == editionid)\
            .filter(UserBook.user_id == userid)\
            .filter(UserBook.condition_id > 0)\
            .filter(UserBook.condition_id <= 5)\
            .first()
        if userbook:
            session.delete(userbook)
            session.commit()

    except SQLAlchemyError as exp:
        session.rollback()
        app.logger.error(f"editionowner_remove: {str(exp)}")
        return ResponseType("editionowner_remove: Tietokantavirhe.",
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    return ResponseType(None, HttpResponseCode.OK.value)


def editionwishlist_get(editionid: int) -> ResponseType:
    """
    Get the wishlist owners of an edition.

    Args:
        editionid (int): The ID of the edition.

    Returns:
        ResponseType: The API response containing the owners of the edition.
    """
    session = new_session()
    try:
        userbooks = session.query(UserBook)\
            .filter(UserBook.edition_id == editionid)\
            .filter(UserBook.condition_id == 6)\
            .all()
    except SQLAlchemyError as exp:
        app.logger.error(f"editionwishlist_get: {str(exp)}")
        return ResponseType("editionwishlist_get: Tietokantavirhe.",
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    try:
        schema = UserBookSchema(many=True)
        retval = schema.dump(userbooks)
    except exceptions.MarshmallowError as exp:
        app.logger.error(f"editionwishlist_get: {str(exp)}")
        return ResponseType("editionwishlist_get: Tietokantavirhe.",
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    return ResponseType(retval, HttpResponseCode.OK.value)


def editionwishlist_add(editionid: int, userid: int) -> ResponseType:
    """
    Add a book to the user's wishlist.

    Args:
        editionid (int): The ID of the book edition.
        userid (int): The ID of the user.

    Returns:
        ResponseType: A response containing the result of the operation.
    """
    session = new_session()
    ub = session.query(UserBook)\
        .filter(UserBook.edition_id == editionid)\
        .filter(UserBook.user_id == userid)\
        .first()

    if ub:
        if ub.condition_id == 6:
            return ResponseType(None, HttpResponseCode.OK.value)
        # Owning and wishlisting share one row per user and edition.
        return ResponseType("Painos on jo kokoelmassa.",
                            HttpResponseCode.BAD_REQUEST.value)

    try:
        userbook = UserBook(edition_id=editionid,
                            user_id=userid,
                            condition_id=6)
        session.add(userbook)
        session.commit()
    except SQLAlchemyError as exp:
        session.rollback()
        app.logger.error(f"editionwishlist_add: {str(exp)}")
        return ResponseType("editionwishlist_add: Tietokantavirhe.",
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    return ResponseType(None, HttpResponseCode.OK.value)


def editionwishlist_remove(editionid: int, userid: int) -> ResponseType:
    """
    Remove user from edition's wishlist.

    Args:
    editionid (int): Id of the edition.
    userid (int): Id of the user.

    Returns:
    ResponseType: Result of the operation.
    """
    session = new_session()
    try:
        userbook = session.query(UserBook)\
            .filter(UserBook.edition_id == editionid)\
            .filter(UserBook.user_id == userid)\
            .filter(UserBook.condition_id == 6)\
            .first()
        if userbook:
            session.delete(userbook)
            session.commit()

    except SQLAlchemyError as exp:
        session.rollback()
        app.logger.error(f"editionwishlist_remove: {str(exp)}")
        return ResponseType("editionwishlist_remove: Tietokantavirhe.",
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    return ResponseType(None, HttpResponseCode.OK.value)


def editionwishlist_user(editionid: int, userid: int) -> ResponseType:
    """
    Checks if given user (userid) has given edition (editionid) in their
    wishlist.

    Args:
    editionid (int): The id of the edition.
    userid (int): The id of the user.

    Returns:
    ResponseType: A JSON response containing a boolean value indicating if the
    edition is in the users wishlist.
    """
    session = new_session()
    try:
        ub = session.query(UserBook)\
            .filter(UserBook.edition_id == editionid)\
            .filter(UserBook.user_id == userid)\
            .filter(UserBook.condition_id == 6)\
            .first()
    except SQLAlchemyError as exp:
        session.rollback()
        app.logger.error(f"editionwishlist_user: {str(exp)}")
        return ResponseType("editionwishlist_user: Tietokantavirhe.",
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)

    return ResponseType(
        {'wishlisted': ub is not None}, HttpResponseCode.OK.value
    )


def work_edition_ownership(user_id: int, work_id: int) -> ResponseType:
    """Return {edition_id: owner info} for the printings of a work the user
    owns, in the same shape as editionowner_get gives for one printing.
    """
    session = new_session()
    try:
        books = session.query(UserBook)\
            .join(Edition, Edition.id == UserBook.edition_id)\
            .filter(Edition.work_id == work_id)\
            .filter(UserBook.user_id == user_id)\
            .filter(UserBook.condition_id > 0)\
            .filter(UserBook.condition_id < 6)\
            .all()
        schema = UserBookSchema()
        retval = {str(b.edition_id): schema.dump(b) for b in books}
    except (SQLAlchemyError, exceptions.MarshmallowError) as exp:
        app.logger.error(f"work_edition_ownership: {str(exp)}")
        return ResponseType("work_edition_ownership: Tietokantavirhe.",
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)
    return ResponseType(retval, HttpResponseCode.OK.value)


def work_edition_prices(user_id: int, work_id: int) -> ResponseType:
    """Return best price and match quality for editions in a work that the
    user owns or has wishlisted."""
    session = new_session()
    try:
        work_edition_ids = {
            e.id
            for e in session.query(Edition)
            .filter(Edition.work_id == work_id)
            .all()
        }
        if not work_edition_ids:
            return ResponseType({}, HttpResponseCode.OK)

        condition_map: Dict[int, str] = {
            c.id: f'K{c.value}'
            for c in session.query(BookCondition).all()
        }

        owned_books = [
            {'edition_id': ub.edition_id,
             'condition_name': condition_map.get(ub.condition_id, 'K3')}
            for ub in session.query(UserBook).filter(
                UserBook.user_id == user_id,
                UserBook.edition_id.in_(work_edition_ids),
                UserBook.condition_id >= 1,
                UserBook.condition_id <= 5,
            ).all()
        ]
        wishlist_books = [
            {'edition_id': ub.edition_id, 'condition_name': 'K0'}
            for ub in session.query(UserBook).filter(
                UserBook.user_id == user_id,
                UserBook.edition_id.in_(work_edition_ids),
                UserBook.condition_id == 6,
            ).all()
        ]

        if owned_books:
            _attach_best_prices(session, owned_books, False)
        if wishlist_books:
            _attach_best_prices(session, wishlist_books, True)

        result: Dict[int, Any] = {}
        for book in owned_books + wishlist_books:
            if book.get('best_price') is not None:
                result[book['edition_id']] = {
                    'best_price': book['best_price'],
                    'match_quality': book['match_quality'],
                }

        return ResponseType(result, HttpResponseCode.OK)
    finally:
        session.close()


def get_edition_work(edition_id: int) -> ResponseType:
    """
    Get the work ID for a given edition ID.

    Args:
        edition_id (int): The ID of the edition.

    Returns:
        ResponseType: Response containing the work ID or error message.
    """

    session = new_session()

    try:
        edition = session.query(Edition).filter(Edition.id == edition_id)\
            .first()

        if not edition:
            return ResponseType(
                f'Painosta ei löytynyt tunnuksella: {edition_id}',
                status=HttpResponseCode.NOT_FOUND.value
            )

        if not edition.work_id:
            return ResponseType(
                f'Painoksella {edition_id} ei ole liitettyä teosta',
                status=HttpResponseCode.NOT_FOUND.value
            )

        return ResponseType(edition.work_id, HttpResponseCode.OK.value)

    except Exception as e:
        app.logger.error(f'get_edition_work: Database error: {e}')
        return ResponseType(
            'Tietokantavirhe haettaessa teosta.',
            status=HttpResponseCode.INTERNAL_SERVER_ERROR.value
        )
    finally:
        session.close()


def copy_edition(edition_id: int) -> ResponseType:
    """
    Creates a copy of an existing edition with all related data except owners
    and wishlist.

    Args:
        edition_id (int): The ID of the edition to copy

    Returns:
        ResponseType: The ID of the newly created edition, or 404 if the
        edition doesn't exist.
    """
    session = new_session()

    try:
        # Get the original edition
        original_edition = session.get(Edition, edition_id)
        if not original_edition:
            return ResponseType(f'Painosta ei löydy. id={edition_id}.',
                                HttpResponseCode.NOT_FOUND.value)

        # Create a new edition with copied fields
        new_edition = Edition(
            title=original_edition.title,
            subtitle=original_edition.subtitle,
            pubyear=original_edition.pubyear,
            work_id=original_edition.work_id,
            publisher_id=original_edition.publisher_id,
            editionnum=original_edition.editionnum,
            version=original_edition.version,
            isbn=original_edition.isbn,
            printedin=original_edition.printedin,
            pubseries_id=original_edition.pubseries_id,
            pubseriesnum=original_edition.pubseriesnum,
            coll_info=original_edition.coll_info,
            pages=original_edition.pages,
            binding_id=original_edition.binding_id,
            format_id=original_edition.format_id,
            size=original_edition.size,
            dustcover=original_edition.dustcover,
            coverimage=original_edition.coverimage,
            misc=original_edition.misc,
            imported_string=original_edition.imported_string,
            verified=original_edition.verified
        )

        session.add(new_edition)
        session.flush()  # Get the new edition ID

        # Copy edition contributors (roles 2,3,4,5,7)
        original_ecs = session.query(EditionContributor)\
            .filter_by(edition_id=edition_id).all()
        for original_ec in original_ecs:
            new_ec = EditionContributor(
                edition_id=new_edition.id,
                person_id=original_ec.person_id,
                role_id=original_ec.role_id,
                real_person_id=original_ec.real_person_id,
                description=original_ec.description
            )
            session.add(new_ec)

        # Copy edition short story links
        original_shorts = session.query(EditionShortStory)\
            .filter_by(edition_id=edition_id).all()
        for original_ess in original_shorts:
            new_ess = EditionShortStory(
                edition_id=new_edition.id,
                shortstory_id=original_ess.shortstory_id,
                order_num=original_ess.order_num
            )
            session.add(new_ess)

        # Copy edition images
        for original_image in original_edition.images:
            new_image = EditionImage(
                edition_id=new_edition.id,
                image_src=original_image.image_src,
                image_attr=original_image.image_attr
            )
            session.add(new_image)

        # Copy edition links
        edition_links = (
            session.query(EditionLink).filter_by(edition_id=edition_id).all()
        )
        for original_link in edition_links:
            new_link = EditionLink(
                edition_id=new_edition.id,
                link=original_link.link,
                description=original_link.description
            )
            session.add(new_link)

        # Copy edition prices
        edition_prices = (
            session.query(EditionPrice).filter_by(edition_id=edition_id).all()
        )
        for original_price in edition_prices:
            new_price = EditionPrice(
                edition_id=new_edition.id,
                date=original_price.date,
                condition_id=original_price.condition_id,
                price=original_price.price
            )
            session.add(new_price)

        log_changes(session, obj=new_edition, action='Uusi')
        session.commit()
        return ResponseType(new_edition.id,
                            HttpResponseCode.OK.value)

    except Exception as e:
        session.rollback()
        app.logger.error(f'copy_edition: {e}')
        return ResponseType(
            'Tietokantavirhe kopioitaessa painosta.',
            status=HttpResponseCode.INTERNAL_SERVER_ERROR.value
        )
    finally:
        session.close()
