# Open decisions

Each decision blocks the phase listed. Record the choice here (status, date, rationale), then update the design doc if it changes the design.

| ID | Decision | Options | Blocks | Status |
| --- | --- | --- | --- | --- |
| ADR-001 | ChatGPT write access | Read-only plan with the inbox bridge; Business workspace for writes | Phase 2 | Accepted |
| ADR-002 | Built-in client memory | Off in every client; kept for style preferences only | Phase 2 | Accepted |
| ADR-003 | Consolidation and extraction model | Local on the server host; API model for quality | Phase 4; Files track | Proposed |
| ADR-004 | Embedding model | Local; API | Phase 1 | Accepted |
| ADR-005 | Obsidian backend sync | Files mode (an outside service syncs the vault folder); git mode (the container syncs with a Git remote); encrypted mode (git mode with a Fit-encrypted remote) | Phase 0 | Accepted |
| ADR-006 | Low-trust client tier (e.g. Muse) | Separate credential on the same server; separate server instance | Phase 2 | Accepted; credential part superseded by ADR-020 |
| ADR-007 | Hard purge and sensitive store | Monthly or on demand; encrypt a sensitive store or not | Phase 3 | Proposed |
| ADR-008 | Work store | None; a separate store under an employer-approved account | Any | Proposed |
| ADR-009 | Transcript archive | Run the 60-day trial; skip; choose capture sources | Optional track | Proposed |
| ADR-010 | Next storage backend | Logseq; Notion; Anytype; AppFlowy; Joplin; OneNote (as mirror). Decide after a spike per candidate | Backends track | Proposed |
| ADR-011 | Residency defaults | Which sensitivity labels each cloud, self-hosted or best-effort backend and the blob store may hold | Backends track; Files track | Proposed |
| ADR-012 | Mirror edits | Strictly read-only mirrors; mirror edits feed the inbox as captures | Backends track | Proposed |
| ADR-013 | Files in the tool contract | Optional `x-mcp-file` attachment fields on existing write tools; a new file tool in a later contract version. Wait for a stable revision of the MCP file-uploads extension | Files track | Proposed |
| ADR-014 | Blob store | Server data volume; S3-compatible object store; backend-native file storage. Also: may small files be copied into the vault for offline viewing | Files track | Proposed |
| ADR-015 | Transcript archive engine | Our own sealer and importer; MemPalace as the local search and mining engine for the cold archive only | Transcript archive track | Proposed |
| ADR-016 | Scope recall to entity or domain before vector search | Scoped prefilter; unscoped hybrid search as designed. Adopt only if non-inferior in every probe family | Phase 1 | Rejected |
| ADR-017 | Decay in current-mode recall | τ drops cold claims from default recall, as designed; current semantic claims never decay out of recall, and decay only ranks and tiers; a floor or exempt classes; seeded usage history for imports | Phase 1; Phase 3 | Accepted |
| ADR-018 | Answer threshold across embedders | One threshold for every embedder; a threshold calibrated per embedder on labelled probes; rank fusion for ordering with a separate abstention check | Phase 1 | Accepted |
| ADR-019 | Canonicalizer model | The cross-encoder (threshold 0.9) is the default when the fastembed extra is installed, else exact matching; configurable. A match to a different entity is a question for the user, never a merge (2026-12-17) | Phase 2 | Accepted |
| ADR-020 | Client authentication | Every call carries a bearer token from the server config file; the token lists the client names a call may claim; no OAuth in pv-memory | Phase 2 | Accepted |

## Recorded decisions

