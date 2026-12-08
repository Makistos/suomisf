# pylint: disable=no-member, too-few-public-methods, too-many-ancestors
""" SQLAlchemy models for person page. Optimized for speed / size. """
from marshmallow import fields
from app import ma
from app.orm_decl import (Person, Edition, Article, Awarded, ShortStory,
                          PersonImage)
from .model import (LanguageSchema, PersonBriefSchema, PersonLinkBriefSchema,
                    WorkBriefSchema,
                    ShortBriefSchema,
                    PublisherBriefSchema, EditionImageBriefSchema,
                    IssueBriefSchema,
                    TagBriefSchema, AwardBriefSchema, AwardCategorySchema,
                    CountryBriefSchema, StoryTypeSchema, GenreBriefSchema,
                    BookseriesBriefSchema, WorkContributorSchema,
                    WorkTypeBriefSchema, EditionContributorSchema,
                    StoryContributorSchema)


# Tag chips read only these; TagBriefSchema's id lists of every work,
# story and article with the tag cost three queries per tag.
PERSON_TAG_FIELDS = ('id', 'name', 'type')


class PersonPageBriefSchema(ma.SQLAlchemySchema):  # type: ignore
    """ Person schema, shortest usable version. """
    id = fields.Integer()
    name = fields.String()
    alt_name = fields.String()
    fullname = fields.String(allow_none=True)


class PersonPagePubseriesSchema(ma.SQLAlchemySchema):  # type: ignore
    """ Pubseries schema, shortest usable version. """
    id = fields.Integer()
    name = fields.String()
    publisher = fields.Nested(PublisherBriefSchema(only=('id', 'name')))




class PersonPageArticleSchema(ma.SQLAlchemyAutoSchema):  # type: ignore
    """ Article schema."""
    class Meta:
        """ Metadata for SQLAlchemyAutoSchema. """
        model = Article
    id = fields.Int()
    title = fields.String()
    person = fields.String()
    author_rel = ma.List(fields.Nested(PersonPageBriefSchema))
    tags = ma.List(fields.Nested(TagBriefSchema(only=PERSON_TAG_FIELDS)))
    issue = fields.Nested(lambda: IssueBriefSchema(
        only=['id', 'cover_number', 'magazine', 'year', 'number']))
    excerpt = fields.String()


class PersonPageEditionBriefSchema(ma.SQLAlchemySchema):  # type: ignore
    """ Edition schema with just id, title and work relationship. """
    id = fields.Int()
    title = fields.String()
    pubyear = fields.Int(allow_none=True)
    publisher = fields.Nested(PublisherBriefSchema, allow_none=True)
    work = fields.Nested(lambda: WorkBriefSchema(only=['id', 'title',
                                                       'orig_title']))
    owners = ma.List(fields.Nested(PersonBriefSchema(only=('id', 'name'))))
    wishlisted = ma.List(fields.Nested(PersonBriefSchema(only=('id', 'name'))))


class PersonPageEditionWorkSchema(ma.SQLAlchemySchema):  # type: ignore
    """ Edition work schema. """
    id = fields.Int()
    title = fields.String()
    orig_title = fields.String()
    author_str = fields.String()
    pubyear = fields.Int()
    editions = ma.List(fields.Nested(lambda: PersonPageEditionBriefSchema(
        only=['id', 'title', 'work', 'owners', 'wishlisted'])))
    genres = ma.List(fields.Nested(GenreBriefSchema))
    bookseriesnum = fields.String(allow_none=True)
    bookseries = fields.Nested(
        lambda: BookseriesBriefSchema(exclude=['works']))
    tags = ma.List(fields.Nested(TagBriefSchema(only=PERSON_TAG_FIELDS)))
    contributions = ma.List(fields.Nested(lambda: WorkContributorSchema(
        only=['description', 'person', 'role'])))
    language_name = fields.Nested(LanguageSchema)
    work_type = fields.Nested(WorkTypeBriefSchema)


class PersonPageEditionSchema(ma.SQLAlchemyAutoSchema):  # type: ignore
    """ Edition schema. """
    class Meta:
        """ Metadata for SQLAlchemyAutoSchema. """
        model = Edition
    id = fields.Int()
    title = fields.String(allow_none=True)
    pubyear = fields.Int(allow_none=True)
    publisher = fields.Nested(PublisherBriefSchema, only=('id', 'name'),
                              allow_none=True)
    images = ma.List(fields.Nested(EditionImageBriefSchema))
    pubseries = fields.Nested(PersonPagePubseriesSchema)
    work = fields.Nested(lambda: PersonPageEditionWorkSchema(
        only=['id', 'title', 'author_str', 'orig_title', 'pubyear',
              'editions', 'genres', 'bookseries', 'tags',
              'contributions', 'language_name', 'work_type']))
    contributions = ma.List(fields.Nested(EditionContributorSchema))
    owners = ma.List(fields.Nested(PersonBriefSchema(only=('id', 'name'))))
    wishlisted = ma.List(fields.Nested(PersonBriefSchema(only=('id', 'name'))))


