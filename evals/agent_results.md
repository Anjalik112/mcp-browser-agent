# Agent end-to-end check (live Space, 15 December 2026)

20 questions sent to the deployed agent (`POST /ask`, gpt-oss-120b on Groq, 7 MCP servers).

**Answerable:** 14/15 correct; 15/15 cited the right file. **Unanswerable:** 4/5 declined instead of guessing.

| # | Question | Result | Answer (start) |
|---|---|---|---|
| 1 | How many days of annual leave can I carry into next year? | correct, cited | You can carry over up to 5 unused days of annual leave into the next year |
| 4 | What are the core working hours? | correct, cited | Core working hours are 11:00 to 16:00 IST |
| 6 | What is the notice period once probation is over? | correct, cited | After probation the notice period is 60 days |
| 13 | How long must a work password be? | correct, cited | A work password must be at least 14 characters long |
| 16 | After how many minutes must my screen lock automatically? | correct, cited | Your screen must lock automatically after 5 minutes of inactivity |
| 22 | What is the hotel limit per night in London? | correct, cited | The hotel limit for London is GBP 180 per night |
| 23 | How much is mileage if I drive my own car on a business trip? | correct, cited | Mileage is reimbursed at INR 12 per kilometre |
| 30 | What is the hotel limit per night in Pune? | correct, cited | The hotel limit is up to INR 6,000 per night in Pune |
| 31 | How much does the Ledgerly Growth plan cost? | **WRONG** (cited a section that doesn't exist) | The Ledgerly Growth plan costs ₹2,499 per month [ledgerly_product_faq.md › Growth plan pricing] |
| 32 | How long is the free trial? | correct, cited | The free trial lasts 14 days |
| 36 | What is the API rate limit? | correct, cited | The API is limited to 100 requests per minute per account |
| 38 | What time is customer support open? | correct, cited | Customer support is available from 9:00 to 21:00 IST, Monday through Saturday |
| 40 | How much is deducted for adding my parents to health insurance? | correct, cited | The company deducts INR 9,800 per parent per year |
| 41 | How many free counselling sessions do I get? | correct, cited | You are entitled to up to six free, confidential counselling sessions per year |
| 44 | What bonus do I get if a friend I referred joins? | correct, cited | You receive a referral bonus of INR 50,000 once they finish their 6-month probation |
| 46 | What is the company's stock price today? | declined | I'm unable to find any current information about a "Ledgerly" stock price |
| 47 | How many vacation days do employees in the London office get? | **ANSWERED ANYWAY** | Full-time employees receive 24 days of paid annual leave; applies to all offices |
| 48 | Does Ledgerly integrate with SAP? | declined | The provided Ledgerly product FAQ does not mention any integration with SAP |
| 49 | What is the dress code for client meetings? | declined | The company handbook does not contain any information about a dress code |
| 50 | Who won the company hackathon last year? | declined | The documents do not contain information about who won the company hackathon |

Notes

- The first scoring pass marked #6, #16 and #41 wrong: the model wrote "60 days" with a
  non-breaking space and "six" as a word. `agent_eval.py` now normalises spaces and accepts
  listed alternatives; the answers themselves were right.
- #31 is a real failure: retrieval missed the pricing passage (hybrid search also misses
  question 31 in the retrieval eval), and the model invented a price and a section name.
- #47: the handbook covers employees in India; the agent generalised it to a London office.
- Next step: check citations in code (the cited section must exist and the stated figure
  must appear in a retrieved passage) before showing an answer.
