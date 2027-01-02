from datetime import date

from django.contrib.contenttypes.fields import GenericRelation
from django.contrib.gis.db import models
from django.contrib.postgres.fields import DateRangeField
from django.urls import reverse
from django.utils.translation import gettext_lazy as _

from core.models import CRMBase, CRMTreeBase, Person, Boundary, SourcedModel


class PoliticalParty(CRMTreeBase):
    """
    A formal political party active with candidates and/or elected officials being represented.
    """

    name = models.CharField()
    LEVEL_CHOICES = (
        ('national', 'National'),
        ('state', 'State'),
        ('county', 'County'),
    )
    level = models.CharField(
        blank=True,
        choices=LEVEL_CHOICES,
    )
    description = models.TextField(blank=True)
    abbreviation = models.CharField(blank=True)
    initial = models.CharField(blank=True)
    notes = models.TextField(blank=True)
    # TODO: Should parties be linked to boundaries?
    # TODO: Should they be hierarchical since they technically are?

    def __repr__(self):
        return self.name

    def __str__(self):
        return self.name

    class Meta:
        ordering = ['name']
        verbose_name_plural = 'Political Parties'


class Voter(CRMBase):
    """
    An individual voter record.
    """

    class Status(models.TextChoices):
        ACTIVE = 'active', _('Active')
        INACTIVE = 'inactive', _('Inactive')

    id = models.CharField(primary_key=True)
    political_party = models.ForeignKey(
        PoliticalParty,
        blank=True,
        null=True,
        on_delete=models.RESTRICT,
    )
    # Store original party code to ensure all party mappings can be made
    political_party_code = models.CharField()
    prefix_name = models.CharField(
        'Prefix Name',
        blank=True,
    )
    first_name = models.CharField(
        'First Name',
        blank=True,
    )
    middle_name = models.CharField(
        'Middle Name',
        blank=True,
    )
    last_name = models.CharField(
        'Last Name',
        blank=True,
    )
    suffix_name = models.CharField(
        'Suffix Name',
        blank=True,
    )
    sex = models.CharField(
        'Sex',
        blank=True,
    )
    birth_date = models.DateField(
        'Birth Date',
        null=True,
        blank=True,
    )
    initial_registration_date = models.DateField(
        'Initial Registration',
        null=True,
        blank=True,
    )
    last_registration_date = models.DateField(
        'Current Registration',
        null=True,
        blank=True,
    )
    last_election_date = models.DateField(
        null=True,
        blank=True,
    )
    last_voting_date = models.DateField(
        null=True,
        blank=True,
    )
    voter_precinct = models.CharField(blank=True)
    voter_polling_place = models.CharField(blank=True)
    status = models.CharField(
        choices=Status.choices,
        default=Status.ACTIVE,
    )
    physical_address_street_number = models.CharField(
        'Address Number',
        blank=True,
    )
    physical_address_street_number_suffix = models.CharField(blank=True)
    physical_address_street_name = models.CharField(
        'Address Street Name',
        blank=True,
    )
    physical_address_unit = models.CharField(
        'Address Unit',
        blank=True,
    )
    physical_address_supplemental = models.CharField(
        'Address Supplement',
        blank=True,
    )
    physical_address_city = models.CharField(
        'City',
        blank=True,
    )
    municipality = models.ForeignKey(
        Boundary,
        blank=True,
        null=True,
        related_name='municipal_voters',
        on_delete=models.SET_NULL,
    )
    # Store original municipality code to ensure all municipality mappings can be made
    municipality_code = models.CharField()
    county = models.ForeignKey(
        Boundary,
        blank=True,
        null=True,
        related_name='county_voters',
        on_delete=models.SET_NULL,
    )
    state = models.ForeignKey(
        Boundary,
        blank=True,
        null=True,
        related_name='state_voters',
        on_delete=models.SET_NULL,
    )
    physical_address_zip_code = models.CharField(
        'ZIP Code',
        blank=True,
    )
    mailing_address = models.CharField(
        'Mailing Address',
        blank=True,
    )
    mailing_address_supplemental = models.CharField(
        'Mailing Address Supplement',
        blank=True,
    )
    mailing_address_city = models.CharField(
        'Mailing City',
        blank=True,
    )
    mailing_address_state = models.CharField(
        'Mailing State',
        blank=True,
    )
    mailing_address_zip_code = models.CharField(
        'Mailing ZIP Code',
        blank=True,
    )
    phone_number = models.CharField(
        'Phone Number',
        blank=True,
    )
    email_address = models.CharField(
        'Email',
        blank=True,
    )
    data_export_date = models.DateField()

    # TODO: Add point geom field

    def __str__(self):
        return f'{self.first_name} {self.last_name}'

    def full_name(self):
        if self.first_name and self.last_name:
            return str(self)
        else:
            return 'N/A'

    def short_physical_address(self):
        street_number = self.physical_address_street_number
        street_number_suffix = self.physical_address_street_number_suffix
        street_number_supplemental = self.physical_address_supplemental
        print(street_number_supplemental)
        street_name = self.physical_address_street_name
        unit = self.physical_address_unit
        print(unit)

        if unit and not street_number_supplemental:
            address = f'{street_number}{street_number_suffix} {street_name} Unit {unit}'
        elif street_number_supplemental and not unit:
            address = f'{street_number}{street_number_suffix} {street_name} {street_number_supplemental}'
        elif unit and street_number_supplemental:
            address = f'{street_number}{street_number_suffix} {street_name} {street_number_supplemental} Unit {unit}'
        else:
            address = f'{street_number}{street_number_suffix} {street_name}'

        return address

    def full_physical_address(self):
        street_number = self.physical_address_street_number
        street_number_suffix = self.physical_address_street_number_suffix
        street_name = self.physical_address_street_name
        city = self.physical_address_city
        state = self.state
        zip_code = self.physical_address_zip_code

        # TODO: Add unit and supplementals
        address = f'{street_number}{street_number_suffix} {street_name} {city} {str(state).upper()} {zip_code}'

        return address


