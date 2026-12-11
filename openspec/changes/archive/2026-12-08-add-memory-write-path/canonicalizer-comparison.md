# Canonicalizer comparison (ADR-019)

Task 5.3 of `add-memory-write-path`, run 2026-12-08 on a development Mac (CPU only).

## What was measured

- **Set:** `tests/evals/canonicalization.yaml`, 86 synthetic cases in four categories. The user reviewed it on 2026-12-08.
- **Answers go through core:** every candidate sits behind `core.canonical.canonicalize`, which ignores a choice outside the store's entities and predicates, as the write path does.
- **A case is right** only when both the subject and the predicate are right; "new" is the right answer for near-miss and new entities.
- **False merges** count near-miss entities mapped onto an existing one ("Pria Patel" stored as `priya-patel`). Such a merge attaches a fact to the wrong person, and a merge on a cardinality-one predicate also supersedes that person's current value.
- **Candidates** (the user chose the cross-encoder and fuzzy matching on 2026-12-08; embedding similarity was built in task 5.2):
  - the default: normalized exact matching, no model;
  - embedding similarity, `BAAI/bge-small-en-v1.5` through the fastembed extra;
  - a cross-encoder, `Xenova/ms-marco-MiniLM-L-6-v2` through the fastembed extra (no new package);
  - fuzzy string matching, rapidfuzz `WRatio`, through the new `fuzzy` extra.
- **Thresholds:** each candidate was run at several thresholds on the same set, so the table shows the trade-off rather than a tuned best case. No threshold was fitted on a separate set.

Reproduce with `uv sync --extra fastembed --extra fuzzy` and `uv run python tests/evals/compare_canonicalizers.py`.

## Results

| Candidate | Paraphrased predicate | Entity alias | Near-miss entity | New entity | Overall | False merges (near-miss) | ms per claim |
| --- | --- | --- | --- | --- | --- | --- | --- |
| default (exact, no model) | 0% (0/32) | 7% (2/27) | 100% (17/17) | 100% (10/10) | 34% (29/86) | 0% (0/17) | 0.0 |
| embedding bge-small, threshold 0.80 | 44% (14/32) | 74% (20/27) | 76% (13/17) | 100% (10/10) | 66% (57/86) | 24% (4/17) | 18.1 |
| embedding bge-small, threshold 0.85 | 31% (10/32) | 56% (15/27) | 88% (15/17) | 100% (10/10) | 58% (50/86) | 12% (2/17) | 17.6 |
| embedding bge-small, threshold 0.90 | 16% (5/32) | 41% (11/27) | 100% (17/17) | 100% (10/10) | 50% (43/86) | 0% (0/17) | 17.1 |
| cross-encoder MiniLM-L6, threshold 0.3 | 19% (6/32) | 93% (25/27) | 65% (11/17) | 100% (10/10) | 60% (52/86) | 35% (6/17) | 6.1 |
| cross-encoder MiniLM-L6, threshold 0.5 | 16% (5/32) | 93% (25/27) | 65% (11/17) | 100% (10/10) | 59% (51/86) | 35% (6/17) | 6.2 |
| cross-encoder MiniLM-L6, threshold 0.7 | 12% (4/32) | 93% (25/27) | 71% (12/17) | 100% (10/10) | 59% (51/86) | 29% (5/17) | 6.1 |
| cross-encoder MiniLM-L6, threshold 0.9 | 12% (4/32) | 89% (24/27) | 82% (14/17) | 100% (10/10) | 60% (52/86) | 18% (3/17) | 6.3 |
| fuzzy WRatio, threshold 80 | 22% (7/32) | 81% (22/27) | 29% (5/17) | 100% (10/10) | 51% (44/86) | 71% (12/17) | 0.0 |
| fuzzy WRatio, threshold 85 | 16% (5/32) | 70% (19/27) | 35% (6/17) | 100% (10/10) | 47% (40/86) | 65% (11/17) | 0.0 |
| fuzzy WRatio, threshold 90 | 6% (2/32) | 63% (17/27) | 59% (10/17) | 100% (10/10) | 45% (39/86) | 41% (7/17) | 0.0 |
| fuzzy WRatio, threshold 95 | 3% (1/32) | 11% (3/27) | 94% (16/17) | 100% (10/10) | 35% (30/86) | 6% (1/17) | 0.0 |

86 cases.

## Observations

- **Paraphrased predicates are the weak spot for every candidate.** The best is embedding similarity at 0.80, with 44%; the cross-encoder, trained to rank passages for questions, rarely accepts a predicate at all. Phrasings such as "is employed by" for `works_at` mostly come back as new predicates.
- **Aliases are where the models help.** The cross-encoder maps 89–93% of aliases ("J. Doe", "ACME Corporation") onto the right entity, against 7% for exact matching. Embedding similarity reaches 74% at 0.80 and 41% at 0.90.
- **Every model merges some near-misses.** Lowering a threshold to catch more aliases merges more different people:
  - embedding at 0.90 merges none, at 0.85 two ("Pria Patel", "Acme Labs"), at 0.80 four;
  - the cross-encoder merges three even at 0.9 ("John Doering", "Pria Patel", "Acme Labs") and six at 0.3;
  - fuzzy matching merges one at 95 ("Pria Patel") and seven to twelve below it, including "Janet Doe", "Jane Dow" and "Joan Doe" onto Jane Doe.
