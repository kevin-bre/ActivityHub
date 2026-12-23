from django import template
from django.templatetags.static import static
from django.urls import reverse
from django.utils.html import format_html

register = template.Library()


@register.simple_tag
def icon(name):
    """Show a symbol from icons.svg."""
    return format_html(
        '<svg class="icon" aria-hidden="true"><use href="{}#{}"></use></svg>',
        static("activities/icons.svg"),
        name,
    )


@register.simple_tag
def avatar(user, size=""):
    """Show the initial of a user on a color that always stays the same for this user."""
    hue = sum(ord(letter) * (i + 1) * 37 for i, letter in enumerate(user.username)) % 360
    return format_html(
        '<span class="avatar {}" style="--hue: {}" title="{}" aria-hidden="true">{}</span>',
        size,
        hue,
        user.username,
        user.username[:1].upper(),
    )


@register.inclusion_tag("nav_item.html", takes_context=True)
def nav_item(context, url_name, icon_name, label, css_class="", active_for="", count=0):
    """A navigation entry, active_for lists further pages that belong to it."""
    match = context["request"].resolver_match
    current = match.url_name if match else ""
    return {
        "url": reverse(url_name),
        "icon_name": icon_name,
        "label": label,
        "css_class": css_class,
        "active": current in [url_name, *active_for.split()],
        "count": count,
    }