class GoverningBody(CRMBase):
    """
    A governing body is a level of government responsible for legislative,
    executive, and judicial authority for a defined geographic area containing
    one or more political subdivisions within it.

    Examples include federal, state, county, and municipal governments, each
    with specific governmental branches and/or offices.
    """

    class Level(models.TextChoices):
        FEDERAL = 'federal', _('Federal')
        STATE = 'state', _('State')
        COUNTY = 'county', _('County')
        MUNICIPAL = 'municipal', _('Municipal')

    name = models.CharField()
    short_name = models.CharField(blank=True, null=True)
    abbreviation = models.CharField(blank=True, null=True)
    description = models.TextField(blank=True)
    level = models.CharField(choices=Level.choices)
    boundary = models.ForeignKey(
        'core.Boundary',
        on_delete=models.RESTRICT,
    )
    capital = models.ForeignKey(
        'core.Boundary',
        blank=True,
        null=True,
        related_name='capital',
        on_delete=models.RESTRICT,
    )
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ['name']
        verbose_name_plural = 'Governing Bodies'

    # TODO: Add point geom field (based on capitol)

    def __str__(self):
        return self.name


class PublicOffice(CRMTreeBase):
    """
    Represents the office that public officials serve within a governing body.
    """

    class OfficeType(models.TextChoices):
        LEGISLATIVE = 'legislative', _('Legislative')
        EXECUTIVE = 'executive', _('Executive')
        JUDICIAL = 'judicial', _('Judicial')
        OTHER = 'other', _('Other')

    class ChamberType(models.TextChoices):
        UNICAMERAL = 'unicameral', _('Unicameral')
        BICAMERAL = 'bicameral', _('Bicameral')
        TRICAMERAL = 'tricameral', _('Tricameral')
        TETRACAMERAL = 'tetracameral', _('Tetracameral')

    ocd_organization = models.UUIDField(blank=True, null=True)
    governing_body = models.ForeignKey(
        GoverningBody,
        on_delete=models.DO_NOTHING,
    )

    office_type = models.CharField(
        default='legislative',
        blank=True,
        null=True,
        choices=OfficeType.choices,
    )

    bill_prefix = models.CharField(blank=True)
    simple_resolution_prefix = models.CharField(blank=True)
    concurrent_resolution_prefix = models.CharField(blank=True)
    joint_resolution_prefix = models.CharField(blank=True)

    # TODO: Only display when office_type is legislative
    chamber_type = models.CharField(
        default='unicameral',
        choices=ChamberType.choices,
    )

    # TODO: Define chamber order (i.e. Upper House, Lower House) via sort index?

    name = models.CharField()
    description = models.TextField(blank=True)
    total_seats = models.IntegerField(
        # TODO: Can this be the total of child objects?
        default=1,
    )
    seats_per_subdivision = models.IntegerField(default=1)
    notes = models.TextField(blank=True)
    # TODO: Term length?

    class Meta:
        verbose_name_plural = 'Public Offices'

    def __str__(self):
        return self.name

    def officials_count(self):
        return len(self.publicofficial_set.all())