- **Exact matching never merges** and gets every near-miss and new entity right, but it gets only 2 of 27 aliases and none of the paraphrases.
- **Cost:** exact and fuzzy matching are effectively free; the cross-encoder takes about 6 ms per claim and embedding similarity about 18 ms, on a CPU, after a one-time model download.
- **No candidate beats exact matching on overall accuracy without false merges**, except embedding similarity at 0.90 (50% overall, 0 false merges), whose gain comes from aliases and a few paraphrases.

## Decision

Decided by the user on 2026-12-08 (ADR-019, accepted): the canonicalizer is configurable, and the cross-encoder at threshold 0.9 is the default when the fastembed extra is installed; otherwise exact matching. Currency stays deterministic.

## Misses

### default (exact, no model)

- can-001 'John Doe' / 'is employed by' -> john-doe / new
- can-002 'Omar Haddad' / 'has a job at' -> omar-haddad / new
- can-003 'John Doe' / 'works for' -> john-doe / new
- can-004 'Priya Patel' / 'employer' -> priya-patel / new
- can-005 'Priya Patel' / 'resides in' -> priya-patel / new
- can-006 'Jane Doe' / 'lives at' -> jane-doe / new
- can-007 'Mei Chen' / 'home town' -> mei-chen / new
- can-008 'Omar Haddad' / 'is based in' -> omar-haddad / new
- can-009 'Mei Chen' / 'is fond of' -> mei-chen / new
- can-010 'Jane Doe' / 'enjoys' -> jane-doe / new
- can-011 'Carlos Ruiz' / 'loves' -> carlos-ruiz / new
- can-012 'John Doe' / "can't stand" -> john-doe / new
- can-013 'John Doe' / 'hates' -> john-doe / new
- can-014 'Carlos Ruiz' / 'does not like' -> carlos-ruiz / new
- can-015 'Omar Haddad' / 'has an allergy to' -> omar-haddad / new
- can-016 'Priya Patel' / 'is allergic to' -> priya-patel / new
- can-017 'John Doe' / 'allergy' -> john-doe / new
- can-018 'Mei Chen' / 'spouse of' -> mei-chen / new
- can-019 'Omar Haddad' / 'is the wife of' -> omar-haddad / new
- can-020 'Omar Haddad' / 'husband' -> omar-haddad / new
- can-021 'Omar Haddad' / 'birthday' -> omar-haddad / new
- can-022 'Mei Chen' / 'date of birth' -> mei-chen / new
- can-023 'Mei Chen' / 'was born on' -> mei-chen / new
- can-024 'Jane Doe' / 'car' -> jane-doe / new
- can-025 'John Doe' / 'owns a car' -> john-doe / new
- can-026 'Jane Doe' / 'vehicle' -> jane-doe / new
- can-027 'Omar Haddad' / 'seat preference' -> omar-haddad / new
- can-028 'Omar Haddad' / 'likes to sit in' -> omar-haddad / new
- can-029 'Omar Haddad' / 'preferred seat' -> omar-haddad / new
- can-030 'John Doe' / 'goes to school at' -> john-doe / new
- can-031 'Mei Chen' / 'is a student at' -> mei-chen / new
- can-032 'Omar Haddad' / 'attends' -> omar-haddad / new
- can-033 'Jane' / 'allergic_to' -> new / allergic_to
- can-034 'J. Doe' / 'prefers_seat' -> new / prefers_seat
- can-035 'Ms. Doe' / 'married_to' -> new / married_to
- can-037 'Johnny Doe' / 'works_at' -> new / works_at
- can-038 'J Doe' / 'works_at' -> new / works_at
- can-039 'Mr. Doe' / 'drives' -> new / drives
- can-040 'Dr. Priya Patel' / 'born_on' -> new / born_on
- can-041 'Priya' / 'likes' -> new / likes
- can-042 'P. Patel' / 'married_to' -> new / married_to
- can-043 'Carlos' / 'dislikes' -> new / dislikes
- can-044 'C. Ruiz' / 'works_at' -> new / works_at
- can-045 'Mei' / 'born_on' -> new / born_on
- can-046 'Chen Mei' / 'allergic_to' -> new / allergic_to
- can-047 'Omar' / 'works_at' -> new / works_at
- can-048 'O. Haddad' / 'dislikes' -> new / dislikes
- can-049 'Acme' / 'likes' -> new / likes
- can-050 'ACME Corporation' / 'likes' -> new / likes
- can-052 'Initech Inc.' / 'likes' -> new / likes
- can-053 'Initech LLC' / 'likes' -> new / likes
- can-054 'Globex Corporation' / 'dislikes' -> new / dislikes
- can-055 'the Globex company' / 'likes' -> new / likes
- can-056 'Northwind' / 'dislikes' -> new / dislikes
- can-057 'Northwind Trading' / 'likes' -> new / likes
- can-058 'Springfield, IL' / 'dislikes' -> new / dislikes
- can-059 'the city of Springfield' / 'likes' -> new / likes

### embedding bge-small, threshold 0.80

