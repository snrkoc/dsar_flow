/**
 * The navy top bar: name, the five menu sections (each opens a drop-down list of its pages,
 * no second bar), the organisation, EN | FR and the user menu.
 */
import { Group, Menu, Text, UnstyledButton } from "@mantine/core";
import { useLingui } from "@lingui/react";
import { useQueryClient } from "@tanstack/react-query";
import { NavLink, useLocation, useNavigate } from "react-router";

import { api, type AuthStatus } from "../api";
import { pageTitle, SECTION_ORDER, sectionTitle } from "../labels";
import { COLORS } from "../theme";
import { LanguageSwitch } from "./LanguageSwitch";
import { useSession } from "./session";

function currentPage(pathname: string): string {
  return pathname.replace(/^\/+/, "").split("/")[0] ?? "";
}

function SectionMenu({ section, pages, active }: { section: string; pages: string[]; active: string }) {
  const isActive = pages.includes(active);
  return (
    <Menu position="bottom-start" offset={0} radius="md" shadow="md" withinPortal>
      <Menu.Target>
        <UnstyledButton
          h={52}
          px={2}
          c={isActive ? "white" : COLORS.menuText}
          fz={14}
          data-section={section}
          style={{ display: "flex", alignItems: "center", gap: 5 }}
        >
          <span
            style={
              isActive
                ? { textDecoration: "underline", textDecorationColor: COLORS.redLine, textDecorationThickness: 2, textUnderlineOffset: 7 }
                : undefined
            }
          >
            {sectionTitle(section)}
          </span>
          <span style={{ fontSize: 9, opacity: 0.8 }} aria-hidden>
            ▼
          </span>
        </UnstyledButton>
      </Menu.Target>
      <Menu.Dropdown miw={240} p={4}>
        {pages.map((page) => {
          const current = page === active;
          return (
            <Menu.Item
              key={page}
              component={NavLink}
              to={`/${page}`}
              aria-current={current ? "page" : undefined}
              fz={14}
              fw={current ? 600 : 400}
              c={current ? COLORS.navy : undefined}
              bg={current ? COLORS.currentItem : undefined}
              style={current ? { borderLeft: `3px solid ${COLORS.redLine}`, borderRadius: 0 } : undefined}
            >
              {pageTitle(page)}
            </Menu.Item>
          );
        })}
      </Menu.Dropdown>
    </Menu>
  );
}

export function TopBar() {
  const { i18n } = useLingui();
  const { me, orgId, setOrgId, access } = useSession();
  const client = useQueryClient();
  const location = useLocation();
  const navigate = useNavigate();
  const active = currentPage(location.pathname);
  const org = me.organisations.find((item) => item.id === orgId);
  const signOut = async () => {
    await api.post("/api/auth/sign-out").catch(() => undefined);
    navigate("/");
    // Straight to the sign-in screen, without asking the API again for the ended session.
    client.removeQueries({ predicate: (query) => query.queryKey[0] !== "status" });
    client.setQueryData<AuthStatus>(["status"], { accounts_exist: true, signed_in: false, signed_out: true });
  };
  return (
    <Group component="header" h={52} px={24} gap={26} bg={COLORS.navy} wrap="nowrap" style={{ position: "sticky", top: 0, zIndex: 100 }}>
      <Text component={NavLink} to="/" c="white" fw={700} fz={16} mr={10} style={{ textDecoration: "none" }}>
        Castrum DPO
      </Text>
      <Group component="nav" gap={26} wrap="nowrap" aria-label={i18n._("Main menu")}>
        {SECTION_ORDER.filter((key) => access?.menu[key]?.length).map((key) => (
          <SectionMenu key={key} section={key} pages={access!.menu[key]} active={active} />
        ))}
      </Group>
      <Group ml="auto" gap={18} wrap="nowrap">
        {me.organisations.length > 0 && (
          <Menu position="bottom-end" withinPortal>
            <Menu.Target>
              <UnstyledButton c="white" fz={14} data-testid="org-switcher">
                {org?.name ?? ""} {me.organisations.length > 1 ? "▾" : ""}
              </UnstyledButton>
            </Menu.Target>
            {me.organisations.length > 1 && (
              <Menu.Dropdown>
                {me.organisations.map((item) => (
                  <Menu.Item key={item.id} onClick={() => setOrgId(item.id)} fw={item.id === orgId ? 600 : 400}>
                    {item.name}
                  </Menu.Item>
                ))}
              </Menu.Dropdown>
            )}
          </Menu>
        )}
        <LanguageSwitch signedIn />
        <Menu position="bottom-end" withinPortal>
          <Menu.Target>
            <UnstyledButton c="white" fz={14} data-testid="user-menu">
              {me.name} ▾
            </UnstyledButton>
          </Menu.Target>
          <Menu.Dropdown>
            <Menu.Item component={NavLink} to="/account">
              {pageTitle("account")}
            </Menu.Item>
            {access?.pages.includes("members") && (
              <Menu.Item component={NavLink} to="/members">
                {pageTitle("members")}
              </Menu.Item>
            )}
            {me.platform_admin && (
              <Menu.Item component={NavLink} to="/platform">
                {pageTitle("platform")}
              </Menu.Item>
            )}
            <Menu.Divider />
            <Menu.Item onClick={signOut}>{i18n._("Sign out")}</Menu.Item>
          </Menu.Dropdown>
        </Menu>
      </Group>
    </Group>
  );
}
