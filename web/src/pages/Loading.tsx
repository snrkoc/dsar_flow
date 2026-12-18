import { Alert, Center, Loader } from "@mantine/core";
import { useLingui } from "@lingui/react";

import { ApiError } from "../api";
import { PageHeader } from "../components/PageHeader";

export function Loading() {
  return (
    <Center py={60}>
      <Loader color="navy" />
    </Center>
  );
}

/** A page whose data could not be read: the API's message, already in the user's language. */
export function LoadError({ error, title }: { error: unknown; title: string }) {
  const { i18n } = useLingui();
  return (
    <>
      <PageHeader title={title} />
      <Alert color="red" title={i18n._("Could not load this page")}>
        {error instanceof ApiError ? error.message : String(error)}
      </Alert>
    </>
  );
}
