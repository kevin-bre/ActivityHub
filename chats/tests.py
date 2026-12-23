from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import Friendship
from activities.models import Activity, Location, Sport

from .models import Chat, Group, Message, groups_of, unread_chats


class CommunityTestCase(TestCase):
    def setUp(self):
        User = get_user_model()
        self.anna, self.ben, self.carl = [User.objects.create_user(n) for n in ("anna", "ben", "carl")]
        Friendship.objects.create(from_user=self.anna, to_user=self.ben, accepted=True)
        self.client.force_login(self.anna)

    def create_group(self, owner, *members, **values):
        chat = Chat.objects.create()
        chat.members.add(owner, *members)
        return Group.objects.create(chat=chat, owner=owner, **({"name": "Lauftreff"} | values))

    def post(self, name, /, *args, **data):
        return self.client.post(reverse(name, args=args), data)

    def get(self, name, /, *args, **params):
        return self.client.get(reverse(name, args=args), params)


class ChatTests(CommunityTestCase):
    def setUp(self):
        super().setUp()
        self.chat = Chat.objects.direct(self.anna, self.ben)

    def write(self, author, text="Hallo", chat=None):
        return Message.objects.create(chat=chat or self.chat, author=author, text=text)

    def test_friends_share_one_chat(self):
        self.assertRedirects(self.post("chat_direct", "ben"), reverse("chat_detail", args=[self.chat.pk]))
        self.client.force_login(self.ben)
        self.post("chat_direct", "anna")
        self.assertEqual(Chat.objects.count(), 1)

    def test_group_with_the_same_members_is_not_the_direct_chat(self):
        self.chat.delete()
        group = self.create_group(self.anna, self.ben)
        self.assertNotEqual(Chat.objects.direct(self.anna, self.ben), group.chat)

    def test_only_friends_can_start_a_chat(self):
        self.assertEqual(self.post("chat_direct", "carl").status_code, 403)
        Friendship.objects.create(from_user=self.carl, to_user=self.anna)
        self.assertEqual(self.post("chat_direct", "carl").status_code, 403)
        self.assertEqual(self.post("chat_direct", "anna").status_code, 403)

    def test_message_is_sent_and_shown(self):
        self.post("chat_detail", self.chat.pk, text="Kommst du heute?")
        message = Message.objects.get()
        self.assertEqual((message.author, message.chat), (self.anna, self.chat))
        self.client.force_login(self.ben)
        self.assertContains(self.get("chat_detail", self.chat.pk), "Kommst du heute?")
        self.assertContains(self.get("chats"), "Kommst du heute?")

    def test_empty_message_is_rejected_and_html_is_escaped(self):
        self.post("chat_detail", self.chat.pk, text="   ")
        self.assertFalse(Message.objects.exists())
        self.post("chat_detail", self.chat.pk, text="<script>alert(1)</script>")
        self.assertNotContains(self.get("chat_detail", self.chat.pk), "<script>alert(1)")

    def test_outsiders_cannot_read_or_write(self):
        self.write(self.anna, "Geheim")
        self.client.force_login(self.carl)
        self.assertEqual(self.get("chat_detail", self.chat.pk).status_code, 404)
        self.assertEqual(self.get("chat_new_messages", self.chat.pk, after=0).status_code, 404)
        self.assertEqual(self.post("chat_detail", self.chat.pk, text="Hi").status_code, 404)
        self.assertNotContains(self.get("chats"), "Geheim")

    def test_old_messages_stay_readable_after_the_friendship_ends(self):
        self.write(self.ben, "Bis morgen")
        Friendship.objects.all().delete()
        self.assertContains(self.get("chat_detail", self.chat.pk), "Bis morgen")
        self.assertEqual(self.post("chat_detail", self.chat.pk, text="Hi").status_code, 403)

    def test_new_messages_are_loaded_after_a_given_one(self):
        first, second = self.write(self.ben, "Eins"), self.write(self.ben, "Zwei")
        response = self.get("chat_new_messages", self.chat.pk, after=first.pk)
        self.assertEqual(list(response.context["chat_messages"]), [second])
        for after in ("abc", "-1", ""):
            self.assertEqual(self.get("chat_new_messages", self.chat.pk, after=after).status_code, 404)

    def test_unread_messages_are_counted_until_the_chat_is_opened(self):
        group = self.create_group(self.ben, self.anna, self.carl)
        for author in (self.ben, self.ben, self.anna):
            self.write(author)
        self.write(self.carl, chat=group.chat)
        self.assertEqual(unread_chats(self.anna), 2)
        unread = {chat.pk: chat.unread for chat in Chat.objects.for_list(self.anna)}
        self.assertEqual(unread, {self.chat.pk: 2, group.chat.pk: 1})
        self.get("chat_detail", self.chat.pk)
        self.get("chat_new_messages", group.chat.pk, after=0)
        self.assertEqual(unread_chats(self.anna), 0)
        self.assertEqual(unread_chats(self.ben), 2)

    def test_chat_with_the_latest_message_comes_first(self):
        group = self.create_group(self.ben, self.anna)
        self.write(self.ben, chat=group.chat)
        self.write(self.anna)
        self.assertEqual(list(Chat.objects.for_list(self.anna)), [self.chat, group.chat])

    def test_login_is_required(self):
        self.client.logout()
        for name, args in (("chats", []), ("chat_detail", [self.chat.pk]), ("groups", [])):
            url = reverse(name, args=args)
            self.assertRedirects(self.client.get(url), f"{reverse('login')}?next={url}")


