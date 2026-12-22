from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db.models import ProtectedError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Activity, Location, Sport


class ModelTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user("anna")
        self.football = Sport.objects.create(name="Fußball")
        self.location = Location.objects.create(
            name="Sportplatz", address="Musterstraße 1", latitude=48.37, longitude=10.90
        )
        self.location.sports.add(self.football)

    def build_activity(self, **changes):
        values = {
            "sport": self.football,
            "location": self.location,
            "organizer": self.user,
            "start": timezone.now() + timedelta(days=1),
            "max_participants": 10,
        }
        return Activity(**(values | changes))

    def test_sport_name_must_be_unique(self):
        with self.assertRaises(ValidationError):
            Sport(name="Fußball").full_clean()

    def test_locations_can_be_found_by_sport(self):
        Location.objects.create(name="Halle", address="Weg 2", latitude=48.36, longitude=10.89)
        self.assertEqual(list(Location.objects.filter(sports=self.football)), [self.location])

    def test_activity_is_valid_without_description(self):
        self.build_activity().full_clean()

    def test_activity_needs_at_least_two_participants(self):
        with self.assertRaises(ValidationError) as error:
            self.build_activity(max_participants=1).full_clean()
        self.assertIn("max_participants", error.exception.message_dict)

    def test_activities_are_sorted_by_start(self):
        later = self.build_activity(start=timezone.now() + timedelta(days=5))
        later.save()
        sooner = self.build_activity()
        sooner.save()
        self.assertEqual(list(Activity.objects.all()), [sooner, later])

    def test_used_sport_and_location_cannot_be_deleted(self):
        self.build_activity().save()
        for used in (self.football, self.location):
            with self.assertRaises(ProtectedError):
                used.delete()


class DemoDataTests(TestCase):
    def load(self):
        call_command("load_demo_data", verbosity=0)

    def test_creates_valid_upcoming_activities(self):
        self.load()
        self.assertTrue(Activity.objects.exists())
        for activity in Activity.objects.all():
            activity.full_clean()
            self.assertGreater(activity.start, timezone.now())
            self.assertIn(activity.sport, activity.location.sports.all())

    def test_demo_user_can_log_in(self):
        self.load()
        self.assertTrue(self.client.login(username="demo", password="demo"))
        self.assertEqual(self.client.get("/admin/").status_code, 200)

    def test_running_twice_creates_no_duplicates(self):
        self.load()
        models = (Sport, Location, Activity, get_user_model())
        before = [model.objects.count() for model in models]
        self.load()
        self.assertEqual([model.objects.count() for model in models], before)

    def test_keeps_existing_data(self):
        user = get_user_model().objects.create_user("demo", password="own-password")
        Sport.objects.create(name="Fußball")
        self.load()
        user.refresh_from_db()
        self.assertTrue(user.check_password("own-password"))
        self.assertFalse(user.is_superuser)
        self.assertEqual(Sport.objects.filter(name="Fußball").count(), 1)

    def shift_activities(self, days):
        for activity in Activity.objects.all():
            activity.start -= timedelta(days=days)
            activity.save()

    def test_running_again_next_day_creates_no_duplicates(self):
        self.load()
        before = Activity.objects.count()
        self.shift_activities(days=1)
        self.load()
        self.assertEqual(Activity.objects.count(), before)

    def test_past_activities_are_replaced_by_new_ones(self):
        self.load()
        before = Activity.objects.count()
        self.shift_activities(days=30)
        self.load()
        self.assertEqual(Activity.objects.filter(start__gt=timezone.now()).count(), before)


class HomeTests(TestCase):
    def test_shows_only_upcoming_activities(self):
        call_command("load_demo_data", verbosity=0)
        past = Activity.objects.first()
        past.start = timezone.now() - timedelta(days=1)
        past.save()
        response = self.client.get(reverse("home"))
        self.assertEqual(len(response.context["activities"]), Activity.objects.count() - 1)
        self.assertNotIn(past, response.context["activities"])

    def test_works_without_activities(self):
        self.assertContains(self.client.get(reverse("home")), "Noch keine Aktivitäten")

    def test_filter_by_sport(self):
        call_command("load_demo_data", verbosity=0)
        sport = Sport.objects.get(name="Fußball")
        activities = self.client.get(reverse("home"), {"sport": sport.pk}).context["activities"]
        self.assertEqual({activity.sport for activity in activities}, {sport})

    def test_invalid_filter_shows_everything(self):
        call_command("load_demo_data", verbosity=0)
        for value in ("abc", "999", ""):
            response = self.client.get(reverse("home"), {"sport": value})
            self.assertEqual(len(response.context["activities"]), Activity.objects.count())

    def search(self, **params):
        return self.client.get(reverse("home"), params)

    def test_search_finds_sport_location_address_and_description(self):
        call_command("load_demo_data", verbosity=0)
        for query, count in (
            ("fußball", 2),
            ("reesepark", 2),
            ("Ilsungstraße", 1),
            ("Hallenschuhe", 1),
            ("fußball reesepark", 1),
            ("  ", 5),
        ):
            with self.subTest(query):
                self.assertEqual(len(self.search(q=query).context["activities"]), count)

    def test_search_and_sport_can_be_combined(self):
        call_command("load_demo_data", verbosity=0)
        sport = Sport.objects.get(name="Basketball")
        response = self.search(q="reesepark", sport=sport.pk)
        self.assertEqual([activity.sport for activity in response.context["activities"]], [sport])

    def test_search_without_result_shows_message(self):
        call_command("load_demo_data", verbosity=0)
        self.assertContains(self.search(q="Schach"), "Keine passenden Aktivitäten")

    def test_suggestions_come_from_upcoming_activities(self):
        call_command("load_demo_data", verbosity=0)
        Activity.objects.filter(sport__name="Laufen").update(cancelled=True)
        suggestions = self.search(q="Schach").context["suggestions"]
        self.assertIn("Fußball", suggestions)
        self.assertIn("Reesepark", suggestions)
        self.assertNotIn("Laufen", suggestions)


