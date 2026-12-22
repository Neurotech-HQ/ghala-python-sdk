"""GHALA_KEY=ghala_test_... python examples/pagination.py"""

from ghala import Ghala

ghala = Ghala()

# Every failed message, across pages, one request per page.
for message in ghala.messages.each(status="failed"):
    print(message.id, message.phone, message.error)

# Or step page by page.
page = ghala.contacts.list(limit=50)
print(len(page))
while page.has_next_page():
    page = page.next_page()
    print(len(page))
