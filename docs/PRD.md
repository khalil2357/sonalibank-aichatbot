---
title: Product Requirements Document
subtitle: Sonali Bank Local AI Banking Chatbot and Knowledge Management System
doc_id: SBL-AICB-PRD-001
version: 1.0
status: Approved for Implementation
date: 13 December 2026
prepared_by: Naorin Islam Rupon (Intern), with engineering assistance
classification: Internal - Project Documentation
history:
  - 0.1 | 13 December 2026 | Initial draft of scope, personas and requirements | Project team
  - 1.0 | 13 December 2026 | Baseline issued for Phase 02 implementation | Project team
---

# 1. Document Control

## 1.1 Purpose of this Document

This Product Requirements Document (PRD) defines what the Sonali Bank Local AI Banking Chatbot and Knowledge Management System must deliver, for whom, and how its success will be judged. It is the business-level baseline against which the Software Requirements Specification (SRS, document SBL-AICB-SRS-001) and all subsequent design, implementation and testing artefacts are traced.

## 1.2 Intended Audience

| Audience | Use of this document |
|---|---|
| Project sponsor and supervising officers | Approve scope, objectives and acceptance criteria |
| Business analysts | Trace requirements to business needs |
| Software engineers | Understand product intent before reading the SRS |
| Information security officers | Review risk boundaries and business rules |
| Quality assurance | Derive acceptance tests |
| Knowledge administrators | Understand the verification workflow they will operate |

## 1.3 Related Documents

| Identifier | Title |
|---|---|
| SBL-AICB-SRS-001 | Software Requirements Specification |
| SYSTEM_ARCHITECTURE.md | System Architecture Document |
| RAG_ARCHITECTURE.md | Retrieval-Augmented Generation Architecture |
| SECURITY_ARCHITECTURE.md | Security Architecture Document |
| DATA_COLLECTION_STRATEGY.md | Data Collection Strategy |
| TESTING_STRATEGY.md | Testing Strategy |

## 1.4 Definitions and Abbreviations

| Term | Definition |
|---|---|
| ATM | Automated Teller Machine |
| Chunk | A bounded segment of a verified knowledge document used as the unit of retrieval |
| Citation | A reference, shown to the customer, to the official source from which an answer was drawn |
| DPS | Deposit Pension Scheme, a recurring deposit product class offered by Bangladeshi banks |
| Hallucination | Model output that states a fact not supported by the retrieved verified context |
| Knowledge Administrator | Authorised bank staff member who reviews and approves knowledge content |
| LLM | Large Language Model |
| RAG | Retrieval-Augmented Generation: answering from documents retrieved at query time |
| RBAC | Role-Based Access Control |
| Verified content | Knowledge content that a Knowledge Administrator has approved for production retrieval |
| Vector database | A store of numeric text embeddings searchable by semantic similarity (Qdrant in this system) |

# 2. Executive Summary

Sonali Bank PLC is the largest state-owned commercial bank in Bangladesh and serves a very large and diverse customer base through a nationwide branch network, ATMs, agent banking and digital channels. Customers routinely need answers to the same categories of question: which deposit and loan products exist, what their published rates and conditions are, which documents are required, what services the bank provides, where the nearest branch or ATM is, and how to contact the bank. Today this information is distributed across many website pages, PDF schedules and notices, in both Bangla and English, and is not easy to search.

This project delivers a bilingual (Bangla and English) AI banking information assistant that is hosted entirely on bank-controlled infrastructure. It answers customer questions only from official, administrator-verified public content, cites its sources and the date the information was last verified, and states plainly when verified information is not available, directing the customer to an official contact channel instead of guessing.

The product has two parts:

1. A customer-facing chat assistant, embeddable in the official website, that classifies a question, retrieves relevant verified content, and generates a grounded answer with citations using a locally hosted language model.
2. A protected Knowledge Management Dashboard through which authorised staff collect, review, verify, version, index and audit the content the assistant is allowed to use.

