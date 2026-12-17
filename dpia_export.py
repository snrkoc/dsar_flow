"""Castrum DPO, DPIA export as Markdown (no Streamlit, no database). PDF comes in version 1.1.

The export is written in the language lang (the organisation's document language)."""
import dpia
import dpia_catalogue as dc
import i18n
from i18n import N_


def _line(text) -> str:
    return (str(text or "").strip() or "-").replace("\n", "  \n")


def to_markdown(item: dict, risk_list: list, org: dict, activities: list,
                lang: str = i18n.DEFAULT) -> str:
    t = lambda text: i18n.gettext(text, lang) if isinstance(text, str) else text  # noqa: E731
    sections = item.get("sections") or {}
    names = ", ".join(f"{a['ref']} {a['name']}" for a in activities
                      if a["id"] in item.get("activity_ids", []))
    gdpr = (org.get("gdpr_applies") or "") == "yes"
    out = [f"# {item['ref']}: {item['title']}", "",
           t(N_("Data controller: {name}")).format(name=org.get("name", "")) + "  ",
           t(N_("RoPA activities: {names}")).format(names=names or "-") + "  ",
           t(N_("Version {version}, status: {status}")).format(
               version=item.get("version", 1),
               status=t(dpia.STATUS_LABELS.get(item.get("status"), item.get("status")))) + "  ",
           t(N_("Legal basis: FADP art. 22 and 23; OPDo art. 14; GDPR art. 35 and 36") if gdpr
             else N_("Legal basis: FADP art. 22 and 23; OPDo art. 14")), ""]
    for key, title in dc.SECTIONS:
        out += [f"## {t(title)}", ""]
        for field, label, _ in dc.FIELDS.get(key, []):
            out.append(f"**{t(label)}:** {_line(sections.get(key, {}).get(field))}  ")
        if key == "processing":
            out += ["", "| {} | {} | {} |".format(t(N_("Principle")), t(N_("Answer")),
                                                  t(N_("Reference"))), "|---|---|---|"]
            answers = sections.get("principles", {})
            for pkey, text, ref in dc.PRINCIPLES:
                out.append(f"| {t(text)} | {t(dc.PRINCIPLE_ANSWERS.get(answers.get(pkey), '-'))} | "
                           f"{t(ref)} |")
        if key == "risks":
            out += ["| {} | {} | {} | {} |".format(t(N_("Risk")), t(N_("Likelihood")),
                                                   t(N_("Severity")), t(N_("Level"))),
                    "|---|---|---|---|"]
            for r in risk_list:
                out.append(f"| {r['title']} | {t(dc.LIKELIHOOD.get(r['likelihood'], '-'))} | "
                           f"{t(dc.SEVERITY.get(r['severity'], '-'))} | "
                           f"{t(dc.LEVEL_LABELS.get(r['before'], '-'))} |")
        if key == "measures":
            for r in risk_list:
                measures = [f"{m['key']} {t(m['text'])} ({t(m.get('status_label', '-'))})"
                            for m in r["measure_rows"]]
                if r.get("other_measures"):
                    measures.append(r["other_measures"])
                out.append(f"- **{r['title']}:** {'; '.join(measures) or '-'}")
        if key == "residual":
            out += ["", "| {} | {} | {} | {} | {} |".format(
                        t(N_("Risk")), t(N_("Likelihood")), t(N_("Severity")),
                        t(N_("Residual level")), t(N_("Outside our control"))),
                    "|---|---|---|---|---|"]
            for r in risk_list:
                out.append(f"| {r['title']} | {t(dc.LIKELIHOOD.get(r['res_likelihood'], '-'))} | "
                           f"{t(dc.SEVERITY.get(r['res_severity'], '-'))} | "
                           f"{t(dc.LEVEL_LABELS.get(r['after'], '-'))} | "
                           f"{t(N_('Yes')) if r.get('cannot_influence') else t(N_('No'))} |")
        if key == "result":
            result = item.get("result") or dpia.residual(risk_list)
            rows = ((N_("Residual risk"), t(dpia.RESIDUAL_LABELS.get(result, result))),
                    (N_("Decision"), t(dc.RESULT_ACCEPTABLE.get(item.get("acceptable"), "-"))),
                    (N_("Reason"), _line(item.get("decision_reason"))),
                    (N_("Approved by"), f"{_line(item.get('approved_by'))} "
                                        f"{(item.get('approved_at') or '')[:10]}"),
                    (N_("Next review"), _line(item.get("review_date"))))
            out += [f"**{t(label)}:** {value}  " for label, value in rows]
        if key == "consultation":
            data = item.get("consultation") or {}
            duties = dpia.consultation(item.get("result") or dpia.residual(risk_list), org, data)
            if (item.get("result") or dpia.residual(risk_list)) != dpia.RESIDUAL_HIGH:
                out.append(t(N_("Not required: the residual risk is not high (FADP art. 23 "
                                "para. 1).")))
            for duty_key, text, ref in duties:
                sent = data.get(f"{duty_key}_sent", "")
                due = dpia.answer_due(duty_key, sent, bool(data.get(f"{duty_key}_extended")))
                out.append(f"- {t(text)} ({t(ref)})" + (
                    " " + t(N_("Sent {sent}, answer due {due}.")).format(sent=sent, due=due)
                    if sent else ""))
        out.append("")
    return "\n".join(out)
