# Eine App mit WIAI Datastore nutzen

Der WIAI Datastore ist ein Speicherdienst der Fakultät WIAI für kleine Web-Apps, die Beschäftigte der Universität Bamberg für die eigene Arbeit bauen. Eine solche App verarbeitet Ihre Daten auf Ihrem Gerät und legt sie **verschlüsselt** auf dem Server der Fakultät ab: Die App verschlüsselt sie, bevor sie gesendet werden. Dadurch erreichen Sie Ihre Daten von mehreren Geräten aus und können eine Vertretung oder ein kleines Team einladen. Diese Seite erklärt, was Sie brauchen, was Sie sicher aufbewahren müssen und wer was sehen kann. [English version]({{base}}/docs/users.en)

## Was Sie brauchen

1. **Einen Beitrittscode** von der Person, die die App betreibt. Sie brauchen ihn einmal, um Ihren Tresor anzulegen. Ein Tresor ist Ihr verschlüsselter Speicherplatz in der App.
2. **Eine eigene Passphrase** mit mindestens 12 Zeichen. Vier oder mehr unzusammenhängende Wörter eignen sich gut
   („lila Elefant marschiert langsam“). Die App weist sehr verbreitete Passphrasen (auch deutsche wie „ichliebedich123“) und solche aus bekannten Datenlecks zurück. Ist die Prüfung auf Datenlecks nicht erreichbar, verlangt sie eine stärkere Passphrase. Wenn Sie eine Passphrase wählen, sendet Ihr Browser die ersten fünf Zeichen einer Prüfsumme der Passphrase an den Server der Fakultät, der in Ihrem Auftrag den Dienst Pwned Passwords (USA) fragt; der Dienst sieht weder die Passphrase noch Ihre IP-Adresse.
3. **Ihr Zugangsblatt.** Nach dem Anlegen des Tresors zeigt die App es an: Ihre Zugangskennung (fünf Gruppen zu vier Zeichen) und
   Ihren Notfallcode. Drucken oder speichern Sie das Blatt und bewahren Sie es getrennt von Ihrem Rechner auf.

**Niemand kann Ihre Passphrase zurücksetzen.** Der Server kennt sie nicht. Wenn Sie sie verlieren, hilft nur das
Verfahren unter „Wiederherstellung bei vergessener Passphrase“ weiter unten.

## Zugangskennung, Passphrase, Notfallcode

| Was | Wofür | Geheim? |
|---|---|---|
| Zugangskennung | Benennt Ihren Tresor. Sie geben sie auf einem neuen Gerät zusammen mit der Passphrase ein. | Nein, bewahren Sie sie beim Zugangsblatt auf. |
| Passphrase | Öffnet Ihre Daten. Nur im Kopf oder in Ihrem Passwortmanager. | Ja |
| Notfallcode | Erlaubt der Fakultät, Ihren Zugang wiederherzustellen, wenn Sie die Passphrase verlieren. | Ja. Getrennt vom Rechner aufbewahren. |

## Auf einem neuen Gerät oder nach dem Löschen des Browserspeichers

Öffnen Sie die App und geben Sie Ihre Zugangskennung und Ihre Passphrase ein. Die App meldet
„Dieses Gerät ist neu für Ihren Tresor.“ Das ist normal. Auf jedem Gerät sehen Sie danach dieselben Daten.

## Teilen

Eigentümerinnen und Eigentümer teilen ihren ganzen Tresor: Wählen Sie in der App **Tresor**, eine Rolle und erzeugen Sie einen Einladungscode. Eine Vertretung laden Sie zum Beispiel mit „Darf bearbeiten“ ein und entziehen ihr den Zugang, wenn die Vertretung endet.

- **Darf bearbeiten**: darf lesen und ändern. **Nur lesen**: darf nur lesen. Eingeladene Personen sehen den ganzen Tresor.
- Schicken Sie den Code über einen anderen Weg als die App selbst (persönlich, Chat). Er läuft nach 2 Tagen ab.
- Die andere Person gibt den Code in der App ein und wählt eine **eigene Passphrase**. Bei Ihnen erscheint „Eine Einladung wurde eingelöst.“
- **Entziehen** beendet den Zugang sofort. Danach verschlüsselt die App alle Daten mit neuen Schlüsseln neu. Bei großen Tresoren dauert das
  eine Weile und setzt sich von selbst fort, wenn Sie die Seite schließen.
