"""NaijaTutor AI: demo/premium access, Paystack payments, CBT and admin services.

This package layers a Nigerian exam-prep business model on top of DeepTutor's
optional multi-user mode. It never replaces DeepTutor's account store: users,
passwords, roles and sessions stay in :mod:`deeptutor.multi_user`; NaijaTutor
keeps its own records (profiles, entitlements, payments, usage, CBT) in one
SQLite database with versioned migrations (:mod:`deeptutor.naijatutor.db`).

Everything is server-enforced. Clients (web, Android, iOS, Windows) only
display what the API returns.
"""

PRODUCT_NAME = "NaijaTutor AI"