class PoliticalSubdivision(CRMBase):
    """
    A political subdivision is a defined subset of a public office, again with a
    defined geographic area coterminous or as a subset of the public office.
    It is generally used to represent specific political districts and the
    seat(s) included in that district.
    """

    # The current lines. SubdivisionBoundary has the lines for each session.
    boundary = models.ForeignKey(
        'core.Boundary',
        blank=True,
        null=True,
        on_delete=models.PROTECT,
    )
    public_office = models.ForeignKey(
        PublicOffice,
        blank=True,
        null=True,
        on_delete=models.PROTECT,
    )
    name = models.CharField()
    description = models.TextField(blank=True)
    district = models.IntegerField(
        null=True,
        blank=True,
    )
    seats = models.IntegerField(default=1)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ['name']
        verbose_name_plural = 'Political Subdivisions'

    def __repr__(self):
        return f'{self.name}'

    def __str__(self):
        return f'{self.name}'

    def governing_body(self):
        return self.public_office.governing_body

    def update_district(self):
        d = self.boundary.geoidfq[-3:]
        print(d)
        self.district = d
        self.save()



class SubdivisionBoundary(CRMBase):
    """
    The lines a political subdivision had during a legislative session. A
    district keeps its identity when it's redrawn, so "Ohio's 9th" is one
    PoliticalSubdivision with a different boundary in some Congresses.

    To find who represents a point, match on the session as well as the point.
    """

    political_subdivision = models.ForeignKey(
        PoliticalSubdivision,
        related_name='session_boundaries',
        on_delete=models.CASCADE,
    )
    legislative_session = models.ForeignKey('LegislativeSession', on_delete=models.PROTECT)
    boundary = models.ForeignKey('core.Boundary', on_delete=models.PROTECT)

    class Meta:
        verbose_name_plural = 'Subdivision Boundaries'
        constraints = [
            models.UniqueConstraint(
                fields=['political_subdivision', 'legislative_session'],
                name='unique_subdivision_boundary_per_session',
            ),
        ]

    def __str__(self):
        return f'{self.political_subdivision}, {self.legislative_session.name}'