### ADR-005: Obsidian backend sync
- Status: Accepted
- Date: 2026-11-12
- Decision: The Obsidian backend supports three sync modes, chosen per deployment with `PV_MEMORY_OBSIDIAN_SYNC`. In files mode (the default) the backend reads and writes a vault folder and an outside service syncs it, such as a sidecar running Obsidian Headless or the Obsidian desktop app with community sync plugins. In git mode the container also pulls from and pushes to a Git remote on a frequent schedule. How other Git clients and devices use that remote is outside the design. In encrypted mode, added 2026-11-13, the container syncs the same way with a remote whose paths and contents are encrypted in the [Fit](https://github.com/joshuakto/fit) plugin's format, for compatibility with devices that sync through Fit: it keeps a bare clone of the remote and decrypts each pull into the vault folder. mem-system is a local Git repo in every mode.
- Rationale: The question was originally which mobile Git client to recommend. Device clients are each deployment's choice, so the design owns only the server side. One backend with three modes shares all the vault logic: git mode is files mode plus pull and push, and encrypted mode is git mode plus Fit's encryption. Encrypted mode was added because Fit is a widely used Git sync plugin for Obsidian on mobile, and interoperating with it means reading and writing its format.
- Consequences: Each mode has its own fixed capability profile. Files mode is `writes: check_then_write`, `history: none`, `proposals: staged` and `purge: best_effort`, so the residency default limits it to General labels until ADR-011 decides otherwise. Git mode is `writes: conditional`, `history: git`, `proposals: branch` and `purge: rewrite`, and encrypted mode shares that profile. Encrypted mode refuses to open without a password file, and an encrypted remote still counts as cloud residency, because Fit's format leaves file names recoverable and does not stop a writer to the remote from forging files. The backend is renamed from `obsidian-git` to `obsidian`. In files mode the Phase 0 gate measures lag from the time the user notes the edit, because a file's modification time records when the sync service wrote it.

### ADR-004: Embedding model
- Status: Accepted
- Date: 2026-11-17
- Decision: Embeddings are local only, through the modular embedder layer. Every fastembed model stays configurable (`PV_MEMORY_EMBED_MODEL`), and `BAAI/bge-small-en-v1.5` is the default model. Embeddings stay an opt-in extra (`pv-memory[fastembed]`, enabled with `PV_MEMORY_EMBEDDER=fastembed`); without it, recall is full-text only. No API embedder is adopted; one would still need the user's approval, since it sends statements off the host.
- Rationale: bge-small led on the synthetic household set and tied bge-base through the pipeline on LongMemEval, at a third of bge-base's embedding time and half its memory. A modular layer keeps the choice open, as for storage backends.
- Consequences: the answer threshold is shared across models (ADR-018), so switching model changes how often recall abstains.
- Evidence: the embedding model dominates retrieval scores. An independent replication of MemPalace's raw LongMemEval run measured recall@5 of 96.0% with bge-base-en-v1.5 and 73.6% with all-MiniLM-L6-v2, on the same data and method ([KUSGA, 2026](https://hugo-kusga-com.pages.dev/articles/llm-memory-in-2026-why-most-benchmark-claims-dont-survive-scrutiny/); secondary, from a competing vendor). MemPalace's own `benchmarks/BENCHMARKS.md` reports bge-large 3.5 points above MiniLM on LoCoMo top-10 ([repo](https://github.com/milla-jovovich/mempalace)).
- Measured (`add-recall-and-authority` task 10, step b, 2026-11-14; `embedding-comparison.md` in the change folder): on the synthetic household set, with τ off and abstention held at the control's 100%, current-value correctness was 36% with no embedder, 42% with all-MiniLM-L6-v2, 39% with bge-base-en-v1.5 and 62% with bge-small-en-v1.5. Each model's best threshold differed (ADR-018), and under the template τ no model added more than 5 points (ADR-017). bge-small leading bge-base reverses the published ranking.
- Cross-checked (task 10, step c, 2026-11-16; LongMemEval, 500 questions, τ off): on vectors alone bge-base ranks first (recall_any@5 95.1%, against 92.1% for bge-small and 92.3% for MiniLM), and full-text search alone beats all three (97.4%). Through the pipeline at equal abstention, bge-small and bge-base tie (86% evidence in the top 5 at 50% abstention), both above MiniLM and the control (73% and 70% at 53%). bge-base cost three times bge-small's embedding time. The household gap between the two bge models is mostly threshold calibration.
- Trade-offs: a local model keeps text on the server host and has no per-call cost, but needs memory and CPU there and must be provisioned ahead of time; an API model may score higher but sends statements off the host, which needs the user's approval under CLAUDE.md.

### ADR-017: Decay in current-mode recall
- Status: Accepted
- Date: 2026-11-17
- Decision: option (b) combined with (c), with an exhaustive search tool in place of (a):
  1. **τ no longer filters current recall of semantic or procedural records.** Current, in-window semantic and procedural records are always eligible; episodic records keep τ as a filter. Activation orders results and sets the hot and cold tiers.
  2. **Forgetting is relative to volume.** Recall fills `recall.budget_tokens` in activation order. What does not fit is left out, counted in `left_out`, and a hint tells the agent that more matched than fitted: narrow the question, or use the exhaustive search.
  3. **Protected classes.** Claims whose predicate is on a stable-predicate list in policies (for example birthdays, relationships, names), and claims the user marks as core, are never forgotten and take the budget first.
  4. **Exhaustive search as a separate tool.** It searches every current fact, with no budget trim and no decay. It can be slow on a large store, and its tool description says so. Option (a), τ as a filter on recall, is not offered.
- Rationale: forgetting should depend on how many other facts compete for the context, not on time alone. A stable fact nobody asked about lately is still true; it should give way only when the budget is full.
- Consequences: the tool contract gains a tool and an optional overflow hint, before v1 freezes; policies gain the stable-predicate list; records gain a core mark. The design's read path (step 5) changes. The household measurements are rerun under this rule before ADR-018 is calibrated.
- Options considered and evidence:
  - (a) **As designed:** an item below its type's τ is cold and leaves default recall; only deep or historical recall returns it. Grounded in Anderson & Schooler's need-probability account and Mem0's decay at recall.
  - (b) **Current semantic claims never decay out of recall:** activation orders results and sets the hot and cold tiers for the bootstrap and views, but a current, in-window semantic claim is always eligible for current recall. [ai-memory](https://github.com/akitaonrails/ai-memory/blob/main/docs/design-memory-aging.md) takes this stance ("semantic and procedural never decay"; its retention score is "consumed only by the forget-sweep and curator, never by retrieval ranking").
  - (c) **A floor or exempt classes:** decay filters, but stable predicates (identity, relationships, birthdays) or a user-marked core tier never fall below τ. [Agent Second Brain](https://github.com/smixs/agent-second-brain) floors relevance at 0.1 and never demotes its core tier.
  - (d) **Seeded usage:** keep (a), and give imported or backfilled claims a usage history at import so they start warm.
  - Evidence: on the synthetic household set (`add-recall-and-authority` task 10, 2026-11-14; 244 claims with no usage history), direct current-value probes scored 22% with the template τ and 72% with τ off, with no embedder. Under the template τ no embedding model added more than 5 points at equal abstention. The household has no usage history, so it overstates what a store in daily use would lose; imported and rarely used facts behave like it.
  - Trade-offs: (a) keeps recall small and follows the forgetting research, but silently drops stable facts nobody has asked about lately, which a user reads as the system forgetting what it was told. (b) and (c) keep stable facts reachable at the cost of more candidates competing for the budget; abstention then rests on relevance alone.

### ADR-018: Answer threshold across embedders
- Status: Accepted
- Date: 2026-11-17
- Decision: option (a), one `recall.answer_threshold` for every embedder, changed by hand when the model changes.
- Value: 0.70, chosen by the user on 2026-11-17 after the rerun under the ADR-017 rule (`add-recall-and-authority` task 12). It is the lowest value at which both no embedder and bge-small decline every household trick question; bge-small then answers 62% of current-value probes against 36% without an embedder, and reworded current-value probes fall from 82% at 0.60 to 30%. On the seeded gate set, abstention recall is 100% without an embedder and 90% with bge-small (abs-010, "Who is Jane's manager at Acme Corp?", is answered with Jane's employer). If reworded questions go unanswered too often in use, the next step is option (b), not a lower shared value.
- Rationale: the simplest rule; per-embedder calibration and rank fusion can follow if a single value proves too coarse.
- Options considered and evidence:
  - (a) **One threshold** (`recall.answer_threshold`, 0.6 in the template) over the larger of word overlap and vector similarity, as built.
  - (b) **A threshold per embedder**, chosen on labelled probes and qualified by a lower confidence bound, so a small probe set cannot pass a threshold by luck. [GBrain](https://github.com/garrytan/gbrain/blob/master/src/core/ai/decide/calibrate.ts) picks thresholds this way, with a Wilson 95% lower bound on precision and a minimum sample size.
  - (c) **Rank fusion for ordering** (reciprocal rank fusion of full-text, vector and graph results, as [GBrain](https://github.com/garrytan/gbrain) and [ai-memory](https://github.com/akitaonrails/ai-memory) do), which needs no common score scale, plus a separate abstention check, calibrated as in (b). A model-based answerability check, as in [GBrain](https://github.com/garrytan/gbrain/blob/master/src/core/ai/decide/answerable.ts), is possible only on the host or under the egress rules in the design's Security section.
  - Evidence: in the task 10 sweep each model's best threshold differed (0.65 to 0.70, against the template's 0.6), because each model's similarity scores sit on a different scale; with τ off, at 0.6, bge-small kept only 39% abstention while the control kept 93%.
  - Trade-offs: (a) is simplest but ties the threshold to one model's scale. (b) adds a calibration step per embedder change. (c) changes the scoring the read path describes and still needs (b) for abstention.

### ADR-016: Scope recall to entity or domain before vector search
- Status: Rejected
- Date: 2026-11-17
- Decision: option (b), unscoped hybrid search as designed. Scoping is not implemented now.
- Rationale: at the chosen answer threshold of 0.70 (ADR-018), scoping changed no probe outcome in any family, with or without an embedder (`add-recall-and-authority` task 13). It met the non-inferiority bar but showed no gain, and would add a code path whose benefit appears only at lower thresholds.
- Consequences: none to the design; recall stays as built. Revisit if the answer threshold is lowered, if a probe set shows other entities' records crowding answers at the chosen threshold, or if domain fields make domain scoping measurable. `tests/evals/compare_scoping.py` reruns the comparison.
- Options considered and evidence:
  - (a) **Scoped prefilter:** narrow candidates to the query's entity or domain before vector search, as MemPalace's wings and rooms do.
  - (b) **Unscoped hybrid search, as designed:** full-text and vector search over everything that passes the validity, quarantine and sensitivity filters, expanded one hop along entity links.
  - Claimed gain: MemPalace's marketing reported 60.9% recall@10 across all closets against 94.8% with wing and room filtering, a 34% gain.
  - Contrary evidence: MemPalace's own BENCHMARKS.md shows rooms mode at 89.4% recall@5 against 96.6% raw on LongMemEval, and room routing at 84.8% recall@10 against 88.9% for unscoped hybrid search on LoCoMo; a speaker filter at 58.0% was abandoned for a ranking boost. An independent run found room filtering lowered recall@5 by about 1.2 points with MiniLM and 1.4 with bge-base ([KUSGA](https://hugo-kusga-com.pages.dev/articles/llm-memory-in-2026-why-most-benchmark-claims-dont-survive-scrutiny/)).
  - Trade-offs: scoping cuts candidates and latency and can lower interference, but a wrong scope silently hides the right record, which hurts abstention and current-value probes most.
  - Decision rule: run scoped against unscoped on pv-memory's probes with the embedding model held fixed (`add-recall-and-authority` task 13). Adopt only if the scoped variant is non-inferior in every probe family.
  - Measured (task 13, 2026-11-17; `scoping-comparison.md` in the change folder): entity scoping by subject name, at the chosen threshold of 0.70, on the household and seeded sets, with no embedder and with bge-small. Every family scored the same scoped and unscoped, so scoping is non-inferior but gains nothing. At 0.70, other people's records never clear the threshold, and the one remaining near miss (abs-010) is about the same person the question names. Scoping helps only below the chosen threshold: at 0.60 it fixes one current-value probe, and at 0 it lifts recall@5 from 15% to 56%. A strict variant, with no candidates when the question names no known person, also abstains on unknown names, at the unmeasured cost of questions that name someone by relationship.

## Notes on proposed decisions

Evidence gathered for decisions that are still open. None of these picks an option.

### ADR-015: Transcript archive engine: build our own vs use MemPalace
- Status: Proposed. Depends on ADR-009 (run the archive at all).
- (a) **Our own sealer and importer**, as designed under Evidence retention: per-month keys, user-turn extraction, duplicate dropping, a small search over the archive.
- (b) **[MemPalace](https://github.com/milla-jovovich/mempalace) (MIT) as the local search and mining engine for the cold archive only.** It never feeds default recall, never writes to the vaults, and stays behind the archive's encryption and retention rules. It would run as its own sidecar, not as a pv-memory dependency.
- For (b): mature normalizers for Claude.ai, ChatGPT, Claude Code, Codex CLI, Gemini CLI and Slack exports; verbatim chunked search with strong published retrieval; local, with no API key.
- Against (b): ChromaDB and SQLite stores outside pv-memory's per-month key model, so expiring a month means deleting and rebuilding its index; the first embedding run downloads a model and must be pre-provisioned on a host without egress; a large, fast-moving codebase (version 3.12, frequent changes); multi-party Slack turns are not the user's evidence and must be excluded; the README warns that impostor domains distribute look-alike installers, so it must come only from the GitHub repo or PyPI.
- Next step: a spike in the transcript archive track (SPEC.md) before this is decided.

### ADR-001: ChatGPT write access
- Status: Accepted
- Date: 2026-11-19
- Decision: No client and no client plan is special-cased in code or in the design. Whether a client may write is configuration: each client's `write_mode` in the deployment's scopes config, which may be `none` for any client the user wants read-only. The read-only variant of the generated instructions and the `_inbox/` bridge serve any client set to `none`.
- Rationale: plan limits change and differ from what the design recorded (the user writes to MCP servers from ChatGPT on Plus). The deployment knows what its clients can do; the code does not need to.
- Consequences: the design's Client integration table drops plan-specific claims about writes. The template's `chatgpt` scope loses its ADR-001 comment.

### ADR-002: Built-in client memory
- Status: Accepted
- Date: 2026-11-19
- Decision: Whether each client keeps its built-in memory, and for what, is the user's choice per client. The onboarding conversation (`add-onboarding`) asks which clients to configure and what restrictions to place on each, records the answer in that client's scope, and the generated instructions carry it. pv-memory ships no fixed guidance.
- Rationale: users weigh the convenience of built-in memory differently per client; client instructions are generated, never fixed text.
- Consequences: the fixed line "Keep personal facts out of built-in memory." in `core/instructions.py` becomes generated from the scope. The scope gains a field for it, specified in `add-onboarding`.

### ADR-006: Low-trust client tier
- Status: Accepted; the credential part (a per-scope `credential_ref` that decides the client) superseded by ADR-020 on 2026-12-08
- Date: 2026-11-19
- Decision: Isolation is enforced by the MCP server, through each client's scope, never by running a separate deployment. A client self-identifies by name. A deployment may give a client its own bearer credential for strong isolation, and is not required to: when a scope names a credential, a call claiming that client must present it, and a call presenting it acts as that client whatever name it claims.
- Rationale: one server keeps one rules engine and one audit trail; per-client credentials let a deployment harden the clients it trusts least, or most, without forcing every deployment to manage tokens.
- Consequences: `credential_ref` in the scopes config becomes optional. A client without one is identified by its name alone, which guards against mistakes, not against a hostile caller; the write path specifies both cases (`add-memory-write-path`).

### ADR-020: Client authentication
- Status: Accepted
- Date: 2026-12-08
- Decision: pv-memory checks a bearer token on every HTTP request except `GET /healthz`, and does no OAuth. Tokens are configured like pv-icloud's and pv-grocy's: a per-deployment server config file (`config/pv-memory.yaml`, or `PV_MEMORY_CONFIG`) lists each token by label, its SHA-256 and the client names it allows. A client names itself independently of its token; a call whose token does not allow the client it claims is refused.
- Rationale: deployments put an MCP gateway in front that signs users in (OAuth) and sends each server a bearer token; pv-memory should work the same way as the deployment's other servers. An allow list per token lets a deployment choose at deployment time between one gateway per client, each with its own token, and a shared gateway whose token allows a set of clients.
- Consequences: no unauthenticated tool call; the server refuses to start without a valid token file. `credential_ref` and its environment secrets are removed from the scopes config, and a token no longer decides the client (supersedes that part of ADR-006; isolation is still enforced by the server through each client's scope). `PV_MEMORY_TOKEN_ISSUER` and `PV_MEMORY_TOKEN_AUDIENCE` are dropped. Task scopes, planned for the same slice, were dropped at the same time. Specified in `add-bearer-tokens`.

### ADR-019: Canonicalizer model
- Status: Accepted
- Date: 2026-12-08
- Decision: the canonicalizer is configurable (`PV_MEMORY_CANONICALIZER`: `none`, `embedding`, `cross_encoder` or `fuzzy`; `PV_MEMORY_CANONICALIZER_MODEL`; `PV_MEMORY_CANONICALIZER_THRESHOLD`). When none is set, the default is the cross-encoder (`Xenova/ms-marco-MiniLM-L-6-v2`, threshold 0.9) if the fastembed extra is installed, and exact matching (`none`) otherwise.
- Rationale: on the 86-case set (`openspec/changes/add-memory-write-path/canonicalizer-comparison.md`) the cross-encoder mapped 89% of aliases at 0.9 against 7% for exact matching, at about 6 ms per claim, and needs no package beyond fastembed. 0.9 was the most cautious threshold measured.
- Consequences: at 0.9 it still matched 3 of 17 near-miss names (John Doering, Pria Patel, Acme Labs). Amended 2026-12-17 (#45, `add-entity-aliases`): a model's choice of a different existing entity is never a merge. The claim is stored under its own normalized subject and an `alias` review item asks the user whether the two are one; approving adds the alias to the entity's note and joins the two names' facts through the deterministic currency rule, rejecting keeps them apart for good. Aliases the user lists on an entity note match exactly with no model. So the 3 near-misses become 3 review questions, not wrong merges. No candidate handled paraphrased predicates well. A model only chooses among existing entities and predicates and core validates its answer; currency stays deterministic. If the default cannot start (no model download), the server falls back to exact matching and logs why; an explicit choice that cannot start stops it. The `fuzzy` extra (rapidfuzz) ships for those who choose it.

## Template

```markdown
### ADR-00X: <title>
- Status: Accepted | Rejected | Superseded
- Date:
- Decision:
- Rationale:
- Consequences:
```
