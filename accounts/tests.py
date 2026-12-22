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


class FollowTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.anna, self.ben, self.carl = [User.objects.create_user(n) for n in ("anna", "ben", "carl")]
        self.sport = Sport.objects.create(name="Fußball")
        self.location = Location.objects.create(
            name="Platz", address="Weg 1", latitude=48.3, longitude=10.9
        )
        self.by_ben = self.create_activity(self.ben)
        self.by_carl = self.create_activity(self.carl)
        self.client.force_login(self.anna)

    def create_activity(self, organizer, **changes):
        values = {"start": timezone.now() + timedelta(days=1), "max_participants": 4}
        return Activity.objects.create(
            sport=self.sport, location=self.location, organizer=organizer, **(values | changes)
        )

    def url(self, name, user):
        return reverse(name, args=[user.username])

    def follow(self, user):
        return self.client.post(self.url("follow", user))

    def followed(self):
        return list(self.client.get(reverse("profile")).context["following"])

    def test_follow_and_unfollow(self):
        self.assertContains(self.client.get(self.url("user_page", self.ben)), self.url("follow", self.ben))
        self.assertRedirects(self.follow(self.ben), self.url("user_page", self.ben))
        self.follow(self.ben)
        self.assertEqual(self.followed(), [self.ben])
        self.assertContains(self.client.get(self.url("user_page", self.ben)), self.url("unfollow", self.ben))
        self.client.post(self.url("unfollow", self.ben))
        self.assertEqual(self.followed(), [])

    def test_following_is_not_mutual(self):
        self.follow(self.ben)
        self.client.force_login(self.ben)
        self.assertEqual(self.followed(), [])

    def test_users_cannot_follow_themselves(self):
        self.follow(self.anna)
        self.assertEqual(self.followed(), [])

    def test_own_user_page_leads_to_profile(self):
        self.assertRedirects(self.client.get(self.url("user_page", self.anna)), reverse("profile"))

    def test_following_needs_login_and_post(self):
        self.assertEqual(self.client.get(self.url("follow", self.ben)).status_code, 405)
        self.client.logout()
        for name in ("user_page", "follow", "unfollow"):
            with self.subTest(name):
                url = self.url(name, self.ben)
                self.assertRedirects(self.client.post(url), f"{reverse('login')}?next={url}")

    def test_unknown_user_is_not_found(self):
        self.assertEqual(self.client.get(reverse("user_page", args=["niemand"])).status_code, 404)

    def test_user_page_shows_only_upcoming_organized_activities(self):
        self.create_activity(self.ben, cancelled=True)
        self.create_activity(self.ben, start=timezone.now() - timedelta(days=1))
        self.by_carl.participants.add(self.ben)
        response = self.client.get(self.url("user_page", self.ben))
        self.assertEqual(list(response.context["activities"]), [self.by_ben])

    def test_filter_shows_only_activities_organized_by_followed_users(self):
        self.follow(self.ben)
        self.by_carl.participants.add(self.ben)
        response = self.client.get(reverse("home"), {"followed": "on"})
        self.assertEqual(list(response.context["activities"]), [self.by_ben])

    def test_filter_on_map_hides_locations_without_matching_activities(self):
        Location.objects.create(name="Halle", address="Weg 2", latitude=48.4, longitude=10.8)
        self.follow(self.ben)
        response = self.client.get(reverse("map"), {"followed": "on"})
        self.assertEqual(response.context["locations"], [self.location])
        self.assertEqual(response.context["locations"][0].upcoming, [self.by_ben])

    def test_filter_is_only_available_after_login(self):
        self.assertContains(self.client.get(reverse("home")), 'name="followed"')
        self.client.logout()
        response = self.client.get(reverse("home"), {"followed": "on"})
        self.assertNotContains(response, 'name="followed"')
        self.assertEqual(len(response.context["activities"]), 2)

    def test_names_on_the_detail_page_link_to_the_user_page(self):
        self.by_ben.participants.add(self.carl)
        response = self.client.get(reverse("activity_detail", args=[self.by_ben.pk]))
        for user in (self.ben, self.carl):
            self.assertContains(response, self.url("user_page", user))


class ProfileActivitiesTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.anna, self.ben = [User.objects.create_user(name) for name in ("anna", "ben")]
        self.sport = Sport.objects.create(name="Fußball")
        self.location = Location.objects.create(
            name="Platz", address="Weg 1", latitude=48.3, longitude=10.9
        )
        self.client.force_login(self.anna)

    def create_activity(self, organizer, hours, **changes):
        activity = Activity.objects.create(
            sport=self.sport,
            location=self.location,
            organizer=organizer,
            start=timezone.now() + timedelta(hours=hours),
            max_participants=4,
            **changes,
        )
        activity.participants.add(self.anna)
        return activity

    def test_past_activities_are_listed_separately_newest_first(self):
        old = self.create_activity(self.anna, -48)
        recent = self.create_activity(self.ben, -24)
        own = self.create_activity(self.anna, 24)
        joined = self.create_activity(self.ben, 24)
        context = self.client.get(reverse("profile")).context
        self.assertEqual(list(context["activities"]), [own])
        self.assertEqual(list(context["joined_activities"]), [joined])
        self.assertEqual(list(context["past_activities"]), [recent, old])

    def test_running_activity_is_not_past_until_it_ends(self):
        running = self.create_activity(self.anna, -1, end=timezone.now() + timedelta(hours=1))
        ended = self.create_activity(self.anna, -2, end=timezone.now() - timedelta(hours=1))
        context = self.client.get(reverse("profile")).context
        self.assertEqual(list(context["activities"]), [running])
        self.assertEqual(list(context["past_activities"]), [ended])

    def test_cancelled_activity_stays_visible_until_its_start(self):
        cancelled = self.create_activity(self.ben, 24, cancelled=True)
        response = self.client.get(reverse("profile"))
        self.assertEqual(list(response.context["joined_activities"]), [cancelled])
        self.assertContains(response, "Abgesagt")
