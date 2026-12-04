# Legal, ethical and OPSEC guardrails

1. **Public data only.** Only official, documented public APIs. No scraping, no login-walled or private content, no fake accounts.
2. **Passive mode.** The system never posts, comments, likes, follows or messages anyone.
3. **Lawful purpose.** A case cannot be opened without the examiner's public-data declaration and a stated scope and date range.
4. **Data minimisation.** Collection is limited to the case keywords, region and dates. Identities are pseudonymised at ingestion.
5. **Purpose limitation and retention.** Data belongs to a case. Delete it when the case is closed and the retention period ends (to be configured, e.g. 30 days).
6. **Human in the loop.** The system only flags content. Analysts confirm or dismiss. Takedown requests, notices and FIRs go through the agency's own legal process.
7. **Accountability.** Every action is written to a tamper-evident custody log.
8. **Evidence integrity.** SHA-256 hashes for every item and a sealed manifest support certification of electronic records (Bharatiya Sakshya Adhiniyam, 2023, Section 63).
9. **Platform terms.** Respect each API's terms and quotas (YouTube API Services Terms, Bluesky developer guidelines, GDELT usage guidance).
10. **No classified data.** The framework handles open-source data only and is kept separate from any restricted internal system.

Relevant laws to cite in the report: Digital Personal Data Protection Act 2023, Information Technology Act 2000,
Bharatiya Sakshya Adhiniyam 2023, and the organisation's own social media and OPSEC policy.
