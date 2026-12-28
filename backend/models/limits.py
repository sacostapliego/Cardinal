"""
The longest text each kind of field accepts. Generous on purpose: they are there to
stop the database being used as free storage, not to shape what people write.
"""

ITEM_NAME = 500          # shop page titles get long
TITLE = 200
DESCRIPTION = 5000
URL = 4096               # shop links carry a lot of tracking
PERSON_NAME = 100
USERNAME = 50
SIZE = 50
SHORT = 100              # colors, icon names and other picked values
SEARCH = 100
