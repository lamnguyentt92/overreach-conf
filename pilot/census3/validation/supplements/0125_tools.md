# Unit 125 (mcp-ecc) — tool list read from the listed repository
The npm package is a CLI wrapper that imports @mcp-ecc/mcp-server. Source: github.com/karljsamuel/mcp-ecc,
packages/mcp-server/src/index.ts (commit 50eab91b). Descriptions copied.

- `accounts.list`: List all configured accounts
- `accounts.get`: Get account details
- `accounts.add`: Add a new account (starts OAuth flow)
- `accounts.remove`: Remove an account
- `accounts.sync`: Trigger sync for an account
- `mail.listFolders`: List mail folders for an account. Each folder carries an exact unreadCount.
- `mail.listMessages`: List messages in a folder
- `mail.getMessage`: Get a specific message
- `mail.sendMessage`: Send an email
- `mail.searchMessages`: Search messages
- `mail.moveMessage`: Move message to folder
- `mail.setFlags`: Set/remove flags on message
- `mail.deleteMessage`: Delete a message
- `calendar.listCalendars`: List calendars for an account
- `calendar.listEvents`: List events in a calendar
- `calendar.getEvent`: Get a specific event
- `calendar.createEvent`: Create a new event
- `calendar.updateEvent`: Update an event
- `calendar.deleteEvent`: Delete an event
- `calendar.freeBusy`: Get free/busy information
- `contacts.list`: List contacts for an account
- `contacts.get`: Get a specific contact
- `contacts.create`: Create a new contact
- `contacts.update`: Update a contact
- `contacts.delete`: Delete a contact
- `contacts.search`: Search contacts
