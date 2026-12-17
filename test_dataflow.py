"""Tests of the data flow map: graph, flags, filters, layout, drawing and downloads."""
import unittest
import xml.etree.ElementTree as ET
from io import BytesIO

import dataflow as df
import dataflow_export as dx
import dataflow_svg as sv
import i18n


def activity(id_, ref, name, subjects=("members",), categories=(("identity", "2 years"),),
             sensitive=(), recipients=(), transfers=(), status="active"):
    return {"id": id_, "ref": ref, "name": name, "purpose": "Purpose", "status": status,
            "data_subjects": list(subjects), "data_subjects_note": "",
            "data_categories": [{"category": c, "description": "", "retention": r}
                                for c, r in categories],
            "sensitive": list(sensitive), "recipients": list(recipients),
            "transfers": list(transfers)}


def processor(id_, name, hosting="Switzerland", provider="Switzerland", access=(),
              safeguard="", activities=(), categories=("identity",)):
    return {"id": id_, "ref": f"DP-{id_:03d}", "name": name, "service_type": "other",
            "service": "", "hosting_country": hosting, "provider_country": provider,
            "access_countries": list(access), "safeguard": safeguard,
            "activity_ids": list(activities), "data_categories": list(categories),
            "contract_status": "signed"}


ACTIVITIES = [
    activity(1, "R-01", "Members", recipients=[{"type": "internal", "detail": "Committee"},
                                                {"type": "processors", "detail": "Bexio"}]),
    activity(2, "R-02", "Support", subjects=("beneficiaries",), sensitive=("health",),
             categories=(("identity", ""),),
             transfers=[{"recipient": "Partner", "country": "India", "safeguard": "derogation"}]),
    activity(3, "R-03", "Newsletter", subjects=("subscribers", "members")),
    activity(4, "R-04", "Old activity", status="retired"),
]
PROCESSORS = [processor(7, "Mailchimp", hosting="India", provider="United States",
                        activities=[3]),
              processor(8, "Infomaniak", activities=[1, 2]),
              processor(9, "Swiss host, US owner", provider="United States", activities=[3]),
              processor(10, "No country", hosting="", provider="", activities=[1])]


def build(gdpr=False):
    return df.build(ACTIVITIES, PROCESSORS, gdpr)