- Wem der Zugang entzogen wurde, behält, was er oder sie schon heruntergeladen hatte.

## Wenn zwei Personen dasselbe ändern

Die App fragt nach, bevor sie etwas überschreibt. Der Standarddialog meldet „Ein anderes Gerät oder eine andere Person hat eine neuere Version
gespeichert“ und bietet **Andere behalten** und **Meine behalten** an. Die Version, die Sie nicht behalten, bleibt im Verlauf und lässt sich wiederherstellen. Apps können einen Verlauf früherer Versionen zeigen.

## Auf einen früheren Tag zurückgehen

Als Eigentümerin oder Eigentümer können Sie den ganzen Tresor auf den Stand am Ende eines früheren Tages zurücksetzen, zum Beispiel wenn eine fehlerhafte neue Version der App Einträge geleert hat. Dafür bewahrt der Server 30 Tage lang den Stand am Ende jedes Tages auf, an dem sich etwas geändert hat (deutsche Zeit). Die App selbst muss dafür nichts können.

1. Öffnen Sie [{{base}}/export/]({{base}}/export/), geben Sie die App-ID und Ihre Zugangskennung ein, wählen Sie **Entsperren** und geben Sie im nächsten Fenster Ihre Passphrase ein.
2. Wählen Sie unter **Auf einen früheren Tag zurückgehen** einen Tag und dann **Prüfen**. Die Seite zeigt, welche Einträge auf den Stand dieses Tages zurückgesetzt und welche entfernt würden. Noch ändert sich nichts.
3. Laden Sie zuerst den Export herunter (dieselbe Seite, **Alles als ZIP herunterladen**), schließen Sie die App auf allen Geräten, bestätigen Sie das und wählen Sie **Wiederherstellen**.

- Einträge, die sich seit diesem Tag geändert haben, bekommen ihren damaligen Stand zurück; Einträge, die es damals noch nicht gab, werden entfernt. Ihre anderen Geräte und eingeladene Personen sehen das wie jede andere Änderung.
- Der Stand vor dem Zurücksetzen bleibt im Verlauf. In demselben Browser bietet die Seite danach **Wiederherstellung vom … rückgängig machen** an.
- Eingeladene Personen können nicht zurücksetzen, auch nicht mit „Darf bearbeiten“. Einen einzelnen Eintrag holen Sie über den Verlauf der App zurück, wenn die App einen zeigt.
- Die Tagesstände zählen zum Speicherplatz Ihres Tresors. Wird er knapp, entfernt der Server die ältesten Tagesstände zuerst; Einträge ohne Stand von dem gewählten Tag meldet die Seite und lässt sie, wie sie sind.

## Was die Fakultät sehen kann

Kurz gesagt: **Die Daten sind Ende-zu-Ende-verschlüsselt; die Fakultät verwahrt für Notfälle einen Wiederherstellungsschlüssel.** Die Einzelheiten:

- Der Server speichert nur verschlüsselte Daten. Er sieht, welche App Sie nutzen, wie viele Einträge Sie haben, wie groß sie sind, wann Daten
  gespeichert und abgerufen werden und wie viele Personen Zugang haben (als anonyme Einträge). Namen, Texte und Dateien sieht er nicht. Mit Namen kennt er nur die Beschäftigten, die im Dashboard eine App anlegen und verwalten; wer eine App nutzt, erscheint für ihn nur als Tresor ohne Namen.
- Die Zugriffsprotokolle des Webservers sind für diesen Dienst abgeschaltet. IP-Adressen dienen nur der Begrenzung von Anfragen und werden nur im
  Arbeitsspeicher gehalten.
- **Die Ausnahme:** Die Fakultät verwahrt einen Wiederherstellungsschlüssel (Treuhandschlüssel), offline beim Betreiber. Wer diesen Schlüssel besitzt, kann jeden
  Tresor entschlüsseln. Er wird nur im Verfahren bei vergessener Passphrase verwendet, und jede Nutzung wird protokolliert.
- Die App selbst sieht Ihre Daten, solange sie läuft. Nutzen Sie nur Apps, denen Sie vertrauen.
- Frühere Versionen bleiben verschlüsselt auf dem Server, auch von gelöschten Einträgen: die letzten 10 Versionen jedes Eintrags (der Betrieb kann für eine App eine andere Zahl festlegen) und die Tagesstände von bis zu 30 Tagen. Außerdem gibt es verschlüsselte Sicherungen des Servers: Nachdem Sie Daten gelöscht haben oder jemand den Zugang verliert, bleiben alte Kopien für die
  in den [Datenschutzhinweisen]({{base}}/privacy) genannte Zeit in Sicherungen.