class PublicOfficial(CRMBase, SourcedModel):
    """
    Represents elected or appointed public officials that are lobbying targets. Contains unique
    data associated with a specific person in a specific position for a specific period of time.
    Becomes a permanent record for archival references such as terms, bills, votes, etc.
    """

    person = models.ForeignKey(Person, on_delete=models.RESTRICT)
    position = models.ForeignKey(
        'PublicOfficialPosition',
        blank=True,
        null=True,
        on_delete=models.RESTRICT,
    )

    description = models.TextField(blank=True)
    is_seeking_reelection = models.BooleanField(default=True)
    # TODO: How do we track data that could change for this official? May need
    # a log of changes associated with this record as well.
    political_party = models.ForeignKey(
        PoliticalParty,
        blank=True,
        null=True,
        on_delete=models.PROTECT,
    )
    # TODO: Create term field as range? Might not work for appointed officials. What about gaps in terms?
    service_start = models.DateField(
        null=True,
        blank=True,
    )
    service_end = models.DateField(
        null=True,
        blank=True,
    )
    official_profile_url = models.URLField(blank=True)
    official_profile_thumbnail_url = models.URLField(blank=True)
    official_profile_photo_url = models.URLField(blank=True)
    contacts = models.ManyToManyField(
        'core.Contact',
        blank=True,
    )
    notes = models.TextField(blank=True)
    ocd_person = models.CharField(blank=True)

    class Meta:
        #ordering = ['last_name']
        verbose_name_plural = 'Public Officials'
    
    def is_elected(self):
        return self.position.is_elected

    def full_name(self):
        return str(self.person)

    def full_name_with_title(self):
        return f'{self.title} {self.person.first_name} {self.person.last_name}'

    def __str__(self):
        return self.full_name()


class PublicOfficialPosition(CRMBase):
    """
    Defined governmental positions, attached to public offices (and political subdivisions, where applicable), held by
    public officials. These are the positions sought after when people are elected or appointed as public
    officials, and the same public official can hold multiple positions or shift between them in their career.
    """

    class Type(models.TextChoices):
        LEGISLATIVE = 'legislative', _('Legislative')
        EXECUTIVE = 'executive', _('Executive')
        JUDICIAL = 'judicial', _('Judicial')
        ADMINISTRATIVE = 'administrative', _('Administrative')
        CLERICAL = 'clerical', _('Clerical')

    name = models.CharField()
    description = models.TextField(blank=True)
    is_elected = models.BooleanField(default=True)
    is_leadership = models.BooleanField(default=False)
    leadership_title = models.CharField(blank=True)
    public_office = models.ForeignKey(
        PublicOffice,
        blank=True,
        null=True,
        on_delete=models.PROTECT,
    )
    political_subdivision = models.ForeignKey(
        PoliticalSubdivision,
        blank=True,
        null=True,
        on_delete=models.PROTECT,
    )
    type = models.CharField(
        choices=Type.choices,
        default=Type.LEGISLATIVE,
    )
    public_official = models.ForeignKey(
        PublicOfficial,
        blank=True,
        null=True,
        on_delete=models.PROTECT,
    )
    notes = models.TextField(blank=True)

    class Meta:
        verbose_name_plural = 'Public Official Positions'

    def __str__(self):
        return self.name


class PublicOfficialGroup(CRMTreeBase):
    """
    Used to organize public officials.
    """

    name = models.CharField()
    description = models.TextField(blank=True)
    public_officials = models.ManyToManyField(
        PublicOfficial,
        blank=True,
    )

    class Meta:
        verbose_name_plural = 'Public Official Groups'

    def __str__(self):
        return self.name

    def __repr__(self):
        return self.name


class LegislativeCommittee(CRMTreeBase, SourcedModel):
    """
    Represents committees, commissions, or other bodies that review legislation
    before releasing it for final passage.
    """

    # TODO: Enable nest for subcommittees

    name = models.CharField()
    description = models.TextField(blank=True)
    #classification = models.CharField
    public_office = models.ForeignKey(
        PublicOffice,
        blank=True,
        null=True,
        on_delete=models.DO_NOTHING,
    )
    notes = models.TextField(blank=True)
    sources = models.JSONField(blank=True, null=True)
    links = models.JSONField(blank=True, null=True)
    other_names = models.JSONField(blank=True, null=True)
    ocd_organization = models.UUIDField(blank=True, null=True)
    identifiers = GenericRelation('core.ExternalIdentifier')

    class Meta:
        verbose_name_plural = 'Legislative Committees'

    def __str__(self):
        return self.name


