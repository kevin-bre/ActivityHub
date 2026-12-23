from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import connection
from django.db.models import ProtectedError
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from chats.models import Chat, Group, Message

from .models import Activity, Comment, Location, Sport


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

    def test_running_twice_creates_no_duplicate_messages_or_groups(self):
        call_command("load_demo_data", verbosity=0)
        before = Message.objects.count(), Group.objects.count(), Chat.objects.count()
        call_command("load_demo_data", verbosity=0)
        self.assertEqual((Message.objects.count(), Group.objects.count(), Chat.objects.count()), before)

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

    def test_number_of_people_starts_with_a_valid_value(self):
        for name in ("activity_create", "activity_spontaneous"):
            field = self.client.get(reverse(name)).context["form"]["max_participants"]
            self.assertEqual(field.value(), 6)
            self.assertIn('min="2"', str(field))

    def test_form_can_be_left_without_saving(self):
        for url, target in (
            (reverse("activity_create"), reverse("home")),
            (self.url("activity_edit"), self.url("activity_detail")),
        ):
            self.assertContains(
                self.client.get(url), f'<a class="button secondary" href="{target}">Abbrechen</a>', html=True
            )


class ParticipationTests(TestCase):
    def setUp(self):
        users = get_user_model().objects
        self.organizer = users.create_user("anna")
        self.user = users.create_user("ben")
        self.other = users.create_user("carl")
        sport = Sport.objects.create(name="Fußball")
        location = Location.objects.create(
            name="Platz", address="Weg 1", latitude=48.3, longitude=10.9
        )
        location.sports.add(sport)
        self.activity = Activity.objects.create(
            sport=sport,
            location=location,
            organizer=self.organizer,
            start=timezone.now() + timedelta(days=1),
            max_participants=3,
        )
        self.detail_url = self.url("activity_detail")
        self.client.force_login(self.user)

    def url(self, name):
        return reverse(name, args=[self.activity.pk])

    def assertParticipants(self, *users):
        self.assertCountEqual(self.activity.participants.all(), users)

    def test_organizer_takes_part_automatically(self):
        self.assertParticipants(self.organizer)

    def test_join_and_leave(self):
        self.assertRedirects(self.client.post(self.url("activity_join")), self.detail_url)
        self.assertParticipants(self.organizer, self.user)
        self.assertRedirects(self.client.post(self.url("activity_leave")), self.detail_url)
        self.assertParticipants(self.organizer)

    def test_joining_twice_counts_once(self):
        self.client.post(self.url("activity_join"))
        self.client.post(self.url("activity_join"))
        self.assertParticipants(self.organizer, self.user)

    def test_full_activity_cannot_be_joined(self):
        self.activity.max_participants = 2
        self.activity.save()
        self.activity.participants.add(self.other)
        self.assertNotContains(self.client.get(self.detail_url), self.url("activity_join"))
        self.client.post(self.url("activity_join"))
        self.assertParticipants(self.organizer, self.other)

    def test_place_becomes_free_after_leaving(self):
        self.activity.participants.add(self.user, self.other)
        self.assertEqual(self.activity.free_places, 0)
        self.client.post(self.url("activity_leave"))
        self.assertEqual(self.activity.free_places, 1)

    def test_cancelled_or_past_activity_cannot_be_joined_or_left(self):
        for changes in ({"cancelled": True}, {"start": timezone.now() - timedelta(hours=1)}):
            Activity.objects.filter(pk=self.activity.pk).update(cancelled=False)
            Activity.objects.filter(pk=self.activity.pk).update(**changes)
            with self.subTest(**changes):
                self.client.post(self.url("activity_join"))
                self.assertParticipants(self.organizer)
                self.activity.participants.add(self.user)
                self.client.post(self.url("activity_leave"))
                self.assertParticipants(self.organizer, self.user)
                self.activity.participants.remove(self.user)

    def test_organizer_cannot_leave(self):
        self.client.force_login(self.organizer)
        self.assertNotContains(self.client.get(self.detail_url), self.url("activity_leave"))
        self.client.post(self.url("activity_leave"))
        self.assertParticipants(self.organizer)

    def test_links_alone_change_nothing(self):
        for name in ("activity_join", "activity_leave"):
            self.assertEqual(self.client.get(self.url(name)).status_code, 405)

    def test_joining_requires_login(self):
        self.client.logout()
        self.client.post(self.url("activity_join"))
        self.assertParticipants(self.organizer)

    def test_names_are_only_visible_after_login(self):
        self.activity.participants.add(self.other)
        self.assertContains(self.client.get(self.detail_url), "carl")
        self.client.logout()
        response = self.client.get(self.detail_url)
        self.assertNotContains(response, "carl")
        self.assertContains(response, "2 von 3")

    def test_limit_cannot_drop_below_number_of_participants(self):
        self.activity.participants.add(self.user, self.other)
        self.client.force_login(self.organizer)
        data = {
            "sport": self.activity.sport.pk,
            "location": self.activity.location.pk,
            "start": f"{timezone.localtime(self.activity.start):%Y-%m-%dT%H:%M}",
            "level": "all",
        }
        response = self.client.post(self.url("activity_edit"), data | {"max_participants": 2})
        self.assertIn("max_participants", response.context["form"].errors)
        response = self.client.post(self.url("activity_edit"), data | {"max_participants": 4})
        self.assertRedirects(response, self.detail_url)
        self.assertParticipants(self.organizer, self.user, self.other)

    def test_profile_marks_organized_and_joined_activities(self):
        self.activity.participants.add(self.user)
        self.assertContains(self.client.get(reverse("profile")), "Du bist dabei")
        self.client.force_login(self.organizer)
        self.assertContains(self.client.get(reverse("profile")), "Dein Termin")

    def test_home_does_not_query_every_activity(self):
        self.client.logout()
        with CaptureQueriesContext(connection) as one:
            self.client.get(reverse("home"))
        for _ in range(3):
            self.activity.pk = None
            self.activity._state.adding = True
            self.activity.save()
        with CaptureQueriesContext(connection) as many:
            self.client.get(reverse("home"))
        self.assertEqual(len(one), len(many))


