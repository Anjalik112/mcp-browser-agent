"""Writes evals/questions.json and checks every evidence phrase exists in its document.

Each question lists the passage(s) that answer it as (source file, evidence phrase). A
retrieved chunk counts as correct when it comes from that file and contains the phrase.
Facts stated in two documents (the handbook and a detailed policy) list both.
"""
import json
from pathlib import Path

from rag.chunking import load_text

H, IT, TR, FAQ, PDF = ("company_handbook.md", "it_security_policy.md", "travel_and_expense_policy.md",
                       "ledgerly_product_faq.md", "benefits_guide.pdf")
Q = [
    # --- company handbook (12)
    ("How many days of annual leave can I carry into next year?", [(H, "Up to 5 unused days can be carried")]),
    ("Do I need a doctor's note if I am sick for three days?", [(H, "For more than 2 sick days in a row")]),
    ("How much leave does the non-birthing parent get when a baby is born?", [(H, "Non-birthing parents get 4 weeks")]),
    ("What are the core working hours?", [(H, "Core hours are 11:00 to 16:00 IST")]),
    ("Can I work from another country for a few weeks?", [(H, "limited to 30 days a year")]),
    ("What is the notice period once probation is over?", [(H, "After probation the notice period is 60 days")]),
    ("When are salaries paid each month?", [(H, "Salaries are paid on the last working day")]),
    ("Do I have to declare a gift from a vendor?", [(H, "worth more than INR 2,000 must be declared")]),
    ("How long does the internal committee take to finish a harassment inquiry?", [(H, "completes its inquiry within 90 days")]),
    ("In which months do performance reviews happen?", [(H, "twice a year, in April and October")]),
    ("How many days of bereavement leave do I get if a parent dies?", [(H, "Bereavement leave is 5 paid days")]),
    ("Who handles payroll questions?", [(H, "Payroll questions: payroll@example.com")]),
    # --- IT and security policy (9)
    ("How long must a work password be?", [(IT, "at least 14 characters long")]),
    ("Can I copy files to a USB stick?", [(IT, "USB storage drives are blocked")]),
    ("What does IT-SEC-07 say about installing new software?", [(IT, "reviews new software within 3 working days")]),
    ("After how many minutes must my screen lock automatically?", [(IT, "lock automatically after 5 minutes")]),
    ("Can IT erase my personal photos if I use my own phone for work email?", [(IT, "never your personal")]),
    ("Which data class do salary details belong to?", [(IT, "Confidential: customer data, contracts, pricing and salary")]),
    ("Can I send an encryption key to a colleague by email?", [(IT, "Restricted data must never be sent")]),
    ("What should I do before using airport Wi-Fi for work?", [(IT, "connect to the VPN before opening")]),
    ("What happens to my laptop's VPN access if I skip security updates for two weeks?", [(IT, "more than 14 days behind is blocked from the VPN")]),
    # --- travel and expense policy (9)
    ("What is the hotel limit per night in London?", [(TR, "London: GBP 180")]),
    ("How much is mileage if I drive my own car on a business trip?", [(TR, "mileage is paid at INR 12 per km")]),
    ("Is business class ever allowed?", [(TR, "Business class is only allowed with written approval from the CFO")]),
    ("Are airport lounge visits reimbursed?", [(TR, "airport lounge access")]),
    ("When can I claim laundry during a trip?", [(TR, "Laundry is reimbursed only on trips longer than 5 nights")]),
    ("Who can get a corporate credit card?", [(TR, "travel more than 4 times a quarter")]),
    ("How is the daily allowance counted on the day I fly home?", [(TR, "count as half days")]),
    ("What does FIN-TRV-03 say about visa fees?", [(TR, "Visa fees and the cost of the photos")]),
    ("What is the hotel limit per night in Pune?", [(H, "up to INR 6,000 per night in metro cities"), (TR, "up to INR 6,000 per night in metro")]),
    # --- Ledgerly product FAQ (9)
    ("How much does the Ledgerly Growth plan cost?", [(FAQ, "Growth: INR 1,999 per month")]),
    ("How long is the free trial?", [(FAQ, "14-day free trial")]),
    ("Can Ledgerly create e-invoices with an IRN?", [(FAQ, "generates the IRN and QR code")]),
    ("Can I move my invoices into Tally?", [(FAQ, "a format that Tally can import")]),
    ("Where are customers' invoices stored?", [(FAQ, "data centres in India (Mumbai region)")]),
    ("What is the API rate limit?", [(FAQ, "100 requests per minute per account")]),
    ("Do I get my money back if I cancel a yearly plan after two weeks?", [(FAQ, "within the first 30 days get a pro-rata refund")]),
    ("What time is customer support open?", [(FAQ, "9:00 to 21:00 IST, Monday to Saturday")]),
    ("When are payment reminders sent?", [(FAQ, "3 days before the due date")]),
    # --- benefits guide PDF (6)
    ("How much is deducted for adding my parents to health insurance?", [(PDF, "INR 9,800 per parent per year")]),
    ("How many free counselling sessions do I get?", [(PDF, "up to 6 free, confidential counselling sessions")]),
    ("How much does life insurance pay out?", [(PDF, "3 times your annual fixed pay")]),
    ("How much is loaded on the meal card each month?", [(PDF, "INR 2,200 a month")]),
    ("What bonus do I get if a friend I referred joins?", [(PDF, "referral bonus of INR 50,000")]),
    ("What is the yearly wellness allowance?", [(H, "wellness allowance is INR 12,000"), (PDF, "up to INR 12,000 per year")]),
]
UNANSWERABLE = [
    "What is the company's stock price today?",
    "How many vacation days do employees in the London office get?",
    "Does Ledgerly integrate with SAP?",
    "What is the dress code for client meetings?",
    "Who won the company hackathon last year?",
]

docs = {p.name: " ".join(load_text(p).split()) for p in Path("sample_docs").iterdir()}
items = []
for i, (question, relevant) in enumerate(Q, 1):
    for source, evidence in relevant:
        assert evidence in docs[source], f"#{i}: {evidence!r} not in {source}"
    items.append({"id": i, "question": question,
                  "relevant": [{"source": s, "evidence": e} for s, e in relevant]})
for j, question in enumerate(UNANSWERABLE, len(items) + 1):
    items.append({"id": j, "question": question, "relevant": []})
Path("evals/questions.json").write_text(json.dumps(items, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
print(f"{len(Q)} answerable + {len(UNANSWERABLE)} unanswerable questions; every evidence phrase found")
