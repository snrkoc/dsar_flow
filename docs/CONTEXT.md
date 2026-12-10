# DSAR Flow – design context

Source material for design decisions: course notes (Modules 4.2, 11, 12, Soner's own notes), the 5-stage procedure diagram, and the current prototype. Prototype, fictional data, not legal advice. Items marked **(verify)** come from lecture notes and should be checked against the statute text before they go into the product or a CV.

## 1. Purpose of the tool

Help a controller (responsable du traitement) handle right-of-access requests (nLPD Art. 25, GDPR Art. 15) in a documented, deadline-safe way, with a human (DPO) taking every legal decision. AI only suggests; it never decides, and the tool sends nothing by itself.

## 2. Reference procedure (diagram, 5 stages)

| # | Stage | Meaning on the diagram | Notes from the course |
|---|---|---|---|
| 1 | **Enregistrer** | Record the request | Log every request; phone the person; prepare letter templates / a form; staff must recognise a request and forward it to the DPO |
| 2 | **Identifier** | "Which data are concerned?" | Needs the register of processing activities; a person can be employee and customer: do not share with HR (imperméabilité) |
| 3 | **Traiter** | Collect the requested data | Reply contains only the requester's own personal data |
| 4 | **Répondre** | Provide the information | Secure channel; explain codes and abbreviations (lexicon) |
| 5 | **Clôturer** | Evaluate the processing time | Document and prove what was done and when; clear deadlines for stakeholders; automate |

Ambiguity to resolve: in the diagram "Identifier" is about identifying the **data**, not the person. Checking the requester's identity (Art. 25 / OPDo Art. 16(5)) has no stage of its own, so the design puts it at the end of stage 1, before any data is collected.

## 3. Legal content to build in

### 3.1 Nature of the right (nLPD Art. 25)
- No conditions, no reason needed, no harm to personality required.
- Not transferable on death, no limitation period, cannot be waived in advance, may be repeated.
- In principle free (except disproportionate effort).
- Any form of request is valid, via any channel (hence staff training and intake from several channels).
- The controller stays responsible when a processor (sous-traitant) holds the data.
- Typical motives (course figures): about 10% curious, about 89% in conflict with the controller (dismissal, dispute), about 1% preparing other rights. Design consequence: expect adversarial requests; keep the audit trail tight; a wrong or incomplete answer given intentionally is a criminal offence (Art. 60 nLPD, lecture says let. b, **(verify)**).

### 3.2 Content of the answer
Whether data are processed; a copy of the data; and: controller identity and contact, purpose, retention period or criteria, origin if not collected from the person, existence of an automated individual decision and its logic, recipients or categories of recipients. (GDPR Art. 15 adds: right to rectify, erase, restrict, object; right to complain; transfer safeguards.)

### 3.3 Identity verification
- Do not ask for an ID card by reflex. It only helps if the controller holds something to compare it with (signature, photo).
- Better: login to the account, a code sent to the registered phone or email, reply from the registered address.
- Consequence for the prototype: the method list in `storage.METHODS` should put "identity document seen" last and mark it as the weakest option.

### 3.4 Restrictions (Art. 26)
Refuse, restrict or defer when: a formal law provides it (e.g. professional secrecy); a third party's overriding interest requires it; the request is manifestly unfounded; or, for a private controller, its own overriding interest requires it and the data are not disclosed to third parties. **The reason must always be stated.** Extra grounds for media (Art. 27) are out of scope.

### 3.5 Modalities
- Deadline: normally 30 days; if more time is needed the controller announces the extension within the 30 days (OPDo Art. 18). GDPR: one month, extendable by two, notified within the first month.
- Security: if a file is sent encrypted, the password must not go in the same email. Registered post with acknowledgement, or an encrypted USB key handed over in person.
- Not answering is not a criminal offence, but the person can sue (simplified civil procedure, CPC Art. 243(2)(d) **(verify)**).
- Other cases from the course: CCTV is within access; a person can ask whether they are on a blacklist; police must bring a prosecutor's order (ordonnance) to obtain documents.

### 3.6 Neighbouring rights (not built yet)
Information (Art. 19), objection, rectification, erasure, human review of automated decisions, complaint to the FDPIC, court action, and portability (Art. 28: data given by the person, processed automatically, based on consent or contract, electronic format, same restrictions as Art. 29). Possible later request types.

### 3.7 Unlawful processing (Module 12): why it matters here
Three-step reasoning: personal data? infringement of personality? justification? Justifications: consent, overriding public interest, overriding private interest (Art. 31(2): contract, competition, creditworthiness, research and statistics, media, public figures), law. Relevant mainly to deletion and objection requests and to the "unclear" label of the classifier; not part of the access workflow itself.

## 4. Information governance behind the answer

Finding the data needs a data life cycle (collection, flow, hosting, use, transfers, destruction) and a **register of processing activities**, which answers: Who, What, Why, Where, Until when, How (security measures). Course figures: about 46% of data is structured, about 54% unstructured (shared folders, mail, attachments), of which part is ROT (redundant, obsolete, trivial); unstructured data cannot realistically be found on request.

Design consequence: the synthetic sources should be described like register entries.

## 5. Where the prototype stands against the 5 stages

| Stage | Done | Gap |
|---|---|---|
| 1 Enregistrer | Case register, inbox intake, in-page message view, local-model type suggestion, deadlines (nLPD/GDPR), weekend flag, audit log, identity gate with customer database | Letter templates are only identity check; no phone/other channels; no staff-forwarding path; method order (see 3.3) |
| 2 Identifier | Case linked to a customer record | `processing.csv` has purpose, retention, origin, recipients; missing **Where** (location), **How** (security measures), processors, employee/customer separation |
| 3 Traiter | Collection from CRM, billing, support; only own records; internal notes held back | Human review of held-back notes is a warning only; no recorded decision |
| 4 Répondre | PDF report (French), draft mark until approved | No restriction/refusal decision with stated reason (Art. 26); no lexicon of codes; no delivery-method guidance (password separate, registered post); no cover letter |
| 5 Clôturer | Status `sent`, audit log, extension | No explicit **closed** step; no processing-time evaluation (days used vs. deadline); no reminders |

## 6. Design implications (to decide next)

1. Rename or extend statuses to follow the diagram: registered, identity verified, data collected, answer approved, sent, closed (closing stores days taken and whether on time).
2. Add a human **decision record** per case: full answer, partial (restriction with reason code from Art. 26), refusal, or deferral. Report text follows from it.
3. Extend the register with Where and How, plus processor names; show them in the report.
4. Delivery step: choose the channel (email encrypted, registered post, USB in person) and show the matching rule (password separately).
5. Add a short lexicon to the report for codes and abbreviations used in source fields.
6. Closing metrics for stage 5, shown in the app and in the README.
7. Later: reminders, reply drafting with the local model, request type "portability".
8. UI polish and README screenshot stay last.

## 7. Open questions
- Keep French as the report language and English for the UI?
- Should the tool store the reason for a refusal as free text or a fixed list of Art. 26 grounds? (Fixed list is easier to audit.)
- Is the notes' statement on Art. 60 and CPC 243 to be quoted anywhere? If so, verify first.
