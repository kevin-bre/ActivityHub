from django.contrib import admin

from .models import Activity, Location, Sport

admin.site.register(Sport)
admin.site.register(Location)


@admin.register(Activity)
class ActivityAdmin(admin.ModelAdmin):
    list_display = ["sport", "location", "start", "organizer", "max_participants", "cancelled"]
    list_filter = ["sport", "level"]
    # Participants join on the website, where the rules are checked
    exclude = ["participants"]