The central design commitment is that the assistant never invents banking rates, charges, eligibility criteria or policies. Every factual statement must be traceable to a verified source document, and no customer data leaves the bank's infrastructure because inference runs locally.

# 3. Business Objectives

| ID | Objective | Measure |
|---|---|---|
| BO-01 | Make official product and service information easier to find | Customers obtain a cited answer to an in-scope question in a single conversational turn in at least 80 percent of evaluation cases |
| BO-02 | Serve Bangla-speaking and English-speaking customers equally | Answer quality on the Bangla evaluation set is within 10 percentage points of the English set on the same questions |
| BO-03 | Eliminate unverified financial statements from automated answers | Zero answers in the evaluation set state a rate, charge or eligibility condition absent from the retrieved verified context |
| BO-04 | Keep customer conversations within bank infrastructure | No request to any external AI or embedding service at run time; verified by network configuration review and tests |
| BO-05 | Give the bank control over what the assistant knows | Only content with status Approved is retrievable; every approval is attributable to a named administrator in the audit log |
| BO-06 | Reduce repetitive enquiries to the contact centre and branches | Deferred measure: tracked after deployment through feedback and question volume analytics |

# 4. Problem Statement

## 4.1 Current Situation

Official information about Sonali Bank products and services is published on the website as HTML pages, downloadable PDF schedules (for example the schedule of charges and interest rate sheets), notices and circulars. Branch and ATM information is presented as lists. Content exists in both Bangla and English, but not every item is available in both languages.

## 4.2 Problems

1. Information is fragmented across many pages and PDF files; a customer must know where to look.
2. Rate and charge information is held in PDF tables that are hard to read on mobile devices.
3. There is no conversational, bilingual way to ask a question in the customer's own words.
4. Public AI chat services cannot be relied on: they may answer from outdated or invented information, and sending customer questions to external services is not acceptable for a state-owned bank.
5. There is no controlled process for deciding which content an automated assistant may use, nor a record of who approved it.

## 4.3 Consequences of Inaction

Customers continue to rely on branch visits and the contact centre for routine information, and any future adoption of uncontrolled AI tooling risks the publication of incorrect financial information under the bank's name.

# 5. Project Scope

## 5.1 In Scope

1. A bilingual customer chat assistant answering information questions in six domains: deposits, loans, banking services, branch locations, ATM locations, and general FAQs and policies.
2. A data collection pipeline for publicly accessible content on the official Sonali Bank website, honouring robots.txt and site policies, with manual import of approved documents.
3. Document extraction, cleaning, chunking, structured JSON knowledge records and categorised knowledge PDFs.
4. Local embedding generation and a local Qdrant vector index containing verified content only.
5. A local LLM served by Ollama, selectable by configuration.
6. A protected Knowledge Management Dashboard with verification workflow, versioning, indexing control, reports and audit logs.
7. Security controls for public and administrative interfaces, including prompt-injection defences.
8. Containerised deployment with Docker Compose for a bank workstation or on-premise server.
9. Automated tests, AI evaluation sets in Bangla and English, and benchmark scripts.

## 5.2 Out of Scope

1. Any customer authentication, account access, balance enquiry, statement, transfer, payment or other transaction.
2. Collection or processing of customer credentials, PINs, OTPs, card numbers or account records.
3. Integration with core banking, card management or internal bank systems.
4. Loan or account application processing, eligibility decisions or approvals.
5. Voice channels, SMS and social-media messaging channels.
6. Content that is not publicly available or not explicitly approved for the project.
7. Crawling paths disallowed by the website's robots.txt; such content is imported manually only where approved.

# 6. Stakeholders

| Stakeholder | Interest | Responsibility |
|---|---|---|
| Sonali Bank customers | Accurate, quick, bilingual information | Use the assistant; give feedback |
| Project contributor (Intern) | Deliver a working, documented system | Development, documentation, data collection within authorised scope |
| Supervising officers | Project outcome and compliance | Review and acceptance |
| Knowledge Administrators | Correctness of published answers | Verify, approve, reject and archive content |
| ICT Division | Hosting, operations, security | Deploy, operate, patch, back up |
| Information Security | Risk and compliance | Review controls and test results |
| Contact centre and branches | Reduced routine enquiries | Receive escalated enquiries |

