from datetime import timedelta

from django.contrib.auth import get_user, get_user_model
from django.db import IntegrityError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from activities.models import Activity, Location, Sport

from .models import Friendship, Notification, friends_of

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

    def test_bio_and_favorite_sports_are_shown_on_the_profile(self):
        sport = Sport.objects.create(name="Klettern")
        data = {"theme": "auto", "bio": "Klettere gern", "favorite_sports": [sport.pk]}
        self.client.post(reverse("settings"), data)
        response = self.client.get(reverse("profile"))
        self.assertContains(response, "Klettere gern")
        self.assertContains(response, "Klettern")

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


class FriendTests(TestCase):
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

    def post(self, name, user):
        return self.client.post(reverse(name, args=[user.username]))

    def make_friends(self):
        Friendship.objects.create(from_user=self.ben, to_user=self.anna, accepted=True)

    def test_request_must_be_accepted(self):
        self.post("friend_request", self.ben)
        self.assertEqual(list(friends_of(self.anna)), [])
        self.assertEqual(self.post("friend_accept", self.ben).status_code, 404)
        self.client.force_login(self.ben)
        self.assertContains(self.client.get(reverse("friends")), "Anfragen an dich")
        self.post("friend_accept", self.anna)
        self.assertEqual(list(friends_of(self.anna)), [self.ben])
        self.assertEqual(list(friends_of(self.ben)), [self.anna])

    def test_requests_from_both_sides_become_a_friendship(self):
        self.post("friend_request", self.ben)
        self.post("friend_request", self.ben)
        self.assertEqual(Friendship.objects.filter(accepted=False).count(), 1)
        self.client.force_login(self.ben)
        self.post("friend_request", self.anna)
        self.assertEqual(Friendship.objects.filter(accepted=True).count(), 1)

    def test_database_allows_only_one_entry_per_pair(self):
        self.make_friends()
        with self.assertRaises(IntegrityError):
            Friendship.objects.create(from_user=self.anna, to_user=self.ben)

    def test_users_cannot_befriend_themselves(self):
        self.post("friend_request", self.anna)
        self.assertFalse(Friendship.objects.exists())

    def test_request_can_be_declined_and_friendship_ended(self):
        for accepted in (False, True):
            with self.subTest(accepted=accepted):
                Friendship.objects.create(from_user=self.ben, to_user=self.anna, accepted=accepted)
                self.post("friend_remove", self.ben)
                self.assertFalse(Friendship.objects.exists())

    def test_strangers_cannot_end_a_friendship(self):
        self.make_friends()
        self.client.force_login(self.carl)
        self.post("friend_remove", self.anna)
        self.assertTrue(Friendship.objects.exists())

    def test_changes_need_login_and_post(self):
        for name in ("friend_request", "friend_accept", "friend_remove"):
            url = reverse(name, args=["ben"])
            with self.subTest(name):
                self.client.force_login(self.anna)
                self.assertEqual(self.client.get(url).status_code, 405)
                self.client.logout()
                self.assertRedirects(self.client.post(url), f"{reverse('login')}?next={url}")

    def test_search_finds_other_users(self):
        response = self.client.get(reverse("friends"), {"q": "N"})
        self.assertEqual(list(response.context["found"]), [self.ben])

    def test_own_user_page_leads_to_profile(self):
        url = reverse("user_page", args=["anna"])
        self.assertRedirects(self.client.get(url), reverse("profile"))

    def test_unknown_user_is_not_found(self):
        self.assertEqual(self.client.get(reverse("user_page", args=["niemand"])).status_code, 404)

    def test_user_page_shows_only_upcoming_organized_activities(self):
        self.create_activity(self.ben, cancelled=True)
        self.create_activity(self.ben, start=timezone.now() - timedelta(days=1))
        self.by_carl.participants.add(self.ben)
        response = self.client.get(reverse("user_page", args=["ben"]))
        self.assertEqual(list(response.context["activities"]), [self.by_ben])

    def test_filter_shows_only_activities_organized_by_friends(self):
        self.make_friends()
        self.by_carl.participants.add(self.ben)
        Location.objects.create(name="Halle", address="Weg 2", latitude=48.4, longitude=10.8)
        response = self.client.get(reverse("home"), {"friends": "on"})
        self.assertEqual(list(response.context["activities"]), [self.by_ben])
        response = self.client.get(reverse("map"), {"friends": "on"})
        self.assertEqual(response.context["locations"], [self.location])

    def test_filter_is_only_available_after_login(self):
        self.assertContains(self.client.get(reverse("home")), 'name="friends"')
        self.client.logout()
        response = self.client.get(reverse("home"), {"friends": "on"})
        self.assertNotContains(response, 'name="friends"')
        self.assertEqual(len(response.context["activities"]), 2)

    def test_names_on_the_detail_page_link_to_the_user_page(self):
        self.by_ben.participants.add(self.carl)
        response = self.client.get(reverse("activity_detail", args=[self.by_ben.pk]))
        for user in (self.ben, self.carl):
            self.assertContains(response, reverse("user_page", args=[user.username]))


class NotificationTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.anna, self.ben, self.carl = [User.objects.create_user(n) for n in ("anna", "ben", "carl")]
        Friendship.objects.create(from_user=self.anna, to_user=self.ben, accepted=True)
        sport = Sport.objects.create(name="Fußball")
        location = Location.objects.create(name="Platz", address="Weg 1", latitude=48.3, longitude=10.9)
        location.sports.add(sport)
        self.activity = Activity.objects.create(
            sport=sport,
            location=location,
            organizer=self.anna,
            start=timezone.now() + timedelta(days=2),
            max_participants=4,
        )
        self.client.force_login(self.anna)

    def post(self, name, data=None):
        return self.client.post(reverse(name, args=[self.activity.pk]), data)

    def texts(self, user):
        return [notification.text for notification in user.notifications.all()]

    def test_organizer_learns_about_new_participants_and_comments(self):
        self.client.force_login(self.ben)
        self.post("activity_join")
        self.post("activity_join")
        self.post("comment_create", {"text": "Hallo"})
        texts = self.texts(self.anna)
        self.assertEqual(len(texts), 2)
        self.assertIn("ben hat kommentiert", texts[0])
        self.assertIn("ben macht mit", texts[1])
        self.assertEqual(self.texts(self.ben), [])

    def test_participants_learn_about_cancellation(self):
        self.activity.participants.add(self.ben)
        self.post("activity_cancel")
        self.assertIn("abgesagt", self.texts(self.ben)[0])
        self.assertEqual(self.texts(self.anna), [])
        self.assertEqual(self.texts(self.carl), [])

    def test_participants_learn_about_a_new_time_but_not_about_a_new_text(self):
        self.activity.participants.add(self.ben)
        data = {
            "sport": self.activity.sport.pk,
            "location": self.activity.location.pk,
            "start": f"{timezone.localtime(self.activity.start):%Y-%m-%dT%H:%M}",
            "max_participants": 4,
            "level": "all",
            "description": "Neu",
        }
        Activity.objects.update(start=self.activity.start.replace(second=0, microsecond=0))
        self.post("activity_edit", data)
        self.assertEqual(self.texts(self.ben), [])
        new_start = timezone.localtime(self.activity.start) + timedelta(days=1)
        self.post("activity_edit", data | {"start": f"{new_start:%Y-%m-%dT%H:%M}"})
        self.assertIn("geändert", self.texts(self.ben)[0])

    def test_only_friends_can_be_invited_and_only_once(self):
        for _ in range(2):
            self.post("activity_invite", {"friends": ["ben", "carl"]})
        self.assertEqual(len(self.texts(self.ben)), 1)
        self.assertEqual(self.texts(self.carl), [])

    def test_notifications_are_marked_as_read_when_opened(self):
        Notification.objects.send([self.anna], "Etwas ist passiert", "/")
        self.assertContains(self.client.get(reverse("home")), 'class="count"')
        self.assertContains(self.client.get(reverse("notifications")), "Etwas ist passiert")
        self.assertNotContains(self.client.get(reverse("home")), 'class="count"')

    def test_notifications_are_private(self):
        Notification.objects.send([self.ben], "Nur für Ben", "/")
        self.assertNotContains(self.client.get(reverse("notifications")), "Nur für Ben")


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

    def listed(self, **params):
        return list(self.client.get(reverse("profile"), params).context["activities"])

    def test_past_activities_are_listed_separately_newest_first(self):
        old = self.create_activity(self.anna, -48)
        recent = self.create_activity(self.ben, -24)
        own = self.create_activity(self.anna, 24)
        joined = self.create_activity(self.ben, 24)
        self.assertEqual(self.listed(), [own, joined])
        self.assertEqual(self.listed(ansicht="vergangen"), [recent, old])

    def test_running_activity_is_not_past_until_it_ends(self):
        running = self.create_activity(self.anna, -1, end=timezone.now() + timedelta(hours=1))
        ended = self.create_activity(self.anna, -2, end=timezone.now() - timedelta(hours=1))
        self.assertEqual(self.listed(), [running])
        self.assertEqual(self.listed(ansicht="vergangen"), [ended])

    def test_cancelled_activity_stays_visible_until_its_start(self):
        cancelled = self.create_activity(self.ben, 24, cancelled=True)
        response = self.client.get(reverse("profile"))
        self.assertEqual(list(response.context["activities"]), [cancelled])
        self.assertContains(response, "Abgesagt")
