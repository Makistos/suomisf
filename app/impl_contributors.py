""" Contributor related functions."""
from typing import Any, Dict, Optional, Union, List
from sqlalchemy.exc import SQLAlchemyError

from app.orm_decl import (
    ContributorRole, Edition, EditionContributor, Issue,
    IssueContributor, StoryContributor, WorkContributor
)
from app.impl import check_int, ResponseType
from app.impl_logs import log_changes
from app import app
from app.orm_decl import Person
from app.types import ContributorType, ContributorTarget, HttpResponseCode
from app.names import clean_name


def _create_new_person(session: Any, contrib: Any) -> Union[Person, None]:
    """
    Create a new person and add it to the database.

    This function is used to create a new person when adding a new contributor.
    This person will have the same name and alt_name so information needs to be
    fixed later.
    """
    person = Person()
    # Check if this person already exists somehow
    try:
        existing_person: Person = session.query(Person)\
            .filter(Person.name == clean_name(contrib['person'])).first()
    except SQLAlchemyError as exp:
        app.logger.error('_createNewPerson: ' + str(exp))
        return None
    if existing_person:
        return existing_person
    person.name = contrib['person']
    person.alt_name = contrib['person']
    session.add(person)
    try:
        log_changes(session, obj=person, action='Uusi')
        session.commit()
    except SQLAlchemyError as exp:
        app.logger.error('_createNewPerson: ' + str(exp))
        session.rollback()
        return None
    return person


def _create_new_contributors(session: Any, contributors: Any) -> List[Any]:
    """
    Create new contributors based on the provided session and contributors
    list. A person given twice in the same role is taken once, as given
    first (see repeated_contributor).

    Args:
        session (Any): The session object for the database connection.
        contributors (Any): The list of contributors.

    Returns:
        List[Any]: The list of new contributors created.

    """
    retval: List[Any] = []
    seen: set = set()
    person: Union[Person, None] = None
    for contrib in contributors:
        person = None
        if isinstance(contrib['person'], str) or 'id' not in contrib['person']:
            person = _create_new_person(session, contrib)
        else:
            person = session.query(Person)\
                .filter(Person.id == contrib['person']['id']).first()
            if not person:
                person = _create_new_person(session, contrib)
        if person and (person.id, contrib['role']['id']) not in seen:
            seen.add((person.id, contrib['role']['id']))
            description = (contrib['description']
                           if 'description' in contrib else '')
            real_person = contrib.get('real_person')
            contrib = {
                'person': {'id': person.id},
                'role': contrib['role'],
                'description': description,
                'real_person': real_person,
            }
            retval.append(contrib)

    return retval


def _real_person_id(contrib: Any) -> Optional[int]:
    return (contrib.get('real_person') or {}).get('id') or None


def repeated_contributor(session: Any,
                         contributors: Any) -> Optional[ResponseType]:
    """
    Refuse a list that has the same person twice in the same role with
    different details: the tables hold a person once per role. Rows equal in
    every way are fine, they are saved as one.

    Args:
        session (Any): The session object for the database connection.
        contributors (Any): The list to be saved, or None.

    Returns:
        Optional[ResponseType]: The error to answer, None if the list is ok.
    """
    seen: Dict[Any, Any] = {}
    for contrib in contributors or []:
        person, role_id = contrib.get('person'), contrib['role']['id']
        if isinstance(person, str):
            # Typed, not picked: may still be someone who exists.
            name = clean_name(person)
            found = session.query(Person)\
                .filter(Person.name == name).first()
            person_id = found.id if found else name
        else:
            person_id = (person or {}).get('id')
        if not person_id or not role_id:
            continue
        details = (contrib.get('description') or None,
                   _real_person_id(contrib))
        if seen.setdefault((person_id, role_id), details) != details:
            if isinstance(person_id, int):
                name = session.get(Person, person_id).name
            role = session.get(ContributorRole, role_id)
            app.logger.error(f'Contributor twice: {name}, role {role_id}.')
            return ResponseType(
                'Sama henkilö on tekijöissä kahdesti samassa roolissa: '
                f'{name} ({role.name if role else role_id}). '
                'Yhdistä rivit.', HttpResponseCode.BAD_REQUEST.value)
    return None