class MapTests(TestCase):
    def setUp(self):
        call_command("load_demo_data", verbosity=0)
        self.park = Location.objects.get(name="Reesepark")

    def names(self, **params):
        response = self.client.get(reverse("map"), params)
        return {location.name for location in response.context["locations"]}

    def test_shows_all_locations_even_without_activities(self):
        Activity.objects.all().delete()
        self.assertEqual(self.names(), {location.name for location in Location.objects.all()})

    def test_coordinates_use_a_dot(self):
        # The German number format would write 48,37 which JavaScript cannot read
        self.assertContains(self.client.get(reverse("map")), 'data-lat="48.3765557"')

    def test_popup_links_to_upcoming_activities_only(self):
        first, second = self.park.activities.all()
        Activity.objects.filter(pk=second.pk).update(cancelled=True)
        response = self.client.get(reverse("map"))
        self.assertContains(response, reverse("activity_detail", args=[first.pk]))
        self.assertNotContains(response, reverse("activity_detail", args=[second.pk]))

    def test_filter_by_sport_shows_locations_offering_it(self):
        sport = Sport.objects.get(name="Basketball")
        self.assertEqual(self.names(sport=sport.pk), {"Reesepark", "Erhard-Wunderlich-Sporthalle"})

    def test_search_finds_locations_and_activities(self):
        self.assertEqual(self.names(q="Kriegshaber"), {"Reesepark"})
        self.assertEqual(self.names(q="Hallenschuhe"), {"Erhard-Wunderlich-Sporthalle"})
        self.assertEqual(self.names(q="Schach"), set())

    def test_location_name_is_escaped(self):
        self.park.name = "<script>alert(1)</script>"
        self.park.save()
        self.assertNotContains(self.client.get(reverse("map")), self.park.name)

    def test_new_activity_starts_with_location_from_map(self):
        url = f"{reverse('activity_create')}?location={self.park.pk}"
        self.assertContains(self.client.get(reverse("map")), url)
        self.client.force_login(get_user_model().objects.get(username="lena"))
        form = self.client.get(url).context["form"]
        self.assertRegex(str(form["location"]), rf'value="{self.park.pk}"[^>]* checked')
        self.assertEqual(
            self.client.get(reverse("activity_create"), {"location": "abc"}).status_code, 200
        )