class LegislativeCommitteeRole(CRMBase, SourcedModel):
    """
    Roles for each committee.
    """

    class Type(models.TextChoices):
        CHAIR = 'chair', _('Chair')
        VICE_CHAIR = 'vice-chair', _('Vice-Chair')
        EX_OFFICIO = 'ex-officio', _('Ex-Officio')
        MEMBER = 'member', _('Member')

    committee = models.ForeignKey(LegislativeCommittee, blank=True, null=True, on_delete=models.DO_NOTHING)
    description = models.TextField(blank=True)
    is_leadership = models.BooleanField(default=False)
    leadership_title = models.CharField(blank=True)
    type = models.CharField(
        choices=Type.choices,
        default=Type.MEMBER,
    )
    public_official = models.ForeignKey(
        PublicOfficial,
        blank=True,
        null=True,
        on_delete=models.DO_NOTHING,
    )
    # TODO: Create term field as range? Might not work for appointed officials.
    service_start = models.DateField(
        null=True,
        blank=True,
    )
    service_end = models.DateField(
        null=True,
        blank=True,
    )
    notes = models.TextField(blank=True)

    class Meta:
        verbose_name_plural = 'Legislative Committee Roles'

    def __str__(self):
        return self.committee.name


class LegislativeSession(CRMBase):
    """
    Represents legislative sessions, within which bills exist and must be enacted
    before the session ends and the legislative process restarts.
    """

    # TODO: Can this be automated for each defined governing body's
    # legislative branch?

    session_id = models.CharField(blank=True, null=True)
    # Set for sessions that cover every chamber, such as the 119th Congress.
    # Sessions of a single chamber can use public_office instead.
    governing_body = models.ForeignKey(
        GoverningBody,
        blank=True,
        null=True,
        on_delete=models.PROTECT,
    )
    short_code = models.CharField(blank=True, null=True)
    public_office = models.ForeignKey(
        PublicOffice,
        blank=True,
        null=True,
        on_delete=models.PROTECT
    )
    name = models.CharField(blank=True)
    description = models.TextField(blank=True)
    # TODO: Set based on duration field
    start_date = models.DateField(blank=True, null=True)
    end_date = models.DateField(blank=True, null=True)
    date_range = DateRangeField(blank=True, null=True)
    notes = models.TextField(blank=True)

    class Meta:
        verbose_name_plural = 'Legislative Sessions'

    def __str__(self):
        return self.name


