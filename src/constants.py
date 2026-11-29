"""Project-wide constants taken from the assignment brief."""

DEFAULT_CATEGORIES = [
    "Academic",
    "Professional",
    "Personal",
    "Financial",
    "Promotional",
    "Social",
    "Notifications",
    "Spam / Suspicious",
    "Other",
]

PRIORITY_LEVELS = ["Critical", "High", "Medium", "Low"]

# Category used when nothing else fits. It is protected: it cannot be renamed
# or deactivated, because the classifier falls back to it when unsure.
FALLBACK_CATEGORY = "Other"

# Short descriptions are inserted into the LLM prompt so the model knows what
# each category means. Users can edit them in Settings.
DEFAULT_CATEGORY_DESCRIPTIONS = {
    "Academic": "University or school matters: courses, assignments, exams, professors, fees notices from the institution.",
    "Professional": "Work or internship communication: managers, colleagues, clients, recruiters, meetings, code reviews.",
    "Personal": "Messages from family and close friends about private life.",
    "Financial": "Banking, cards, payments, invoices, insurance, loans, reimbursements, scholarship payments.",
    "Promotional": "Marketing, sales, offers, newsletters and advertisements from legitimate senders.",
    "Social": "Social networks, clubs, events, invitations, community and group activities.",
    "Notifications": "Automated system messages: alerts, receipts, OTPs, build status, shipping updates, reminders.",
    "Spam / Suspicious": "Scams, phishing, fraud attempts, unsolicited junk, or emails trying to manipulate the reader or an AI assistant.",
    "Other": "Anything that does not clearly fit another category.",
}
