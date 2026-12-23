import secrets

from django.contrib.auth import get_user_model
from django.test import TestCase

from ..models import Boundary, OrganizationAccount, UserAccount


class UserAccountTests(TestCase):

    def test_user_model_is_user_account(self):
        self.assertIs(get_user_model(), UserAccount)

    def test_user_account_creation(self):
        password = secrets.token_urlsafe()
        user = UserAccount.objects.create_user(email='name@example.com', password=password)
        self.assertEqual(user.email, 'name@example.com')
        self.assertTrue(user.check_password(password))
        self.assertFalse(user.is_staff)

    def test_superuser_creation(self):
        user = UserAccount.objects.create_superuser(email='admin@example.com', password=secrets.token_urlsafe())
        self.assertTrue(user.is_staff)
        self.assertTrue(user.is_superuser)


class OrganizationAccountTests(TestCase):

    def test_organization_account_creation(self):
        boundary = Boundary.objects.create(name='Pennsylvania')
        org_account = OrganizationAccount.objects.create(
            name='March on Harrisburg',
            territory=boundary,
        )
        self.assertIsInstance(org_account, OrganizationAccount)
