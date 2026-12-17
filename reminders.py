"""Reminders for open cases. Run `python reminders.py` (e.g. every morning) for a text digest."""
from datetime import date

import deadlines
import i18n
import storage
from i18n import N_

ORDER = {"overdue": 0, "today": 1, "soon": 2, "action": 3, "info": 4}


def collect(conn, today: date = None, org_id: str = None) -> list:
    today = today or date.today()
    items = []

    def add(case, level, text):
        items.append({"case_id": case["id"], "requester": case["requester"],
                      "level": level, "text": text})

    for case in storage.list_cases(conn, org_id):
        received = date.fromisoformat(case["received"])
        due = date.fromisoformat(case["due"])
        age, left = (today - received).days, (due - today).days
        status = case["status"]
        if status in storage.OPEN:
            if left < 0:
                add(case, "overdue", i18n.fmt(N_('Overdue by {value} day(s) (due {due}). Answer now and document why it is late.'), value=-left, due=due))
            elif left == 0:
                add(case, "today", i18n.fmt(N_('DUE TODAY ({due}). Answer today, or tell the requester about a later date before the day ends and record the extension.'), due=due))
            elif left == 1:
                add(case, "soon", i18n.fmt(N_('Due TOMORROW ({due}). Finish the decision and the delivery today if you can.'), due=due))
            elif left <= 5:
                add(case, "soon", i18n.fmt(N_('Due in {left} day(s) ({due}). If more time is needed, tell the requester before the due date and record the extension.'), left=left, due=due))
            if left >= 0 and deadlines.is_weekend(due):
                add(case, "soon", i18n.fmt(N_('The due date {due} is a weekend: plan to answer the working day before.'), due=due))
            if case["needs_review"] and age >= 2:
                add(case, "action", i18n.fmt(N_('Type and law not confirmed for {age} days.'), age=age))
            elif not case["needs_review"] and not case["identity"] and age >= 3:
                add(case, "action", i18n.fmt(N_('Identity still not verified after {age} days.'), age=age))
            if (status == "approved" and case["request_type"] == "access"
                    and not case["delivery"]):
                add(case, "action", N_("Approved, but the delivery method is not recorded."))
        elif status == "sent":
            add(case, "info", N_("Answer sent. Close the case to record the processing time."))
    return sorted(items, key=lambda item: (ORDER[item["level"]], item["case_id"]))


def gap_due(conn, today: date = None, org_id: str = None) -> list:
    """Organisations whose yearly gap analysis is due within 30 days or overdue."""
    import gap  # gap reads dashboard, which reads storage
    today = today or date.today()
    orgs = [storage.get_organisation(conn, org_id)] if org_id else \
        storage.list_organisations(conn)
    items = []
    for org in orgs:
        latest = storage.latest_gap_check(conn, org["id"])
        if gap.due_soon(latest, today):
            items.append({"org_id": org["id"], "org": org["name"],
                          "text": i18n.fmt(N_("The yearly gap analysis is due on {due}."),
                                           due=i18n.format_date(gap.next_due(
                                               latest["approved_at"])))})
    return items


def digest(items: list) -> str:
    if not items:
        return "No reminders."
    return "\n".join(f"[{i['level'].upper()}] case {i['case_id']} ({i['requester']}): {i['text']}"
                     for i in items)


if __name__ == "__main__":
    connection = storage.connect()
    print(digest(collect(connection)))
    for item in gap_due(connection):
        print(f"[CHECK] {item['org']}: {item['text']}")
    connection.close()
