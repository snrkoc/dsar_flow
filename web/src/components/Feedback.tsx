import { Alert } from "@mantine/core";

import { ApiError } from "../api";

/** The answer to a save: the API's message (already translated) or the success text. */
export function Feedback({ error, success }: { error?: unknown; success?: string }) {
  if (error)
    return (
      <Alert color="red" mt={10} role="alert">
        {error instanceof ApiError ? error.message : String(error)}
      </Alert>
    );
  if (success)
    return (
      <Alert color="green" mt={10} role="status">
        {success}
      </Alert>
    );
  return null;
}
