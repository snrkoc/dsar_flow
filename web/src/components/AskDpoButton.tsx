import { Anchor, Button, Modal, Stack, Text } from "@mantine/core";
import { useLingui } from "@lingui/react";
import { useState } from "react";

import { COLORS } from "../theme";

const SUPPORT_EMAIL = "info@alpinelegalcyber.ch";

/** The red "Ask your DPO" button, bottom right on every page: a real person answers. */
export function AskDpoButton() {
  const { i18n } = useLingui();
  const [open, setOpen] = useState(false);
  return (
    <>
      <Button
        color="red"
        radius="xl"
        size="md"
        onClick={() => setOpen(true)}
        style={{ position: "fixed", right: 28, bottom: 22, zIndex: 50, background: COLORS.red }}
      >
        {i18n._("Ask your DPO")}
      </Button>
      <Modal opened={open} onClose={() => setOpen(false)} title={i18n._("Ask your DPO")} centered>
        <Stack gap="sm">
          <Text>{i18n._("A data protection officer of our team answers your question. Write to us:")}</Text>
          <Anchor href={`mailto:${SUPPORT_EMAIL}`}>{SUPPORT_EMAIL}</Anchor>
          <Text fz="sm" c={COLORS.muted}>
            {i18n._("The chat with your DPO moves to the new app with the other pages.")}
          </Text>
        </Stack>
      </Modal>
    </>
  );
}