class AwardedSchema(ma.SQLAlchemyAutoSchema):  # type: ignore
    """ Awarded schema. """
    class Meta:
        """ Metadata for SQLAlchemyAutoSchema. """
        model = Awarded
    id = fields.Int()
    person_id = fields.Int()
    award_id = fields.Int()
    year = fields.Int()
    work_id = fields.Int(allow_none=True)
    award = fields.Nested(AwardBriefSchema)
    person = fields.Nested(PersonPageBriefSchema)
    work = fields.Nested(WorkBriefSchema, allow_none=True)
    category = fields.Nested(AwardCategorySchema)
    story = fields.Nested(ShortBriefSchema)


# The person page's work list (ContributorWorkControl) shows each work's
# editions as a line of text with owned/wishlist marks and their covers in
# the gallery; it never reads the edition's work, which used to repeat the
# whole work (tags, editions...) inside every edition. Stories only link to
# the works their editions belong to.
PERSON_WORK_EDITION_FIELDS = (
    'id', 'title', 'pubyear', 'editionnum', 'version', 'publisher',
    'pubseries', 'images', 'owners', 'wishlisted')
PERSON_STORY_EDITION_FIELDS = (
    'id', 'work.id', 'work.title', 'work.pubyear', 'work.author_str')


class PersonPageShortBriefSchema(ma.SQLAlchemyAutoSchema):  # type: ignore
    """ Short story schema. """
    class Meta:
        """ Metadata for SQLAlchemyAutoSchema. """
        model = ShortStory
    id = fields.Int()
    title = fields.String()
    type = fields.Nested(StoryTypeSchema)
    issues = ma.List(fields.Nested(lambda: IssueBriefSchema(
        only=['id', 'cover_number', 'magazine', 'year', 'number'])))
    editions = ma.List(fields.Nested(
        PersonPageEditionSchema(only=PERSON_STORY_EDITION_FIELDS)))
    genres = ma.List(fields.Nested(GenreBriefSchema))
    contributors = ma.List(fields.Nested(StoryContributorSchema))
    tags = ma.List(fields.Nested(TagBriefSchema(only=PERSON_TAG_FIELDS)))
    language_name = fields.Nested(CountryBriefSchema)
    lang = fields.Nested(LanguageSchema(only=('id',)))


class PersonPageWorkBriefSchema(ma.SQLAlchemySchema):  # type: ignore
    """ Work schema, brief version. """
    id = fields.Int()
    title = fields.String()
    subtitle = fields.String(allow_none=True)
    orig_title = fields.String(allow_none=True)
    author_str = fields.String()
    pubyear = fields.Int(allow_none=True)
    bookseriesnum = fields.String(allow_none=True)
    contributions = ma.List(fields.Nested(WorkContributorSchema))
    editions = ma.List(fields.Nested(
        PersonPageEditionSchema(only=PERSON_WORK_EDITION_FIELDS)))
    genres = ma.List(fields.Nested(GenreBriefSchema))
    bookseries = fields.Nested(
        lambda: BookseriesBriefSchema(exclude=['works']), allow_none=True)
    tags = ma.List(fields.Nested(TagBriefSchema(only=PERSON_TAG_FIELDS)))
    language_name = fields.Nested(LanguageSchema)
    type = fields.Integer()
    work_type = fields.Nested(WorkTypeBriefSchema)


class PersonImageSchema(ma.SQLAlchemyAutoSchema):  # type: ignore
    """ PersonImage schema. """
    class Meta:
        """ Metadata for SQLAlchemyAutoSchema. """
        model = PersonImage
        exclude = ('person_id',)
    id = fields.Int()
    src = fields.String()
    attr = fields.String(allow_none=True)
    license = fields.String(allow_none=True)


class PersonSchema(ma.SQLAlchemyAutoSchema):  # type: ignore
    """ Person schema. """
    class Meta:
        """ Metadata for SQLAlchemyAutoSchema. """
        model = Person
    # Core fields with proper null handling
    id = fields.Int()
    name = fields.String()
    alt_name = fields.String(allow_none=True)
    fullname = fields.String(allow_none=True)
    other_names = fields.String(allow_none=True)
    qid = fields.String(allow_none=True)
    dob = fields.Int(allow_none=True)
    dod = fields.Int(allow_none=True)
    bio = fields.String(allow_none=True)
    bio_src = fields.String(allow_none=True)

    # Relationships
    images = ma.List(fields.Nested(PersonImageSchema))
    nationality = fields.Nested(CountryBriefSchema, allow_none=True)
    real_names = ma.List(fields.Nested(PersonPageBriefSchema))
    aliases = ma.List(fields.Nested(PersonPageBriefSchema))
    links = ma.List(fields.Nested(PersonLinkBriefSchema))
    works = ma.List(fields.Nested(PersonPageWorkBriefSchema))
    stories = ma.List(fields.Nested(PersonPageShortBriefSchema))
    edits = ma.List(fields.Nested(PersonPageEditionSchema))
    editions = ma.List(fields.Nested(PersonPageEditionSchema))
    chief_editor = ma.List(fields.Nested(IssueBriefSchema))
    articles = ma.List(fields.Nested(PersonPageArticleSchema))
    magazine_stories = ma.List(fields.Nested(ShortBriefSchema))
    translated_stories = ma.List(fields.Nested(ShortBriefSchema))
    appears_in = ma.List(fields.Nested(PersonPageArticleSchema))
    personal_awards = ma.List(fields.Nested(AwardBriefSchema))
    awarded = ma.List(fields.Nested(AwardedSchema))
    real_names = ma.List(fields.Nested(PersonPageBriefSchema))