class GroupTests(CommunityTestCase):
    def test_founder_becomes_owner_and_member(self):
        self.post("group_create", name="Lauftreff", is_public="False")
        group = Group.objects.get()
        self.assertEqual(group.owner, self.anna)
        self.assertFalse(group.is_public)
        self.assertEqual(list(groups_of(self.anna)), [group])

    def test_public_group_can_be_joined_and_left(self):
        group = self.create_group(self.ben)
        self.post("group_join", group.pk)
        self.post("group_join", group.pk)
        self.assertEqual(group.chat.members.count(), 2)
        self.post("group_leave", group.pk)
        self.assertEqual(list(group.chat.members.all()), [self.ben])

    def test_private_group_is_hidden_from_others(self):
        group = self.create_group(self.ben, is_public=False)
        self.assertNotContains(self.get("groups"), "Lauftreff")
        self.assertEqual(self.get("group_detail", group.pk).status_code, 404)
        self.assertEqual(self.post("group_join", group.pk).status_code, 404)

    def test_chat_is_only_for_members(self):
        group = self.create_group(self.ben)
        self.assertEqual(self.get("chat_detail", group.chat.pk).status_code, 404)
        self.post("group_join", group.pk)
        self.post("chat_detail", group.chat.pk, text="Hallo zusammen")
        self.assertEqual(group.chat.messages.count(), 1)

    def test_new_members_start_without_unread_messages(self):
        group = self.create_group(self.ben)
        Message.objects.create(chat=group.chat, author=self.ben, text="Alt")
        self.post("group_join", group.pk)
        self.assertEqual(unread_chats(self.anna), 0)

    def test_owner_adds_friends_only(self):
        group = self.create_group(self.anna, is_public=False)
        self.post("group_add", group.pk, username="ben")
        self.assertEqual(self.post("group_add", group.pk, username="carl").status_code, 404)
        self.assertCountEqual(group.chat.members.all(), [self.anna, self.ben])
        self.assertIn("Lauftreff", self.ben.notifications.get().text)

    def test_owner_can_remove_members_but_not_leave(self):
        group = self.create_group(self.anna, self.ben)
        self.post("group_remove", group.pk, username="ben")
        self.post("group_remove", group.pk, username="anna")
        self.post("group_leave", group.pk)
        self.assertEqual(list(group.chat.members.all()), [self.anna])

    def test_members_cannot_manage_the_group(self):
        group = self.create_group(self.ben, self.anna, self.carl)
        for name in ("group_edit", "group_delete", "group_add", "group_remove"):
            with self.subTest(name):
                self.assertEqual(self.post(name, group.pk, username="carl", name="Neu").status_code, 404)
        self.assertEqual(group.chat.members.count(), 3)

    def test_delete_needs_confirmation_and_removes_everything(self):
        group = self.create_group(self.anna)
        Message.objects.create(chat=group.chat, author=self.anna, text="Hallo")
        self.get("group_delete", group.pk)
        self.assertTrue(Group.objects.exists())
        self.post("group_delete", group.pk)
        for model in (Group, Chat, Message):
            self.assertFalse(model.objects.exists())