class Legislation(CRMBase, SourcedModel):
    """
    Represents proposed or existing legislation.
    """

    # Things to consider:
    # - Related bills in the current session (possibly introduced as a package )
    # - Related bills from past sessions (to show lineage from prior bills)
    # - References to existing laws that are impacted by proposed amendments

    class Type(models.TextChoices):
        BILL = 'bill', _('Bill')
        SIMPLE_RESOLUTION = 'simple_resolution', _('Resolution')
        CONCURRENT_RESOLUTION = 'concurrent_resolution', _('Concurrent Resolution')
        JOINT_RESOLUTION = 'joint_resolution', _('Joint Resolution')

    class Status(models.TextChoices):
        PROPOSED = 'proposed', _('Proposed')
        IN_COMMITTEE = 'in-committee', _('In Committee')
        IN_DEBATE = 'in-debate', _('In Debate')
        VOTING_ON = 'voting-on', _('Voting On')
        ADOPTED = 'adopted', _('Adopted')
        REJECTED = 'rejected', _('Rejected')
        # Stages in the US Congress
        INTRODUCED = 'introduced', _('Introduced')
        REPORTED = 'reported', _('Reported by Committee')
        FAILED_ONE_CHAMBER = 'failed-one-chamber', _('Failed One Chamber')
        PASSED_ONE_CHAMBER = 'passed-one-chamber', _('Passed One Chamber')
        PASSED_BOTH_CHAMBERS = 'passed-both-chambers', _('Passed Both Chambers')
        RESOLVING_DIFFERENCES = 'resolving-differences', _('Resolving Differences')
        TO_PRESIDENT = 'to-president', _('To President')
        VETOED = 'vetoed', _('Vetoed')
        BECAME_LAW = 'became-law', _('Became Law')

    ocd_bill = models.UUIDField(blank=True, null=True)
    title = models.CharField(blank=True, null=True)
    description = models.TextField(blank=True)
    sponsor = models.ForeignKey(
        PublicOfficial,
        blank=True,
        null=True,
        related_name='sponsoring',
        on_delete=models.DO_NOTHING,
    )
    co_sponsors = models.ManyToManyField(PublicOfficial, blank=True, related_name='co_sponsoring')
    public_office = models.ForeignKey(PublicOffice, blank=True, null=True, on_delete=models.DO_NOTHING)
    governing_body = models.ForeignKey(
        GoverningBody,
        blank=True,
        null=True,
        on_delete=models.DO_NOTHING,
    )
    # A bill can be referred to several committees, in either chamber.
    committees = models.ManyToManyField(LegislativeCommittee, blank=True, related_name='legislation')
    legislative_session = models.ForeignKey(
        LegislativeSession,
        blank=True,
        null=True,
        on_delete=models.DO_NOTHING,
    )
    number = models.CharField(blank=True)
    url = models.URLField(blank=True)
    type = models.CharField(blank=True, choices=Type.choices)
    status = models.CharField(
        blank=True,
        choices=Status.choices,
    )
    introduced_on = models.DateField(blank=True, null=True)
    # The main topic, in the source's own words
    policy_area = models.CharField(blank=True)
    # Once enacted, such as 'Public Law 119-21'
    law_number = models.CharField(blank=True)
    # When the source last changed its record, so an import can skip the rest
    source_updated_at = models.DateTimeField(blank=True, null=True)
    notes = models.TextField(blank=True)
    identifiers = GenericRelation('core.ExternalIdentifier')

    class Meta:
        verbose_name_plural = 'Legislation'
        constraints = [
            models.UniqueConstraint(
                fields=['legislative_session', 'public_office', 'type', 'number'],
                name='unique_legislation_number',
            ),
        ]
        indexes = [models.Index(fields=['-introduced_on'])]
    
    def name(self):
        if self.type == self.Type.BILL:
            prefix = self.public_office.bill_prefix
        elif self.type == self.Type.SIMPLE_RESOLUTION:
            prefix = self.public_office.simple_resolution_prefix
        elif self.type == self.Type.CONCURRENT_RESOLUTION:
            prefix = self.public_office.concurrent_resolution_prefix
        elif self.type == self.Type.JOINT_RESOLUTION:
            prefix = self.public_office.joint_resolution_prefix
        else:
            prefix = '???'

        return f'{prefix} {self.number}'

    def congress_id(self):
        """A bill's ID at Congress.gov, such as '119/hr/1'. Only for the US Congress."""
        house = self.public_office.name == 'US House of Representatives'
        code = {
            self.Type.BILL: 'hr' if house else 's',
            self.Type.SIMPLE_RESOLUTION: 'hres' if house else 'sres',
            self.Type.CONCURRENT_RESOLUTION: 'hconres' if house else 'sconres',
            self.Type.JOINT_RESOLUTION: 'hjres' if house else 'sjres',
        }[self.type]
        return f'{self.legislative_session.session_id}/{code}/{self.number}'

    def get_absolute_url(self):
        return reverse('bill', args=self.congress_id().split('/'))

    def has_expired(self, today=None):
        """Whether its session ended before it was decided. It would have to be introduced again."""
        undecided = self.status not in (
            self.Status.BECAME_LAW, self.Status.VETOED, self.Status.TO_PRESIDENT, self.Status.ADOPTED, self.Status.REJECTED
        )
        return undecided and self.legislative_session.end_date <= (today or date.today())

    def __repr__(self):
        return self.name()

    def __str__(self):
        return self.name()


