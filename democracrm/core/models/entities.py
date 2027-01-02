from django.contrib.contenttypes.fields import GenericRelation
from django.contrib.contenttypes.models import ContentType
from django.contrib.gis.db import models
from django.utils.translation import gettext_lazy as _

from .base import CRMBase, CRMTreeBase, SourcedModel
from .identifiers import ExternalIdentifier
#from lobbying.models import PoliticalParty
from .places import Site


class Entity(CRMBase):
    """Base class for key entities to tie in common and third party data for social
    graph functionality."""

    class Meta:
        abstract = True


class Person(Entity, SourcedModel):
    """
    Unified record for a person in the database. Links to all current and former roles the person
    can be associated with on the platform to enhance the timelines and social graph analysis
    capabilities.
    """

    prefix_name = models.CharField(blank=True)
    first_name = models.CharField()
    middle_name = models.CharField(blank=True)
    last_name = models.CharField()
    suffix_name = models.CharField(blank=True)
    # The full name as the person or their office writes it, such as 'J. French Hill'
    display_name = models.CharField(blank=True)
    SEX_CHOICES = (
        ('female', 'Female'),
        ('male', 'Male'),
    )
    sex = models.CharField(blank=True, choices=SEX_CHOICES)
    birth_date = models.DateField(blank=True, null=True)
    death_date = models.DateField(blank=True, null=True)
    # TODO: The below FK creates a circular dependency when rebuilding the migrations; it
    # needs to be commented out first, then migrate core, lobbying, uncomment field, then migrate core again
    political_party = models.ForeignKey('lobbying.PoliticalParty', on_delete=models.PROTECT,
                                        blank=True, null=True)
    # Published wording, with where it came from and its date
    biography = models.TextField(blank=True)
    biography_url = models.URLField(blank=True)
    biography_date = models.DateField(blank=True, null=True)
    notes = models.TextField(blank=True)
    ocd_person_id = models.UUIDField(blank=True, null=True)
    identifiers = GenericRelation('core.ExternalIdentifier')

    class Meta:
        verbose_name_plural = 'People'

    def __repr__(self):
        return f'{self.first_name} {self.last_name}'

    def __str__(self):
        return self.display_name or f'{self.first_name} {self.last_name}'


class Organization(CRMTreeBase, Entity):
    """
    Unified record for an organization in the database. Used to group people together to enhance
    the timelines and social graph analysis capabilities. Can be modeled in hierarchies, such as
    for political parties, nonprofits, lobbyists, etc.
    """

    # NOTE: Not yet used to link to governing bodies at this point.

    name = models.CharField()


class Contact(CRMBase):
    """
    Contacts are records for a person or organization that can be attached to a
    number of other models. When their information is updated, it's reflected
    anywhere their contact is linked to keep the information accurate.
    """

    # NOTE: Contacts aren't linked to a Person or Organization record by default, but one can be added later.

    # TODO: Ensure all relevant vCard fields can be imported/exported
    # TODO: If a person is linked, override contact values where relevant

    # TODO: Abstract the reference to either a person or organization
    person = models.ForeignKey(Person, blank=True, null=True, on_delete=models.RESTRICT)
    name_prefix = models.CharField(
        blank=True,
        max_length=50
    )
    first_name = models.CharField(
        max_length=100
    )
    middle_name = models.CharField(
        blank=True,
        max_length=100
    )
    last_name = models.CharField(
        max_length=100
    )
    name_suffix = models.CharField(
        blank=True,
        max_length=50
    )
    title = models.CharField(
        blank=True,
        max_length=255
    )
    personal_phone = models.CharField(
        blank=True,
        max_length=255
    )
    work_phone = models.CharField(
        blank=True,
        max_length=255
    )
    mobile_phone = models.CharField(
        blank=True,
        max_length=255
    )
    personal_fax = models.CharField(
        blank=True,
        max_length=255
    )
    work_fax = models.CharField(
        blank=True,
        max_length=255
    )
    personal_email = models.CharField(
        blank=True,
        max_length=255
    )
    work_email = models.CharField(
        blank=True,
        max_length=255
    )
    url = models.URLField(
        blank=True
    )
    birthday = models.DateField(
        null=True,
        blank=True
    )
    notes = models.TextField(
        blank=True
    )
    # If an address is needed, create and attach to a site
    site = models.ManyToManyField(
        Site,
        blank=True
    )

    # TODO: Implement vCard import/export and QR code generation
    # Might need a custom method on the manager for importing into a new Contact

    class Meta:
        verbose_name_plural = 'Contacts'

    def __str__(self):
        return self.full_name()

    def full_name(self):
        return f'{self.first_name} {self.last_name}'

    @classmethod
    def official(cls):
        """The IDs of contacts imported from a public source. Only these may be shown to everyone."""
        return ExternalIdentifier.objects.filter(
            scheme=ExternalIdentifier.CONGRESS_OFFICE,
            content_type=ContentType.objects.get_for_model(cls),
        ).values('object_id')


class ContactRole(CRMBase):
    """
    Contact Roles are paired with Contacts when linked to other objects to
    provide a specific context to the person or organization when linked to something else.
    """

    # TODO: Complete this model

    name = models.CharField(
        max_length=255
    )
    description = models.TextField(
        blank=True
    )

    class Meta:
        verbose_name_plural = 'Contact Roles'

    def __str__(self):
        return self.name


class ContactGroup(CRMTreeBase):
    """
    Contact Groups are used to organize Contacts. They can be nested to create
    hierarchical directories of contact information.
    """

    name = models.CharField(
        max_length=255
    )
    description = models.TextField(
        blank=True
    )
    # Explore ways to provide UI for this
    contacts = models.ManyToManyField(
        Contact,
        blank=True
    )

    class Meta:
        verbose_name_plural = 'Contact Groups'

    def __str__(self):
        return self.name

class InterpersonalTie(CRMBase):
    """
    people.InterpersonalTie models key relationship data between people
    to map out affinity groups and share awareness of influence
    dynamics via social network analysis. Note that each
    record is only in the context of the first person; the second person
    could have a very different attitude of the relationship.
    """

    class TieStrength(models.TextChoices):
        STRONG = 'strong', _('Strong')
        WEAK = 'weak', _('Weak')
        INVISIBLE = 'invisible', _('Invisible')
        UNKNOWN = 'unknown', _('Unknown')

    class TieAffinity(models.TextChoices):
        POSITIVE = 'positive', _('Positive')
        NEUTRAL = 'neutral', _('Neutral')
        NEGATIVE = 'negative', _('Negative')

    # Person one provides the directional perspective for the record
    # Ex. Person 1 has a strongly positive view of person 2
    person1 = models.ForeignKey(
        Person,
        related_name='ties_from',
        on_delete=models.PROTECT,
    )
    person2 = models.ForeignKey(
        Person,
        related_name='ties_to',
        on_delete=models.PROTECT,
    )
    tie_strength = models.CharField(
        default='unknown',
        choices=TieStrength.choices,
    )
    tie_affinity = models.CharField(
        default='neutral',
        choices=TieAffinity.choices,
    )
    notes = models.TextField(blank=True)

    class Meta:
        verbose_name_plural = 'Interpersonal Ties'

    def relationship_summary(self):
        return f'{self.person1} is {self.tie_strength}/{self.tie_affinity} towards {self.person2}'

    def __str__(self):
        return f'{self.person1} -> {self.person2}'