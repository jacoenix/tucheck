# TUcheck

Tool for checking applicant/juror pairs from a CSV and filling conflict-related output fields based on reposiTUm evidence.

## Goal

Input: a CSV with applicant/juror name pairs and empty review fields.

Output: the same rows enriched with:
- conflict yes/no
- reason
- evidence links

## Expected workflow

1. Load CSV
2. Detect applicant/juror first/last name columns
3. Search reposiTUm for both persons
4. Detect shared evidence heuristically
5. Fill output columns
6. Write enriched CSV

## Current scope

The web UI supports pairwise conflict checking plus a simple section-3 allocation helper.

## Run

CLI:

```bash
cd /Users/goschl/.openclaw/workspace/projects/juror-matcher-paircheck
. .venv/bin/activate
python -m pip install -e .
juror-paircheck "/Users/goschl/.openclaw/workspace/Bitte anschauen.csv"
```

Web UI:

```bash
cd /Users/goschl/.openclaw/workspace/projects/juror-matcher-paircheck
. .venv/bin/activate
python -m pip install -e .
juror-paircheck-web
```

Then open:

- <http://127.0.0.1:5050>

## Modes

- **Datei prüfen**: CSV/XLSX hochladen, geprüfte Datei herunterladen
- **Einzel-Checker**: Bewerber/Juror direkt testen
- **Zuteilung erstellen**: Bewerberliste + Jurorenliste + Anzahl aktiver Juroren hochladen, direkte XLSX-Zuteilung erhalten

## Abschnitt 3: konfliktbewusste Zuteilung mit festem Pool

Die Zuteilung in Abschnitt 3 bleibt bewusst direkt und mit einem Button bedienbar, arbeitet jetzt aber konfliktbewusst innerhalb eines festen aktiven Pools.

Ablauf:

1. Bewerber- und Juror-Dateien laden
2. Aktiven Jurorenpool ausschließlich anhand der gewünschten Jurorenzahl auswählen
3. Erste fachliche Zuteilung innerhalb dieses aktiven Pools berechnen
4. Konfliktchecks **stufenweise** und **gecacht** nur für die im festen Pool relevanten Kandidatenpaare aufbauen
5. Falls Konflikte auftreten, die Zuteilung als erneute Optimierung nur über konfliktfreie Alternativen innerhalb dieses festen Pools berechnen
6. Ergebnis direkt als XLSX bereitstellen

Wichtig:

- Der einmal gewählte **aktive Jurorenpool bleibt fix**.
- Es werden **keine Reservejuroren außerhalb des gewählten Pools** zur Reparatur nachgezogen.
- Wenn innerhalb des festen Pools keine konfliktfreie Lösung für einzelne Bewerber existiert, bleiben diese **nicht zugewiesen**.
- Die Konfliktprüfung läuft jetzt **aggressiv gecacht**, mit **kleinem Kandidatenfenster pro Bewerber** und nur bei Bedarf mit breiterer Suche innerhalb desselben Pools.
- Im Worst Case wird weiterhin der komplette feste Pool geprüft; im typischen Fall werden deutlich weniger Paarchecks gebraucht.
- Die Web-UI zeigt in Abschnitt 3 wieder eine deutlich stärkere Ergebnisansicht mit Abdeckung, Status, aktiven Juroren und Live-Feedback während der Berechnung.
- Die Befangenheitsprüfung für einzelne Paare und hochgeladene Pair-Listen bleibt unverändert.
