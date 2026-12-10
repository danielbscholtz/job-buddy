"""Read-only Gmail access for the job alert emails (LinkedIn, Glassdoor, Indeed).

Google OAuth with a "Desktop app" client and the gmail.readonly scope: the app
never sees the password. The token lives in the system keyring, never in a file
or in the repository. The searches only ask for the alert senders, so nothing
else in the mailbox is read.
"""
