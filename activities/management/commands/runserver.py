from django.contrib.staticfiles.management.commands.runserver import Command as RunserverCommand


class Command(RunserverCommand):
    # Port 8000 is already used by another project on the dev machine
    default_port = "8001"
