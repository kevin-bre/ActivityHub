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


class DetailTests(TestCase):
    def test_home_links_to_detail_page_with_description(self):
        call_command("load_demo_data", verbosity=0)
        activity = Activity.objects.exclude(description="").first()
        url = reverse("activity_detail", args=[activity.pk])
        self.assertContains(self.client.get(reverse("home")), f'href="{url}"')
        self.assertContains(self.client.get(url), activity.description)

    def test_unknown_activity_is_not_found(self):
        self.assertEqual(self.client.get("/aktivitaeten/999/").status_code, 404)
