/**
 * The sign-in steps: password, then (when needed) the 2FA code or the 2FA set-up with its
 * recovery codes, and the forgotten-password form. Every rule is checked by the API.
 */
import { Alert, Anchor, Button, Code, Image, PasswordInput, Stack, Text, TextInput } from "@mantine/core";
import { useLingui } from "@lingui/react";
import { useState } from "react";

import { api, ApiError, type Step, type TotpSetup } from "../api";
import { AuthCard } from "./AuthCard";

type Screen = "password" | "code" | "setup" | "forgot";

function useSubmit() {
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : String(caught));
    } finally {
      setBusy(false);
    }
  }
  return { error, busy, run, setError };
}

function ErrorLine({ message }: { message: string | null }) {
  return message ? (
    <Alert color="red" variant="light" role="alert">
      {message}
    </Alert>
  ) : null;
}

export function SignIn({ onSignedIn, sessionEnded }: { onSignedIn: () => void; sessionEnded?: boolean }) {
  const [screen, setScreen] = useState<Screen>("password");
  const back = () => setScreen("password");
  if (screen === "code") return <CodeStep onDone={onSignedIn} onBack={back} />;
  if (screen === "setup") return <SetupTwoFactor signedIn={false} onDone={onSignedIn} onBack={back} />;
  if (screen === "forgot") return <Forgot onBack={back} />;
  return (
    <PasswordStep
      sessionEnded={sessionEnded}
      onNext={(step) => (step.next === "done" ? onSignedIn() : setScreen(step.next))}
      onForgot={() => setScreen("forgot")}
    />
  );
}

function PasswordStep(props: { onNext: (step: Step) => void; onForgot: () => void; sessionEnded?: boolean }) {
  const { i18n } = useLingui();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const { error, busy, run } = useSubmit();
  return (
    <AuthCard title={i18n._("Sign in to Castrum DPO")}>
      <form
        onSubmit={(event) => {
          event.preventDefault();
          run(async () => props.onNext(await api.post<Step>("/api/auth/sign-in", { email, password })));
        }}
      >
        <Stack>
          {props.sessionEnded && (
            <Alert variant="light">{i18n._("Your session has ended. Please sign in again.")}</Alert>
          )}
          <TextInput label={i18n._("E-mail")} type="email" autoComplete="username" value={email}
            onChange={(event) => setEmail(event.currentTarget.value)} required />
          <PasswordInput label={i18n._("Password")} autoComplete="current-password" value={password}
            onChange={(event) => setPassword(event.currentTarget.value)} required />
          <ErrorLine message={error} />
          <Button type="submit" loading={busy} fullWidth>
            {i18n._("Sign in")}
          </Button>
          <Anchor component="button" type="button" fz="sm" onClick={props.onForgot}>
            {i18n._("Forgot your password?")}
          </Anchor>
        </Stack>
      </form>
    </AuthCard>
  );
}

function BackLink({ onBack }: { onBack: () => void }) {
  const { i18n } = useLingui();
  return (
    <Anchor component="button" type="button" fz="sm" onClick={onBack}>
      {i18n._("Back to sign in")}
    </Anchor>
  );
}

function CodeStep({ onDone, onBack }: { onDone: () => void; onBack: () => void }) {
  const { i18n } = useLingui();
  const [code, setCode] = useState("");
  const { error, busy, run } = useSubmit();
  return (
    <AuthCard title={i18n._("Two-step verification")}>
      <form
        onSubmit={(event) => {
          event.preventDefault();
          run(async () => {
            await api.post<Step>("/api/auth/code", { code });
            onDone();
          });
        }}
      >
        <Stack>
          <Text>{i18n._("Enter the 6-digit code from your authenticator app, or one of your recovery codes.")}</Text>
          <TextInput label={i18n._("Code")} autoComplete="one-time-code" inputMode="text" maxLength={20}
            value={code} onChange={(event) => setCode(event.currentTarget.value)} required />
          <ErrorLine message={error} />
          <Button type="submit" loading={busy} fullWidth>
            {i18n._("Continue")}
          </Button>
          <BackLink onBack={onBack} />
        </Stack>
      </form>
    </AuthCard>
  );
}