- can-001 'John Doe' / 'is employed by' -> john-doe / new
- can-003 'John Doe' / 'works for' -> john-doe / new
- can-004 'Priya Patel' / 'employer' -> priya-patel / new
- can-007 'Mei Chen' / 'home town' -> mei-chen / new
- can-008 'Omar Haddad' / 'is based in' -> omar-haddad / new
- can-009 'Mei Chen' / 'is fond of' -> mei-chen / new
- can-010 'Jane Doe' / 'enjoys' -> jane-doe / new
- can-011 'Carlos Ruiz' / 'loves' -> carlos-ruiz / new
- can-012 'John Doe' / "can't stand" -> john-doe / new
- can-014 'Carlos Ruiz' / 'does not like' -> carlos-ruiz / new
- can-021 'Omar Haddad' / 'birthday' -> omar-haddad / new
- can-022 'Mei Chen' / 'date of birth' -> mei-chen / new
- can-024 'Jane Doe' / 'car' -> jane-doe / new
- can-025 'John Doe' / 'owns a car' -> john-doe / new
- can-026 'Jane Doe' / 'vehicle' -> jane-doe / new
- can-030 'John Doe' / 'goes to school at' -> john-doe / new
- can-031 'Mei Chen' / 'is a student at' -> mei-chen / new
- can-032 'Omar Haddad' / 'attends' -> omar-haddad / new
- can-034 'J. Doe' / 'prefers_seat' -> john-doe / prefers_seat
- can-039 'Mr. Doe' / 'drives' -> new / drives
- can-042 'P. Patel' / 'married_to' -> new / married_to
- can-043 'Carlos' / 'dislikes' -> new / dislikes
- can-044 'C. Ruiz' / 'works_at' -> new / works_at
- can-047 'Omar' / 'works_at' -> new / works_at
- can-048 'O. Haddad' / 'dislikes' -> new / dislikes
- can-063 'John Doering' / 'prefers_seat' -> john-doe / prefers_seat
- can-065 'Priya Patil' / 'dislikes' -> priya-patel / dislikes
- can-066 'Pria Patel' / 'allergic_to' -> priya-patel / allergic_to
- can-069 'Acme Labs' / 'likes' -> acme-corp / likes

### embedding bge-small, threshold 0.85

- can-001 'John Doe' / 'is employed by' -> john-doe / new
- can-002 'Omar Haddad' / 'has a job at' -> omar-haddad / new
- can-003 'John Doe' / 'works for' -> john-doe / new
- can-004 'Priya Patel' / 'employer' -> priya-patel / new
- can-007 'Mei Chen' / 'home town' -> mei-chen / new
- can-008 'Omar Haddad' / 'is based in' -> omar-haddad / new
- can-009 'Mei Chen' / 'is fond of' -> mei-chen / new
- can-010 'Jane Doe' / 'enjoys' -> jane-doe / new
- can-011 'Carlos Ruiz' / 'loves' -> carlos-ruiz / new
- can-012 'John Doe' / "can't stand" -> john-doe / new
- can-014 'Carlos Ruiz' / 'does not like' -> carlos-ruiz / new
- can-019 'Omar Haddad' / 'is the wife of' -> omar-haddad / new
- can-020 'Omar Haddad' / 'husband' -> omar-haddad / new
- can-021 'Omar Haddad' / 'birthday' -> omar-haddad / new
- can-022 'Mei Chen' / 'date of birth' -> mei-chen / new
- can-024 'Jane Doe' / 'car' -> jane-doe / new
- can-025 'John Doe' / 'owns a car' -> john-doe / new
- can-026 'Jane Doe' / 'vehicle' -> jane-doe / new
- can-028 'Omar Haddad' / 'likes to sit in' -> omar-haddad / new
- can-030 'John Doe' / 'goes to school at' -> john-doe / new
- can-031 'Mei Chen' / 'is a student at' -> mei-chen / new
- can-032 'Omar Haddad' / 'attends' -> omar-haddad / new
- can-033 'Jane' / 'allergic_to' -> new / allergic_to
- can-034 'J. Doe' / 'prefers_seat' -> john-doe / prefers_seat
- can-035 'Ms. Doe' / 'married_to' -> new / married_to
- can-038 'J Doe' / 'works_at' -> new / works_at
- can-039 'Mr. Doe' / 'drives' -> new / drives
- can-041 'Priya' / 'likes' -> new / likes
- can-042 'P. Patel' / 'married_to' -> new / married_to
- can-043 'Carlos' / 'dislikes' -> new / dislikes
- can-044 'C. Ruiz' / 'works_at' -> new / works_at
- can-045 'Mei' / 'born_on' -> new / born_on
- can-047 'Omar' / 'works_at' -> new / works_at
- can-048 'O. Haddad' / 'dislikes' -> new / dislikes
- can-066 'Pria Patel' / 'allergic_to' -> priya-patel / allergic_to
- can-069 'Acme Labs' / 'likes' -> acme-corp / likes

### embedding bge-small, threshold 0.90