## Wiederherstellung bei vergessener Passphrase

1. Wenden Sie sich an die Person, die die App betreibt. Sie gibt Ihre Anfrage an den Betreiber des Dienstes weiter. Halten Sie Ihre
   **Zugangskennung** und den **Notfallcode** bereit.
2. Der Betreiber startet die Wiederherstellung. Mit dem Notfallcode beginnt eine **Wartezeit von 72 Stunden**. In dieser Zeit
   zeigt jedes Entsperren Ihres Tresors „Für diesen Tresor wurde eine Wiederherstellung beantragt“ mit der Schaltfläche **Antrag abbrechen**. Wenn Sie
   den Antrag nicht gestellt haben, brechen Sie ab und informieren Sie den Betreiber.
3. Nach der Wartezeit fügt der Betreiber Ihrem Tresor einen neuen Zugang als Eigentümerin oder Eigentümer hinzu und gibt Ihnen einen Einladungscode. Sie lösen ihn
   ein und wählen eine neue Passphrase. Die App meldet „Die Fakultät hat einen Eigentümer-Zugang hinzugefügt“ und bittet um Bestätigung.
4. Der alte Zugang wird nicht automatisch entfernt. Öffnen Sie **Tresor** und entziehen Sie ihn.

Ohne den Notfallcode lassen sich Ihre Daten nicht wiederherstellen.

## Daten aus einer früheren Version der App

Gab es die App vorher als Version, die ihre Daten nur in Ihrem Browser gespeichert hat, fragt die neue Version beim Öffnen nach: „In diesem Browser liegen … Einträge aus einer früheren Version dieser App … Sollen sie in Ihren Tresor kopiert werden?“

- Die App kopiert die Einträge in Ihren Tresor und löscht noch nichts. Sehen Sie sich die Einträge in der App an. Beim **nächsten Start** fragt die App, ob alles da ist, und löscht nach Ihrer Bestätigung die alte Kopie im Browser („Später“ behält sie und fragt wieder). Enthält Ihr Tresor schon eine andere Version eines Eintrags, entscheiden Sie, welche bleibt; die alte Kopie wird nach Ihrer Bestätigung mit den übrigen gelöscht, laden Sie also vorher eine Kopie herunter, wenn Sie die alte Version behalten möchten.
- **Laden Sie vorher eine Kopie herunter** (ein Link in der Frage), wenn Sie eine möchten: eine ZIP-Datei mit allen alten Einträgen und ihren Dateien. Sie ist **nicht verschlüsselt**; bewahren Sie sie sicher auf oder löschen Sie sie, nachdem Sie hineingeschaut haben.
- „Später“ ändert nichts; die alten Daten bleiben unverschlüsselt in diesem Browser, und die App fragt beim nächsten Mal wieder.
- Das kann nur die Eigentümerin oder der Eigentümer eines Tresors. Wurden Sie in den Tresor einer anderen Person eingeladen, lässt die App die alten Daten in Ruhe und zeigt nichts an; übernehmen Sie sie in einem eigenen Tresor.
- Öffnen Sie die neue Version so, wie Sie die alte geöffnet haben (dieselbe Datei am selben Ort oder dieselbe Webadresse): Ein Browser verwahrt die Daten jeder Adresse getrennt.

## Ihre Daten, Ihr Export

Wählen Sie in der App **Tresor** und dann **Alles exportieren** oder öffnen Sie [{{base}}/export/]({{base}}/export/) in einem beliebigen Browser, geben Sie App-ID,
Zugangskennung und Ihre Passphrase ein und laden Sie alles entschlüsselt als ZIP-Datei herunter. Die Dateien sind nicht
verschlüsselt: Bewahren Sie sie sorgfältig auf.

**Dateien, die Sie aus einer App herunterladen, sind nicht verschlüsselt**, gleich was es ist: eine CSV-Tabelle, ein Anhang, eine PDF-Datei, das Export-ZIP. Sobald eine Datei auf Ihrem Rechner liegt, schützt sie nur das, was Ihren Rechner schützt.