class BuildTest(unittest.TestCase):
    def test_columns_and_retired_activities(self):
        flow = build()
        self.assertEqual([n.id for n in flow.column(df.ACTIVITY)],
                         ["activity:1", "activity:2", "activity:3"])
        self.assertNotIn("activity:4", flow.nodes)
        people = {n.id for n in flow.column(df.PEOPLE)}
        self.assertEqual(people, {"people:members", "people:beneficiaries", "people:subscribers"})

    def test_people_are_shared_and_carry_their_categories(self):
        flow = build()
        members = flow.nodes["people:members"]
        self.assertEqual({e.target for e in flow.edges_from(members.id)},
                         {"activity:1", "activity:3"})
        self.assertEqual(str(flow.nodes["people:beneficiaries"].sub), "Identity, Health")

    def test_sensitive_data_is_marked_up_to_the_people(self):
        flow = build()
        self.assertIn(df.SENSITIVE, flow.nodes["activity:2"].flags)
        self.assertIn(df.SENSITIVE, flow.nodes["people:beneficiaries"].flags)
        edge = flow.edges_to("activity:2")[0]
        self.assertEqual(edge.flags, {df.SENSITIVE})
        self.assertEqual(edge.categories, ("identity", "health"))

    def test_abroad_without_safeguard_is_red_up_to_the_activity(self):
        flow = build()
        to_india = next(e for e in flow.edges if e.source == "processor:7")
        self.assertEqual(to_india.target, "place:india")
        self.assertIn(df.NO_SAFEGUARD, to_india.flags)
        self.assertIn(df.NO_SAFEGUARD, flow.nodes["processor:7"].flags)
        self.assertIn(df.NO_SAFEGUARD, flow.nodes["place:india"].flags)
        into = next(e for e in flow.edges if e.target == "processor:7")
        self.assertIn(df.NO_SAFEGUARD, into.flags)

    def test_a_derogation_is_a_safeguard(self):
        flow = build()
        partner = next(e for e in flow.edges if e.source == "transfer:partner")
        self.assertEqual(partner.flags, {df.ABROAD})

    def test_possibly_abroad_and_unknown_country_are_to_check(self):
        flow = build()
        swiss = next(e for e in flow.edges if e.source == "processor:9")
        self.assertEqual((swiss.target, swiss.flags), (df.SWITZERLAND_ID, {df.TO_CHECK}))
        unknown = next(e for e in flow.edges if e.source == "processor:10")
        self.assertEqual(unknown.target, df.UNKNOWN_ID)

    def test_adequate_countries_share_one_box(self):
        flow = df.build([activity(1, "R-01", "A")],
                        [processor(1, "A", hosting="Germany", access=["France"],
                                   activities=[1])])
        place = flow.nodes[df.ADEQUATE_ID]
        self.assertEqual(place.sub, "Germany, France")
        self.assertIn(df.SAFE, place.flags)
        self.assertEqual(flow.fixes, [])

    def test_conditional_country_is_to_check(self):
        flow = df.build([activity(1, "R-01", "A")],
                        [processor(1, "A", hosting="United States", activities=[1])])
        self.assertEqual([f.level for f in flow.fixes], [df.CHECK])
        self.assertIn(df.TO_CHECK, flow.nodes["place:united states"].flags)

    def test_processor_named_in_ropa_but_not_in_list(self):
        flow = build()
        node = flow.nodes["missing:bexio"]
        self.assertIn(df.NOT_LISTED, node.flags)
        self.assertEqual(node.link, ("processors", "new"))
        self.assertIn(df.TO_CHECK, next(e for e in flow.edges if e.target == node.id).flags)

    def test_processor_named_in_ropa_and_in_list_is_one_box(self):
        flow = df.build([activity(1, "R-01", "A", recipients=[
            {"type": "processors", "detail": " infomaniak "}])], [processor(8, "Infomaniak")])
        self.assertIn("processor:8", flow.nodes)
        self.assertFalse(any(n.startswith("missing:") for n in flow.nodes))

    def test_fixes_most_urgent_first_with_full_references(self):
        flow = build(gdpr=True)
        levels = [f.level for f in flow.fixes]
        self.assertEqual(levels, sorted(levels, key=df.LEVEL_ORDER.get))
        first = flow.fixes[0]
        self.assertEqual(str(first.text), "Mailchimp (India): no safeguard recorded")
        self.assertEqual(first.refs, ("FADP art. 16 para. 2", "FADP art. 12 para. 2 let. g",
                                      "GDPR art. 30 para. 1 let. e", "GDPR art. 46 para. 1"))
        texts = [str(f.text) for f in flow.fixes]
        self.assertIn("R-02 Support: no retention period for identity", texts)
        self.assertTrue(any("Bexio" in t for t in texts))
        self.assertTrue(any("No country" in t for t in texts))
        for fix in flow.fixes:
            for ref in fix.refs:
                self.assertNotIn("nLPD", ref)
                self.assertRegex(ref, r"^(FADP|GDPR) art\. \d+")

    def test_no_gdpr_references_when_gdpr_does_not_apply(self):
        self.assertFalse(any(r.startswith("GDPR") for f in build().fixes for r in f.refs))

    def test_activity_without_data_subjects(self):
        flow = df.build([activity(1, "R-01", "A", subjects=())], [])
        self.assertEqual(str(flow.fixes[0].text), "R-01 A: no data subjects entered")

    def test_counts_and_dashboard_status(self):
        flow = build()
        numbers = df.counts(flow)
        self.assertEqual((numbers["activities"], numbers["no_safeguard"], numbers["sensitive"]),
                         (3, 1, 1))
        self.assertEqual(df.dashboard_status(flow)[0], "todo")
        clean = df.build([activity(1, "R-01", "A")], [processor(1, "B", activities=[1])])
        self.assertEqual(df.dashboard_status(clean)[0], "done")

    def test_translation(self):
        flow = build()
        fix = next(f for f in flow.fixes if f.level == df.ACTION)
        self.assertEqual(i18n.gettext(fix.text, "fr"),
                         "Mailchimp (Inde)\u00a0: aucune garantie enregistrée")


