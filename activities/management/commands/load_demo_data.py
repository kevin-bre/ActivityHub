from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from accounts.models import Friendship, Notification, Profile
from activities.models import Activity, Comment, Location, Sport
from chats.models import Chat, Group, Message

SPORTS = {"Fußball": "⚽", "Basketball": "🏀", "Volleyball": "🏐", "Laufen": "🏃"}

# Name, address, latitude, longitude, sports (coordinates from OpenStreetMap)
LOCATIONS = [
    ("Sportanlage Süd", "Ilsungstraße 15c, 86161 Augsburg", 48.3409257, 10.9111725, ["Fußball", "Laufen"]),
    ("Erhard-Wunderlich-Sporthalle", "Ulrich-Hofmaier-Straße 30, 86159 Augsburg", 48.3564180, 10.8801108, ["Basketball", "Volleyball"]),
    ("Wittelsbacher Park", "Antonsviertel, Augsburg", 48.3583320, 10.8824270, ["Laufen", "Volleyball"]),
    ("Reesepark", "Kriegshaber, Augsburg", 48.3765557, 10.8652898, ["Fußball", "Basketball"]),
]

# Sport, location, organizer, days from today, hour, max participants, level, description, further participants
ACTIVITIES = [
    ("Fußball", "Sportanlage Süd", "lena", 2, 18, 10, "all", "Lockeres Spiel, Hauptsache Spaß.", ["jonas"]),
    ("Laufen", "Wittelsbacher Park", "demo", 3, 9, 6, "beginner", "Gemütliche Runde, etwa 5 km.", ["lena", "jonas"]),
    ("Basketball", "Reesepark", "jonas", 5, 17, 6, "advanced", "3 gegen 3, Ball ist vorhanden.", []),
    ("Volleyball", "Erhard-Wunderlich-Sporthalle", "lena", 7, 19, 12, "all", "Bitte Hallenschuhe mitbringen.", ["demo"]),
    ("Fußball", "Reesepark", "demo", 9, 16, 14, "beginner", "", ["lena"]),
]

# Sport and organizer of the activity, author, text
COMMENTS = [
    ("Fußball", "lena", "jonas", "Ich bringe einen Ball mit."),
    ("Fußball", "lena", "lena", "Super, dann nehme ich die Leibchen mit."),
    ("Laufen", "demo", "lena", "Wo genau treffen wir uns?"),
]

# Name, description, sport, public, members (the first one is the owner), messages
GROUPS = [
    (
        "Lauftreff Augsburg",
        "Wir laufen jede Woche eine lockere Runde. Einsteiger sind willkommen.",
        "Laufen",
        True,
        ["lena", "demo", "jonas"],
        [("lena", "Hallo zusammen! Wer ist am Wochenende dabei?"), ("jonas", "Ich, wenn es nicht regnet.")],
    ),
    ("Körbe im Reesepark", "Basketball nach Feierabend.", "Basketball", True, ["jonas"], []),
]


class Command(BaseCommand):
    help = "Legt Beispieldaten und den Demo-Login an. Vorhandene Einträge bleiben unverändert."

    @transaction.atomic
    def handle(self, *args, **options):
        User = get_user_model()
        if not User.objects.filter(username="demo").exists():
            # Public login for local demos only, see README
            User.objects.create_superuser("demo", password="demo")
        for username in ("lena", "jonas"):
            if not User.objects.filter(username=username).exists():
                User.objects.create_user(username)
        demo, lena, jonas = [User.objects.get(username=name) for name in ("demo", "lena", "jonas")]
        if not Friendship.objects.between(demo, lena):
            Friendship.objects.create(from_user=demo, to_user=lena, accepted=True)
        if not Friendship.objects.between(demo, jonas):
            Friendship.objects.create(from_user=jonas, to_user=demo)
            Notification.objects.send(
                [demo], "jonas möchte mit dir befreundet sein.", reverse("friends")
            )

        for name, icon in SPORTS.items():
            Sport.objects.get_or_create(name=name, defaults={"icon": icon})
        for user, bio, sport in (
            (lena, "Spiele seit der Schule Volleyball und Fußball.", "Volleyball"),
            (jonas, "Meistens auf dem Basketballplatz zu finden.", "Basketball"),
        ):
            profile, created = Profile.objects.get_or_create(user=user, defaults={"bio": bio})
            if created:
                profile.favorite_sports.add(Sport.objects.get(name=sport))

        for name, address, latitude, longitude, sports in LOCATIONS:
            location, created = Location.objects.get_or_create(
                name=name,
                address=address,
                defaults={"latitude": latitude, "longitude": longitude},
            )
            if created:
                location.sports.set(Sport.objects.filter(name__in=sports))

        today = timezone.localtime().replace(minute=0, second=0, microsecond=0)
        for (
            sport, location, organizer, days, hour, max_participants, level, description, others
        ) in ACTIVITIES:
            address = next(entry[1] for entry in LOCATIONS if entry[0] == location)
            key = {
                "sport": Sport.objects.get(name=sport),
                "location": Location.objects.get(name=location, address=address),
                "organizer": User.objects.get(username=organizer),
            }
            if not Activity.objects.filter(**key, start__gt=timezone.now()).exists():
                activity = Activity.objects.create(
                    **key,
                    start=(today + timedelta(days=days)).replace(hour=hour),
                    max_participants=max_participants,
                    level=level,
                    description=description,
                )
                activity.participants.add(*User.objects.filter(username__in=others))
                for comment_sport, comment_organizer, author, text in COMMENTS:
                    if (comment_sport, comment_organizer) == (sport, organizer):
                        Comment.objects.create(
                            activity=activity, author=User.objects.get(username=author), text=text
                        )

        if not demo.chats.filter(group=None, members=lena).exists():
            chat = Chat.objects.direct(demo, lena)
            Message.objects.create(chat=chat, author=lena, text="Hi! Hast du am Wochenende Zeit?")

        for name, description, sport, is_public, members, messages in GROUPS:
            owner = User.objects.get(username=members[0])
            if not Group.objects.filter(name=name, owner=owner).exists():
                chat = Chat.objects.create()
                chat.members.set(User.objects.filter(username__in=members))
                Group.objects.create(
                    chat=chat,
                    owner=owner,
                    name=name,
                    description=description,
                    sport=Sport.objects.get(name=sport),
                    is_public=is_public,
                )
                for author, text in messages:
                    Message.objects.create(
                        chat=chat, author=User.objects.get(username=author), text=text
                    )

        if options["verbosity"]:
            self.stdout.write(self.style.SUCCESS("Beispieldaten sind angelegt."))
