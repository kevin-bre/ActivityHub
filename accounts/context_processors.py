from functools import cache

from chats.models import unread_chats

from .models import Friendship


def counts(request):
    """Numbers for the navigation, only queried when a page shows them."""
    user = request.user
    if not user.is_authenticated:
        return {}
    return {
        "new_notifications": cache(lambda: user.notifications.filter(read=False).count()),
        "unread_chats": cache(lambda: unread_chats(user)),
        "friend_requests": cache(
            lambda: Friendship.objects.filter(to_user=user, accepted=False).count()
        ),
    }
