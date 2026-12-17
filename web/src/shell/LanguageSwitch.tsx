import { Group, UnstyledButton } from "@mantine/core";
import { useLingui } from "@lingui/react";

import { api } from "../api";
import { activate, LANGUAGES, type Language } from "../i18n";

/** EN | FR in the top bar. Signed in, the choice is saved on the account (also for e-mails). */
export function LanguageSwitch({ signedIn = false }: { signedIn?: boolean }) {
  const { i18n } = useLingui();
  const choose = (lang: Language) => {
    activate(lang);
    if (signedIn) api.put("/api/me/language", { language: lang }).catch(() => undefined);
  };
  return (
    <Group gap={6} fz={14} c="white">
      {(Object.keys(LANGUAGES) as Language[]).map((lang, index) => (
        <Group key={lang} gap={6}>
          {index > 0 && <span aria-hidden>|</span>}
          <UnstyledButton
            c="white"
            fz={14}
            fw={i18n.locale === lang ? 700 : 400}
            aria-pressed={i18n.locale === lang}
            aria-label={LANGUAGES[lang]}
            onClick={() => choose(lang)}
          >
            {lang.toUpperCase()}
          </UnstyledButton>
        </Group>
      ))}
    </Group>
  );
}
