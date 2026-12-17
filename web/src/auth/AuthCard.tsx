import { Box, Center, Group, Paper, Text, Title } from "@mantine/core";

import { LanguageSwitch } from "../shell/LanguageSwitch";
import { COLORS } from "../theme";

/** The frame of every sign-in screen: navy bar with the name, a white card in the middle. */
export function AuthCard({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <Box mih="100vh" bg={COLORS.page}>
      <Group h={52} px={24} justify="space-between" bg={COLORS.navy}>
        <Text c="white" fw={700} fz={16}>
          Castrum DPO
        </Text>
        <LanguageSwitch />
      </Group>
      <Center pt={64} px={16}>
        <Paper withBorder radius="md" p={28} w={420} maw="100%" style={{ borderColor: COLORS.border }}>
          <Title order={2} fz={20} mb={16}>
            {title}
          </Title>
          {children}
        </Paper>
      </Center>
    </Box>
  );
}