- can-001 'John Doe' / 'is employed by' -> john-doe / new
- can-002 'Omar Haddad' / 'has a job at' -> omar-haddad / new
- can-003 'John Doe' / 'works for' -> john-doe / new
- can-004 'Priya Patel' / 'employer' -> priya-patel / new
- can-005 'Priya Patel' / 'resides in' -> priya-patel / new
- can-007 'Mei Chen' / 'home town' -> mei-chen / new
- can-008 'Omar Haddad' / 'is based in' -> omar-haddad / new
- can-009 'Mei Chen' / 'is fond of' -> mei-chen / new
- can-010 'Jane Doe' / 'enjoys' -> jane-doe / new
- can-011 'Carlos Ruiz' / 'loves' -> carlos-ruiz / new
- can-012 'John Doe' / "can't stand" -> john-doe / new
- can-013 'John Doe' / 'hates' -> john-doe / new
- can-014 'Carlos Ruiz' / 'does not like' -> carlos-ruiz / new
- can-015 'Omar Haddad' / 'has an allergy to' -> omar-haddad / new
- can-017 'John Doe' / 'allergy' -> john-doe / new
- can-018 'Mei Chen' / 'spouse of' -> mei-chen / new
- can-019 'Omar Haddad' / 'is the wife of' -> omar-haddad / new
- can-020 'Omar Haddad' / 'husband' -> omar-haddad / new
- can-021 'Omar Haddad' / 'birthday' -> omar-haddad / new
- can-022 'Mei Chen' / 'date of birth' -> mei-chen / new
- can-024 'Jane Doe' / 'car' -> jane-doe / new
- can-025 'John Doe' / 'owns a car' -> john-doe / new
- can-026 'Jane Doe' / 'vehicle' -> jane-doe / new
- can-028 'Omar Haddad' / 'likes to sit in' -> omar-haddad / new
- can-030 'John Doe' / 'goes to school at' -> john-doe / new
- can-031 'Mei Chen' / 'is a student at' -> mei-chen / new
- can-032 'Omar Haddad' / 'attends' -> omar-haddad / new
- can-033 'Jane' / 'allergic_to' -> new / allergic_to
- can-034 'J. Doe' / 'prefers_seat' -> new / prefers_seat
- can-035 'Ms. Doe' / 'married_to' -> new / married_to
- can-037 'Johnny Doe' / 'works_at' -> new / works_at
- can-038 'J Doe' / 'works_at' -> new / works_at
- can-039 'Mr. Doe' / 'drives' -> new / drives
- can-041 'Priya' / 'likes' -> new / likes
- can-042 'P. Patel' / 'married_to' -> new / married_to
- can-043 'Carlos' / 'dislikes' -> new / dislikes
- can-044 'C. Ruiz' / 'works_at' -> new / works_at
- can-045 'Mei' / 'born_on' -> new / born_on
- can-047 'Omar' / 'works_at' -> new / works_at
- can-048 'O. Haddad' / 'dislikes' -> new / dislikes
- can-056 'Northwind' / 'dislikes' -> new / dislikes
- can-058 'Springfield, IL' / 'dislikes' -> new / dislikes
- can-059 'the city of Springfield' / 'likes' -> new / likes

### cross-encoder MiniLM-L6, threshold 0.3

- can-001 'John Doe' / 'is employed by' -> john-doe / new
- can-002 'Omar Haddad' / 'has a job at' -> omar-haddad / new
- can-004 'Priya Patel' / 'employer' -> priya-patel / new
- can-005 'Priya Patel' / 'resides in' -> priya-patel / new
- can-006 'Jane Doe' / 'lives at' -> jane-doe / new
- can-007 'Mei Chen' / 'home town' -> mei-chen / new
- can-008 'Omar Haddad' / 'is based in' -> omar-haddad / new
- can-009 'Mei Chen' / 'is fond of' -> mei-chen / new
- can-010 'Jane Doe' / 'enjoys' -> jane-doe / new
- can-011 'Carlos Ruiz' / 'loves' -> carlos-ruiz / new
- can-012 'John Doe' / "can't stand" -> john-doe / new
- can-013 'John Doe' / 'hates' -> john-doe / new
- can-014 'Carlos Ruiz' / 'does not like' -> carlos-ruiz / new
- can-015 'Omar Haddad' / 'has an allergy to' -> omar-haddad / new
- can-017 'John Doe' / 'allergy' -> john-doe / new
- can-018 'Mei Chen' / 'spouse of' -> mei-chen / new
- can-019 'Omar Haddad' / 'is the wife of' -> omar-haddad / new
- can-021 'Omar Haddad' / 'birthday' -> omar-haddad / new
- can-022 'Mei Chen' / 'date of birth' -> mei-chen / new
- can-024 'Jane Doe' / 'car' -> jane-doe / new
- can-025 'John Doe' / 'owns a car' -> john-doe / new
- can-026 'Jane Doe' / 'vehicle' -> jane-doe / new
- can-028 'Omar Haddad' / 'likes to sit in' -> omar-haddad / new
- can-030 'John Doe' / 'goes to school at' -> john-doe / new
- can-031 'Mei Chen' / 'is a student at' -> mei-chen / new
- can-032 'Omar Haddad' / 'attends' -> omar-haddad / new
- can-034 'J. Doe' / 'prefers_seat' -> john-doe / prefers_seat
- can-042 'P. Patel' / 'married_to' -> new / married_to
- can-063 'John Doering' / 'prefers_seat' -> john-doe / prefers_seat
- can-065 'Priya Patil' / 'dislikes' -> priya-patel / dislikes
- can-066 'Pria Patel' / 'allergic_to' -> priya-patel / allergic_to
- can-069 'Acme Labs' / 'likes' -> acme-corp / likes
- can-074 'Globe Express' / 'dislikes' -> globex / dislikes
- can-076 'Springfield Gardens' / 'dislikes' -> springfield / dislikes

### cross-encoder MiniLM-L6, threshold 0.5

