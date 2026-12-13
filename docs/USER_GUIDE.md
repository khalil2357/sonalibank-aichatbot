---
title: User Guide
subtitle: Sonali Bank Local AI Banking Chatbot and Knowledge Management System
doc_id: SBL-AICB-UG-001
version: 1.0
status: Issued with release 1.0
date: 13 December 2026
prepared_by: Naorin Islam Rupon (Intern), with engineering assistance
classification: Internal - Project Documentation
history:
  - 1.0 | 13 December 2026 | First issue covering the customer assistant and the knowledge dashboard | Project team
---

# 1. Introduction

The system has two parts:

| Part | Address | Users |
|---|---|---|
| Customer assistant | the site root, for example `https://<host>/` | Members of the public asking about Sonali Bank products and services |
| Knowledge dashboard | `https://<host>/admin` | Bank staff who verify the information the assistant may use |

The assistant answers only from information that a Knowledge Administrator has verified against an official Sonali Bank source. When it has no verified information it says so and refers the customer to the hotline 16639 (+880 9610016639). It cannot see accounts, perform transactions or approve applications.

# 2. Customer Assistant

## 2.1 Starting a conversation

Open the site. The welcome screen shows a short introduction and suggested questions. Select a suggested question, or type a question in the box at the bottom ("Type your question…") and press Send or the Enter key. Shift+Enter starts a new line. A question can be up to 1,000 characters.

## 2.2 Language

Use the Language selector (English / বাংলা) at the top of the page. The selector changes the interface language and the language of answers. Questions may be typed in either language; answers follow the selected language.

## 2.3 Reading an answer

While the assistant works, the message "Searching verified information" is shown, followed by the answer as it is written. When the answer is complete it is checked automatically; the checked version replaces the draft.

Each answer contains:

| Part | Meaning |
|---|---|
| Numbered markers such as [1] | The source that supports the statement. Select a marker to open that source |
| Sources list | The official pages or documents the answer was taken from |
| Last verified date | When a bank officer last confirmed the source |

Select a source to open the source panel. It shows the title, an excerpt and an "Open official source" link to the bank's own website.

If the assistant cannot find verified information, it says so and gives the hotline number. It does not guess rates, charges or conditions.

## 2.4 Copy, feedback and history

Below each answer: Copy places the answer text on the clipboard; Helpful and Not helpful send feedback to the bank's knowledge team.

The left sidebar ("Conversations") lists the conversations from this browser. Select one to reopen it, use "New conversation" to start again, delete a single conversation with its delete button, or remove all with "Clear all". On a phone, open the sidebar with the Menu button. Conversations are kept for 30 days and then deleted automatically. They are linked only to this browser, not to a name or account.

## 2.5 Safety and privacy

Never type a PIN, OTP, password, card number or account number. If a message contains something that looks like one, the assistant hides it before storing the message and reminds you not to share it. The assistant cannot access accounts; for anything about your own account, contact your branch or call 16639.

## 2.6 Limits

If many questions are sent in a short time the assistant asks you to wait (at most 20 questions per minute and 300 per day from one connection). The information is general and may change; confirm current rates and charges with a branch before making a decision.

# 3. Knowledge Dashboard

## 3.1 Signing in

Open `/admin`. Enter the username and password issued by a super administrator. After five failed attempts the account is locked for 15 minutes. The sign-in token lasts 15 minutes and is renewed automatically while you work; a session ends after 8 hours in any case. Use Sign out (bottom left) when you finish. Passwords must be at least 12 characters and contain three kinds of character (lower case, upper case, digits, symbols).

## 3.2 Roles

| Role | Can do |
|---|---|
| viewer | See every page; cannot change anything |
| knowledge_admin | Verify, upload, edit, archive and re-extract documents; import and export JSON; manage sources; run collection and indexing |
| super_admin | Everything, plus create and disable administrator accounts |

## 3.3 Overview

Shows document counts by status and category, the number awaiting verification, indexed chunks and vectors, approved structured records, feedback totals, and the last collection run and index job.

## 3.4 Verification queue and document review

The Verification queue lists new documents and new versions of approved documents. Only approved content is ever used by the assistant, so this queue is the core of the work.

Open a document to review it. The page shows its status, category, source address, dates, extraction status and any review flags on the left, and on the right "Extracted text (what the assistant will use)" with a version selector and "Download original". Below are the structured records produced from the text.

