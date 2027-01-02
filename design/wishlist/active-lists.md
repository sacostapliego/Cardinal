# Active and inactive lists

January 2027. Many lists never get a due date, so claimed items and friends' lists without one were
treated as inactive even when people were using them. Each page also had its own rule. There is now one.

| List | Result |
|---|---|
| Date is today or later | Active |
| Date has passed | Inactive |
| No date, activity in the last 90 days | Active |
| No date, quiet for longer | Inactive |

A claimed item is active for as long as its list is. The rule is `isListActive` in
`desktop/src/utils/wishlistUtils.ts`, and covers Home, Lists, Items Claimed and the desktop sidebar.

## What counts as activity
- Creating or editing the list.
- Adding or editing an item on it.
- Claiming an item, **but never in what the owner is sent**. Claims do not show on the owner's side
  (see [visibility-modes.md](visibility-modes.md)), and a quiet list turning active would give one away.
  This holds for open lists too.

Pledges toward a contribution item do not count. The API works it out in
`backend/services/list_activity.py` and sends `last_activity_at`. It needs no new columns, but relies on
migration `007_claims_keep_updated_at`, which stops a claim from changing an item's edited date.

## On Home
- Friends' lists and claimed items with no date now appear, after the dated ones.
- Claimed items only move above the lists when one of them is due soon.
- Up Next, the calendar and the bell still need a date.