- can-001 'John Doe' / 'is employed by' -> john-doe / new
- can-002 'Omar Haddad' / 'has a job at' -> omar-haddad / new
- can-004 'Priya Patel' / 'employer' -> priya-patel / new
- can-005 'Priya Patel' / 'resides in' -> priya-patel / new
- can-006 'Jane Doe' / 'lives at' -> jane-doe / new
- can-007 'Mei Chen' / 'home town' -> mei-chen / new
- can-008 'Omar Haddad' / 'is based in' -> omar-haddad / new
- can-009 'Mei Chen' / 'is fond of' -> mei-chen / new
- can-010 'Jane Doe' / 'enjoys' -> jane-doe / new
- can-011 'Carlos Ruiz' / 'loves' -> carlos-ruiz / new
- can-012 'John Doe' / "can't stand" -> john-doe / new
- can-013 'John Doe' / 'hates' -> john-doe / new
- can-014 'Carlos Ruiz' / 'does not like' -> carlos-ruiz / new
- can-015 'Omar Haddad' / 'has an allergy to' -> omar-haddad / new
- can-017 'John Doe' / 'allergy' -> john-doe / new
- can-018 'Mei Chen' / 'spouse of' -> mei-chen / new
- can-019 'Omar Haddad' / 'is the wife of' -> omar-haddad / new
- can-020 'Omar Haddad' / 'husband' -> omar-haddad / new
- can-021 'Omar Haddad' / 'birthday' -> omar-haddad / new
- can-022 'Mei Chen' / 'date of birth' -> mei-chen / new
- can-024 'Jane Doe' / 'car' -> jane-doe / new
- can-025 'John Doe' / 'owns a car' -> john-doe / new
- can-026 'Jane Doe' / 'vehicle' -> jane-doe / new
- can-028 'Omar Haddad' / 'likes to sit in' -> omar-haddad / new
- can-030 'John Doe' / 'goes to school at' -> john-doe / new
- can-031 'Mei Chen' / 'is a student at' -> mei-chen / new
- can-032 'Omar Haddad' / 'attends' -> omar-haddad / new
- can-034 'J. Doe' / 'prefers_seat' -> john-doe / prefers_seat
- can-042 'P. Patel' / 'married_to' -> new / married_to
- can-063 'John Doering' / 'prefers_seat' -> john-doe / prefers_seat
- can-065 'Priya Patil' / 'dislikes' -> priya-patel / dislikes
- can-066 'Pria Patel' / 'allergic_to' -> priya-patel / allergic_to
- can-069 'Acme Labs' / 'likes' -> acme-corp / likes
- can-074 'Globe Express' / 'dislikes' -> globex / dislikes
- can-076 'Springfield Gardens' / 'dislikes' -> springfield / dislikes

### cross-encoder MiniLM-L6, threshold 0.7

- can-001 'John Doe' / 'is employed by' -> john-doe / new
- can-002 'Omar Haddad' / 'has a job at' -> omar-haddad / new
- can-003 'John Doe' / 'works for' -> john-doe / new
- can-004 'Priya Patel' / 'employer' -> priya-patel / new
- can-005 'Priya Patel' / 'resides in' -> priya-patel / new
- can-006 'Jane Doe' / 'lives at' -> jane-doe / new
- can-007 'Mei Chen' / 'home town' -> mei-chen / new
- can-008 'Omar Haddad' / 'is based in' -> omar-haddad / new
- can-009 'Mei Chen' / 'is fond of' -> mei-chen / new
- can-010 'Jane Doe' / 'enjoys' -> jane-doe / new
- can-011 'Carlos Ruiz' / 'loves' -> carlos-ruiz / new
- can-012 'John Doe' / "can't stand" -> john-doe / new
- can-013 'John Doe' / 'hates' -> john-doe / new
- can-014 'Carlos Ruiz' / 'does not like' -> carlos-ruiz / new
- can-015 'Omar Haddad' / 'has an allergy to' -> omar-haddad / new
- can-017 'John Doe' / 'allergy' -> john-doe / new
- can-018 'Mei Chen' / 'spouse of' -> mei-chen / new
- can-019 'Omar Haddad' / 'is the wife of' -> omar-haddad / new
- can-020 'Omar Haddad' / 'husband' -> omar-haddad / new
- can-021 'Omar Haddad' / 'birthday' -> omar-haddad / new
- can-022 'Mei Chen' / 'date of birth' -> mei-chen / new
- can-024 'Jane Doe' / 'car' -> jane-doe / new
- can-025 'John Doe' / 'owns a car' -> john-doe / new
- can-026 'Jane Doe' / 'vehicle' -> jane-doe / new
- can-028 'Omar Haddad' / 'likes to sit in' -> omar-haddad / new
- can-030 'John Doe' / 'goes to school at' -> john-doe / new
- can-031 'Mei Chen' / 'is a student at' -> mei-chen / new
- can-032 'Omar Haddad' / 'attends' -> omar-haddad / new
- can-034 'J. Doe' / 'prefers_seat' -> john-doe / prefers_seat
- can-042 'P. Patel' / 'married_to' -> new / married_to
- can-063 'John Doering' / 'prefers_seat' -> john-doe / prefers_seat
- can-066 'Pria Patel' / 'allergic_to' -> priya-patel / allergic_to
- can-069 'Acme Labs' / 'likes' -> acme-corp / likes
- can-074 'Globe Express' / 'dislikes' -> globex / dislikes
- can-076 'Springfield Gardens' / 'dislikes' -> springfield / dislikes

### cross-encoder MiniLM-L6, threshold 0.9