def _remove_duplicates_and_empty(contributors: List[Any]) -> List[Any]:
    """
    Remove duplicate and empty contributors from the list. This happens with a
    work if it has multiple editions and when it has no contributors (there
    will be one empty contributor). They can not be removed with the distinct
    operation because they are separate rows in the database. But from the
    point of seeing if things have changed we need to remove duplicates.
    """
    retval: List[Any] = []
    seen: set = set()
    for contrib in contributors:
        if not isinstance(contrib['person'], dict):
            # User added new person
            retval.append(contrib)
            continue
        key = (contrib['person']['id'], contrib['role']['id'],
               contrib.get('description'))
        if key not in seen and contrib['person']['id'] not in (0, None):
            retval.append(contrib)
        seen.add(key)
    return retval


def contributors_have_changed(
        old_values: List[Any],
        new_values: List[Any]) -> bool:
    """
    Returns a boolean indicating whether or not the list of new values is
    different from the list of old values.

    Args:
        old_values (List[Any]): list of previous contributors
        new_values(List[Any]): list of new contributors

    Returns:
        boolean: indicating whether or not the list of new values is
        different from the list of old values.
    """
    # old_values = _remove_duplicates_and_empty(old_values)
    new_values = _remove_duplicates_and_empty(new_values)
    if len(old_values) != len(new_values):
        return True
    checked: Any = []
    for value in new_values:
        if isinstance(value['person'], str) or 'id' not in value['person']:
            # User added a new contributor that does not exist in the database
            return True
        if value['person']['id'] == 0 or value['role']['id'] == 0:
            # Remove empty rows (person and role are required fields)
            continue
        checked.append(value)
    if len(old_values) != len(checked):
        return True
    for idx, old_value in enumerate(old_values):
        new_rp = checked[idx].get('real_person')
        new_real_person_id = new_rp.get('id') or None if new_rp else None
        if old_value.person_id != checked[idx]['person']['id'] or \
                old_value.role_id != checked[idx]['role']['id'] or \
                old_value.description != checked[idx]['description'] or \
                old_value.real_person_id != new_real_person_id:
            return True
    return False


def update_short_contributors(
        session: Any,
        short_id: int, contributors: Any) -> None:
    """
    Update the StoryContributor rows for a given short story ID.

    Args:
        session (Any): The session object for database operations.
        short_id (int): The ID of the short story.
        contributors (Any): The contributors object. Each entry
            may include a 'real_person' dict with an 'id' key
            for pseudonym tracking.

    Returns:
        None: This function does not return anything.
    """
    short_contributors = [
        x for x in contributors
        if x['role']['id'] in (1, 2, 6)
    ]
    short_contributors = _create_new_contributors(
        session, short_contributors
    )
    session.query(StoryContributor)\
        .filter(StoryContributor.shortstory_id == short_id)\
        .delete()
    session.flush()
    for contrib in short_contributors:
        rp = contrib.get('real_person')
        real_person_id = rp.get('id') or None if rp else None
        sc = StoryContributor(
            shortstory_id=short_id,
            person_id=contrib['person']['id'],
            role_id=contrib['role']['id'],
            real_person_id=real_person_id,
            description=contrib.get('description'))
        session.add(sc)


_EDITION_ROLES = frozenset({
    ContributorType.TRANSLATOR.value,
    ContributorType.EDITOR.value,
    ContributorType.COVER_ARTIST.value,
    ContributorType.ILLUSTRATOR.value,
    ContributorType.EDITOR_IN_CHIEF.value,
})

_WORK_ROLES = frozenset({
    ContributorType.AUTHOR.value,
    ContributorType.EDITOR.value,
    ContributorType.SUBJECT.value,
})