class SpontaneousActivityTests(TestCase):
    def setUp(self):
        call_command("load_demo_data", verbosity=0)
        self.user = get_user_model().objects.get(username="lena")
        self.client.force_login(self.user)
        self.location = Location.objects.get(name="Reesepark")
        self.data = {
            "sport": Sport.objects.get(name="Fußball").pk,
            "location": self.location.pk,
            "max_participants": 4,
            "level": "all",
            "hours": 2,
        }

    def create(self):
        self.client.post(reverse("activity_spontaneous"), self.data)
        return Activity.objects.latest("pk")

    def url(self, name, activity):
        return reverse(name, args=[activity.pk])

    def test_starts_now_and_ends_after_chosen_hours(self):
        activity = self.create()
        self.assertLess(timezone.now() - activity.start, timedelta(minutes=1))
        self.assertEqual(activity.end - activity.start, timedelta(hours=2))
        self.assertTrue(activity.is_running)
        self.assertEqual(list(activity.participants.all()), [self.user])

    def test_rejects_invalid_input(self):
        count = Activity.objects.count()
        running = Sport.objects.get(name="Laufen").pk
        for field, value, error_field in (("hours", 12, "hours"), ("sport", running, "location")):
            with self.subTest(field):
                response = self.client.post(
                    reverse("activity_spontaneous"), self.data | {field: value}
                )
                self.assertIn(error_field, response.context["form"].errors)
        self.assertEqual(Activity.objects.count(), count)

    def test_running_activity_is_first_on_home_and_visible_on_map(self):
        activity = self.create()
        response = self.client.get(reverse("home"))
        self.assertEqual(response.context["activities"][0], activity)
        self.assertContains(response, "Läuft gerade")
        self.assertContains(self.client.get(reverse("map")), self.url("activity_detail", activity))

    def test_others_can_join_while_it_is_running(self):
        activity = self.create()
        self.client.force_login(get_user_model().objects.get(username="jonas"))
        self.client.post(self.url("activity_join", activity))
        self.assertEqual(activity.participants.count(), 2)

    def test_disappears_after_the_end(self):
        activity = self.create()
        Activity.objects.filter(pk=activity.pk).update(
            start=timezone.now() - timedelta(hours=2), end=timezone.now() - timedelta(minutes=1)
        )
        self.assertNotIn(activity, self.client.get(reverse("home")).context["activities"])
        self.client.force_login(get_user_model().objects.get(username="jonas"))
        self.client.post(self.url("activity_join", activity))
        self.assertEqual(activity.participants.count(), 1)

    def test_organizer_can_end_it_early(self):
        activity = self.create()
        self.assertContains(
            self.client.get(self.url("activity_detail", activity)), self.url("activity_end", activity)
        )
        self.client.post(self.url("activity_end", activity))
        activity.refresh_from_db()
        self.assertFalse(activity.is_open)
        self.assertFalse(activity.cancelled)

    def test_only_organizer_can_end_it(self):
        activity = self.create()
        self.client.force_login(get_user_model().objects.get(username="jonas"))
        self.assertEqual(self.client.post(self.url("activity_end", activity)).status_code, 404)
        activity.refresh_from_db()
        self.assertTrue(activity.is_running)

    def test_running_activity_cannot_be_edited_or_cancelled(self):
        activity = self.create()
        for name in ("activity_edit", "activity_cancel"):
            self.assertEqual(self.client.get(self.url(name, activity)).status_code, 404)

    def test_planned_activity_cannot_be_ended(self):
        activity = Activity.objects.filter(organizer=self.user).first()
        self.assertEqual(self.client.post(self.url("activity_end", activity)).status_code, 404)

    def test_requires_login(self):
        self.client.logout()
        url = reverse("activity_spontaneous")
        self.assertRedirects(self.client.get(url), f"{reverse('login')}?next={url}")


class CommentTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.organizer, self.author, self.other = [
            User.objects.create_user(name) for name in ("anna", "ben", "carl")
        ]
        sport = Sport.objects.create(name="Fußball")
        location = Location.objects.create(name="Platz", address="Weg 1", latitude=48.3, longitude=10.9)
        self.activity = Activity.objects.create(
            sport=sport,
            location=location,
            organizer=self.organizer,
            start=timezone.now() + timedelta(days=1),
            max_participants=4,
        )
        self.url = reverse("activity_detail", args=[self.activity.pk])
        self.comment_url = reverse("comment_create", args=[self.activity.pk])

    def create_comment(self):
        return Comment.objects.create(activity=self.activity, author=self.author, text="Wer bringt den Ball mit?")

    def test_users_can_comment_without_joining(self):
        self.client.force_login(self.author)
        response = self.client.post(self.comment_url, {"text": "Wer bringt den Ball mit?"})
        self.assertRedirects(response, self.url + "#kommentare")
        comment = Comment.objects.get()
        self.assertEqual((comment.activity, comment.author), (self.activity, self.author))
        self.assertContains(self.client.get(self.url), "Wer bringt den Ball mit?")

    def test_empty_or_too_long_text_is_rejected(self):
        self.client.force_login(self.author)
        for text in ("", "   ", "a" * 501):
            with self.subTest(length=len(text)):
                response = self.client.post(self.comment_url, {"text": text})
                self.assertIn("text", response.context["comment_form"].errors)
        self.assertFalse(Comment.objects.exists())

    def test_html_in_comments_is_escaped(self):
        self.client.force_login(self.author)
        self.client.post(self.comment_url, {"text": "<script>alert(1)</script>"})
        self.assertNotContains(self.client.get(self.url), "<script>alert(1)")

    def test_comments_need_login(self):
        self.create_comment()
        self.assertNotContains(self.client.get(self.url), "Wer bringt den Ball mit?")
        self.assertRedirects(
            self.client.post(self.comment_url, {"text": "Hallo"}),
            f"{reverse('login')}?next={self.comment_url}",
        )
        self.assertEqual(Comment.objects.count(), 1)

    def test_only_author_and_organizer_can_delete(self):
        for user, allowed in ((self.author, True), (self.organizer, True), (self.other, False)):
            with self.subTest(user.username):
                comment = self.create_comment()
                delete_url = reverse("comment_delete", args=[comment.pk])
                self.client.force_login(user)
                self.assertEqual(delete_url in self.client.get(self.url).content.decode(), allowed)
                response = self.client.post(delete_url)
                self.assertEqual(response.status_code, 302 if allowed else 404)
                self.assertEqual(Comment.objects.filter(pk=comment.pk).exists(), not allowed)

    def test_comments_are_sorted_and_do_not_need_a_query_each(self):
        self.client.force_login(self.other)
        comments = []
        query_counts = []
        for _ in range(3):
            comments.append(self.create_comment())
            with CaptureQueriesContext(connection) as queries:
                response = self.client.get(self.url)
            query_counts.append(len(queries))
        self.assertEqual(list(response.context["comments"]), comments)
        self.assertEqual(len(set(query_counts)), 1, query_counts)