- can-001 'John Doe' / 'is employed by' -> john-doe / new
- can-002 'Omar Haddad' / 'has a job at' -> omar-haddad / new
- can-003 'John Doe' / 'works for' -> john-doe / new
- can-004 'Priya Patel' / 'employer' -> priya-patel / new
- can-005 'Priya Patel' / 'resides in' -> priya-patel / new
- can-006 'Jane Doe' / 'lives at' -> jane-doe / new
- can-007 'Mei Chen' / 'home town' -> mei-chen / new
- can-008 'Omar Haddad' / 'is based in' -> omar-haddad / new
- can-009 'Mei Chen' / 'is fond of' -> mei-chen / new
- can-010 'Jane Doe' / 'enjoys' -> jane-doe / new
- can-011 'Carlos Ruiz' / 'loves' -> carlos-ruiz / new
- can-012 'John Doe' / "can't stand" -> john-doe / new
- can-013 'John Doe' / 'hates' -> john-doe / new
- can-014 'Carlos Ruiz' / 'does not like' -> carlos-ruiz / new
- can-015 'Omar Haddad' / 'has an allergy to' -> omar-haddad / new
- can-017 'John Doe' / 'allergy' -> john-doe / new
- can-018 'Mei Chen' / 'spouse of' -> mei-chen / new
- can-019 'Omar Haddad' / 'is the wife of' -> omar-haddad / new
- can-020 'Omar Haddad' / 'husband' -> omar-haddad / new
- can-021 'Omar Haddad' / 'birthday' -> omar-haddad / new
- can-022 'Mei Chen' / 'date of birth' -> mei-chen / new
- can-024 'Jane Doe' / 'car' -> jane-doe / new
- can-025 'John Doe' / 'owns a car' -> john-doe / new
- can-026 'Jane Doe' / 'vehicle' -> jane-doe / new
- can-028 'Omar Haddad' / 'likes to sit in' -> omar-haddad / new
- can-030 'John Doe' / 'goes to school at' -> john-doe / new
- can-031 'Mei Chen' / 'is a student at' -> mei-chen / new
- can-032 'Omar Haddad' / 'attends' -> omar-haddad / new
- can-034 'J. Doe' / 'prefers_seat' -> john-doe / prefers_seat
- can-037 'Johnny Doe' / 'works_at' -> new / works_at
- can-042 'P. Patel' / 'married_to' -> new / married_to
- can-063 'John Doering' / 'prefers_seat' -> john-doe / prefers_seat
- can-066 'Pria Patel' / 'allergic_to' -> priya-patel / allergic_to
- can-069 'Acme Labs' / 'likes' -> acme-corp / likes

### fuzzy WRatio, threshold 80

- can-001 'John Doe' / 'is employed by' -> john-doe / new
- can-003 'John Doe' / 'works for' -> john-doe / new
- can-004 'Priya Patel' / 'employer' -> priya-patel / new
- can-005 'Priya Patel' / 'resides in' -> priya-patel / new
- can-006 'Jane Doe' / 'lives at' -> jane-doe / new
- can-007 'Mei Chen' / 'home town' -> mei-chen / new
- can-008 'Omar Haddad' / 'is based in' -> omar-haddad / new
- can-009 'Mei Chen' / 'is fond of' -> mei-chen / new
- can-010 'Jane Doe' / 'enjoys' -> jane-doe / new
- can-011 'Carlos Ruiz' / 'loves' -> carlos-ruiz / new
- can-012 'John Doe' / "can't stand" -> john-doe / new
- can-013 'John Doe' / 'hates' -> john-doe / new
- can-014 'Carlos Ruiz' / 'does not like' -> carlos-ruiz / likes
- can-018 'Mei Chen' / 'spouse of' -> mei-chen / new
- can-019 'Omar Haddad' / 'is the wife of' -> omar-haddad / new
- can-020 'Omar Haddad' / 'husband' -> omar-haddad / new
- can-021 'Omar Haddad' / 'birthday' -> omar-haddad / new
- can-022 'Mei Chen' / 'date of birth' -> mei-chen / new
- can-024 'Jane Doe' / 'car' -> jane-doe / new
- can-025 'John Doe' / 'owns a car' -> john-doe / new
- can-026 'Jane Doe' / 'vehicle' -> jane-doe / new
- can-027 'Omar Haddad' / 'seat preference' -> omar-haddad / new
- can-028 'Omar Haddad' / 'likes to sit in' -> omar-haddad / likes
- can-030 'John Doe' / 'goes to school at' -> john-doe / allergic_to
- can-032 'Omar Haddad' / 'attends' -> omar-haddad / new
- can-034 'J. Doe' / 'prefers_seat' -> new / prefers_seat
- can-035 'Ms. Doe' / 'married_to' -> new / married_to
- can-038 'J Doe' / 'works_at' -> jane-doe / works_at
- can-039 'Mr. Doe' / 'drives' -> new / drives
- can-042 'P. Patel' / 'married_to' -> new / married_to
- can-060 'Janet Doe' / 'dislikes' -> jane-doe / dislikes
- can-061 'Jane Dow' / 'born_on' -> jane-doe / born_on
- can-062 'Jake Doe' / 'likes' -> jane-doe / likes
- can-063 'John Doering' / 'prefers_seat' -> john-doe / prefers_seat
- can-064 'Joan Doe' / 'prefers_seat' -> jane-doe / prefers_seat
- can-065 'Priya Patil' / 'dislikes' -> priya-patel / dislikes
- can-066 'Pria Patel' / 'allergic_to' -> priya-patel / allergic_to
- can-067 'Carla Ruiz' / 'drives' -> carlos-ruiz / drives
- can-068 'Carlos Ruis' / 'works_at' -> carlos-ruiz / works_at
- can-072 'Intech' / 'dislikes' -> initech / dislikes
- can-074 'Globe Express' / 'dislikes' -> globex / dislikes
- can-076 'Springfield Gardens' / 'dislikes' -> springfield / dislikes

### fuzzy WRatio, threshold 85

