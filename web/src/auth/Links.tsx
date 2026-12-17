/**
 * Screens opened from an e-mail link: choose a new password (?reset=...) and accept an
 * invitation (?invite=...). The token is taken out of the address bar at once and sent to
 * the API in the request body only.
 */
import { Alert, Button, PasswordInput, Stack, Text, TextInput } from "@mantine/core";
import { useLingui } from "@lingui/react";
import { useEffect, useState } from "react";

import { api, ApiError, type Invitation } from "../api";
import { AuthCard } from "./AuthCard";
import { ErrorLine, useSubmit } from "./SignIn";

export type LinkKind = "reset" | "invite";

/** Reads ?reset= or ?invite= once and removes it from the address bar and history. */
export function takeLinkToken(): { kind: LinkKind; token: string } | null {
  const params = new URLSearchParams(window.location.search);
  for (const kind of ["reset", "invite"] as const) {
    const token = params.get(kind);
    if (token) {
      window.history.replaceState(null, "", window.location.pathname);
      return { kind, token };
    }
  }
  return null;
}

function GoToSignIn({ onDone }: { onDone: () => void }) {
  const { i18n } = useLingui();
  return <Button onClick={onDone}>{i18n._("Go to sign in")}</Button>;
}

export function ResetPassword({ token, onDone }: { token: string; onDone: () => void }) {
  const { i18n } = useLingui();
  const [first, setFirst] = useState("");
  const [second, setSecond] = useState("");
  const [saved, setSaved] = useState(false);
  const { error, busy, run, setError } = useSubmit();
  return (
    <AuthCard title={i18n._("Choose a new password")}>
      {saved ? (
        <Stack>
          <Alert color="green" variant="light">{i18n._("Password saved. Sign in with it now.")}</Alert>
          <GoToSignIn onDone={onDone} />
        </Stack>
      ) : (
        <form
          onSubmit={(event) => {
            event.preventDefault();
            if (first !== second) {
              setError(i18n._("The two passwords are not the same."));
              return;
            }
            run(async () => {
              await api.post("/api/auth/reset", { token, password: first });
              setSaved(true);
            });
          }}
        >
          <Stack>
            <PasswordInput label={i18n._("New password")} autoComplete="new-password" value={first}
              onChange={(event) => setFirst(event.currentTarget.value)} required />
            <PasswordInput label={i18n._("Repeat the new password")} autoComplete="new-password" value={second}
              onChange={(event) => setSecond(event.currentTarget.value)} required />
            <ErrorLine message={error} />
            <Button type="submit" loading={busy}>{i18n._("Save the password")}</Button>
          </Stack>
        </form>
      )}
    </AuthCard>
  );
}

export function AcceptInvitation({ token, onDone }: { token: string; onDone: () => void }) {
  const { i18n } = useLingui();
  const [invite, setInvite] = useState<Invitation | null>(null);
  const [gone, setGone] = useState<string | null>(null);
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [again, setAgain] = useState("");
  const [joined, setJoined] = useState(false);
  const { error, busy, run, setError } = useSubmit();

  useEffect(() => {
    api.post<Invitation>("/api/auth/invitation", { token }).then(setInvite, (caught) =>
      setGone(caught instanceof ApiError ? caught.message : String(caught)),
    );
  }, [token]);

  if (gone || joined) {
    return (
      <AuthCard title={i18n._("Invitation")}>
        <Stack>
          {gone ? (
            <Alert color="red" variant="light">{gone}</Alert>
          ) : (
            <Alert color="green" variant="light">{i18n._("Welcome! Sign in with your e-mail and password.")}</Alert>
          )}
          <GoToSignIn onDone={onDone} />
        </Stack>
      </AuthCard>
    );
  }
  if (!invite) return <AuthCard title={i18n._("Invitation")}>{null}</AuthCard>;
  return (
    <AuthCard title={i18n._("Invitation")}>
      <form
        onSubmit={(event) => {
          event.preventDefault();
          if (invite.needs_password && password !== again) {
            setError(i18n._("The two passwords are not the same."));
            return;
          }
          run(async () => {
            await api.post("/api/auth/invitation/accept", {
              token,
              name: invite.existing_account ? null : name,
              password,
            });
            setJoined(true);
          });
        }}
      >
        <Stack>
          {invite.organisation && (
            <Text>
              {i18n._("{inviter} invites you to {organisation}.", {
                inviter: invite.inviter,
                organisation: invite.organisation,
              })}
            </Text>
          )}
          <TextInput label={i18n._("E-mail")} value={invite.email} disabled />
          {!invite.existing_account && (
            <TextInput label={i18n._("Your name")} value={name} onChange={(event) => setName(event.currentTarget.value)} required />
          )}
          <PasswordInput
            label={invite.needs_password ? i18n._("Password") : i18n._("Your password")}
            autoComplete={invite.needs_password ? "new-password" : "current-password"}
            value={password}
            onChange={(event) => setPassword(event.currentTarget.value)}
            required
          />
          {invite.needs_password && (
            <PasswordInput label={i18n._("Repeat the password")} autoComplete="new-password" value={again}
              onChange={(event) => setAgain(event.currentTarget.value)} required />
          )}
          <ErrorLine message={error} />
          <Button type="submit" loading={busy}>{i18n._("Accept the invitation")}</Button>
        </Stack>
      </form>
    </AuthCard>
  );
}