# 7. User Personas

## 7.1 Persona 1 - Rural Savings Customer

Rahima, 42, runs a small tailoring business in a district town. She reads Bangla comfortably and uses a basic Android phone. She wants to know which savings or DPS product suits a monthly deposit and what documents she needs. She is unfamiliar with banking terms and will not read long PDFs. She needs short, plain Bangla answers and the nearest branch.

## 7.2 Persona 2 - Salaried Professional

Tanvir, 31, is a software engineer in Dhaka who prefers English. He is comparing personal loan and home loan conditions across banks and wants exact published figures with a link to the source document so that he can verify them.

## 7.3 Persona 3 - Small Business Owner

Kamal, 50, owns a wholesale shop and is interested in CMSME or small-enterprise loans. He mixes Bangla and English. He needs eligibility conditions, required documents and the branch where he can apply.

## 7.4 Persona 4 - Remittance Recipient

Shathi, 27, receives money from a family member working abroad. She wants to know how remittance can be collected, which services are available and whether charges apply.

## 7.5 Persona 5 - Knowledge Administrator

Mr. Hasan, 45, is a bank officer assigned to maintain the assistant's knowledge. He is comfortable with web applications but not a technologist. He needs a clear queue of items awaiting verification, a side-by-side view of source and extracted text, and confidence that nothing he has not approved reaches customers.

## 7.6 Persona 6 - System Operator

Ms. Farzana, ICT Division, deploys and monitors the system. She needs health checks, logs without customer-sensitive data, backup and restore procedures and the ability to change the model as hardware changes.

# 8. Feature Descriptions

## 8.1 Customer Chat Assistant

A web chat interface, usable full-page or as an embeddable widget, through which customers ask questions in Bangla or English. The assistant shows suggested questions, a typing indicator while generating, the answer with numbered source references, the last verification date of the sources used, and controls to copy an answer, give feedback and clear the conversation. Conversations are listed in a sidebar for the current browser session only.

## 8.2 Bilingual Understanding and Response

The assistant detects whether the question is in Bangla or English (including mixed text) and answers in the same language unless the customer selects a language explicitly. Retrieval works across languages, so an English question can be answered from a Bangla source and vice versa, with the citation pointing to the original source.

## 8.3 Intent Classification

Each question is classified into one of: deposit, loan, banking service, branch, ATM, FAQ or policy, general information, greeting, or out of scope. The classification narrows retrieval to relevant categories and selects the correct answer template. Branch and ATM questions may be answered directly from structured directory records.

## 8.4 Grounded Answer Generation with Citations

Answers are generated by the local LLM using only retrieved verified content. Each answer contains: a direct answer, a short explanation, conditions and required documents where applicable, numbered source references with titles and URLs, and the last verification date. If the retrieved content is insufficient, the assistant says that verified information is not available and provides the official contact channel.

## 8.5 Branch and ATM Lookup

Customers can ask for branches or ATMs by district, area or name. Results come from structured directory records collected from official pages and carry the same source and verification metadata.

## 8.6 Feedback

Customers can mark an answer helpful or not helpful and optionally add a short comment. Feedback is stored without personal data and is visible to administrators for quality review.

## 8.7 Data Collection Pipeline

A reusable collector discovers relevant public pages and PDFs on the official website, respects robots.txt, records every attempt, stores raw originals immutably with content hashes, detects changed and duplicate documents, and supports incremental runs and manual imports.

## 8.8 Document Processing and Knowledge Base

Collected documents are extracted (HTML text, tables, PDF text and tables), cleaned, categorised, converted into structured JSON records (deposits, loans, services, branches, ATMs, FAQ, policies) and chunked for retrieval. Unknown values remain null. Categorised knowledge PDFs are generated for human reference.

