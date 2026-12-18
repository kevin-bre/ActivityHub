# ActivityHub

Webanwendung für das Fach „Agile Webanwendungen mit Python“ an der TH Augsburg (WS 2026/27).

Auf ActivityHub kann man Sportaktivitäten in der Nähe finden, eigene anlegen und sich bei anderen eintragen.

## Lokal starten

Voraussetzung: Python 3.12 oder neuer.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

Danach läuft die Anwendung unter http://127.0.0.1:8000/.