class DetailTests(TestCase):
    def test_home_links_to_detail_page_with_description(self):
        call_command("load_demo_data", verbosity=0)
        activity = Activity.objects.exclude(description="").first()
        url = reverse("activity_detail", args=[activity.pk])
        self.assertContains(self.client.get(reverse("home")), f'href="{url}"')
        self.assertContains(self.client.get(url), activity.description)

    def test_unknown_activity_is_not_found(self):
        self.assertEqual(self.client.get("/aktivitaeten/999/").status_code, 404)


class ManageActivityTests(TestCase):
    def setUp(self):
        call_command("load_demo_data", verbosity=0)
        self.activity = Activity.objects.filter(organizer__username="lena").first()
        self.client.force_login(self.activity.organizer)
        self.data = {
            "sport": self.activity.sport.pk,
            "location": self.activity.location.pk,
            "start": f"{timezone.localtime() + timedelta(days=4):%Y-%m-%dT%H:%M}",
            "max_participants": 8,
            "level": "beginner",
            "description": "Neu",
        }

    def url(self, name, activity=None):
        return reverse(name, args=[(activity or self.activity).pk])

    def test_create_sets_organizer(self):
        response = self.client.post(reverse("activity_create"), self.data)
        activity = Activity.objects.latest("pk")
        self.assertRedirects(response, self.url("activity_detail", activity))
        self.assertEqual(activity.organizer, self.activity.organizer)
        self.assertEqual(f"{timezone.localtime(activity.start):%Y-%m-%dT%H:%M}", self.data["start"])

    def test_create_rejects_invalid_input(self):
        other_sport = Sport.objects.exclude(locations=self.activity.location).first()
        count = Activity.objects.count()
        for field, value, error_field in (
            ("start", "2020-01-01T10:00", "start"),
            ("max_participants", 1, "max_participants"),
            ("sport", other_sport.pk, "location"),
        ):
            with self.subTest(field):
                response = self.client.post(reverse("activity_create"), self.data | {field: value})
                self.assertIn(error_field, response.context["form"].errors)
        self.assertEqual(Activity.objects.count(), count)

    def test_edit_form_contains_current_start(self):
        response = self.client.get(self.url("activity_edit"))
        self.assertContains(
            response, f'value="{timezone.localtime(self.activity.start):%Y-%m-%dT%H:%M}"'
        )

    def test_edit_changes_activity(self):
        self.client.post(self.url("activity_edit"), self.data)
        self.activity.refresh_from_db()
        self.assertEqual(self.activity.description, "Neu")

    def test_cancel_needs_confirmation(self):
        self.client.get(self.url("activity_cancel"))
        self.activity.refresh_from_db()
        self.assertFalse(self.activity.cancelled)

    def test_cancelled_activity_is_marked_and_hidden_from_home(self):
        self.client.post(self.url("activity_cancel"))
        self.assertContains(self.client.get(self.url("activity_detail")), "Abgesagt")
        self.assertContains(self.client.get(reverse("profile")), "Abgesagt")
        self.assertNotIn(self.activity, self.client.get(reverse("home")).context["activities"])

    def test_cancelled_or_past_activity_cannot_be_changed(self):
        for changes in ({"cancelled": True}, {"start": timezone.now() - timedelta(hours=1)}):
            Activity.objects.filter(pk=self.activity.pk).update(**changes)
            for name in ("activity_edit", "activity_cancel"):
                with self.subTest(name, **changes):
                    self.assertEqual(self.client.post(self.url(name), self.data).status_code, 404)
                    self.assertNotContains(
                        self.client.get(self.url("activity_detail")), self.url(name)
                    )
            Activity.objects.filter(pk=self.activity.pk).update(cancelled=False)

    def test_other_users_cannot_change_activity(self):
        self.client.force_login(get_user_model().objects.get(username="jonas"))
        for name in ("activity_edit", "activity_cancel"):
            self.assertEqual(self.client.post(self.url(name), self.data).status_code, 404)
            self.assertNotContains(self.client.get(self.url("activity_detail")), self.url(name))
        self.activity.refresh_from_db()
        self.assertFalse(self.activity.cancelled)
        self.assertNotEqual(self.activity.description, "Neu")

    def test_login_is_required(self):
        self.client.logout()
        for url in (reverse("activity_create"), self.url("activity_edit"), self.url("activity_cancel")):
            self.assertRedirects(self.client.post(url, self.data), f"{reverse('login')}?next={url}")

    def test_level_is_saved_and_shown(self):
        self.client.post(self.url("activity_edit"), self.data)
        for url in (self.url("activity_detail"), reverse("home")):
            self.assertContains(self.client.get(url), "Anfänger")

    def test_level_is_preselected_and_must_be_valid(self):
        form = self.client.get(reverse("activity_create")).context["form"]
        self.assertEqual(form["level"].value(), "all")
        response = self.client.post(reverse("activity_create"), self.data | {"level": "weltklasse"})
        self.assertIn("level", response.context["form"].errors)

    def test_form_can_be_left_without_saving(self):
        for url, target in (
            (reverse("activity_create"), reverse("home")),
            (self.url("activity_edit"), self.url("activity_detail")),
        ):
            self.assertContains(
                self.client.get(url), f'<a class="button secondary" href="{target}">Abbrechen</a>', html=True
            )
