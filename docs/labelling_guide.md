# Labelling guide for fact sentences

Read this before you label in `tools/label/index.html`. It takes five minutes. Every example below is a real sentence from our runs (the pool ids are in brackets), except where it says otherwise.

## What a good fact is

A sentence is good when all of these hold:

1. It is a complete sentence.
2. It says who did what. A named company, product or organisation does something.
3. It has a concrete detail: a number, a date, a name or a place.
4. It makes sense on its own, without the sentence before it.
5. It reports news, something that happened or will happen, rather than explaining or selling.

Two good examples:

- "Kaeser Compressors launched its redesigned DSG series of oil-free, rotary screw air compressors from 125 to 250 horsepower (hp)." [r_0289]
- "Burckhardt Compression has secured two orders for the Boaventura Energy Complex, a major Petrobras project in Brazil, for the supply of six..." [r_0082]

Whether the claim is true is not the question. A company boasting about its own new plant is still good if the sentence is concrete. "Fact or claim" is a separate label and you set it separately.

## The eight reasons a sentence is bad

Pick the one reason that fits best. If two fit, pick the one higher in this list.

| Code | Meaning | Real examples |
|---|---|---|
| `page_text` | navigation, legal, cookie, contact or link text | "For more information, visit https://www.zeks.com." [r_0113]; "For more information, visit https://cascadeenergy.com." [r_0293] |
| `question` | a question, including headline questions | "What Is a Heatless Desiccant Air Dryer?" [r_0015]; "How Long Do Oilless Compressors Last?" [r_0068] |
| `cut_off` | incomplete or garbled: ends mid-thought, half a quote, a heading, a `<PERSON>` left by the scrubber, markup | "The P300 AC joins the recently introduced Polaris P750 as part of" [r_0059]; "Benefits of Blower Purge Desiccant Dryers" [r_0025] |
| `how_to_advice` | tips, teasers, "learn how", talking to the reader | "Explore the role modern compressor controls can play in supporting efficient, reliable compressed air operations." [r_0013]; "You can place a master pressure regulator right after the air receiver tank..." [r_0031] |
| `advertising` | slogans and sales language with nothing that happened | "Exotic Automation offers a comprehensive portfolio of solutions, including custom hoses and fittings..." [r_0101]; "Supported by over 80 respected brands, its products and services excel in the most complex and harsh conditions." [r_0077] |
| `vague_reference` | starts with These, It, They, He, This and so on, and needs the sentence before it | "These 125, 150, 175, 200 and 250 hp models are available air- and water-cooled..." [r_0037]; "It also added a dedicated training center on-site for customers, partners and service technicians." [r_0224] |
| `off_topic` | not about compressors, air treatment or the companies we track | "Since the advent of nuclear weapons, a smaller percent of people have died in military conflicts than any time in recorded history." [r_0193]; "Selected students will participate in two research experiences: one at an Energy Department National Laboratory and another in private industry." [r_0134] |
| `no_detail` | a general statement with nothing concrete in it | "Pipe layout matters just as much." [r_0011]; "Compressor fluid does much more than lubricate." [r_0137] |

## Five tricky cases and how to rule

1. A press-release claim that is concrete is good. "Hitachi Global Air Power, an industry leader in innovative compressed air solutions, has received the Caught YOU Doing Something Good award" [r_0072] has sales words in it, but it reports a dated award. Label it good. Sales words only make a sentence `advertising` when nothing happened.

2. A question is bad even when the article answers it in the next sentence. "Is a Rotary Screw Compressor Better for Auto Body Shops?" [r_0127] is `question`, full stop. The answer sentence is judged on its own; "For most auto body shops, a rotary screw compressor is the better choice..." [r_0211] is advice, so it is `how_to_advice`.

3. "The company..." with no company named in the sentence is `vague_reference`. "The company has delivered more than 5,000 systems that let customers make their own nitrogen from compressed air." [r_0146] has a good number, but you cannot tell whose systems they are from the sentence alone. The same goes for "The orders mark an important milestone..." [r_0155].

4. "You" inside a quote is not advice. If a named person or company is quoted and the quote says "you", judge the sentence as a whole. The rule for `how_to_advice` is about the page talking to the reader, not about the word.

5. A sentence with a `<PERSON>` placeholder is `cut_off`, even when the rest is good news, for example "The Board of Directors has appointed <PERSON> as President Systems Division..." [r_0213]. We cannot show a fact with a hole in it. This is a team rule from parent4.md; if the scrubber is changed later, this ruling changes with it.

## Quick checks while labelling

- Read the sentence alone. Cover the article title. If you need the title to know who it is about, it is `vague_reference`.
- If you would not paste it into a weekly news summary for a manager, it is probably bad. Then find the reason.
- When unsure between good and bad, choose bad and add a note. A missed fact costs less than a junk fact on the page.
- Decide from the sentence, not from what the rules or the model said about it.

The made-up training examples in `data/brain/synthetic.json` follow these same rulings, with invented company names.
