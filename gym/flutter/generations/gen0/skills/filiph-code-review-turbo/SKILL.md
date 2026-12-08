---
name: filiph-code-review-turbo
description: Run a multiple-agent code review on the current uncommited changes or a part of a project. Waits for subagents in parallel, then cross-references all findings to filter out hallucinations. Use when you want a thorough, multi-perspective code review.
disable-model-invocation: true
allowed-tools: Bash(gh:*) Bash(codex:*) Bash(cat:*) Bash(tee:*) Bash(sleep:*) Agent Read Grep Glob Write(/tmp/*)
---

# Code Review Turbo

Multiple-agent code review, with cross-referencing to separate real bugs from hallucinations.

## Step 1: Identify changes for review

We review either a (sub)set of uncommitted changes in the current repo, or a particular part of the current repo.

ASK the user if there is doubt about what changes to review.


## Step 2: Build the Review Prompt

Gather the context for the sub-agents. Either run `git diff` (for uncommitted changes) or something like `git ls-files --directory path/to/directory/` (for a part of the project).

Then construct the following review prompt (referred to as `REVIEW_PROMPT` below). This EXACT prompt must be used for ALL sub-agents — do not alter it:

---

**START OF REVIEW_PROMPT**

You are reviewing a <code change/part of this repository>. Here it is:

<INSERT DIFF OR LIST OF FILES HERE>

Review this code thoroughly. Focus on these categories IN ORDER OF IMPORTANCE:

### 1. Functional Bugs (MOST IMPORTANT)
Look for logic errors, off-by-one errors, null/undefined issues, race conditions, incorrect conditionals, missing edge cases, wrong variable usage, broken control flow, and any code that simply won't work as intended. This is BY FAR the most important category.

### 2. KISS Violations
Overly complex solutions where simpler ones exist. Unnecessary abstractions, premature generalizations, or convoluted logic.

### 3. DRY Violations
Duplicated logic that should be extracted. Copy-pasted code with minor variations.

### 4. Missing Tests
New functionality or bug fixes lacking appropriate test coverage.

### 5. Performance Issues
- For SQL queries: DO NOT GUESS what the query planner will do. Instead, run `EXPLAIN ANALYZE` on the actual local database to verify.
- For migrations: Will they lock tables for too long? Are they safe for large tables?
- For application code: N+1 queries, unnecessary allocations, missing batching, O(n^2) loops on large datasets.

### 6. Accessibility Issues
For any HTML/Flutter files: missing semantics/aria labels, improper heading hierarchy, missing alt text, keyboard navigation issues, color contrast concerns.

DO NOT report:
- Code formatting or style issues (these are linted automatically)
- Minor type issues (also linted)
- Nitpicks that don't affect correctness or maintainability

For each issue found, report:
- **File and line number**
- **Severity**: critical / high / medium / low
- **Category**: which of the above categories
- **Description**: what the issue is and why it matters
- **Suggestion**: how to fix it

Return a structured list grouped by severity (critical first, then high, medium, low).

**END OF REVIEW_PROMPT**

---

## Step 3: Run Sub-Agents in Parallel

Launch these at the same time (in parallel):

### 3a. Claude Sonnet 5 Sub-Agent
Use the Agent tool to spawn a sub-agent with the full `REVIEW_PROMPT`. This agent should have access to Bash, Read, Grep, and Glob tools so it can run EXPLAIN queries and inspect code.

### 3b. Grok 4.6 Sub-Agent
Same as above.

### 3c. Gemini 3.1 Pro Sub-Agent
Same as above.


## Step 4: Cross-Reference and Validate

**CRITICAL: DO NOT do any of your own code research, file reading, or EXPLAIN queries until ALL sub-agents have returned their results.** If you investigate the code first, you will form your own opinions and become a 4th agent with a veto over the other 3 — biased toward confirming your own findings and dismissing theirs. The whole point of this step is to be an OBJECTIVE judge of three independent reviewers.

### Step 4a: Compile findings FIRST (no research yet)

Collect and deduplicate all findings from the three agents into a single list. For each unique issue, note which agent(s) reported it. Do NOT yet judge whether the issues are real — just organize them.

### Step 4b: NOW do your own research to validate

Only after compiling the full list, go through each finding and verify it:

- **Read the actual source code** around each reported issue (not just the diff)
- **Run EXPLAIN ANALYZE** on any flagged SQL queries against local database
- **Check test files** to see if flagged "missing tests" actually exist
- **Trace the logic** for any reported functional bugs — actually verify the bug is real

For each unique issue, determine:
- Is it a **real issue** (confirmed by your investigation)?
- Is it a **hallucination** (the code doesn't actually have this problem)?
- Which agents found it and which missed it?

Be especially careful not to dismiss a finding just because only one agent reported it — sometimes the lone dissenter found the most critical bug.

## Step 5: Final Report

Present the validated findings in this format:

### Critical Issues
(issues you confirmed are real and need fixing before merge)

### High Issues
(real issues that should be fixed)

### Medium Issues
(real but lower-risk issues)

### Low Issues
(minor improvements, optional)

### Dismissed Findings
(issues reported by agents that turned out to be hallucinations or false positives — briefly explain why each was dismissed)

### Agent Agreement Summary
A table showing which agent found which real issue:

| Issue | Claude | Gemini | ... | Verdict |
|-------|--------|--------|-----|---------|
| ...   | ...    | ...    | ... | ...     |

End with a clear **recommendation**: ready to merge, merge after fixes, or needs significant rework.
