/**
 * Draft the record from a description: the local AI and fixed keyword rules suggest catalogue
 * activities, the person ticks the ones that apply; they become draft entries to check.
 */
import { Alert, Button, Checkbox, Group, SimpleGrid, Stack, Text, Textarea } from "@mantine/core";
import { useLingui } from "@lingui/react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { api } from "../../api";
import { Box } from "../../components/Box";
import { Feedback } from "../../components/Feedback";
import { COLORS } from "../../theme";
import type { DraftOptions, Saved } from "./types";

interface Suggestions {
  ai: string[];
  rules: string[];
  note: string;
}

export function DraftBox({ orgId, open }: { orgId: string; open: boolean }) {
  const { i18n } = useLingui();
  const client = useQueryClient();
  const base = `/api/orgs/${encodeURIComponent(orgId)}/ropa/draft`;
  const options = useQuery({ queryKey: ["ropa-draft", orgId], queryFn: () => api.get<DraftOptions>(base) });
  const [description, setDescription] = useState("");
  const [picked, setPicked] = useState<Set<string>>(new Set());
  const [found, setFound] = useState<Suggestions | null>(null);
  const [message, setMessage] = useState("");
  const suggest = useMutation({
    mutationFn: () => api.post<Suggestions>(`${base}/suggest`, { description }),
    onSuccess: (result) => {
      setFound(result);
      const present = new Set(options.data?.entries.filter((e) => e.present).map((e) => e.key));
      setPicked(new Set([...result.ai, ...result.rules].filter((key) => !present.has(key))));
    },
  });
  const add = useMutation({
    mutationFn: () => api.post<Saved[]>(`${base}/add`, { keys: [...picked] }),
    onSuccess: (saved) => {
      client.invalidateQueries({ queryKey: ["ropa", orgId] });
      client.invalidateQueries({ queryKey: ["ropa-draft", orgId] });
      setPicked(new Set());
      setFound(null);
      setMessage(i18n._("{count} draft entry(ies) added. Open each one to adapt it.", { count: saved.length }));
    },
  });
  const sources = (key: string) =>
    [found?.ai.includes(key) ? i18n._("AI") : "", found?.rules.includes(key) ? i18n._("keywords") : ""].filter(Boolean);
  return (
    <Box collapsible defaultOpen={open} title={i18n._("Draft the record from a description (uses AI)")}>
      <Stack gap={10} px={18} py={12}>
        <Alert color="violet">
          {i18n._(
            "This feature uses AI. The AI only suggests activities; you decide which ones to keep and check every draft entry before you save it.",
          )}
        </Alert>
        <Textarea
          label={i18n._("What does your organisation do?")}
          placeholder={i18n._(
            "e.g. Association in Lausanne giving social aid to migrants, with 40 volunteers. We receive donations and send a newsletter.",
          )}
          value={description}
          onChange={(e) => setDescription(e.currentTarget.value)}
          maxLength={options.data?.max_description ?? 1000}
          autosize
          minRows={3}
        />
        <div>
          <Button size="xs" variant="default" onClick={() => suggest.mutate()} loading={suggest.isPending}>
            {i18n._("Suggest activities")}
          </Button>
        </div>
        <Feedback error={suggest.error} />
        {found?.note && <Alert color="orange">{found.note}</Alert>}
        <SimpleGrid cols={{ base: 1, md: 2 }} spacing={8}>
          {options.data?.entries.map((entry) => {
            const from = sources(entry.key);
            const notes = [
              entry.present ? i18n._("already in the record") : "",
              !entry.present && from.length ? i18n._("suggested by {sources}", { sources: from.join(" + ") }) : "",
              entry.check_sensitive ? i18n._("check for sensitive data") : "",
            ].filter(Boolean);
            return (
              <div key={entry.key}>
                <Checkbox
                  label={entry.name}
                  title={entry.purpose}
                  disabled={entry.present}
                  checked={picked.has(entry.key)}
                  onChange={(event) => {
                    const next = new Set(picked);
                    if (event.currentTarget.checked) next.add(entry.key);
                    else next.delete(entry.key);
                    setPicked(next);
                    setMessage("");
                  }}
                />
                {notes.length > 0 && (
                  <Text fz={12} c={COLORS.muted} ml={30}>
                    {notes.join(" · ")}
                  </Text>
                )}
              </div>
            );
          })}
        </SimpleGrid>
        <Group>
          <Button onClick={() => add.mutate()} disabled={!picked.size} loading={add.isPending}>
            {i18n._("Add selected as draft entries")}
          </Button>
        </Group>
        <Feedback error={add.error} success={message} />
      </Stack>
    </Box>
  );
}
