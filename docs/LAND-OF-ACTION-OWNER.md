# Guide for Land of Action's owner

The tracker follows your bills through the New Mexico Legislature. It checks three times a day, at 6:00 AM, 11:30 AM and 7:00 PM, and
makes two things in Ghost:

- **The bulletin**: an email to subscribers, listing only the bills that need action. It is never shown on the website.
- **The master list page**: one page on the website, `landofaction.org/state-legislation/`, with every bill on your list.

You decide which bills are followed and what is said about them. The tracker adds the facts: where each bill is, hearings, whom to
call, sponsors and news. It never writes your positions or reasons.

## Before January 4, 2027

1. [ ] **Give the Mac's owner your email address.** After each update you get the bulletin, the page and a list of anything missing.
2. [ ] **Fill in the bill list** (below) and send it to the Mac's owner. Until it has at least one bill, nothing is made and you get
       no email.
3. [ ] **Look at the master list page in Ghost.** Leave it as a draft for now. You may add a photo, text or buttons above or below
       the tracker's block. Do not change the page's address.
4. [ ] **Check that you can sign in to Ghost** and see the newsletter "Action items - NM Legislative Session 2027".

### The bill list

A spreadsheet with one row per bill, saved as **CSV UTF-8**. Keep the column names in the first row exactly as they are.

| Column | What to write |
|---|---|
| `bill` | **Required.** The bill's number: `HB99` |
| `recommendation` | **Required.** `support` or `oppose` |
| `short_title` | A plain name. If empty, the official title is used |
| `what_it_does` | One or two plain sentences |
| `why` | Your reasons, one per line |
| `talking_points` | What a caller can say, one per line |
| `links` | News or analysis, one per line: `Headline (2027-01-29) https://...` |
| `news_words` | Words that mark a headline as being about this bill, one set per line: `road bond` |

Inside a cell, you can put `|` between items instead of starting new lines. Bill numbers appear once bills are filed, from
January 4. If something is left empty, the bulletin says `[Editors: ... needed]` in its place, so fill it in before you publish.

## From January 4

### The first few days: you check, then publish

**The bulletin, each morning.** A second one comes at midday only if something readers must act on has changed. None comes in the
evening.

1. [ ] Open the email from the tracker. When its subject starts `To approve in Ghost`, follow the link to the draft.
2. [ ] Read it. Check the date, the number of bills, and one hearing against the Legislature's website. Look for `[Editors:`.
3. [ ] Choose **Publish**, then the newsletter **Action items - NM Legislative Session 2027**. Ghost may start on another one.
4. [ ] Choose **Email only**. "Publish and email" would also put it on the website.
5. [ ] Check that the recipients are all the newsletter's subscribers, then send.

Be prompt in the morning. Some committees stop taking sign-ups at 8:00 AM, others at 12:30 PM.

**The master list page.**

1. [ ] Open the page in Ghost and preview it, on a computer and a phone. While it is a draft, the tracker updates it and nobody else
       sees it.
2. [ ] When it looks right, publish it, once. **From then on every update changes the public page at once, with no check first.**

### After that: automatic

- [ ] When you are content with the bulletins, tell the Mac's owner to switch to automatic sending. They then go to subscribers
      without waiting for you.
- [ ] Keep reading the email after each update. Its subject says what happened:

| Subject starts | Meaning |
|---|---|
| `To approve in Ghost` | A draft is waiting for you |
| `Sent to subscribers` | It has gone out |
| `No newsletter` | None was due this time. The page is still updated |
| `Newsletter problem` | Something failed. The Mac's owner is told too |

### Changing the list

Send the Mac's owner a new copy of the whole list whenever a bill, position or reason changes. Do this when the email lists something
missing. Changes typed into the tracker's block in Ghost are lost at the next update.

### If something is wrong

- **In a bulletin already sent:** correct the post in Ghost. That fixes the copy people open in a browser, not the emails. If it
  matters, such as a wrong room or time, also send a short correction, as Email only, to the same newsletter.
- **In a fact, such as a hearing:** the Legislature's website is right. Tell the Mac's owner.
- **"Could not be read" in the email or bulletin:** the tracker could not check that source. It does not mean there is no hearing or
  no news. Check by hand if it matters that day.
