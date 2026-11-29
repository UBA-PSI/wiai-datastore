# Using an app with WIAI Datastore

The WIAI Datastore is a storage service of the WIAI faculty for small web apps that staff of the University of Bamberg build for their own work. Such an app processes your data on your device and keeps it **encrypted** on the faculty’s server: the app encrypts it before it is sent. You can then reach your data from several devices and invite a stand-in or a small team. This page explains what you need, what to keep safe and who can see what. [Deutsche Fassung]({{base}}/docs/users.de)

## What you need

1. **A join code** from the person who runs the app. You need it once, to create your vault. A vault is your encrypted storage space in the app.
2. **A passphrase of your own**, at least 12 characters. Four or more unrelated words work well ("purple elephant marching slowly").
   The app rejects very common passphrases (also German ones such as "ichliebedich123") and passphrases that appear in known data breaches. If the breach check cannot be reached, the app asks for a stronger passphrase. When you choose a passphrase, your browser sends the first five characters of a checksum of the passphrase to the faculty's server, which asks the Pwned Passwords service (USA) on your behalf; the service sees neither the passphrase nor your IP address.
3. **Your access sheet.** After creating your vault the app shows it: your access ID (five groups of four characters) and your
   emergency code. Print it or save it, and keep it apart from your computer.

**Nobody can reset your passphrase.** The server does not know it. If you lose it, only the procedure under "Recovery if you forget the passphrase" below helps.

## Access ID, passphrase, emergency code

| What | What it is for | Secret? |
|---|---|---|
| Access ID | Names your vault. You enter it together with your passphrase on a new device. | No, but keep it with your sheet. |
| Passphrase | Opens your data. Only in your head or your password manager. | Yes |
| Emergency code | Lets the faculty restore access if you lose your passphrase. | Yes. Keep it apart from your computer. |

## On a new device or after clearing the browser

Open the app and enter your access ID and your passphrase. The app says
"This device is new to your vault." That is normal. From then on you see the same data on each device.

## Sharing

Owners share their whole vault: in the app choose **Vault**, pick a role and create an invite code. A stand-in, for example, gets "Can edit", and you revoke their access when the stand-in period ends.

- **Can edit**: can read and change. **Read only**: can only read. Invited people see the whole vault.
- Send the code over another channel than the app itself (in person, a chat). It expires after 2 days.
- The other person enters the code in the app and chooses a **passphrase of their own**. You see "An invitation was redeemed."
- **Revoke** ends someone's access at once. The app then re-encrypts all data under new keys; this takes a while for large
  vaults and continues by itself if you close the page.
- Revoked people keep what they already downloaded.

## When two people change the same thing

The app asks before it overwrites anything. The standard dialog says "Another device or person saved a newer version" and offers
**Keep theirs** and **Keep mine**. The version you do not keep stays in the history and can be restored. Apps may show a history of earlier versions.

## Go back to an earlier day

As the owner you can put the whole vault back to how it was at the end of an earlier day, for example when a faulty new version of the app emptied entries. For this the server keeps, for 30 days, the state at the end of each day on which something changed (German time). The app itself needs nothing for it.

1. Open [{{base}}/export/]({{base}}/export/), enter the app ID and your access ID, choose **Unlock** and enter your passphrase in the next window.
2. Under **Go back to an earlier day**, pick a day and choose **Check**. The page shows which entries would be put back to that day and which would be removed. Nothing changes yet.
3. Download the export first (same page, **Download everything as ZIP**), close the app on all devices, confirm that, and choose **Restore**.

- Entries that changed since that day get their state of that day back; entries that did not exist then are removed. Your other devices and invited people see this like any other change.
- The state before the restore stays in the history. In the same browser the page then offers **Undo the restore of …**.
- Invited people cannot restore, not even with "Can edit". To get back a single entry, use the app's history if the app shows one.
- The daily states count against your vault's storage. When it runs short, the server removes the oldest daily states first; the page lists entries that have no state from the chosen day and leaves them as they are.

## What the faculty can see

In short: **Data is end-to-end encrypted; the faculty holds a recovery key for emergencies.** The details:

- The server stores only encrypted data. It sees which app you use, how many items you have, how large they are, when data is
  saved and read and how many people have access (as anonymous entries). It does not see names, texts or files. The only people it knows by name are the staff who create and manage an app in the dashboard; a person using an app appears to the server only as a vault without a name.
- Server logs of the web server are switched off for this service. IP addresses are used for rate limiting in memory only.
- **The exception:** the faculty keeps a recovery key (escrow key), stored offline by the operator. Whoever holds this key can decrypt every
  vault. It is used only in the procedure for a forgotten passphrase, and every use is logged.
- The app itself sees your data while it runs. Use only apps you trust.
- Earlier versions stay on the server, encrypted, also of deleted entries: the last 10 versions of each entry (the operator can set another number for an app) and the daily states of up to 30 days. Encrypted backups of the server exist as well: after you delete data or someone loses access, old copies remain in backups for the
  retention period named in the [privacy information]({{base}}/privacy).

## Recovery if you forget the passphrase

1. Contact the person who runs the app, who passes your request to the operator of the service. Have your **access ID** and
   **emergency code** ready.
2. The operator starts the recovery. With the emergency code a **72-hour waiting period** begins. During it, every unlock of
   your vault shows "A recovery of this vault was requested" with a **Cancel the request** button. If you did not ask for it, cancel it
   and tell the operator.
3. After the waiting period the operator adds a new owner access to your vault and gives you an invite code. You redeem it and
   choose a new passphrase. The app says "The faculty added an owner access" and asks you to confirm.
4. The old access is not removed automatically. Open **Vault** and revoke it.

Without the emergency code your data cannot be recovered.

## Data from an earlier version of the app

If the app existed before as a version that kept its data only in your browser, the new version asks when you open it: "This browser holds … entries from an earlier version of this app … Copy them into your vault?"

- The app copies the entries into your vault and deletes nothing yet. Look at the entries in the app. At the **next start** it asks whether everything is there and, if you confirm, deletes the old copy in the browser ("Not now" keeps it and asks again). If your vault already holds a different version of an entry, you decide which one to keep; the old copy of an entry is deleted with the rest if you confirm, so download a copy first if you want to keep the old version.
- **Download a copy first** if you want one (a link in the question): it is a ZIP file with all old entries and their files. It is **not encrypted**, so keep it safe or delete it after you have looked at it.
- "Not now" changes nothing; the old data stays unencrypted in this browser and the app asks again next time.
- Only the owner of a vault can do this. If you were invited into someone else's vault, the app leaves the old data alone and says nothing on screen; take it over in a vault of your own.
- Open the new version the way you opened the old one (the same file in the same place, or the same web address): a browser keeps the data of every address separately.

## Your data, your export

Choose **Vault** in the app and then **Export everything**, or open [{{base}}/export/]({{base}}/export/) in any browser, enter the app ID, your access ID and your passphrase, and download everything decrypted as a ZIP file. The files are not encrypted: store them carefully.

**Files you download from an app are not encrypted**, whatever they are: a CSV table, an attachment, a PDF, the export ZIP. Once a file is on your computer, it is protected only by what protects your computer.
