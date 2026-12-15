# Ledgerly Product FAQ (sample data)

Ledgerly is the invoicing and payments app that our (fictional) company sells to small businesses in India. This FAQ
is made up so the RAG server has a customer-facing document next to the internal policies.

## What is Ledgerly?
Ledgerly lets small businesses create GST-compliant invoices, send them by email or WhatsApp, collect payments by UPI,
cards or bank transfer, and see who still owes them money. It runs in the browser and has apps for Android and iOS.

## Plans and pricing
- Starter: INR 499 per month, for up to 3 users and 100 invoices a month.
- Growth: INR 1,999 per month, for up to 10 users and unlimited invoices.
- Enterprise: custom pricing, unlimited users, single sign-on and a dedicated account manager.

Prices exclude 18% GST. Paying yearly gives 2 months free.

## Is there a free trial?
Yes. Every new account gets a 14-day free trial of the Growth plan, with no card required. At the end of the trial you
choose a plan, or the account becomes read-only until you do.

## Which payment methods can customers use?
Invoices include a payment link that accepts UPI, debit and credit cards, net banking and bank transfer. Ledgerly
marks an invoice as paid automatically when a UPI or card payment succeeds. Bank transfers are matched when you import
your bank statement.

## Does Ledgerly support GST e-invoicing?
Yes. On the Growth and Enterprise plans, Ledgerly generates the IRN and QR code for e-invoices through the government
portal. You need your GSTIN and e-invoice portal credentials to switch this on.

## Can I export my data?
You can export invoices, customers and payments as CSV or Excel at any time, on every plan. Growth and Enterprise
plans can also export vouchers in a format that Tally can import.

## Where is my data stored?
All customer data is stored in data centres in India (Mumbai region) and backed up every day to a second region in
India. Data is encrypted at rest and in transit.

## How do I keep my Ledgerly account secure?
Turn on two-factor authentication in Settings > Security; you can use an authenticator app or SMS codes. Enterprise
customers can require single sign-on for all their users. Ledgerly staff will never ask for your password or one-time
codes.

## Does the mobile app work offline?
Yes. The Android and iOS apps can create invoices offline; they sync automatically when the phone is back online.
Payment links are only created once the invoice has synced.

## Is there an API?
Yes, on the Growth and Enterprise plans. The REST API is limited to 100 requests per minute per account; Enterprise
plans can ask for a higher limit. Webhooks notify your system when an invoice is paid.

## What is the uptime commitment?
Enterprise plans include a 99.9% monthly uptime SLA with service credits if it is missed. Starter and Growth plans
have no formal SLA, though they run on the same infrastructure.

## When is support available?
Chat and email support is available from 9:00 to 21:00 IST, Monday to Saturday, for every plan. Enterprise customers
also get phone support and a 1-hour first response time for urgent issues.

## Can I get a refund?
Monthly plans can be cancelled at any time and stop at the end of the billing month; they are not refunded. Yearly
plans cancelled within the first 30 days get a pro-rata refund.

## How do I close my account?
Account owners can close the account in Settings > Billing. The data is kept for a 30-day grace period, during which
the account can be restored, and is then deleted permanently.

## Can I invoice in other currencies?
Yes. Invoices can be issued in 25 currencies. Reports are always shown in INR, using the exchange rate on the invoice
date.

## Recurring invoices and reminders
You can schedule recurring invoices weekly, monthly or yearly. Ledgerly sends payment reminders 3 days before the due
date, on the due date, and 7 days after it; you can change or switch off each reminder.
