# Security Review, Sealed Introductions

Date, 29 December 2026. Reviewer shape, Decepticon hackathon skill. Scope checker, own local code only, hackathon lab only, no live target, no external system, no install, no Docker run. Target folder, workspace hackathons flyio sealed introductions.

## Recon notes

1. Stack, Python standard library HTTP server, one matcher module, one Box client module, static page, static script, JSON state file, local packet folder.
2. Routes, home page, style file, script file, health, connector status, state, audit, reset seed, cards, packet.
3. Trust boundary, public demo visitor can read state and audit, can add cards, can ask packet filing, operator consent switches are self asserted in this demo design.
4. Secrets, no token in code, no Authorization header sent by app, Box credential stays with connector, gateway URL comes from environment.
5. Private data, private name and private contact stay in local state file, public card returns masked name and sealed contact, state route check found zero private contact fields and zero seed private names.

## Findings and blue team fixes

### 1. Stored script injection through listing text, severity high, fixed

Evidence, match summary, reasons, missing proof, room fields and audit fields were placed into page HTML without escaping. A card summary with script markup could run in a visitor browser.
Fix, escapeHtml added in static script, every user controlled value placed into HTML now passes through escapeHtml.
Verify, code search shows escaped summary, reasons, missing proof, masked fields, score and audit fields. Existing tests still pass.

### 2. Reset wipe and duplicate guard bypass, severity high, fixed

Evidence, reset seed route had no guard. Any visitor could wipe cards, packets and audit, then file the same pair again.
Fix, reset is locked unless ALLOW_SEED_RESET is set in the deployment environment. Page shows the locked message when reset is refused.
Verify, local check with guard header returned 403 and reset locked message. Unit test covers reset gate default locked.

### 3. Cross site request forgery and simple request abuse, severity high, fixed

Evidence, POST routes parsed JSON body without content type check, custom header check or origin check.
Fix, POST guard requires JSON content type, X-Sealed-Request header value 1, and same host origin when origin is present. Page script sends the header.
Verify, local reset check with plain text content type returned 403 request guard refused. Unit test covers good origin, bad origin and plain text refusal.

### 4. Consent gate type bypass, severity high, fixed

Evidence, consent check used truthiness. Text value false counted as true, number value 1 counted as true.
Fix, reveal_allowed now requires exact boolean true for consent one, consent two and terms.
Verify, local packet check with text false values returned 403 reveal refused. Unit test covers text false and number values.

### 5. Contact masking bypass, severity high, fixed

Evidence, redaction covered plain email and phone only. Links, handles and obfuscated email could pass. Category, place, budget, timeline and language were returned raw in public card, and match reasons used raw category, place and language.
Fix, redaction now covers obfuscated email, plain email, links, handles and phone shapes. Public card fields and match reason fields now pass through redaction.
Verify, unit tests cover link, handle, obfuscated email and public field redaction. State route check found zero private contact fields and zero seed private names.

### 6. Side confusion crash, severity medium, fixed

Evidence, packet route accepted an offer id as want id and a want id as offer id, match lookup could return none, packet text could crash.
Fix, packet route checks want side and offer side, and returns pair not found when match is none.
Verify, local side swap check returned 404 pair not found.

### 7. Duplicate packet race and state corruption, severity medium, fixed

Evidence, threaded server handled POST routes without a lock. Two packet requests for one pair could both pass duplicate check. State save wrote the file in place.
Fix, one state lock wraps GET and POST handling. State save writes a temporary file then replaces the state file.
Verify, code review confirms lock and atomic replace. Tests pass.

### 8. Body and card abuse, severity medium, fixed

Evidence, request body length had no limit, bad length could crash, payload could be a list, cards had no cap, audit had no cap, ranking cost grows with card count.
Fix, body limit 16384 bytes, bad length and non object payload return bad request, card cap 100, audit cap 200.
Verify, local big body check returned 400 bad request. Tests pass.

### 9. Box gateway honesty and error leakage, severity medium, fixed

Evidence, gateway success was claimed even when response had no file id. Raw gateway error text could enter audit, and gateway URL could be unsafe scheme or internal address if environment was set wrong. Upload filename could carry path or quote characters when called directly.
Fix, gateway success now requires a file id. Error text is generic. Gateway URL must be https, or http on local lab hosts only. Filename is reduced to a safe base name. Raw gateway response is no longer returned.
Verify, unit tests cover filename traversal, gateway scheme guard and gateway response with no file id.

### 10. Secret leakage through repo files, severity medium, fixed

Evidence, local state file holds private name and private contact in plain text, packet folder holds packet text, no ignore file existed.
Fix, ignore file added for data folder, cache files and env file.
Verify, ignore file present in project folder. Residual risk, operator must still keep state file out of public repo and use fictional demo data only.

### 11. Missing browser safety headers, severity low, fixed

Evidence, page and JSON responses had no content type sniffing guard, frame guard, content security policy or cache guard.
Fix, JSON responses send nosniff and no store. File responses send nosniff, frame deny and a self only content security policy.
Verify, local health check showed nosniff and no store headers.

## Residual risks

1. Demo has no user login. Anyone with the demo link can read public summaries, trust notes, masked initials, packets preview and audit. Use fictional data only.
2. Consent switches are operator asserted. Real product needs signed consent proof from both sides before reveal.
3. Card adding and packet filing remain public for demo use. Card cap and body limit reduce abuse, rate limit at platform edge is still wise before public launch.
4. Reset is locked by default. Operator can set ALLOW_SEED_RESET in Sprite environment only for a controlled demo reset window, then remove it.
5. Box upload path still needs dashboard Gateway Playground confirmation during deploy. App now refuses to claim Box success without a file id.

## Verify results

1. Unit tests, 13 ran, all passed.
2. Local health, 200, ok true, app name Sealed Introductions.
3. Reset without guard, 403.
4. Reset with guard and locked deployment, 403.
5. Consent text false packet, 403.
6. Side swap packet, 404.
7. Big body card, 400.
8. State private check, zero matches for private contact field and seed private names.

## Severity count

Critical, 0. High, 5. Medium, 5. Low, 1. Total, 11. Fixed in code, 11. Residual design risks, 5 listed above.
