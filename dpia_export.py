"""Castrum DPO, DPIA export as Markdown (no Streamlit, no database). PDF comes in version 1.1."""
import dpia
import dpia_catalogue as dc


def _line(text) -> str:
    return (str(text or "").strip() or "-").replace("\n", "  \n")


def to_markdown(item: dict, risk_list: list, org: dict, activities: list) -> str:
    sections = item.get("sections") or {}
    names = ", ".join(f"{a['ref']} {a['name']}" for a in activities
                      if a["id"] in item.get("activity_ids", []))
    out = [f"# {item['ref']}: {item['title']}", "",
           f"Data controller: {org.get('name', '')}  ",
           f"RoPA activities: {names or '-'}  ",
           f"Version {item.get('version', 1)}, status: "
           f"{dpia.STATUS_LABELS.get(item.get('status'), item.get('status'))}  ",
           "Legal basis: FADP art. 22 and 23; OPDo art. 14"
           + ("; GDPR art. 35 and 36" if (org.get("gdpr_applies") or "") == "yes" else ""), ""]
    for key, title in dc.SECTIONS:
        out += [f"## {title}", ""]
        for field, label, _ in dc.FIELDS.get(key, []):
            out.append(f"**{label}:** {_line(sections.get(key, {}).get(field))}  ")
        if key == "processing":
            out += ["", "| Principle | Answer | Reference |", "|---|---|---|"]
            answers = sections.get("principles", {})
            for pkey, text, ref in dc.PRINCIPLES:
                out.append(f"| {text} | {dc.PRINCIPLE_ANSWERS.get(answers.get(pkey), '-')} | "
                           f"{ref} |")
        if key == "risks":
            out += ["| Risk | Likelihood | Severity | Level |", "|---|---|---|---|"]
            for r in risk_list:
                out.append(f"| {r['title']} | {dc.LIKELIHOOD.get(r['likelihood'], '-')} | "
                           f"{dc.SEVERITY.get(r['severity'], '-')} | "
                           f"{dc.LEVEL_LABELS.get(r['before'], '-')} |")
        if key == "measures":
            for r in risk_list:
                measures = [f"{m['key']} {m['text']} ({m.get('status_label', '-')})"
                            for m in r["measure_rows"]]
                if r.get("other_measures"):
                    measures.append(r["other_measures"])
                out.append(f"- **{r['title']}:** {'; '.join(measures) or '-'}")
        if key == "residual":
            out += ["", "| Risk | Likelihood | Severity | Residual level | Outside our control |",
                    "|---|---|---|---|---|"]
            for r in risk_list:
                out.append(f"| {r['title']} | {dc.LIKELIHOOD.get(r['res_likelihood'], '-')} | "
                           f"{dc.SEVERITY.get(r['res_severity'], '-')} | "
                           f"{dc.LEVEL_LABELS.get(r['after'], '-')} | "
                           f"{'Yes' if r.get('cannot_influence') else 'No'} |")
        if key == "result":
            result = item.get("result") or dpia.residual(risk_list)
            out.append(f"**Residual risk:** {dpia.RESIDUAL_LABELS.get(result, result)}  ")
            out.append(f"**Decision:** {dc.RESULT_ACCEPTABLE.get(item.get('acceptable'), '-')}  ")
            out.append(f"**Reason:** {_line(item.get('decision_reason'))}  ")
            out.append(f"**Approved by:** {_line(item.get('approved_by'))} "
                       f"{(item.get('approved_at') or '')[:10]}  ")
            out.append(f"**Next review:** {_line(item.get('review_date'))}  ")
        if key == "consultation":
            data = item.get("consultation") or {}
            duties = dpia.consultation(item.get("result") or dpia.residual(risk_list), org, data)
            if (item.get("result") or dpia.residual(risk_list)) != dpia.RESIDUAL_HIGH:
                out.append("Not required: the residual risk is not high (FADP art. 23 para. 1).")
            for duty_key, text, ref in duties:
                sent = data.get(f"{duty_key}_sent", "")
                due = dpia.answer_due(duty_key, sent, bool(data.get(f"{duty_key}_extended")))
                out.append(f"- {text} ({ref})" + (f" Sent {sent}, answer due {due}." if sent
                                                  else ""))
        out.append("")
    return "\n".join(out)