class LegislationAction(CRMBase, SourcedModel):

    # Plural data integrated

    class Type(models.TextChoices):
        INTRODUCED = 'introduced', _('Introduced')
    
    plural_id = models.UUIDField(blank=True, null=True)
    legislation = models.ForeignKey(Legislation, blank=True, null=True, on_delete=models.DO_NOTHING)
    # Public office is linked to legislation
    action = models.CharField(blank=True, null=True, choices=Type)
    description = models.CharField(blank=True, null=True)
    timestamp = models.DateTimeField(blank=True, null=True)
    # Many official actions have a date but no time
    acted_on = models.DateField(blank=True, null=True)
    classification = models.CharField(blank=True, null=True)
    order = models.CharField(blank=True, null=True)

    class Meta:
        verbose_name_plural = 'Legislative Actions'


class LegislationGroup(CRMBase):
    """
    Used to group legislation for campaign tracking (i.e. House and Senate bills for same campaign, etc.)
    """

    plural_id = models.UUIDField(blank=True, null=True)
    name = models.CharField()
    description = models.TextField(blank=True)
    legislation = models.ManyToManyField(
        Legislation,
        blank=True,
    )
    notes = models.TextField(blank=True)

    class Meta:
        verbose_name_plural = 'Legislation Group'

    def __str__(self):
        return self.name


# Should we have a base tracker for legislation, regulations, and budgets?
class LegislationTracker(CRMBase):
    """
    Used to track legislation, including bills and resolutions.
    """

    name = models.CharField()
    description = models.TextField(blank=True)
    # Needs to be only one; the same legislation could be tracked multiple times
    # for multiple purposes, and it's easiest to map support to this as a proxy.
    legislation = models.ForeignKey(
        Legislation,
        on_delete=models.PROTECT
    )
    notes = models.TextField(blank=True)

    class Meta:
        verbose_name_plural = 'Legislation Tracker'

    def __str__(self):
        return self.name


class RecordedVote(CRMBase, SourcedModel):
    """
    One vote in a chamber where each member's position was recorded, also known
    as a roll call. Voice votes have no record of individual positions, so they
    appear only as a LegislationAction.
    """

    class Category(models.TextChoices):
        PASSAGE = 'passage', _('Passage')
        AMENDMENT = 'amendment', _('Amendment')
        PROCEDURAL = 'procedural', _('Procedural')
        NOMINATION = 'nomination', _('Nomination')
        OTHER = 'other', _('Other')

    legislative_session = models.ForeignKey(LegislativeSession, on_delete=models.PROTECT)
    # The chamber that voted
    public_office = models.ForeignKey(PublicOffice, on_delete=models.PROTECT)
    # Congress restarts its vote numbers each year: 1 or 2 here is the first or
    # second session of a Congress. Leave at 1 where numbers don't restart.
    session_number = models.PositiveSmallIntegerField(default=1)
    # Some states don't number their votes
    number = models.PositiveIntegerField(blank=True, null=True)
    held_on = models.DateField()
    held_at = models.DateTimeField(blank=True, null=True)

    # What was voted on. A vote on a nomination or a procedural matter may have
    # no legislation.
    legislation = models.ForeignKey(
        Legislation,
        blank=True,
        null=True,
        related_name='recorded_votes',
        on_delete=models.PROTECT,
    )
    category = models.CharField(blank=True, choices=Category.choices)
    # The official wording, never rewritten
    question = models.TextField()
    description = models.TextField(blank=True)
    required_majority = models.CharField(blank=True)
    result = models.CharField(blank=True)

    # Totals as published by the source. Compare with count_positions().
    yes_count = models.PositiveSmallIntegerField(default=0)
    no_count = models.PositiveSmallIntegerField(default=0)
    present_count = models.PositiveSmallIntegerField(default=0)
    not_voting_count = models.PositiveSmallIntegerField(default=0)
    other_count = models.PositiveSmallIntegerField(default=0)
    # The Vice President isn't a senator, so a tie-breaking vote is kept apart
    # from the members' votes and isn't in the totals.
    tie_breaker_by = models.CharField(blank=True)
    tie_breaker_vote = models.CharField(blank=True)

    class Meta:
        verbose_name_plural = 'Recorded Votes'
        ordering = ['-held_on', '-number']
        constraints = [
            models.UniqueConstraint(
                fields=['legislative_session', 'public_office', 'session_number', 'number'],
                name='unique_recorded_vote_number',
            ),
        ]
        indexes = [models.Index(fields=['-held_on'])]

    def __str__(self):
        return f'{self.public_office} vote {self.number or "(no number)"}, {self.held_on}'

    def count_positions(self):
        """Count the members' votes by position, including positions with none."""
        counts = dict.fromkeys(MemberVote.Position.values, 0)
        rows = self.member_votes.order_by().values_list('position').annotate(models.Count('id'))
        counts.update(rows)
        return counts

    def totals_match(self):
        """Whether the members' votes add up to the totals the source published."""
        counts = self.count_positions()
        position = MemberVote.Position
        return (
            counts[position.YES] == self.yes_count
            and counts[position.NO] == self.no_count
            and counts[position.PRESENT] == self.present_count
            and counts[position.NOT_VOTING] == self.not_voting_count
            and counts[position.OTHER] == self.other_count
        )