class LevelFilterTests(TestCase):
    def setUp(self):
        user = get_user_model().objects.create_user("anna")
        sport = Sport.objects.create(name="Fußball")
        self.activities = {}
        for level in Activity.Level.values:
            location = Location.objects.create(name=level, address="Weg 1", latitude=48.3, longitude=10.9)
            self.activities[level] = Activity.objects.create(
                sport=sport,
                location=location,
                organizer=user,
                start=timezone.now() + timedelta(days=1),
                level=level,
                max_participants=4,
            )

    def test_shows_chosen_level_and_activities_for_all_levels(self):
        response = self.client.get(reverse("home"), {"level": "beginner"})
        expected = [self.activities["all"], self.activities["beginner"]]
        self.assertCountEqual(response.context["activities"], expected)

    def test_map_hides_locations_without_matching_activities(self):
        response = self.client.get(reverse("map"), {"level": "expert"})
        names = [location.name for location in response.context["locations"]]
        self.assertCountEqual(names, ["all", "expert"])

    def test_empty_or_invalid_level_shows_everything(self):
        for level in ("", "unknown"):
            with self.subTest(level):
                response = self.client.get(reverse("home"), {"level": level})
                self.assertEqual(len(response.context["activities"]), 4)


class LocationChoiceTests(TestCase):
    def test_forms_say_which_sports_a_location_offers(self):
        call_command("load_demo_data", verbosity=0)
        self.client.force_login(get_user_model().objects.get(username="lena"))
        location = Location.objects.get(name="Reesepark")
        sports = " ".join(str(sport.pk) for sport in location.sports.all())
        for name in ("activity_create", "activity_spontaneous"):
            with self.subTest(name):
                self.assertRegex(
                    self.client.get(reverse(name)).content.decode(),
                    rf'data-sports="{sports}">\s*<input type="radio" name="location" value="{location.pk}"',
                )


class OverviewTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user("anna")
        self.sport = Sport.objects.create(name="Fußball", icon="⚽")
        self.location = Location.objects.create(
            name="Platz", address="Weg 1", latitude=48.3, longitude=10.9
        )

    def create_activity(self, **delta):
        return Activity.objects.create(
            sport=self.sport,
            location=self.location,
            organizer=self.user,
            start=timezone.now() + timedelta(**delta),
            max_participants=4,
        )

    def test_filter_by_time(self):
        soon = self.create_activity(seconds=30)
        this_week = self.create_activity(days=4)
        later = self.create_activity(days=20)
        for when, expected in (
            ("today", [soon]),
            ("week", [soon, this_week]),
            ("", [soon, this_week, later]),
        ):
            with self.subTest(when):
                response = self.client.get(reverse("home"), {"when": when})
                self.assertEqual(list(response.context["activities"]), expected)

    def test_day_label(self):
        today = self.create_activity(seconds=30)
        tomorrow = self.create_activity(days=1)
        self.assertEqual(today.day_label, "Heute")
        self.assertEqual(tomorrow.day_label, "Morgen")
        self.assertIn(", ", self.create_activity(days=3).day_label)

    def test_home_shows_next_own_activity(self):
        self.create_activity(days=4)
        first = self.create_activity(days=2)
        self.assertNotIn("next_activity", self.client.get(reverse("home")).context)
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse("home")).context["next_activity"], first)
