import { Button, type ButtonProps } from "@mantine/core";
import { Link } from "react-router";

import { useSession } from "../shell/session";

/**
 * A button to another page of the app; hidden when the user's role does not include that page
 * (the API refuses its data in any case).
 */
export function PageLink({
  page,
  children,
  search = "",
  ...props
}: { page: string; children: React.ReactNode; search?: string } & ButtonProps) {
  const { access } = useSession();
  if (!page || !(access?.pages.includes(page) ?? false)) return null;
  return (
    <Button component={Link} to={`/${page}${search}`} size="xs" {...props}>
      {children}
    </Button>
  );
}
