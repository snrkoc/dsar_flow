import { Text } from "@mantine/core";
import { useLingui } from "@lingui/react";

import { Box } from "../components/Box";
import { PageHeader } from "../components/PageHeader";
import { pageTitle } from "../labels";
import { COLORS } from "../theme";

/** A page that is not moved yet: it still works in the current (Streamlit) app. */
export function Placeholder({ page }: { page: string }) {
  const { i18n } = useLingui();
  return (
    <>
      <PageHeader title={pageTitle(page)} />
      <Box title={i18n._("This page is moving to the new app")}>
        <Text px={18} py={14} c={COLORS.muted}>
          {i18n._("Until it is ready here, use this page in the current app. Your data is the same in both.")}
        </Text>
      </Box>
    </>
  );
}

/** A page the user's role does not include (the API refuses its data in any case). */
export function NotAllowed() {
  const { i18n } = useLingui();
  return (
    <>
      <PageHeader title={i18n._("Page not available")} />
      <Text c={COLORS.muted}>{i18n._("Your role in this organisation does not include this page.")}</Text>
    </>
  );
}