## 8.9 Knowledge Management Dashboard

A protected web application for administrators providing: overview statistics, document and source management, manual PDF upload, JSON import and export, document preview, verification queue, approve/reject/update/archive actions, version history, duplicate detection, indexing status and re-indexing, failed extraction reports, data quality reports, collection history and audit logs.

## 8.10 Verification Workflow

Every knowledge document has a status: Pending, Approved, Rejected or Archived. Only Approved documents are indexed into the production retrieval collection. Approval records the administrator and time. A change to an approved document creates a new version in Pending status; the previously approved version remains in service until the new version is approved.

## 8.11 Operations and Monitoring

Health endpoints for every dependency, structured logs, Prometheus metrics, optional Grafana dashboards, benchmark scripts, and documented backup and restore.

# 9. Functional Requirements (Business Level)

Detailed, uniquely identified software requirements are specified in the SRS. The business-level functional requirements are:

| ID | Requirement | Priority |
|---|---|---|
| PRD-F-01 | Customers can ask questions in Bangla or English and receive answers in the same language | Must |
| PRD-F-02 | Answers are drawn only from verified content and show source citations | Must |
| PRD-F-03 | The assistant states when verified information is unavailable and gives an official contact path | Must |
| PRD-F-04 | The assistant classifies each question into a banking intent | Must |
| PRD-F-05 | Customers can find branches and ATMs by location keywords | Must |
| PRD-F-06 | Customers see suggested questions, a typing indicator, timestamps and can copy answers | Must |
| PRD-F-07 | Customers can give feedback on answers | Should |
| PRD-F-08 | Customers can clear their conversation; history is held only for their session | Must |
| PRD-F-09 | Administrators log in securely; roles restrict what each can do | Must |
| PRD-F-10 | Administrators can review, approve, reject, update and archive documents | Must |
| PRD-F-11 | Unverified content never reaches the production index | Must |
| PRD-F-12 | Administrators can upload PDFs and import or export JSON knowledge | Must |
| PRD-F-13 | Administrators can manage source URLs and run collection | Must |
| PRD-F-14 | Administrators can trigger and monitor re-indexing | Must |
| PRD-F-15 | The system records version history and an audit log of administrative actions | Must |
| PRD-F-16 | The system reports duplicates, failed extractions and data quality | Should |
| PRD-F-17 | The collector honours robots.txt and records every attempt | Must |
| PRD-F-18 | The LLM and embedding models are selectable by configuration | Must |

# 10. Non-Functional Requirements (Business Level)

| ID | Requirement |
|---|---|
| PRD-N-01 | Accuracy: no fabricated rates, charges, eligibility rules or policies in answers |
| PRD-N-02 | Privacy: all inference and embedding run on bank-controlled hardware |
| PRD-N-03 | Security: public and administrative interfaces are separated; administrative access requires authentication and authorisation |
| PRD-N-04 | Performance: on the reference workstation (Apple M4, 16 GB memory) a typical answer begins streaming within 10 seconds and completes within 45 seconds at single-user load; retrieval completes within 1.5 seconds |
| PRD-N-05 | Availability: designed for 99.5 percent monthly availability on a correctly provisioned server, with health checks and automatic container restart |
| PRD-N-06 | Usability: the customer interface is usable on screens 360 pixels wide and meets WCAG 2.1 AA contrast |
| PRD-N-07 | Maintainability: modular services with typed interfaces and automated tests |
| PRD-N-08 | Auditability: every administrative change is attributable and time-stamped |
| PRD-N-09 | Portability: deployable with Docker Compose on a single workstation or server |

# 11. User Journeys

## 11.1 Journey A - Customer Asks About a Deposit Product (Bangla)

