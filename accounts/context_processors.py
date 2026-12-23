from functools import cache

from .models import Friendship


def counts(request):
    """Numbers for the navigation, only queried when a page shows them."""
    user = request.user
    if not user.is_authenticated:
        return {}
    return {
        "new_notifications": cache(lambda: user.notifications.filter(read=False).count()),
        "friend_requests": cache(
            lambda: Friendship.objects.filter(to_user=user, accepted=False).count()
        ),
    }
