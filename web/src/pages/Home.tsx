/**
 * Home: what Castrum DPO does, the first steps until they are done, and one card per page the
 * user's role includes, grouped like the menu.
 */
import { Anchor, Paper, SimpleGrid, Text, Title } from "@mantine/core";
import { useLingui } from "@lingui/react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router";

import { api, type HomeData } from "../api";
import { Box } from "../components/Box";
import { OnboardingBox } from "../components/Onboarding";
import { PageHeader } from "../components/PageHeader";
import { i18n as core } from "../i18n";
import { pageTitle, SECTION_ORDER, sectionTitle } from "../labels";
import { useSession } from "../shell/session";
import { COLORS } from "../theme";

/** What each page does (same English as modules/home.py, so the French is shared). */
function pageText(page: string): string {
  switch (page) {
    case "dashboard":
      return core._(
        "One view of where the organisation stands: open requests, deadlines, the record and the next step.",
      );
    case "data-flow":
      return core._(
        "One picture of where personal data comes from and where it goes, drawn from the RoPA and the data processors, with flows abroad and sensitive data in colour.",
      );
    case "wizard":
      return core._(
        "Plain yes/no questions, about one hour: drafts your record, your data processors and your privacy notice, for you to check and confirm.",
      );
    case "gap-analysis":
      return core._(
        "Once a year: do you really do what the law asks? Checks what the tool knows, asks the rest, and lists the gaps by importance with one button each to fix them.",
      );
    case "ropa":
      return core._(
        "Record of processing activities: check whether a record is required, then describe each activity, its data, recipients and transfers abroad.",
      );
    case "processors":
      return core._(
        "Data processors (outside services that handle data for you, such as the cloud), their contracts, and data sent to other countries with the safeguards used.",
      );
    case "privacy-notices":
      return core._(
        "Privacy notice and website cookie notice drafted from the RoPA and the data processors, so what you tell people matches what you do.",
      );
    case "requests":
      return core._(
        "Requests from people about their data, above all the right of access: deadline, identity check, decision, answer and journal.",
      );
    case "incidents":
      return core._(
        "Data security breaches: register, risk assessment, and who must be told by when: the FDPIC, EU authorities, the people affected or your data controller.",
      );
    case "security":
      return core._("Technical and organisational measures that protect personal data, with owners and review dates.");
    case "dpia":
      return core._(
        "Data protection impact assessment: check whether one is needed, then rate the risks, link the measures and approve.",
      );
    case "consent-forms":
      return core._(
        "Written consent forms built from the RoPA: one box per purpose, an express box for sensitive data, a parent block for children; approve, then print and sign.",
      );
    case "documents":
      return core._("Exports, templates and other data protection documents of the organisation in one place.");
    default:
      return "";
  }
}

export function Home() {
  const { i18n } = useLingui();
  const { orgId, access } = useSession();
  const query = useQuery({
    queryKey: ["home", orgId],
    queryFn: () => api.get<HomeData>(`/api/orgs/${encodeURIComponent(orgId ?? "")}/home`),
    enabled: orgId !== null && (access?.pages.includes("home") ?? false),
  });
  return (
    <>
      <PageHeader title={i18n._("Welcome to Castrum DPO")} />
      <Box title={query.data?.organisation ?? i18n._("Home")}>
        <Text px={18} pt={12}>
          {i18n._(
            "Castrum DPO helps associations, NGOs and companies in Switzerland meet their duties under the Swiss data protection law (FADP) and, where it applies, the GDPR. Each duty has its own page.",
          )}
        </Text>
        <Text px={18} pt={6} pb={14} fz={14} c={COLORS.muted}>
          {i18n._(
            "The AI suggests and drafts; a person checks and decides at every step. The tool never sends anything by itself.",
          )}
        </Text>
      </Box>
      {query.data && !query.data.onboarding.complete && <OnboardingBox onboarding={query.data.onboarding} />}
      {SECTION_ORDER.map((section) => {
        const pages = (access?.menu[section] ?? []).filter((page) => pageText(page));
        if (!pages.length) return null;
        return (
          <section key={section} style={{ marginTop: 18 }}>
            <Title order={2} fz={17} mb={10}>
              {sectionTitle(section)}
            </Title>
            <SimpleGrid cols={{ base: 1, sm: 2, md: 3 }}>
              {pages.map((page) => (
                <Paper
                  key={page}
                  withBorder
                  radius="md"
                  px={18}
                  py={14}
                  data-testid="home-card"
                  style={{ borderColor: COLORS.border }}
                >
                  <Anchor component={Link} to={`/${page}`} fw={600} fz={16} c={COLORS.navy}>
                    {pageTitle(page)} →
                  </Anchor>
                  <Text fz={14} c={COLORS.muted} mt={4}>
                    {pageText(page)}
                  </Text>
                </Paper>
              ))}
            </SimpleGrid>
          </section>
        );
      })}
    </>
  );
}