Review checklist:

1. Open the original ("Download original") and compare it with the extracted text. Figures, dates, names and conditions must match exactly.
2. Read the review flags:

| Flag | Meaning | Action |
|---|---|---|
| extraction | Text could not be extracted, or only partly | Do not approve a document whose text is missing or unreadable. For scanned or mis-encoded PDFs, obtain a text version or an OCR copy, upload it, and approve that |
| scanned_pages | Some pages are scanned images; the text came from an embedded OCR layer | Check every figure against the original. Remove unreadable passages with Edit before approving |
| injection_suspect | The text contains wording that looks like instructions to an AI | Read it carefully. The assistant treats documents as data, but the text should still be removed if it is not genuine bank content |

3. Check that the category is right (Edit metadata if not).
4. Approve the version, or Reject it with a reason. Rejecting a new version of an approved document keeps the approved version in use.

Approval schedules indexing automatically. Within a minute the content is available to the assistant.

Other actions on the document page:

| Action | Effect |
|---|---|
| Edit metadata | Change title, category or description. Editing the text creates a new version that must be approved |
| Re-extract | Run text extraction again on the stored original, for example after an improvement to the extractor. A changed result becomes a new version awaiting review |
| Archive | Remove the document from the assistant immediately (its vectors are deleted). Use when information is withdrawn or out of date |
| Restore to pending | Return an archived or rejected document to the queue |

## 3.5 Upload and import

Upload PDF document: add an official public document that cannot be collected automatically (for example a circular). Choose the category, give a title and, if it exists, the official address on www.sonalibank.com.bd. Only genuine PDF files up to 25 MB are accepted. The upload enters the verification queue.

JSON: export the approved structured records, or import records in the documented schema ("Validate and import"). Imported records are pending until approved. Records that fail validation are reported and not imported.

## 3.6 Sources and collection

Lists the official addresses the collector visits. Run collection starts a collection run: the collector reads robots.txt first, visits only allowed addresses on the bank's own website, waits two seconds between requests, and never overwrites a stored original. Changed pages appear in the queue as new versions. Select Events on a run to see what was fetched, unchanged, skipped and why.

## 3.7 Indexing

Shows the live vector collection, its size and the index jobs. Incremental re-index adds missing or out-of-date approved documents and removes vectors of documents that are no longer approved. Full rebuild creates a new collection from all approved documents and switches to it in one step; the assistant keeps answering from the old collection until the switch. Only one job runs at a time.

## 3.8 Reports and feedback

Data quality: failed or partial extractions, scanned PDFs, short documents, missing publication dates, near-duplicate documents and injection-like text. Feedback: customer ratings and comments, shown with the answer they refer to, so unclear or missing information can be found and fixed.

## 3.9 Audit log

Every sign-in, failed sign-in, approval, rejection, edit, upload, import, archive, collection and index action is recorded with the user, time and address. The log cannot be edited or deleted, including by administrators.

## 3.10 Users (super_admin)

Create user (username, role, initial password), change a role, or disable an account. Disabling ends the user's sessions. Accounts are never shared.

# 4. Routine Procedures

| When | Task | Role |
|---|---|---|
| Weekly, or when the bank publishes changes | Run collection; review the queue | knowledge_admin |
| Every review | Follow the checklist in 3.4 | knowledge_admin |
| Monthly | Read Reports and feedback; fix unclear or missing information | knowledge_admin |
| Monthly | Review the audit log and the list of users; disable unused accounts | super_admin |
| After an extractor update | Re-extract affected documents and review the new versions | knowledge_admin |

# 5. Troubleshooting

| Symptom | Likely cause | What to do |
|---|---|---|
| Assistant says the service is unavailable | The language model is not running or is overloaded | Inform the system administrator (see the Deployment Guide, section on health checks) |
| Approved document not used in answers | Index job failed or still running | Check Indexing; run Incremental re-index |
| A document shows "image-based PDF" or "unreadable" | Scanned or legacy-font PDF without usable text | Obtain a text version or OCR copy and upload it |
| "Too many requests" | Rate limit reached | Wait one minute |
| Cannot sign in after several attempts | Account locked for 15 minutes | Wait, or ask a super administrator |
