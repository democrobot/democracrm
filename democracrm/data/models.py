from django.contrib.gis.db import models
from django.utils.translation import gettext_lazy as _

from core.models.base import CRMBase


class DataPublisher(CRMBase):
    name = models.CharField()
    description = models.TextField()
    url = models.URLField(blank=True, null=True)
    notes = models.TextField()

class DataSource(CRMBase):
    name = models.CharField()
    publisher = models.ForeignKey(DataPublisher, on_delete=models.PROTECT)
    description = models.TextField()
    url = models.URLField(blank=True, null=True)
    class DeliveryType(models.TextChoices):
        BULK = 'bulk', _('Bulk')
        STREAMING = 'streaming', _('Streaming')
    delivery_type = models.CharField(
        choices=DeliveryType.choices,
    )
    class DeliveryMethod(models.TextChoices):
        API = 'bulk', _('Bulk')
        DOWNLOAD = 'streaming', _('Streaming')
        RSS = 'rss', _('RSS')
        SCRAPING = 'scraping', _('RSS')
    delivery_method = models.CharField(
        choices=DeliveryMethod.choices,
    )


class DataSet(CRMBase):
    name = models.CharField()
    data_source = models.ForeignKey(DataSource, on_delete=models.PROTECT)
    notes = models.TextField()