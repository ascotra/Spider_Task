# Version 2 extension note

The original methodology below still describes the X and Telegram adapters and analysis algorithm. Version 2 adds Facebook authorized Page published posts, Instagram linked professional-account media, and YouTube public video metadata with permission gates. Meta uses literal local text/caption matching, bounded cursor pagination and one account per platform per run. YouTube uses keyword search plus video details, and public status checks; no transcript. Platform metrics are not comparable. See the updated README for platform permissions and limitations. The evaluation now covers the five-platform fictional dataset (35 posts, 19 accounts); see evaluation.json.

# Methodology, design and limitations

## Architecture

Input → explicit authorization and scope → API adapter / JSON import → normalized records + UTC filtering / deduplication → TF-IDF matrix → narrative groups / account-pair events / propagation references → analyst verification → Streamlit and JSON/CSV/HTML.

X uses v2 keyword search with pagination, requested user/media expansions, and per-platform caps. Telegram uses an authenticated Telethon user session, public broadcast channel allowlist, server search and publication window; channel-level identity, not private sender identity. X user creation timestamps are collected when available; Telegram does not expose channel creation reliably. No inferred dates, profile-photo matching or cross-platform person identity linkage. Account keys are platform-namespaced. Missing engagement remains null. Photos/videos are references, not downloaded binaries. No OCR, audio transcription, video manipulation or reverse image search. Links can expire or be removed. Long posts, edits and replies not fully captured.

## Narrative identification

Unicode NFKC + case folding, strip URLs, tokenize words (retain negation), character TF-IDF 3–5 grams with sublinear term frequency, cosine similarity. Process posts chronologically; greedily assign to a cluster when minimum similarity to all members ≥ 0.38 and the simple English stance hint agrees. Otherwise create singleton. Complete-link requirement reduces chain merging. Representative post is the member with largest mean within-cluster similarity. The label is an excerpt, not an AI-generated assertion. Counts are by post, date and platform. Stance is a limited keyword heuristic: quotes, sarcasm, multiple claims, multilingual text, semantic paraphrases and counter-narratives may be mishandled. Order-sensitive; no claim-level ground truth evaluation performed. TF-IDF is corpus-dependent. Thresholds can be tuned using held-out permitted labels; do not cherry-pick evaluation results.

## Coordination

Two distinct platform-qualified accounts form a candidate when normalized text length ≥25 characters, cosine similarity ≥0.82 (exact normalized text =1), and posts appear within 5 minutes. Repeated pattern requires ≥2 bursts separated by >30 minutes and ≥2 distinct earlier-post normalized texts. Single bursts remain review leads. Canonical URL overlap is supporting evidence; explicit references are shown in propagation. A network edge represents a repeated pattern, not common control or intent. Connected components group linked accounts; indirect members may have no direct match. Repeated syndication, common press releases or scheduled announcements are alternative hypotheses. Similar account age, profile photos and mutual amplification are not separate coordination detectors in this MVP. Delayed, private, visual-only and paraphrased coordination can be missed. Links do not establish identity or intent. No numerical confidence probability is claimed.

## Origin and spread

Identify earliest observed post per cluster and platform. Explicit forward/repost/citation references and URLs to collected posts are evidence links; only nonnegative elapsed time. For cross-platform earlier/later lexical analogues within 24 hours and same cluster with similarity ≥0.65, retain one best earlier analogue per later post. Chronology does not prove influence. Explicit references can cross narrative clusters. The actual origin may predate the time window or lie outside coverage; no causal model or complete propagation tree. No claim of attribution.

## Claim verification

Narrative labels are not truth ratings. An analyst writes a checkable claim and looks for contemporaneous regulator statements, primary records and independent reporting. Optional Google Fact Check lookup retrieves published candidate ratings verbatim without mapping them to verdicts. Analyst chooses supported, contradicted, misleading context, unverified or not a factual claim and records evidence and rationale. No source or no match does not imply falsehood. Claim checking is human-in-the-loop, not autonomous. Deliberate disinformation intent is not assessed.

## Operational safeguards

X retries transient connection/5xx/429 errors up to 3 attempts, observes retry/reset headers, stops when wait >30 seconds; 401/403/402 fail without retry. Telegram FloodWait stops, explicit channel errors are logged; some earlier results remain available. Hard caps limit cost and memory. No evasion or credential sharing. Results held in memory for this MVP, no permanent database, cache or scheduling. User exports and session file are persisted locally; operators must manage retention, deletions, and licensing obligations. Live coverage notes do not establish completeness. No private content or sensitive individual targeting. No external model downloads or inference API. Input cap 4,000 posts; dense cosine matrix O(n²), pairwise processing and graph layout make large dense bursts expensive; use smaller cap for live demo. No load benchmark or production security audit performed.

## AI use and evaluation

ChatGPT assisted in drafting implementation, tests, synthetic examples and documentation. Core algorithm is deterministic lexical analysis (TF-IDF/cosine), not generative AI. The build environment executed core regression tests and synthetic evaluation; API contracts were checked against documentation. Candidate must inspect code, reproduce results, smoke-test UI and authorized collectors, and independently validate outputs before describing them as their own work. Do not claim live testing that did not occur. See evaluation.json for actual executed metrics. Synthetic pair labels describe planted campaign intent, not proof of real-world coordination. Legitimate syndication may be intentional coordination in the broad behavioral sense; it is a false positive only for the narrower planted campaign membership task.