/** Set up 2FA: at sign-in (required for the account) or when already signed in. */
export function SetupTwoFactor(props: { signedIn: boolean; onDone: () => void; onBack?: () => void }) {
  const { i18n } = useLingui();
  const [setup, setSetup] = useState<TotpSetup | null>(null);
  const [codes, setCodes] = useState<string[] | null>(null);
  const [code, setCode] = useState("");
  const { error, busy, run } = useSubmit();
  if (codes) {
    return (
      <AuthCard title={i18n._("Recovery codes")}>
        <Stack>
          <Alert color="green" variant="light">{i18n._("Two-step verification is on.")}</Alert>
          <Text>
            {i18n._("Keep these recovery codes in a safe place. Each one works once if you lose your phone. They are shown only now.")}
          </Text>
          <Code block data-testid="recovery-codes">{codes.join("\n")}</Code>
          <Button onClick={props.onDone}>{i18n._("I have saved them")}</Button>
        </Stack>
      </AuthCard>
    );
  }
  return (
    <AuthCard title={i18n._("Set up two-step verification")}>
      <Stack>
        <Text>
          {i18n._("Your account needs two-step verification. Install an authenticator app (for example on your phone), scan the code below, then enter the 6-digit code it shows.")}
        </Text>
        {!setup ? (
          <Button loading={busy} onClick={() => run(async () => setSetup(await api.post<TotpSetup>("/api/auth/2fa/begin")))}>
            {i18n._("Show the code")}
          </Button>
        ) : (
          <form
            onSubmit={(event) => {
              event.preventDefault();
              run(async () => {
                const answer = await api.post<{ recovery_codes: string[] }>("/api/auth/2fa/confirm", { code });
                setCodes(answer.recovery_codes);
              });
            }}
          >
            <Stack>
              <Image src={setup.qr} w={200} h={200} alt={i18n._("QR code for the authenticator app")} />
              <Code data-testid="totp-secret">{setup.secret}</Code>
              <TextInput label={i18n._("6-digit code from the app")} maxLength={6} inputMode="numeric"
                autoComplete="one-time-code" value={code} onChange={(event) => setCode(event.currentTarget.value)} required />
              <Button type="submit" loading={busy}>{i18n._("Turn on")}</Button>
            </Stack>
          </form>
        )}
        <ErrorLine message={error} />
        {props.onBack && <BackLink onBack={props.onBack} />}
      </Stack>
    </AuthCard>
  );
}

function Forgot({ onBack }: { onBack: () => void }) {
  const { i18n } = useLingui();
  const [email, setEmail] = useState("");
  const [sent, setSent] = useState(false);
  const { error, busy, run } = useSubmit();
  return (
    <AuthCard title={i18n._("Forgot your password?")}>
      <form
        onSubmit={(event) => {
          event.preventDefault();
          run(async () => {
            await api.post("/api/auth/forgot", { email });
            setSent(true);
          });
        }}
      >
        <Stack>
          <Text>{i18n._("Enter the e-mail of your account. If it exists, we send a link to choose a new password.")}</Text>
          <TextInput label={i18n._("E-mail")} type="email" value={email}
            onChange={(event) => setEmail(event.currentTarget.value)} required />
          <ErrorLine message={error} />
          {sent ? (
            <Alert color="green" variant="light">{i18n._("If an account exists for this e-mail, a link is on its way.")}</Alert>
          ) : (
            <Button type="submit" loading={busy}>{i18n._("Send the link")}</Button>
          )}
          <BackLink onBack={onBack} />
        </Stack>
      </form>
    </AuthCard>
  );
}

export function NoAccountYet() {
  const { i18n } = useLingui();
  return (
    <AuthCard title="Castrum DPO">
      <Stack>
        <Text>{i18n._("No account exists yet. Create the platform administrator first, in a terminal in the project folder:")}</Text>
        <Code block>python -m tools.create_admin</Code>
      </Stack>
    </AuthCard>
  );
}

export { useSubmit, ErrorLine };