class FilterTest(unittest.TestCase):
    def test_no_filter_returns_the_map(self):
        flow = build()
        self.assertIs(df.apply(flow, df.Filters()), flow)

    def test_one_activity(self):
        small = df.apply(build(), df.Filters(activity="activity:3"))
        self.assertEqual([n.id for n in small.column(df.ACTIVITY)], ["activity:3"])
        self.assertIn("people:members", small.nodes)
        self.assertNotIn("internal:committee", small.nodes)

    def test_only_abroad(self):
        small = df.apply(build(), df.Filters(only_abroad=True))
        self.assertEqual({n.id for n in small.column(df.ACTIVITY)}, {"activity:2", "activity:3"})
        self.assertIn("place:india", small.nodes)
        self.assertNotIn("processor:8", small.nodes)  # Infomaniak stays in Switzerland

    def test_only_sensitive_and_category(self):
        flow = build()
        self.assertEqual([n.id for n in df.apply(flow, df.Filters(only_sensitive=True))
                          .column(df.ACTIVITY)], ["activity:2"])
        self.assertEqual([n.id for n in df.apply(flow, df.Filters(category="health"))
                          .column(df.ACTIVITY)], ["activity:2"])

    def test_only_flagged(self):
        flow = df.build(ACTIVITIES[:1] + [activity(5, "R-05", "Clean")], PROCESSORS[1:2])
        kept = [n.id for n in df.apply(flow, df.Filters(only_flagged=True)).column(df.ACTIVITY)]
        self.assertEqual(kept, ["activity:1"])

    def test_fixes_follow_the_filter(self):
        small = df.apply(build(), df.Filters(activity="activity:1"))
        self.assertFalse(any("Mailchimp" in str(f.text) for f in small.fixes))

    def test_categories_in(self):
        self.assertEqual(df.categories_in(build()), ["identity", "health"])


class LayoutTest(unittest.TestCase):
    def test_boxes_do_not_overlap_and_lines_go_left_to_right(self):
        layout = df.layout(build())
        for column, x, width in layout.columns:
            boxes = sorted((b for b in layout.boxes.values() if b.node.column == column),
                           key=lambda b: b.y)
            for upper, lower in zip(boxes, boxes[1:]):
                self.assertLessEqual(upper.y + upper.h, lower.y)
            self.assertTrue(all(b.x == x and b.w == width for b in boxes))
        for _edge, start, end in layout.lines:
            self.assertLess(start[0], end[0])
        self.assertEqual(len(layout.lines), len(build().edges))

    def test_switzerland_first(self):
        places = build().column(df.PLACE)
        self.assertEqual(places[0].id, df.SWITZERLAND_ID)
        self.assertEqual(places[-1].id, df.UNKNOWN_ID)

    def test_empty_map(self):
        layout = df.layout(df.build([], []))
        self.assertEqual(layout.boxes, {})


class DrawingTest(unittest.TestCase):
    def test_svg_is_valid_and_escaped(self):
        evil = activity(1, "R-01", "<script>alert(1)</script>", recipients=[
            {"type": "partners", "detail": 'A "partner" & co'}])
        svg = sv.render(df.layout(df.build([evil], [])), "en", standalone=True)
        root = ET.fromstring(svg.split("\n", 1)[1])
        self.assertEqual(root.tag, "{http://www.w3.org/2000/svg}svg")
        self.assertNotIn("<script>", svg)
        self.assertIn("&lt;script&gt;", svg)

    def test_svg_colours_and_selection(self):
        svg = sv.render(df.layout(build()), "en", selected="processor:7")
        self.assertIn('data-node="processor:7"', svg)
        self.assertIn('stroke="#dc2626" stroke-width="3" stroke-dasharray', svg)
        self.assertIn(sv.STYLE["node"][df.SELECTED][1], svg)
        self.assertIn(">Sensitive<", svg)

    def test_svg_in_french(self):
        svg = sv.render(df.layout(build()), "fr")
        self.assertIn("Sensibles", svg)

    def test_fit(self):
        self.assertEqual(sv.fit("Short", 200, 14), "Short")
        self.assertTrue(sv.fit("A very long name " * 5, 100, 14).endswith("…"))

    def test_edge_style_priority(self):
        self.assertEqual(sv.edge_style({df.SENSITIVE, df.NO_SAFEGUARD}),
                         sv.STYLE["edge"][df.NO_SAFEGUARD])


class ExportTest(unittest.TestCase):
    def test_pdf(self):
        from pypdf import PdfReader
        data = dx.to_pdf("Asso Lac", build(), "en")
        reader = PdfReader(BytesIO(data))
        text = " ".join(page.extract_text() for page in reader.pages)
        self.assertIn("Data flow map", text)
        self.assertIn("Mailchimp", text)
        self.assertIn("FADP art. 16 para. 2", text)
        self.assertEqual(reader.pages[0].mediabox.width > reader.pages[0].mediabox.height, True)

    def test_pdf_empty_and_french(self):
        from pypdf import PdfReader
        data = dx.to_pdf("Asso Lac", df.build([], []), "fr")
        self.assertIn("Carte des flux", PdfReader(BytesIO(data)).pages[0].extract_text())

    def test_svg_download(self):
        data = dx.to_svg(df.layout(build()), "en")
        self.assertTrue(data.startswith(b"<?xml"))
        self.assertEqual(dx.file_name(ext="svg")[-4:], ".svg")


if __name__ == "__main__":
    unittest.main()
