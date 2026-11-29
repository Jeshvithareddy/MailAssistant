"""Helper for defining one synthetic email record."""


def mk(category, priority, needs_reply, sender, subject, body, tags="", alt=None):
    """Build one email record.

    tags : space-separated manual tags (urgent, deadline, detailed, injection).
    alt  : a second acceptable category for genuinely ambiguous emails, else None.
    """
    return {
        "sender": sender,
        "subject": subject,
        "body": body.strip(),
        "true_category": category,
        "true_priority": priority,
        "needs_reply": needs_reply,
        "is_ambiguous": alt is not None,
        "alt_category": alt or "",
        "tags": ";".join(tags.split()),
    }
