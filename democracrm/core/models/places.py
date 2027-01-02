from django.contrib.gis.db import models
from django.utils.translation import gettext_lazy as _


from .base import CRMBase, CRMTreeBase, SourcedModel

class Boundary(CRMTreeBase, SourcedModel):
    """
    A boundary is an official political boundary, represented by a polygon-based geospatial record
    that can be associated with a variety of other spatial overlays, such as governing bodies and
    political subdivisions.
    """

    # For now, boundaries can only have one parent, which is almost always true

    # Name should be the official name of the jurisdiction
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    # Defined areas based off of this: https://www2.census.gov/geo/pdfs/reference/geodiagram.pdf
    # The focus is on areas with jurisdiction over legislation and elections
    # The boundaries will be considered surrounding or within whatever level is defined
    LEVEL_CHOICES = (
        ('nation', 'National'),
        ('state', 'State'),
        ('territory', 'Territory'),
        ('congressional', 'Congressional District'),
        ('upper_legislative', 'Upper Legislative'),
        ('lower_legislative', 'Lower Legislative'),
        ('county', 'County'),
        ('municipality', 'Municipality'),
        ('organizational', 'Organizational'),
    )
    level = models.CharField(
        blank=True,
        choices=LEVEL_CHOICES,
    )
    # Use these to focus map in general views, since capital is where most of our work happens
    # TODO: Ensure singleton assignment for each boundary level in hierarchy
    is_national_capital = models.BooleanField(null=True)
    is_state_capital = models.BooleanField(null=True)
    is_county_capital = models.BooleanField(null=True)
    # Census fields
    geoid = models.CharField(max_length=5, blank=True, null=True)
    geoidfq = models.CharField(max_length=14, blank=True, null=True)
    statens = models.CharField(max_length=8, blank=True, null=True)
    stusps = models.CharField(max_length=2, blank=True, null=True)
    namelsad = models.CharField(max_length=100, blank=True, null=True)
    # The Congress a congressional district's lines apply to, such as '120'.
    # Lines can change between Congresses, so each Congress has its own records.
    cdsessn = models.CharField(max_length=41, blank=True, null=True)
    chamber = models.CharField(blank=True, null=True)
    lsy = models.CharField(max_length=4, blank=True, null=True)
    aland = models.BigIntegerField(blank=True, null=True)
    awater = models.BigIntegerField(blank=True, null=True)
    intptlat = models.CharField(max_length=20, blank=True, null=True)
    intptlon = models.CharField(max_length=20, blank=True, null=True)
    # The Census boundary at full detail. Use this to work out what contains a point.
    geom = models.MultiPolygonField(srid=4326, blank=True, null=True)
    # A lighter outline for drawing maps. Never use it to place an address.
    geom_simplified = models.MultiPolygonField(srid=4326, blank=True, null=True)

    class Meta:
        verbose_name_plural = "Boundaries"
        constraints = [
            models.UniqueConstraint(
                fields=['cdsessn', 'geoid'],
                condition=models.Q(level='congressional'),
                name='unique_district_per_congress',
            ),
        ]
        # indexes = [
        #     models.Index(fields=["geoid", "geoidfq"]),
        #     models.Index(fields=['geom']),
        #     models.Index(fields=["name", 'level']),
        # ]

    def __repr__(self):
        return self.name

    def __str__(self):
        return self.name


class RegionGroup(CRMTreeBase):
    """
    A hierarchical group of Region objects in a one-to-many topology.
    """

    name = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    overlapping_enabled = models.BooleanField(default=False)

    class Meta:
        verbose_name_plural = 'Region Groups'

    def __str__(self):
        return self.name


class Region(CRMBase):
    """
    User-defined regions for use in organizations.
    """

    name = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    boundaries = models.ManyToManyField(Boundary, blank=True)
    group = models.ForeignKey(RegionGroup, null=True, blank=True, on_delete=models.PROTECT)

    class Meta:
        verbose_name_plural = 'Regions'

    def __str__(self):
        return self.name


class SiteGroup(CRMTreeBase):
    """
    A hierarchical group of Site objects in a one-to-many topology.
    """

    name = models.CharField(max_length=100)
    description = models.TextField(blank=True)

    class Meta:
        verbose_name_plural = 'Site Groups'

    def __str__(self):
        return self.name


class Site(CRMBase):
    """
    A Site is a point-based geospatial record.
    """

    name = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    group = models.ForeignKey(SiteGroup, blank=True, null=True,
                              on_delete=models.PROTECT)
    # TODO: Add mailing address
    has_physical_address = models.BooleanField(default=False)
    physical_street_number = models.CharField(blank=True, max_length=100)
    physical_street_direction = models.CharField(blank=True, max_length=100)
    physical_street_name = models.CharField(blank=True, max_length=100)
    physical_street_suffix = models.CharField(blank=True, max_length=100)
    physical_unit_number = models.CharField(blank=True, max_length=100)
    physical_city = models.CharField(blank=True, max_length=100)
    physical_state = models.CharField(blank=True, max_length=100)
    physical_zip_code = models.CharField(blank=True, max_length=100)
    physical_county = models.CharField(blank=True, max_length=100)
    physical_latitude = models.FloatField(null=True, blank=True, max_length=100)
    physical_longitude = models.FloatField(null=True, blank=True, max_length=100)
    has_mailing_address = models.BooleanField(default=False)
    mailing_street_number = models.CharField(blank=True, max_length=100)
    mailing_street_direction = models.CharField(blank=True, max_length=100)
    mailing_street_name = models.CharField(blank=True, max_length=100)
    mailing_street_suffix = models.CharField(blank=True, max_length=100)
    mailing_unit_number = models.CharField(blank=True, max_length=100)
    mailing_po_box = models.CharField(blank=True, max_length=100)
    mailing_city = models.CharField(blank=True, max_length=100)
    mailing_state = models.CharField(blank=True, max_length=100)
    mailing_zip_code = models.CharField(blank=True, max_length=100)
    mailing_county = models.CharField(blank=True, max_length=100)
    mailing_latitude = models.FloatField(null=True, blank=True)
    mailing_longitude = models.FloatField(null=True, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        verbose_name_plural = 'Sites'

    def __str__(self):
        return self.name

    def full_physical_address(self):
        parts = []
        parts.append(self.physical_street_number)
        parts.append(self.physical_street_direction)
        parts.append(self.physical_street_name)
        parts.append(self.physical_street_suffix)
        parts.append(self.physical_unit_number)
        parts.append(self.physical_city)
        parts.append(self.physical_state)
        parts.append(self.physical_zip_code)
        return ' '.join([i for i in parts if i])

    def full_mailing_address(self):
        parts = []
        parts.append(self.mailing_street_number)
        parts.append(self.mailing_street_direction)
        parts.append(self.mailing_street_name)
        parts.append(self.mailing_street_suffix)
        parts.append(self.mailing_unit_number)
        parts.append(self.mailing_po_box)
        parts.append(self.mailing_city)
        parts.append(self.mailing_state)
        parts.append(self.mailing_zip_code)
        return ' '.join([i for i in parts if i])

    def physical_coordinates(self):
        return self.physical_latitude, self.physical_longitude

    def mailing_coordinates(self):
        return self.mailing_latitude, self.mailing_longitude


class Location(CRMTreeBase):
    """
    A simple representation of a space within a site, such as a floor or office in a building.
    """

    site = models.ForeignKey(Site, on_delete=models.PROTECT)
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    unit = models.CharField(blank=True, max_length=255)

    class Meta:
        verbose_name_plural = 'Locations'

    def __str__(self):
        return self.name