class GroupActivityTests(CommunityTestCase):
    def setUp(self):
        super().setUp()
        self.group = self.create_group(self.anna, self.ben)
        self.sport = Sport.objects.create(name="Fußball")
        self.location = Location.objects.create(
            name="Platz", address="Weg 1", latitude=48.3, longitude=10.9
        )
        self.location.sports.add(self.sport)
        self.activity = Activity.objects.create(
            sport=self.sport,
            location=self.location,
            organizer=self.anna,
            start=timezone.now() + timedelta(days=1),
            max_participants=5,
            group=self.group,
        )

    def is_listed(self):
        url = reverse("activity_detail", args=[self.activity.pk])
        pages = [self.get("home"), self.get("map")]
        return [url in page.content.decode() for page in pages]

    def test_members_can_see_and_join(self):
        self.client.force_login(self.ben)
        self.assertEqual(self.is_listed(), [True, True])
        self.post("activity_join", self.activity.pk)
        self.assertIn(self.ben, self.activity.participants.all())
        self.assertEqual(len(self.get("home").context["activities"]), 1)

    def test_others_cannot_see_or_join(self):
        self.client.force_login(self.carl)
        self.assertEqual(self.is_listed(), [False, False])
        self.assertNotContains(self.get("user_page", "anna"), "Fußball")
        self.assertNotContains(self.get("group_detail", self.group.pk), "Fußball")
        for name in ("activity_join", "activity_invite", "comment_create"):
            self.assertEqual(self.post(name, self.activity.pk, text="Hi").status_code, 404)
        self.client.logout()
        self.assertEqual(self.is_listed(), [False, False])
        self.assertEqual(self.get("activity_detail", self.activity.pk).status_code, 404)

    def test_participants_keep_access_after_leaving_the_group(self):
        self.activity.participants.add(self.ben)
        self.group.chat.members.remove(self.ben)
        self.client.force_login(self.ben)
        self.assertEqual(self.get("activity_detail", self.activity.pk).status_code, 200)

    def test_only_group_members_can_be_invited(self):
        Friendship.objects.create(from_user=self.anna, to_user=self.carl, accepted=True)
        self.post("activity_invite", self.activity.pk, friends=["ben", "carl"])
        self.assertEqual(self.ben.notifications.count(), 1)
        self.assertEqual(self.carl.notifications.count(), 0)

    def test_group_stays_selected_when_switching_to_spontaneous(self):
        query = f"?group={self.group.pk}"
        for name, other in (
            ("activity_create", "activity_spontaneous"),
            ("activity_spontaneous", "activity_create"),
        ):
            with self.subTest(name):
                response = self.client.get(reverse(name) + query)
                self.assertEqual(response.context["form"]["group"].value(), str(self.group.pk))
                self.assertContains(response, reverse(other) + query)

    def test_activity_can_only_be_planned_for_own_groups(self):
        data = {
            "sport": self.sport.pk,
            "location": self.location.pk,
            "max_participants": 4,
            "level": "all",
            "hours": 1,
            "group": self.group.pk,
        }
        self.post("activity_spontaneous", **data)
        self.assertEqual(Activity.objects.latest("pk").group, self.group)
        foreign = self.create_group(self.ben, name="Fremd")
        response = self.post("activity_spontaneous", **(data | {"group": foreign.pk}))
        self.assertIn("group", response.context["form"].errors)
