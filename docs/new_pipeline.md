# Our new pipeline: allowed websites, blocked websites, more sources

Group 8, VIT Pune. Plan agreed on 30 November 2026. **This is what we will build next.** The "Where we are" table near
the end says what exists today.

![Our new pipeline](images/new_pipeline.png)

## The idea in four lines

1. If a company's website **allows** us to read it, we read it. Nothing else is needed.
2. If it **blocks** us, we search for what **other websites** say about that company.
3. We always show **where each piece of information came from**, and a person checks it.
4. When we want to grow, one button **finds new websites** for us to add.

---

## A. Allowed website (our original pipeline)

Example: company **XYZ** lets us read its news pages.

1. **Ask permission.** Check the website's rules before reading.
2. **Read** its news pages, slowly (at least 3 seconds between requests).
3. **Take the facts:** company, date, technology, a short fact and the link. We never keep the article text, and
   personal details are removed.
4. **Clean:** remove repeats and merge different spellings of a company name.
5. **Filter:** keep only items that are about compressors, North America, from a trusted source and recent.
6. **Show** the result on the website.

No searching, no search credits.

---

## B. Blocked website

Example: company **ABC** does not let us read its website.

1. **We never open ABC's website.** No tricks, no archive copies.
2. **Search for ABC.** A search service (Firecrawl) gives us headlines and links about ABC. For companies listed in
   the US we also take their official government (SEC) filings, which is free.
3. **Search each important headline again** (up to 5) to find who else is telling the same story.
4. **Ask each of those websites for permission.**
   - It allows us: we read it.
   - It does not: we keep only its headline and link, marked "not opened".
5. **Run the same steps as in A** on the pages we could read: take the facts, clean, filter.
6. **Count copies once.** If two websites print the same press release, that is one source, not two.
7. **Show where it came from**, then **a person marks it Correct or Wrong.** Only the top 5 stories per blocked company.

### What the user sees (made-up example)

> **ABC buys XYZ Pumps**
> **ABC's website blocked us:** ABC link (not opened)
> **Information gathered from:** Site 1 link, Site 2 link
> **Facts:** two or three short facts taken from Site 1 and Site 2
> **Also reported by:** Site 3 (headline only, not read)
> **Check:** Correct / Wrong

### The three labels

| Label | Meaning |
|---|---|
| Read from another website | we read an allowed website that reports the story |
| Official filing | taken from a government filing |
| Headline only | nobody readable reports it yet; not a confirmed fact |

**Who gets this treatment:** only companies whose website refuses us. In our list today these are **Ingersoll Rand**
and **Sundyne**. If another company starts blocking us, it joins automatically.

---

## C. "Find more sources" button

For when we want more websites than we have.

1. You click **Find more sources**.
2. The search service looks for websites that are **not** in our list.
3. Our program checks which of them **allow** reading.
4. You see the **2 or 3 valid ones**.
5. You click **Add**. From the next run they are part of the normal pipeline (A, or B if one later blocks us).

Nothing is added without your click.

### Which websites we want

| Priority | Kind of website |
|---|---|
| 1 | Government and regulators |
| 2 | Competitors' own newsrooms |
| 3 | Compressor and plant trade magazines |
| 4 | Established business news and press-release services |
| 5 | Distributors and partners, only for a deal or a product |

**We drop:** social media, forums, job and shopping sites, sellers of "market size" reports, automatic stock-news
pages, copy-paste blogs and encyclopedias.

---

## Rules we never break

- A website that refuses us is **never opened**, and pressing Confirm or Add never changes that.
- A website that shows **no terms page** gives headline and link only.
- **LinkedIn** is never opened (its rules forbid automated reading). If a search shows a company's LinkedIn post, we use
  only the headline as a hint to search other websites.
- We store **short facts and links**, never full articles, and no personal data.
- Nothing is stored on a laptop; everything goes to Databricks.
- Every piece of information shows its source.

---

## Search credits (Firecrawl)

The free plan gives **1,000 credits every month** with no card; one search of 10 results costs 2 credits
([pricing](https://www.firecrawl.dev/pricing), checked 30 November 2026). Reading pages is done by our own program and
costs nothing. Search results are **saved and reused**, and the screen shows the cost before you click.

| What you do | Credits (at most) |
|---|---|
| Normal run | 0 |
| Open saved results | 0 |
| Search one blocked company (3 searches + 5 headline searches) | 16 |
| Search both blocked companies | 32 |
| Find more sources (5 searches) | 10 |

That is about 30 full blocked-company searches a month for free.

---

## Where we are

| Part | Today |
|---|---|
| A. Allowed website pipeline | built and working |
| Website (Overview, Search, Facts, Sources, Filters, Report, Companies) | built |
| Official government filings | built, tried once, pushed to GitHub |
| B. Blocked-website pipeline (search, headline follow-up, source labels, review file) | built and tested offline; not yet run live (waiting for the Firecrawl key) |
| Labelling page for the fact brain | built; 300 real sentences loaded |
| Fact brain (model-assisted selection) | in progress (Sachi) |
| Website screens for B (Blocked) | in progress (Parth) |
| C. Find more sources button | in progress (Ragini) |
| Firecrawl key | to be added to `.env` (never share it in chat or on GitHub) |

## Next steps

1. Add the Firecrawl key.
2. Run one small test search for Ingersoll Rand and look at the real results.
3. Build B, then C, with their screens on our website.
4. Plan the **brain layer** (the part that rejects meaningless facts and keeps proper ones). It will be planned
   together while the key is being set up, and is not part of this document yet.

## Still to check

- Firecrawl's rules about saving and showing search results.
- How good the search results really are; nothing has been tested yet.
- Quincy Compressor belongs to Atlas Copco, so it should not be counted as a competitor.