class MemberVote(CRMBase):
    """
    How one member voted in a RecordedVote.
    """

    class Position(models.TextChoices):
        YES = 'yes', _('Yes')
        NO = 'no', _('No')
        PRESENT = 'present', _('Present')
        NOT_VOTING = 'not-voting', _('Not Voting')
        # Such as a vote for a named candidate for Speaker
        OTHER = 'other', _('Other')

    recorded_vote = models.ForeignKey(RecordedVote, related_name='member_votes', on_delete=models.CASCADE)
    # The member's record for the term they were serving. Empty when the source
    # gives only a name that hasn't been matched to an official yet.
    public_official = models.ForeignKey(
        PublicOfficial,
        blank=True,
        null=True,
        related_name='member_votes',
        on_delete=models.PROTECT,
    )
    recorded_name = models.CharField(blank=True)
    # Party at the time of the vote, as the source gives it, such as 'D'
    recorded_party = models.CharField(blank=True)
    position = models.CharField(choices=Position.choices)
    # The source's own word, such as 'Yea', 'Aye' or a candidate's name
    recorded_position = models.CharField()

    class Meta:
        verbose_name_plural = 'Member Votes'
        constraints = [
            models.UniqueConstraint(
                fields=['recorded_vote', 'public_official'],
                name='unique_member_vote',
            ),
            models.CheckConstraint(
                condition=models.Q(public_official__isnull=False) | ~models.Q(recorded_name=''),
                name='member_vote_has_a_voter',
            ),
        ]

    def __str__(self):
        return f'{self.public_official or self.recorded_name}: {self.recorded_position}'


class SupportLevel(CRMBase):
    """
    lobbying.SupportLevel models the level of support of an individual public
    official for a specific campaign and associated legislation.
    """

    # FIXME: I'd prefer to use lower case with underscores for field values, but it's
    # too difficult to reformat in templates
    class Status(models.TextChoices):
        STRONGLY_SUPPORTS = 'Strongly Supports', _('Strongly Supports')
        SUPPORTS = 'Supports', _('Supports')
        UNDECIDED_ON = 'Undecided On', _('Undecided On')
        OPPOSES = 'Opposes', _('Opposes')
        STRONGLY_OPPOSES = 'Strongly Opposes', _('Strongly Opposes')

    public_official = models.ForeignKey(
        PublicOfficial,
        on_delete=models.PROTECT,
    )
    tracker = models.ForeignKey(LegislationTracker, on_delete=models.PROTECT,)
    support = models.CharField(choices=Status.choices)
    notes = models.TextField(blank=True)

    class Meta:
        verbose_name_plural = 'Support Levels'

    def __str__(self):
        return self.support
        # return f'Support level of {self.public_official} on {self.campaign}'
