# Writing fiction in English

Use this guide for English manuscripts, including originals based on a non-English premise. Keep the shared approval, continuity, chapter and delivery rules. Use the English conventions here wherever another guide gives Chinese examples, market categories or length units.

## Language and readership

- Answer the author in their chosen language. For “用中文跟我讨论，小说用英文写”, keep the conversation in Chinese and write English titles, dialogue, narration and chapter headings. Write creative plans in English unless the author requests otherwise. Preserve the original premise in `novel.idea` and keep any working translation separate.
- When a user asks for a sample, write a scene directly. For an existing English manuscript, recover its spelling, punctuation, narrator, tense and voice before extending it. A request to translate a passage does not authorize changing an entire book.
- For a new English book, interpret the onboarding choices as readership (for example adult, young adult or middle grade), release form (standalone, series or serial), and the main reading experience. Ask only about unresolved choices. Keep the five-seed and two-preview routes. Pitch in terms of a character, a difficult choice and its cost. Do not assume a Chinese web-serial market or a cliffhanger quota.
- In a standalone book, use internal parts or acts for volume planning. Preserve the user's intended book count. A chapter can end with a choice, a change in a relationship or a discovery. A quiet ending can carry momentum.

## Brief and chapter contract

Record manuscript language, audience, release form, viewpoint and distance, narrative tense, spelling convention, dialogue punctuation and word budget in `novel-brief.md`. Respect a supplied style sheet. Otherwise follow the sample or target readership. When the choice is delegated and no evidence points elsewhere, use contemporary US English and record that choice. Keep British, Australian and other varieties when requested. Preserve character-specific speech and proper names across conventions.

Use `## Mainline Anchors` exactly once in both the story bible and current volume skeleton. Keep later revelations outside this section until the viewpoint character can know them. For tentative milestones use `> Status: Pending confirmation`. Update that marker on actual confirmation or delegation. Keep stable IDs, paths, state keys and machine-readable ledger headers unchanged.

Plan scenes in words. A request for “around 80,000 words” is a planning goal. For 40 chapters this gives an average of 2,000 words, with room for scenes of different weight. Reserve a hard minimum for explicit commitments such as “at least 80,000 words”. Never convert Chinese character bands into word targets.

## Draft directly in English

1. Start in a particular person's experience. Choose details the narrator would notice and words they would use. Keep a close viewpoint inside what the character can perceive, infer or remember. Mark deliberate changes in time or viewpoint clearly.
2. Give each speaker an immediate purpose. Use contractions, interruptions, omissions and forms of address appropriate to the relationship and setting. Start a new paragraph when the speaker changes. Use unobtrusive tags when attribution is needed. Distinguish a speech tag from an action beat, as in “Keep it,” she said. Compare “Keep it.” She pushed the envelope back.
3. Let concrete choices carry the turn. A Chinese source may omit the subject or encode rank in a form of address. Resolve who acted, what shifted and how the relationship sounds in English. Preserve culturally significant names and titles consistently. Avoid translating idioms word for word.
4. Read the ending against the next chapter's opening. Track who has each object, what each person knows and which promise still matters. Keep the emotional consequence even when changing the sentence rhythm.

## Revision and evidence

Use the existing `humanization_revision` step and `draft-humanized.md` path. Read the scene aloud for rhythm, then revise only where the prose obscures action, voice or feeling. Check tense drift, accidental viewpoint shifts, unclear pronouns, dialogue punctuation, repetitive sentence openings, literal translations, redundant emotion labels and inconsistent spelling. Keep deliberate fragments, dialect, irony and repetition. Preserve facts and successful lines. Never use a detector score as an acceptance test.

For example, in a scene where a sister has packed to leave, “He felt a sense of sadness as he looked at the boxes” gives the reader little to notice. If the scene establishes that he helped her pack, “He'd labelled every box except the one by the door” can show his reluctance. Only introduce the box or his involvement when supported by the scene. In a review, identify the passage, its effect and the smallest useful change.

## Saving and delivery

- Start a new managed book with `novelctl.py init <workspace> --title "Last Crossing" --language en`. Keep the original premise with `--idea`. Add `--mode auto` only for delegated work. Continue through the normal opening choices and approval steps.
- Use `set-ending <workspace> --chapter N --min-body-words W` for an explicit minimum. Check `status <workspace> --measure-length` for `body_words`, `chapter_body_words` and `remaining_body_words`. Only reviewed, committed chapter bodies count.
- The local counter excludes Markdown heading lines and HTML comments. Contractions, hyphenated compounds and numbers such as 1,500 count once. Em dashes separate words. Accented Latin names count. Different word processors may split tokens differently. Keep editorial notes, links and metadata outside the prose.
- Put an optional chapter title on a single first line such as `# Chapter 1 — The Crossing`. With no title the exporter supplies `Chapter 1`. Review the ending and verify the exact manuscript version with `finish-book` as in [chapter production](chapter-production.md). Report the final chapter count, accepted word count and TXT path.