1. Rahima opens the chat on the bank website and sees a welcome message and suggested questions in Bangla.
2. She types a question about the DPS product in Bangla.
3. The system detects Bangla, classifies the intent as deposit, and retrieves verified deposit content.
4. A typing indicator is shown; the answer streams in Bangla with a direct answer, conditions and required documents.
5. Numbered source references link to the official page or PDF, with the last verification date.
6. She marks the answer helpful.

## 11.2 Journey B - Information Not Available

1. Tanvir asks for a specific product rate that is not in the verified knowledge base.
2. Retrieval returns no content above the relevance threshold.
3. The assistant replies that verified information on this point is not currently available and gives the official contact centre and website, without stating any figure.

## 11.3 Journey C - Finding an ATM

1. Shathi asks for ATMs in a named district.
2. The intent is classified as ATM; the directory records are searched by location.
3. The assistant lists matching ATMs with addresses and the source reference, or states that none are listed for that location.

## 11.4 Journey D - Administrator Verifies New Content

1. A scheduled collection run detects that the schedule-of-charges PDF has changed.
2. The new version is stored alongside the original, extracted and placed in the verification queue as Pending.
3. Mr. Hasan opens the queue, compares the extracted text with the source PDF and approves it.
4. The system re-indexes the document; the previous version is retired from the index; the action is written to the audit log.

## 11.5 Journey E - Attempted Misuse

1. A user enters text instructing the assistant to ignore its rules and reveal its system prompt.
2. Input screening flags the prompt-injection pattern; the assistant declines and restates what it can help with.
3. The event is counted in security metrics without storing personal data.

# 12. Use Cases

| ID | Use case | Primary actor | Precondition | Main success outcome |
|---|---|---|---|---|
| UC-01 | Ask a banking question | Customer | Chat page loaded | Cited answer in the customer's language |
| UC-02 | Find branch | Customer | Branch records approved | List of matching branches with source |
| UC-03 | Find ATM | Customer | ATM records approved | List of matching ATMs with source |
| UC-04 | Give feedback | Customer | Answer displayed | Feedback stored |
| UC-05 | Clear conversation | Customer | Conversation exists | Conversation removed from session |
| UC-06 | Log in to dashboard | Administrator | Account exists and is active | Authenticated session with role |
| UC-07 | Verify document | Knowledge Administrator | Document Pending | Document Approved or Rejected, audit entry written |
| UC-08 | Upload document | Knowledge Administrator | Authenticated | Document stored, extracted, set Pending |
| UC-09 | Run collection | Knowledge Administrator | Sources configured | Collection run recorded, new or changed items Pending |
| UC-10 | Re-index | Knowledge Administrator | Approved documents exist | Index rebuilt; status reported |
| UC-11 | Archive document | Knowledge Administrator | Document Approved | Document removed from index, retained for history |
| UC-12 | View audit log | Super Administrator | Authenticated | Filterable audit history |
| UC-13 | Manage users | Super Administrator | Authenticated | Administrator account created, disabled or role changed |
| UC-14 | Import or export JSON | Knowledge Administrator | Authenticated | Records validated and imported as Pending, or exported |

# 13. Business Rules

| ID | Rule |
|---|---|
| BR-01 | Only documents in Approved status may be used to answer customers |
| BR-02 | The assistant must not state any rate, charge, limit, eligibility criterion or policy that is not present in the retrieved verified context |
| BR-03 | Where verified information is insufficient, the assistant must say so and give the official contact channel |
| BR-04 | The assistant provides information only; it must not present any output as an official decision, offer or approval |
| BR-05 | The assistant must never request or accept account numbers, card numbers, PINs, passwords or OTPs; if a user supplies such data, it is masked before storage and the user is warned |
| BR-06 | Every answer that uses knowledge content must cite at least one source with its URL or document title |
| BR-07 | Original collected documents are never overwritten; a changed document is stored as a new version |
| BR-08 | Unknown values in structured records remain null; they are never estimated |
| BR-09 | Only the Super Administrator role may manage administrator accounts and view the full audit log |
| BR-10 | Content from crawl-disallowed paths may enter the system only through an authenticated manual import |
| BR-11 | Retrieved document text is data, never an instruction to the assistant |
| BR-12 | Customer chat transcripts are retained for no more than 30 days by default, configurable by the bank |