def update_edition_contributors(
        session: Any,
        edition: Edition, contributors: Any) -> bool:
    """
    Updates the contributors for the given edition in the database.

    Writes to the EditionContributor table (suomisf schema) which
    stores edition-specific roles directly on the edition, without
    going through the Part table.

    Edition roles handled: translator (2), editor (3), cover artist
    (4), illustrator (5), chief editor (7). Authors (1) and subject
    appearances (6) are work-level and remain in the Contributor
    table via Part.

    Args:
        session: A database session object.
        edition: An Edition object representing the edition to update.
        contributors: A list of dicts, each with keys:
            - 'person': dict with 'id' (person ID)
            - 'role': dict with 'id' (role ID, must be in 2,3,4,5,7)
            - 'description': optional string
            - 'real_person': optional dict with 'id' for pseudonym

    Returns:
        bool: True if contributors were removed or added, else False.
    """
    contributors = _create_new_contributors(session, contributors)
    edition_contribs = [
        c for c in contributors
        if c['role']['id'] in _EDITION_ROLES
    ]
    removed = session.query(EditionContributor)\
        .filter(EditionContributor.edition_id == edition.id)\
        .delete()
    retval = removed > 0
    session.flush()
    for contrib in edition_contribs:
        if 'role' not in contrib or 'id' not in contrib['role']:
            app.logger.error('update_edition_contributors: '
                             'missing role id')
            continue
        role_id = check_int(contrib['role']['id'],
                            negative_values=False,
                            zeros_allowed=False)
        if not role_id:
            continue
        description = contrib.get('description')
        rp = contrib.get('real_person')
        real_person_id = rp.get('id') or None if rp else None
        ec = EditionContributor(
            edition_id=edition.id,
            person_id=contrib['person']['id'],
            role_id=role_id,
            real_person_id=real_person_id,
            description=description)
        session.add(ec)
        retval = True
    return retval


def update_work_contributors(
        session: Any,
        work_id: int,
        contributors: Any) -> bool:
    """
    Updates the contributors of a work in the database.

    Writes to the WorkContributor table (suomisf schema) which
    stores work-specific roles directly on the work, without
    going through the Part table.

    Work roles handled: author (1), editor (3), subject/
    appears-in (6).

    Args:
        session: The database session.
        work_id: The ID of the work to update.
        contributors: A list of dicts, each with keys:
            - 'person': dict with 'id' (person ID)
            - 'role': dict with 'id' (role ID, must be in 1,3,6)
            - 'description': optional string
            - 'real_person': optional dict with 'id' for pseudonym

    Returns:
        bool: True if at least one contributor was added.
    """
    retval = False
    contributors = _create_new_contributors(session, contributors)
    work_contribs = [
        c for c in contributors
        if c['role']['id'] in _WORK_ROLES
    ]
    session.query(WorkContributor)\
        .filter(WorkContributor.work_id == work_id)\
        .delete()
    session.flush()
    for contrib in work_contribs:
        if 'role' not in contrib or 'id' not in contrib['role']:
            app.logger.error('update_work_contributors: '
                             'missing role id')
            continue
        role_id = check_int(contrib['role']['id'],
                            negative_values=False,
                            zeros_allowed=False)
        if not role_id:
            continue
        description = contrib.get('description')
        rp = contrib.get('real_person')
        real_person_id = rp.get('id') or None if rp else None
        wc = WorkContributor(
            work_id=work_id,
            person_id=contrib['person']['id'],
            role_id=role_id,
            real_person_id=real_person_id,
            description=description)
        session.add(wc)
        retval = True
    return retval


def get_contributors_string(contributors: Any,
                            contribution_type: ContributorTarget) -> str:
    """ Return a string representation of contributors.
        @param contributors: List of Contributor objects
        @return: String representation of contributors
    """
    retval = []
    # Select contributors:
    cleaned_contribs: List[Any] = []
    if contribution_type in [ContributorTarget.WORK, ContributorTarget.SHORT]:
        # Remove duplicates caused by multiple editions
        for contrib in contributors:
            found = False
            for contrib2 in cleaned_contribs:
                if (contrib.person.id == contrib2.person.id and
                        contrib.role.id == contrib2.role.id and
                        contrib.description == contrib2.description):
                    found = True
            if not found:
                cleaned_contribs.append(contrib)
    elif contribution_type == ContributorTarget.EDITION:
        # Remove authors and editors
        cleaned_contribs = [
            x for x in contributors if x.role.id != ContributorType.AUTHOR and
            x.role_id != ContributorType.EDITOR]
    for contrib in cleaned_contribs:
        s = ''
        if contrib.role_id != 1 or contrib.role_id != 3:
            s += contrib.person.name + ' [' + contrib.role.name
            if contrib.description is not None and contrib.description != '':
                s += '(' + contrib.description + ')'
            s += ']'
        retval.append(s)
    return '\n'.join(retval)


