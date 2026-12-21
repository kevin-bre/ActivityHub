from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db.models import ProtectedError
from django.test import TestCase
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
