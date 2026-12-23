from django.test import TestCase

from ..models import CRMBase


class CRMBaseTests(TestCase):

    def test_crm_base_is_abstract(self):
        with self.assertRaises(TypeError):
            CRMBase()