- can-001 'John Doe' / 'is employed by' -> john-doe / new
- can-003 'John Doe' / 'works for' -> john-doe / new
- can-004 'Priya Patel' / 'employer' -> priya-patel / new
- can-005 'Priya Patel' / 'resides in' -> priya-patel / new
- can-006 'Jane Doe' / 'lives at' -> jane-doe / new
- can-007 'Mei Chen' / 'home town' -> mei-chen / new
- can-008 'Omar Haddad' / 'is based in' -> omar-haddad / new
- can-009 'Mei Chen' / 'is fond of' -> mei-chen / new
- can-010 'Jane Doe' / 'enjoys' -> jane-doe / new
- can-011 'Carlos Ruiz' / 'loves' -> carlos-ruiz / new
- can-012 'John Doe' / "can't stand" -> john-doe / new
- can-013 'John Doe' / 'hates' -> john-doe / new
- can-014 'Carlos Ruiz' / 'does not like' -> carlos-ruiz / new
- can-017 'John Doe' / 'allergy' -> john-doe / new
- can-018 'Mei Chen' / 'spouse of' -> mei-chen / new
- can-019 'Omar Haddad' / 'is the wife of' -> omar-haddad / new
- can-020 'Omar Haddad' / 'husband' -> omar-haddad / new
- can-021 'Omar Haddad' / 'birthday' -> omar-haddad / new
- can-022 'Mei Chen' / 'date of birth' -> mei-chen / new
- can-024 'Jane Doe' / 'car' -> jane-doe / new
- can-025 'John Doe' / 'owns a car' -> john-doe / new
- can-026 'Jane Doe' / 'vehicle' -> jane-doe / new
- can-027 'Omar Haddad' / 'seat preference' -> omar-haddad / new
- can-028 'Omar Haddad' / 'likes to sit in' -> omar-haddad / likes
- can-029 'Omar Haddad' / 'preferred seat' -> omar-haddad / new
- can-030 'John Doe' / 'goes to school at' -> john-doe / allergic_to
- can-032 'Omar Haddad' / 'attends' -> omar-haddad / new
- can-034 'J. Doe' / 'prefers_seat' -> new / prefers_seat
- can-035 'Ms. Doe' / 'married_to' -> new / married_to
- can-038 'J Doe' / 'works_at' -> jane-doe / works_at
- can-039 'Mr. Doe' / 'drives' -> new / drives
- can-042 'P. Patel' / 'married_to' -> new / married_to
- can-048 'O. Haddad' / 'dislikes' -> new / dislikes
- can-057 'Northwind Trading' / 'likes' -> new / likes
- can-058 'Springfield, IL' / 'dislikes' -> new / dislikes
- can-060 'Janet Doe' / 'dislikes' -> jane-doe / dislikes
- can-061 'Jane Dow' / 'born_on' -> jane-doe / born_on
- can-062 'Jake Doe' / 'likes' -> jane-doe / likes
- can-063 'John Doering' / 'prefers_seat' -> john-doe / prefers_seat
- can-064 'Joan Doe' / 'prefers_seat' -> jane-doe / prefers_seat
- can-065 'Priya Patil' / 'dislikes' -> priya-patel / dislikes
- can-066 'Pria Patel' / 'allergic_to' -> priya-patel / allergic_to
- can-067 'Carla Ruiz' / 'drives' -> carlos-ruiz / drives
- can-068 'Carlos Ruis' / 'works_at' -> carlos-ruiz / works_at
- can-072 'Intech' / 'dislikes' -> initech / dislikes
- can-076 'Springfield Gardens' / 'dislikes' -> springfield / dislikes

### fuzzy WRatio, threshold 90

- can-001 'John Doe' / 'is employed by' -> john-doe / new
- can-002 'Omar Haddad' / 'has a job at' -> omar-haddad / new
- can-003 'John Doe' / 'works for' -> john-doe / new
- can-004 'Priya Patel' / 'employer' -> priya-patel / new
- can-005 'Priya Patel' / 'resides in' -> priya-patel / new
- can-006 'Jane Doe' / 'lives at' -> jane-doe / new
- can-007 'Mei Chen' / 'home town' -> mei-chen / new
- can-008 'Omar Haddad' / 'is based in' -> omar-haddad / new
- can-009 'Mei Chen' / 'is fond of' -> mei-chen / new
- can-010 'Jane Doe' / 'enjoys' -> jane-doe / new
- can-011 'Carlos Ruiz' / 'loves' -> carlos-ruiz / new
- can-012 'John Doe' / "can't stand" -> john-doe / new
- can-013 'John Doe' / 'hates' -> john-doe / new
- can-014 'Carlos Ruiz' / 'does not like' -> carlos-ruiz / new
- can-015 'Omar Haddad' / 'has an allergy to' -> omar-haddad / new
- can-017 'John Doe' / 'allergy' -> john-doe / new
- can-018 'Mei Chen' / 'spouse of' -> mei-chen / new
- can-019 'Omar Haddad' / 'is the wife of' -> omar-haddad / new
- can-020 'Omar Haddad' / 'husband' -> omar-haddad / new
- can-021 'Omar Haddad' / 'birthday' -> omar-haddad / new
- can-022 'Mei Chen' / 'date of birth' -> mei-chen / new
- can-024 'Jane Doe' / 'car' -> jane-doe / new
- can-025 'John Doe' / 'owns a car' -> john-doe / new
- can-026 'Jane Doe' / 'vehicle' -> jane-doe / new
- can-027 'Omar Haddad' / 'seat preference' -> omar-haddad / new
- can-028 'Omar Haddad' / 'likes to sit in' -> omar-haddad / likes
- can-029 'Omar Haddad' / 'preferred seat' -> omar-haddad / new
- can-030 'John Doe' / 'goes to school at' -> john-doe / new
- can-031 'Mei Chen' / 'is a student at' -> mei-chen / new
- can-032 'Omar Haddad' / 'attends' -> omar-haddad / new
- can-034 'J. Doe' / 'prefers_seat' -> new / prefers_seat
- can-035 'Ms. Doe' / 'married_to' -> new / married_to
- can-037 'Johnny Doe' / 'works_at' -> new / works_at
- can-038 'J Doe' / 'works_at' -> new / works_at
- can-039 'Mr. Doe' / 'drives' -> new / drives
- can-042 'P. Patel' / 'married_to' -> new / married_to
- can-044 'C. Ruiz' / 'works_at' -> new / works_at
- can-048 'O. Haddad' / 'dislikes' -> new / dislikes
- can-057 'Northwind Trading' / 'likes' -> new / likes
- can-058 'Springfield, IL' / 'dislikes' -> new / dislikes
- can-060 'Janet Doe' / 'dislikes' -> jane-doe / dislikes
- can-063 'John Doering' / 'prefers_seat' -> john-doe / prefers_seat
- can-065 'Priya Patil' / 'dislikes' -> priya-patel / dislikes
- can-066 'Pria Patel' / 'allergic_to' -> priya-patel / allergic_to
- can-068 'Carlos Ruis' / 'works_at' -> carlos-ruiz / works_at
- can-072 'Intech' / 'dislikes' -> initech / dislikes
- can-076 'Springfield Gardens' / 'dislikes' -> springfield / dislikes

