from datetime import timedelta

from django.contrib.auth import get_user, get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from activities.models import Activity, Location, Sport

PASSWORD = "sommer-am-lech-26"


class AccountTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user("anna", password=PASSWORD)

    def register(self, **changes):
        data = {"username": "ben", "password1": PASSWORD, "password2": PASSWORD}
        return self.client.post(reverse("register"), data | changes)

    def test_register_creates_user_and_logs_in(self):
        self.assertRedirects(self.register(), reverse("home"))
        self.assertEqual(get_user(self.client).username, "ben")
        self.assertFalse(get_user(self.client).is_staff)

    def test_register_rejects_invalid_input(self):
        for changes in ({"username": "anna"}, {"password2": "anders"}, {"password1": "123", "password2": "123"}):
            with self.subTest(changes):
                self.assertEqual(self.register(**changes).status_code, 200)
        self.assertEqual(get_user_model().objects.count(), 1)

    def test_login_and_logout(self):
        response = self.client.post(reverse("login"), {"username": "anna", "password": PASSWORD})
        self.assertRedirects(response, reverse("home"))
        self.assertRedirects(self.client.post(reverse("logout")), reverse("home"))
        self.assertFalse(get_user(self.client).is_authenticated)

    def test_login_with_wrong_password_fails(self):
        self.client.post(reverse("login"), {"username": "anna", "password": "falsch"})
        self.assertFalse(get_user(self.client).is_authenticated)

    def test_logged_in_user_is_sent_home_from_login_and_register(self):
        self.client.force_login(self.user)
        for name in ("login", "register"):
            self.assertRedirects(self.client.get(reverse(name)), reverse("home"))

    def test_profile_requires_login(self):
        url = reverse("profile")
        self.assertRedirects(self.client.get(url), f"{reverse('login')}?next={url}")

    def test_profile_shows_only_own_activities(self):
        other = get_user_model().objects.create_user("carl")
        sport = Sport.objects.create(name="Fußball")
        location = Location.objects.create(name="Platz", address="Weg 1", latitude=48.3, longitude=10.9)
        start = timezone.now() + timedelta(days=1)
        own, _ = [
            Activity.objects.create(
                sport=sport, location=location, organizer=user, start=start, max_participants=4
            )
            for user in (self.user, other)
        ]
        self.client.force_login(self.user)
        response = self.client.get(reverse("profile"))
        self.assertEqual(list(response.context["activities"]), [own])


class SettingsTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user("anna", password=PASSWORD)
        self.client.force_login(self.user)

    def test_pages_require_login(self):
        self.client.logout()
        for name in ("settings", "password_change"):
            with self.subTest(name):
                url = reverse(name)
                self.assertRedirects(self.client.get(url), f"{reverse('login')}?next={url}")

    def test_theme_follows_the_device_by_default(self):
        self.assertContains(self.client.get(reverse("home")), 'data-theme="auto"')
        self.client.logout()
        self.assertContains(self.client.get(reverse("home")), 'data-theme="auto"')

    def test_theme_is_saved_for_the_account(self):
        self.client.post(reverse("settings"), {"theme": "dark"})
        self.assertContains(self.client.get(reverse("home")), 'data-theme="dark"')
        self.client.logout()
        self.client.force_login(self.user)
        self.assertContains(self.client.get(reverse("home")), 'data-theme="dark"')

    def test_unknown_theme_is_rejected(self):
        response = self.client.post(reverse("settings"), {"theme": "pink"})
        self.assertIn("theme", response.context["form"].errors)

    def change_password(self, old_password):
        new = "winter-am-lech-26"
        data = {"old_password": old_password, "new_password1": new, "new_password2": new}
        response = self.client.post(reverse("password_change"), data, follow=True)
        self.user.refresh_from_db()
        return response, self.user.check_password(new)

    def test_password_change_keeps_user_logged_in(self):
        response, changed = self.change_password(PASSWORD)
        self.assertTrue(changed)
        self.assertRedirects(response, reverse("settings"))
        self.assertContains(response, "Dein Passwort wurde geändert.")

    def test_password_change_needs_the_old_password(self):
        response, changed = self.change_password("falsch")
        self.assertFalse(changed)
        self.assertIn("old_password", response.context["form"].errors)