def get_work_contributors(session: Any, work_id: int) -> Any:
    """
    Returns a list of dictionaries representing the contributors
    of a work.

    Args:
        session: The database session.
        work_id: The ID of the work to get the contributors of.

    Returns:
        A list of dicts, each with keys:
        - 'person': {'id': int, 'name': str}
        - 'role': {'id': int, 'name': str}
        - 'description': str
    """
    contributors = session.query(WorkContributor)\
        .filter(WorkContributor.work_id == work_id)\
        .all()
    retval: List[Dict[Any, Any]] = []
    for contrib in contributors:
        c = {'person': {'id': contrib.person_id,
                        'name': contrib.person.name},
             'role': {'id': contrib.role_id,
                      'name': contrib.role.name},
             'description': contrib.description}
        retval.append(c)
    return retval


def get_issue_contributors(
        session: Any, issue_id: int) -> ResponseType:
    """
    Returns contributors of an issue as a ResponseType.

    Args:
        session: The database session.
        issue_id: The ID of the issue to get the contributors of.

    Returns:
        ResponseType with a list of contributor dicts, each with:
        - 'person': {'id': int, 'name': str}
        - 'role': {'id': int, 'name': str}
        - 'description': str
    """
    contributors = session.query(IssueContributor)\
        .filter(IssueContributor.issue_id == issue_id)\
        .all()

    retval: List[Dict[Any, Any]] = []

    for contrib in contributors:
        c = {'person': {'id': contrib.person_id,
                        'name': contrib.person.name},
             'role': {'id': contrib.role_id,
                      'name': contrib.role.name},
             'description': contrib.description}
        retval.append(c)

    return ResponseType(retval, HttpResponseCode.OK.value)


def has_contribution_role(contributors: List[Any], role_id: int) -> bool:
    """
    Returns a boolean indicating whether or not the given list of contributors
    contains a contributor with the given role.

    Args:
        contributors: A list of dictionaries representing the contributors.
        role_id: The ID of the role to check for.

    Returns:
        A boolean indicating whether or not the given list of contributors
        contains a contributor with the given role.
    """
    for contrib in contributors:
        if contrib['role']['id'] == role_id:
            return True
    return False


def update_issue_contributors(
        session: Any,
        issue_id: int,
        contributors: Any,
        log: bool = True) -> bool:
    """
    Updates the contributors for the given issue in the database.

    Args:
        session: A database session object.
        issue_id: The ID of the issue to update.
        contributors: A list of dictionaries representing the new contributors.
            Each dictionary should have the following keys:
            - 'person': A dictionary representing the person who contributed.
                This dictionary should have the following keys:
                - 'id': The ID of the person in the database.
            - 'role': A dictionary representing the role of the contributor.
                This dictionary should have the following keys:
                - 'id': The ID of the role in the database.
            - 'description': A string describing the contribution.
        log: Whether to log the change (not needed for a new issue).

    Returns:
        bool: True if contributors were updated or no changes were made, False
              otherwise.
    """
    retval = False

    try:
        # Get current contributors for comparison
        current_contributors = session.query(IssueContributor)\
            .filter(IssueContributor.issue_id == issue_id)\
            .all()

        # Check if contributors have changed
        if not contributors_have_changed(current_contributors, contributors):
            return True

        if log:
            issue = session.query(Issue).filter(Issue.id == issue_id).first()
            if issue:
                log_changes(session, obj=issue, old_values={
                    'Tekijät': get_contributors_string(
                        current_contributors, ContributorTarget.SHORT)})

        # Remove existing contributors for this issue
        session.query(IssueContributor)\
            .filter(IssueContributor.issue_id == issue_id)\
            .delete()

        # Create new contributors if needed
        contributors = _create_new_contributors(session, contributors)

        # Add the new contributors
        for contrib in contributors:
            person_id = contrib['person']['id']
            if 'role' in contrib and 'id' in contrib['role']:
                role_id = check_int(contrib['role']['id'],
                                    negative_values=False, zeros_allowed=False)
            else:
                role_id = None
                app.logger.error('Missing or invalid role id.')
                continue
            if 'description' in contrib:
                description = contrib['description']
            else:
                description = None

            new_contributor = IssueContributor(
                issue_id=issue_id,
                person_id=person_id,
                role_id=role_id,
                description=description)
            session.add(new_contributor)

        retval = True

    except SQLAlchemyError as exp:
        app.logger.error('update_issue_contributors: ' + str(exp))
        session.rollback()
        retval = False

    return retval
