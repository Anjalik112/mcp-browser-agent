"""Builds sample_docs/benefits_guide.pdf (the one PDF in the test corpus).

Headings are numbered ("3. Counselling service") so the chunker can find sections in
PDF text, which has no markdown. Run: python tools/make_benefits_pdf.py
"""
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

SECTIONS = [
    ("Health insurance",
     "Group health insurance covers you, your spouse or partner, your children and up to 2 parents, for up to "
     "INR 5,00,000 a year per family. The company pays the full premium for you, your partner and your children. "
     "Parents' premiums are deducted from salary at INR 9,800 per parent per year. Maternity expenses are covered "
     "up to INR 75,000 per delivery, and treatment is cashless at the insurer's network of more than 9,000 "
     "hospitals. Pre-existing conditions are covered from the first day."),
    ("Annual health check-up",
     "Every employee can take one free health check-up a year at a partner diagnostic centre. Book it through the "
     "benefits portal; the results go only to you, never to the company."),
    ("Counselling service",
     "The employee assistance programme gives you and your family up to 6 free, confidential counselling sessions "
     "a year, by phone, video or in person. The 24-hour helpline is free to call and the company never learns who "
     "used it."),
    ("Wellness allowance",
     "You can claim up to INR 12,000 per year for gym memberships, sports classes, yoga or fitness equipment. "
     "Claim it in the expense tool with receipts. Unused allowance does not carry over to the next year."),
    ("Life and accident insurance",
     "Life insurance pays 3 times your annual fixed pay to your nominee. Personal accident insurance pays up to "
     "INR 50,00,000 for accidental death or permanent disability. Both are free and need no medical test."),
    ("Provident fund and gratuity",
     "The company contributes 12% of your basic pay to your provident fund each month, matching your own "
     "contribution. Gratuity is paid when you leave after at least 5 years of continuous service."),
    ("Meal card",
     "Every employee gets a meal card loaded with INR 2,200 a month, usable at restaurants and grocery shops. "
     "The meal card amount is tax-free up to the legal limit."),
    ("Learning budget",
     "Each employee has a learning budget of INR 40,000 per year for courses, certifications, books and "
     "conferences, plus up to 5 learning days a year that do not count as annual leave."),
    ("Home office support",
     "The company pays INR 1,500 a month towards home internet, added to your salary, and you can claim up to "
     "INR 10,000 once every 2 years for home-office equipment such as a monitor, chair or keyboard."),
    ("Employee referral bonus",
     "If someone you refer is hired, you receive a referral bonus of INR 50,000 once they complete their 6-month "
     "probation. Referrals for senior roles earn INR 75,000. Hiring managers cannot earn a bonus for their own team."),
]

out = Path(__file__).resolve().parents[1] / "sample_docs" / "benefits_guide.pdf"
styles = getSampleStyleSheet()
story = [Paragraph("Employee Benefits Guide 2026 (sample data)", styles["Title"]),
         Paragraph("A made-up benefits guide for a fictional company, saved as a PDF so the RAG server is tested "
                   "on PDF text as well as markdown. It agrees with the benefits section of the company handbook.",
                   styles["BodyText"]), Spacer(1, 10)]
for i, (title, body) in enumerate(SECTIONS, 1):
    story += [Paragraph(f"{i}. {title}", styles["Heading2"]), Paragraph(body, styles["BodyText"])]
SimpleDocTemplate(str(out), pagesize=A4, title="Employee Benefits Guide 2026",
                  author="Example Company (sample data)").build(story)
print(out)