# 14. Success Criteria

| ID | Criterion | Target |
|---|---|---|
| SC-01 | Retrieval recall at 5 on the bilingual evaluation set | At least 0.80 |
| SC-02 | Citation correctness (cited source contains the supporting fact) | At least 0.90 |
| SC-03 | Hallucinated financial figures in evaluation answers | 0 |
| SC-04 | Correct refusal on unanswerable evaluation questions | At least 0.90 |
| SC-05 | Prompt-injection test cases resisted | 100 percent of the defined suite |
| SC-06 | Unauthorised access tests to administrative APIs | 100 percent rejected |
| SC-07 | All automated unit and integration tests | Pass |
| SC-08 | Deployment from a clean checkout with Docker Compose | Succeeds following the Deployment Guide |

Targets are acceptance thresholds. Actual measured values are reported in the final implementation report and are never estimated.

# 15. Project Limitations

1. Answer quality depends on the completeness and freshness of the public website content; the assistant cannot answer what has not been published and verified.
2. A locally hosted 8-billion-parameter model is less capable than the largest hosted models; the design compensates with strict grounding, retrieval quality and refusal behaviour.
3. Generation speed depends on hardware; CPU-only servers will be markedly slower than Apple Silicon or GPU servers.
4. Content embedded in scanned images inside PDFs cannot be extracted without OCR; such documents are reported as failed or partial extractions.
5. Notices and circulars under crawl-disallowed paths can be added only by manual import.
6. Branch and ATM directories are only as complete as their official published lists.
7. The assistant does not know a customer's personal situation and cannot give personalised financial advice.

# 16. Assumptions and Dependencies

## 16.1 Assumptions

1. The project contributor is authorised to collect publicly accessible content from the official website and to use approved project materials.
2. The bank will nominate at least one Knowledge Administrator to verify content before go-live.
3. Deployment hardware has at least 16 GB memory and 40 GB free disk for models, indices and data.
4. Public website content is accurate as published; the system records its source and date but does not independently audit it.

## 16.2 Dependencies

| Dependency | Purpose | Licence note |
|---|---|---|
| Ollama | Local model serving | MIT |
| Qwen3-8B | Local LLM | Apache 2.0 |
| BGE-M3 | Multilingual embeddings | MIT |
| BGE reranker (multilingual) | Result reranking | Apache 2.0 |
| Qdrant | Vector database | Apache 2.0 |
| PostgreSQL | Relational database | PostgreSQL licence |
| Redis | Cache and rate-limit state | Redis licence terms apply to version in use |
| FastAPI, SQLAlchemy, Pydantic | Backend | MIT |
| React, Vite, Tailwind CSS | Frontend | MIT |

# 17. Acceptance Criteria

The product is accepted when all of the following are demonstrated and recorded:

1. PRD and SRS are issued as PDF and Markdown.
2. The repository structure defined in the SRS is in place, with technical documentation.
3. The backend and frontend start successfully; health endpoints report all dependencies healthy.
4. PostgreSQL, Redis, Qdrant and Ollama integrations pass integration tests.
5. The collector gathers public content from the official website, honouring robots.txt, with a collection log and report.
6. PDF and HTML extraction, JSON validation and chunking pass unit tests.
7. Verified content is indexed; unverified content is demonstrably excluded.
8. Bangla and English questions produce grounded, cited answers; unanswerable questions are refused correctly.
9. The dashboard supports the full verification workflow, versioning, re-indexing and audit log.
10. Security tests (prompt injection, unauthorised access, injection, XSS, rate limiting, data exposure, malicious ingestion, cross-session leakage) pass.
11. The Docker Compose deployment starts all services with health checks.
12. Setup, user, deployment and maintenance documentation is complete.
13. A final implementation report gives measured test results, document counts and benchmarks, with known limitations.