### fuzzy WRatio, threshold 95

- can-001 'John Doe' / 'is employed by' -> john-doe / new
- can-002 'Omar Haddad' / 'has a job at' -> omar-haddad / new
- can-003 'John Doe' / 'works for' -> john-doe / new
- can-004 'Priya Patel' / 'employer' -> priya-patel / new
- can-005 'Priya Patel' / 'resides in' -> priya-patel / new
- can-006 'Jane Doe' / 'lives at' -> jane-doe / new
- can-007 'Mei Chen' / 'home town' -> mei-chen / new
- can-008 'Omar Haddad' / 'is based in' -> omar-haddad / new
- can-009 'Mei Chen' / 'is fond of' -> mei-chen / new
- can-010 'Jane Doe' / 'enjoys' -> jane-doe / new
- can-011 'Carlos Ruiz' / 'loves' -> carlos-ruiz / new
- can-012 'John Doe' / "can't stand" -> john-doe / new
- can-013 'John Doe' / 'hates' -> john-doe / new
- can-014 'Carlos Ruiz' / 'does not like' -> carlos-ruiz / new
- can-015 'Omar Haddad' / 'has an allergy to' -> omar-haddad / new
- can-017 'John Doe' / 'allergy' -> john-doe / new
- can-018 'Mei Chen' / 'spouse of' -> mei-chen / new
- can-019 'Omar Haddad' / 'is the wife of' -> omar-haddad / new
- can-020 'Omar Haddad' / 'husband' -> omar-haddad / new
- can-021 'Omar Haddad' / 'birthday' -> omar-haddad / new
- can-022 'Mei Chen' / 'date of birth' -> mei-chen / new
- can-023 'Mei Chen' / 'was born on' -> mei-chen / new
- can-024 'Jane Doe' / 'car' -> jane-doe / new
- can-025 'John Doe' / 'owns a car' -> john-doe / new
- can-026 'Jane Doe' / 'vehicle' -> jane-doe / new
- can-027 'Omar Haddad' / 'seat preference' -> omar-haddad / new
- can-028 'Omar Haddad' / 'likes to sit in' -> omar-haddad / new
- can-029 'Omar Haddad' / 'preferred seat' -> omar-haddad / new
- can-030 'John Doe' / 'goes to school at' -> john-doe / new
- can-031 'Mei Chen' / 'is a student at' -> mei-chen / new
- can-032 'Omar Haddad' / 'attends' -> omar-haddad / new
- can-033 'Jane' / 'allergic_to' -> new / allergic_to
- can-034 'J. Doe' / 'prefers_seat' -> new / prefers_seat
- can-035 'Ms. Doe' / 'married_to' -> new / married_to
- can-037 'Johnny Doe' / 'works_at' -> new / works_at
- can-038 'J Doe' / 'works_at' -> new / works_at
- can-039 'Mr. Doe' / 'drives' -> new / drives
- can-041 'Priya' / 'likes' -> new / likes
- can-042 'P. Patel' / 'married_to' -> new / married_to
- can-043 'Carlos' / 'dislikes' -> new / dislikes
- can-044 'C. Ruiz' / 'works_at' -> new / works_at
- can-045 'Mei' / 'born_on' -> new / born_on
- can-047 'Omar' / 'works_at' -> new / works_at
- can-048 'O. Haddad' / 'dislikes' -> new / dislikes
- can-049 'Acme' / 'likes' -> new / likes
- can-050 'ACME Corporation' / 'likes' -> new / likes
- can-051 'Acme Corp.' / 'likes' -> new / likes
- can-052 'Initech Inc.' / 'likes' -> new / likes
- can-053 'Initech LLC' / 'likes' -> new / likes
- can-054 'Globex Corporation' / 'dislikes' -> new / dislikes
- can-055 'the Globex company' / 'likes' -> new / likes
- can-056 'Northwind' / 'dislikes' -> new / dislikes
- can-057 'Northwind Trading' / 'likes' -> new / likes
- can-058 'Springfield, IL' / 'dislikes' -> new / dislikes
- can-059 'the city of Springfield' / 'likes' -> new / likes
- can-066 'Pria Patel' / 'allergic_to' -> priya-patel / allergic_to
