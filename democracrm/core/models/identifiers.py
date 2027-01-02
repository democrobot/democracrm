from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.contrib.gis.db import models

from .base import CRMBase


class ExternalIdentifierManager(models.Manager):

    def find(self, model, scheme, value):
        """Return the `model` record with this ID, or None."""
        identifier = self.filter(
            content_type=ContentType.objects.get_for_model(model),
            scheme=scheme,
            value=value,
        ).first()
        return identifier.content_object if identifier else None


class ExternalIdentifier(CRMBase):
    """
    An ID that an outside source uses for one of our records, such as a member's
    Bioguide ID. Imports look records up by these IDs, so running an import
    twice updates records instead of duplicating them.

    `scheme` names whose ID it is. It's free text so that a new source doesn't
    need a migration; use the constants below where one fits. A record can have
    several IDs in one scheme, but an ID belongs to only one record of a type.
    """

    BIOGUIDE = 'bioguide'  # Members of Congress, used by Congress.gov and the House
    LIS = 'lis'  # Senators, used in Senate vote files
    CONGRESS_BILL = 'congress-bill'  # '119/hr/1'
    CONGRESS_COMMITTEE = 'congress-committee'  # 'hspw00'
    CONGRESS_OFFICE = 'congress-office'  # A member's office: 'A000055-cullman'
    CENSUS_DISTRICT = 'census-district'  # State and district codes: '3909' is Ohio's 9th
    OPEN_STATES = 'open-states'  # Open Civic Data IDs from Open States (Plural)

    scheme = models.CharField(max_length=50)
    value = models.CharField(max_length=200)
    content_type = models.ForeignKey(ContentType, on_delete=models.CASCADE)
    object_id = models.PositiveBigIntegerField()
    content_object = GenericForeignKey('content_type', 'object_id')

    objects = ExternalIdentifierManager()

    class Meta:
        verbose_name_plural = 'External Identifiers'
        constraints = [
            models.UniqueConstraint(
                fields=['content_type', 'scheme', 'value'],
                name='unique_external_identifier',
            ),
        ]
        indexes = [models.Index(fields=['content_type', 'object_id'])]

    def __str__(self):
        return f'{self.scheme}:{self.value}'
