import secrets

from django.contrib.auth.hashers import identify_hasher
from django.core.exceptions import ValidationError
from django.contrib.auth.password_validation import validate_password
from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from django_otp.admin import OTPAdminSite
from django_otp.plugins.otp_totp.models import TOTPDevice
from auditlog.models import LogEntry

from appserver.client_ip import get_client_ip

from ..models import Boundary, UserAccount

PASSWORD = secrets.token_urlsafe()


class PasswordTests(TestCase):

    @override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.Argon2PasswordHasher'])
    def test_new_passwords_use_argon2(self):
        user = UserAccount.objects.create_user(email='a@example.com', password=PASSWORD)
        self.assertEqual(identify_hasher(user.password).algorithm, 'argon2')

    def test_short_passwords_are_rejected(self):
        with self.assertRaises(ValidationError):
            validate_password(secrets.token_urlsafe()[:11])
        validate_password(PASSWORD)


class ContentSecurityPolicyTests(TestCase):

    def test_pages_send_a_policy_with_a_nonce(self):
        response = self.client.get('/')
        policy = response.headers['Content-Security-Policy']
        self.assertIn("default-src 'self'", policy)
        self.assertIn("frame-ancestors 'none'", policy)
        self.assertRegex(policy, r"script-src 'self' 'nonce-[\w+/=-]+'")

    def test_inline_scripts_carry_the_nonce(self):
        # The page has a script only when there is a map to show
        Boundary.objects.create(name='Testland District 1', level='congressional', cdsessn='120', geoid='3901')
        response = self.client.get('/')
        policy = response.headers['Content-Security-Policy']
        nonce = policy.split("'nonce-")[1].split("'")[0]
        self.assertContains(response, f'<script nonce="{nonce}">')
        self.assertNotContains(response, '<script>')

    def test_analytics_are_off_without_a_key(self):
        response = self.client.get('/')
        self.assertNotContains(response, 'posthog')


class LoginRateLimitTests(TestCase):

    def setUp(self):
        self.user = UserAccount.objects.create_superuser(email='admin@example.com', password=PASSWORD)
        self.login_url = reverse('admin:login')

    def attempt(self, password):
        return self.client.post(
            self.login_url,
            {'username': 'admin@example.com', 'password': password},
            REMOTE_ADDR='203.0.113.7',
        )

    def test_lockout_after_five_failures(self):
        for _ in range(4):
            self.assertEqual(self.attempt('wrong').status_code, 200)
        self.assertEqual(self.attempt('wrong').status_code, 429)
        # Even the right password is refused while locked out.
        self.assertEqual(self.attempt(PASSWORD).status_code, 429)

    def test_success_resets_the_count(self):
        for _ in range(4):
            self.attempt('wrong')
        self.assertEqual(self.attempt(PASSWORD).status_code, 302)
        self.client.logout()
        for _ in range(4):
            self.assertEqual(self.attempt('wrong').status_code, 200)


class ClientAddressTests(SimpleTestCase):

    def address(self, forwarded=None):
        headers = {'X-Forwarded-For': forwarded} if forwarded else {}
        return get_client_ip(RequestFactory().get('/', headers=headers, REMOTE_ADDR='172.18.0.5'))

    @override_settings(TRUSTED_PROXY_COUNT=0)
    def test_forwarded_header_is_ignored_without_a_proxy(self):
        self.assertEqual(self.address('203.0.113.9'), '172.18.0.5')

    @override_settings(TRUSTED_PROXY_COUNT=1)
    def test_address_comes_from_the_proxy(self):
        self.assertEqual(self.address('192.168.1.20'), '192.168.1.20')

    @override_settings(TRUSTED_PROXY_COUNT=1)
    def test_entries_added_by_the_visitor_are_ignored(self):
        self.assertEqual(self.address('1.2.3.4, 203.0.113.9'), '203.0.113.9')

    @override_settings(TRUSTED_PROXY_COUNT=2)
    def test_two_proxies(self):
        self.assertEqual(self.address('1.2.3.4, 203.0.113.9, 10.0.0.2'), '203.0.113.9')

    @override_settings(TRUSTED_PROXY_COUNT=1)
    def test_falls_back_to_the_connecting_address(self):
        self.assertEqual(self.address(), '172.18.0.5')
        self.assertEqual(self.address('not-an-address'), '172.18.0.5')


class SiteLoginTests(TestCase):

    def setUp(self):
        self.user = UserAccount.objects.create_user(email='ann@example.org', password=PASSWORD)

    def log_in(self, password=PASSWORD, **extra):
        return self.client.post('/account/user/log-in/', {'username': self.user.email, 'password': password, **extra})

    def test_navbar_follows_the_login(self):
        self.assertContains(self.client.get('/'), 'href="/account/user/log-in/"')
        self.assertRedirects(self.log_in(), '/')
        self.assertContains(self.client.get('/'), self.user.email)
        self.assertRedirects(self.client.post('/account/user/log-out/'), '/')
        self.assertNotContains(self.client.get('/'), self.user.email)

    def test_login_never_sends_people_to_another_site(self):
        self.assertRedirects(self.log_in(next='https://example.com/'), '/')

    def test_lockout_after_five_failures(self):
        for _ in range(4):
            self.assertContains(self.log_in('wrong'), 'correct email')
        self.assertEqual(self.log_in('wrong').status_code, 429)
        self.assertEqual(self.log_in().status_code, 429)


class AdminTwoFactorTests(TestCase):

    def setUp(self):
        self.user = UserAccount.objects.create_superuser(email='admin@example.com', password=PASSWORD)
        self.site = OTPAdminSite()

    def request(self, verified):
        request = RequestFactory().get('/')
        request.user = self.user
        request.user.is_verified = lambda: verified
        return request

    def test_staff_without_a_verified_device_are_refused(self):
        self.assertFalse(self.site.has_permission(self.request(verified=False)))

    def test_staff_with_a_verified_device_are_allowed(self):
        self.assertTrue(self.site.has_permission(self.request(verified=True)))


class AuditLogTests(TestCase):

    def test_account_changes_are_logged_without_the_password(self):
        user = UserAccount.objects.create_user(email='a@example.com', password=PASSWORD)
        user.is_staff = True
        user.save()
        entries = LogEntry.objects.get_for_object(user)
        self.assertEqual(entries.count(), 2)
        for entry in entries:
            self.assertNotIn('password', entry.changes_dict)

    def test_two_factor_devices_are_logged(self):
        user = UserAccount.objects.create_user(email='a@example.com', password=PASSWORD)
        device = TOTPDevice.objects.create(user=user, name='phone')
        self.assertEqual(LogEntry.objects.get_for_object(device).count(), 1)


class UserAdminTests(TestCase):

    def test_staff_can_add_a_user_by_email(self):
        admin_user = UserAccount.objects.create_superuser(email='admin@example.com', password=PASSWORD)
        self.client.force_login(admin_user)
        response = self.client.post(reverse('admin:core_useraccount_add'), {
            'email': 'new@example.com',
            'usable_password': 'true',
            'password1': PASSWORD,
            'password2': PASSWORD,
        })
        self.assertEqual(response.status_code, 302)
        self.assertTrue(UserAccount.objects.get(email='new@example.com').check_password(PASSWORD))
