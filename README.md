# ActivityHub

Webanwendung für das Fach „Agile Webanwendungen mit Python“ an der TH Augsburg (WS 2026/27).

Auf ActivityHub findet man Leute und Orte zum Sport in Augsburg. Man kann

- Aktivitäten suchen, auf der Karte ansehen, beitreten und selbst anlegen, auch spontan
- sich mit anderen anfreunden, ihnen schreiben und sie zu Aktivitäten einladen
- öffentliche oder private Gruppen gründen, darin chatten und nur für die Gruppe planen
- Fragen unter einer Aktivität stellen und Mitteilungen bekommen, wenn sich etwas ändert

Die Oberfläche passt sich an Handy und Computer an und hat einen hellen und einen dunklen Modus.

## Aufbau

| Ordner | Inhalt |
| --- | --- |
| `activities` | Sportarten, Orte, Aktivitäten, Kommentare, Karte und die gemeinsame Gestaltung |
| `accounts` | Anmeldung, Profil, Einstellungen, Freunde und Mitteilungen |
| `chats` | Gruppen, Chats und Nachrichten |
| `templates` | Grundgerüst der Seiten mit der Navigation |

## Lokal starten

Voraussetzung: Python 3.12 oder neuer.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py load_demo_data
python manage.py runserver
```

Unter Windows heißt der erste Befehl `py -m venv .venv`, und die Umgebung wird mit `.venv\Scripts\activate` aktiviert. Der Rest ist gleich.

Danach läuft die Anwendung unter http://127.0.0.1:8001/. Die Kartenbilder kommen von OpenStreetMap, dafür braucht man eine Internetverbindung.

`load_demo_data` legt Sportarten, Orte in Augsburg, einige Aktivitäten, Gruppen und Nachrichten an, dazu einen Demo-Zugang mit Benutzername `demo` und Passwort `demo`. Damit kommt man auch in die Verwaltung unter http://127.0.0.1:8001/admin/. Der Zugang ist nur für den lokalen Betrieb gedacht.

## Tests

```bash
python manage.py test
```
